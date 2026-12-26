"""Regression checks for release selection and packaging. No live hosts required."""

import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import ci, release_archive


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.stage = Path(temp.name)
        self.release = self.stage / "release"
        self.release.mkdir()
        self.output = self.stage / ".ci/artifacts"
        self.commit = "a" * 40
        (self.release / "REVISION").write_text(self.commit, encoding="ascii")

    def test_checkout_must_match_jenkins(self):
        with patch.dict(os.environ, GIT_COMMIT=self.commit):
            with patch.object(ci, "git", return_value="b" * 40):
                with self.assertRaises(SystemExit):
                    ci.revision()
            with patch.object(
                ci, "git", side_effect=[self.commit, " M server/main.py"]
            ):
                with self.assertRaises(SystemExit):
                    ci.revision()

    def test_local_build_omits_unstaged_deletions(self):
        icon = self.stage / "frontend/public/res/icon.png"
        icon.parent.mkdir(parents=True)
        icon.write_bytes(b"icon")
        paths = "frontend/old-icon.png\0frontend/public/res/icon.png\0"
        with (
            patch.object(ci, "ROOT", self.stage),
            patch.object(ci, "git", return_value=paths),
            patch.dict(os.environ, GIT_COMMIT=""),
        ):
            ci.copy_tracked(self.release, "frontend")
            self.assertEqual(
                (self.release / "frontend/public/res/icon.png").read_bytes(), b"icon"
            )
            self.assertFalse((self.release / "frontend/old-icon.png").exists())
            with patch.dict(os.environ, GIT_COMMIT=self.commit):
                with self.assertRaises(FileNotFoundError):
                    ci.copy_tracked(self.release, "frontend")

    def test_archive_scope_and_checksum(self):
        (self.stage / ".env").write_text("outside")
        ci.package(self.release, self.output)
        archive = self.output / ci.ARCHIVE
        checksum = (self.output / (ci.ARCHIVE + ".sha256")).read_text()
        self.assertEqual(
            checksum,
            hashlib.sha256(archive.read_bytes()).hexdigest() + "  pilotdeck.tar.gz\n",
        )
        with tarfile.open(archive) as bundle:
            self.assertEqual(bundle.getnames(), ["REVISION"])

    def test_stage_aliases_are_local_and_fail_fast(self):
        self.assertEqual(
            ci.GROUPS["all"],
            (
                "preflight",
                "deps",
                "lint",
                "unit",
                "frontend",
                "package",
                "verify",
            ),
        )
        self.assertEqual(ci.GROUPS["build"], ("frontend", "package", "verify"))
        with (
            patch("sys.argv", ["ci.py", "build"]),
            patch.dict(
                ci.STAGES,
                frontend=Mock(side_effect=SystemExit(7)),
                package=Mock(),
                verify=Mock(),
            ),
        ):
            with self.assertRaises(SystemExit) as failure:
                ci.main()
            self.assertEqual(failure.exception.code, 7)
            ci.STAGES["package"].assert_not_called()
            ci.STAGES["verify"].assert_not_called()

    def test_frontend_changes_in_same_dirty_checkout_reject_stale_stage(self):
        source = self.stage / "app.vue"
        source.write_text("initial")
        with patch.object(ci, "tracked", return_value=[("frontend/app.vue", source)]):
            first = ci.web_revision(self.commit + "-dirty")
            (self.release / "REVISION").write_text(first)
            ci.package(self.release, self.output)
            source.write_text("changed")
            second = ci.web_revision(self.commit + "-dirty")
            self.assertNotEqual(first, second)
            with self.assertRaisesRegex(SystemExit, "inputs changed"):
                release_archive.verify(self.output / ci.ARCHIVE, second)

    def test_extract_only_to_empty_directory_after_verification(self):
        ci.package(self.release, self.output)
        archive = self.output / ci.ARCHIVE
        target = self.stage / "unpacked"
        release_archive.verify(archive, self.commit, target)
        self.assertEqual((target / "REVISION").read_text(), self.commit)
        with self.assertRaisesRegex(SystemExit, "empty extraction"):
            release_archive.verify(archive, self.commit, target)
        archive.with_name(archive.name + ".sha256").write_text("invalid")
        with self.assertRaisesRegex(SystemExit, "FAILED"):
            release_archive.verify(archive, self.commit, self.stage / "missing")
        self.assertFalse((self.stage / "missing").exists())

    def test_reject_unsafe_or_duplicate_members_before_extracting(self):
        self.output.mkdir(parents=True)
        archive = self.output / ci.ARCHIVE
        for name in ("../outside", "/absolute", "C:/drive", "duplicate", "linked"):
            with self.subTest(name=name):
                with tarfile.open(archive, "w:gz") as bundle:
                    bundle.add(self.release / "REVISION", arcname="REVISION")
                    member = tarfile.TarInfo(
                        "revision" if name == "duplicate" else name
                    )
                    if name == "linked":
                        member.type = tarfile.SYMTYPE
                        member.linkname = "REVISION"
                    bundle.addfile(member)
                archive.with_name(archive.name + ".sha256").write_bytes(
                    release_archive.checksum(archive)
                )
                with self.assertRaisesRegex(SystemExit, "Invalid archive entry"):
                    release_archive.verify(
                        archive, self.commit, self.stage / "unpacked"
                    )
                self.assertFalse((self.stage / "unpacked").exists())

    def test_publish_preflight_never_invokes_ssh(self):
        ci.package(self.release, self.output)
        (self.stage / "scripts").mkdir()
        for name in ("publish.sh", "release_archive.py"):
            (self.stage / "scripts" / name).write_bytes(
                (ci.ROOT / "scripts" / name).read_bytes()
            )
        env = ci.isolated_env(self.stage)
        env["GIT_COMMIT"] = self.commit
        if os.name == "nt":
            env["PATH"] = str(Path(ci.BASH).parent) + os.pathsep + env["PATH"]
        # Supply only the simulated checkout, without a remote, credentials or an SSH agent.
        guard = """
            git() { if [[ $1 == rev-parse ]]; then echo "$GIT_COMMIT"; fi; }
            ssh() { echo unexpected-ssh; exit 3; }
            source scripts/publish.sh "$@"
        """

        def invoke(flag):
            result = subprocess.run(
                [ci.BASH, "-c", guard, "scripts/publish.sh", flag],
                cwd=self.stage,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotIn("unexpected-ssh", result.stdout)
            return result

        self.assertIn("Incomplete archive", invoke("--check").stderr)
        for name in release_archive.RELEASE_FILES:
            target = self.release / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("sample")
        ci.package(self.release, self.output)
        success = invoke("--check")
        self.assertEqual(success.returncode, 0, success.stderr)
        self.assertIn("No SSH", success.stdout)
        self.assertNotEqual(invoke("--typo").returncode, 0)
        (self.release / "REVISION").write_text(self.commit + "-dirty")
        ci.package(self.release, self.output)
        self.assertNotEqual(invoke("--check").returncode, 0)

    def test_health_requires_expected_process_and_endpoint(self):
        release = self.stage / "releases" / "demo"
        interpreter = release / ".venv/bin/python"
        interpreter.parent.mkdir(parents=True)
        interpreter.write_bytes(b'#!/usr/bin/env bash\nexec "$TEST_PYTHON" "$@"\n')
        interpreter.chmod(0o755)
        (release / "REVISION").write_text(self.commit)
        (self.stage / "health.sh").write_bytes(
            (ci.ROOT / "scripts/health.sh").read_bytes()
        )
        env = ci.isolated_env(self.stage)
        if os.name == "nt":
            env["PATH"] = str(Path(ci.BASH).parent) + os.pathsep + env["PATH"]
        guard = r"""
            export PILOTDECK_HOME="$PWD"
            export TEST_PYTHON=$(command -v python3)
            case "$(uname -s)" in MINGW*|MSYS*) TEST_PYTHON=$(command -v python) ;; esac
            systemctl() { if [[ $1 == show ]]; then echo 42; fi; }
            readlink() {
                if [[ $2 == /proc/42/cwd && $MODE == old ]]; then echo "$PWD/releases/old"
                else echo "$PWD/releases/demo"; fi
            }
            curl() { echo "{\"status\":\"$MODE\"}"; }
            source health.sh "$@"
        """
        for mode in ("healthy", "old", "offline"):
            result = subprocess.run(
                [ci.BASH, "-c", guard, "health.sh", self.commit],
                cwd=self.stage,
                env=dict(env, MODE=mode),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode == 0, mode == "healthy", result.stderr)
            if mode == "old":
                self.assertIn("Service process", result.stderr)

    def test_deploy_rejects_wrong_revision_and_corruption(self):
        ci.package(self.release, self.output)
        script = ci.ROOT / "scripts/deploy.sh"
        env = {**os.environ, "PILOTDECK_HOME": "/unused-test-target", "LC_ALL": "C"}
        if os.name == "nt":
            env["PATH"] = str(Path(ci.BASH).parent) + os.pathsep + env["PATH"]
        # Replace systemctl even if a future change accidentally moves the validation gate.
        guard = 'systemctl() { echo unexpected-systemctl; return 1; }; source "$0" "$@"'

        def deploy(revision):
            result = subprocess.run(
                [
                    ci.BASH,
                    "-c",
                    guard,
                    str(script.relative_to(ci.ROOT).as_posix()),
                    revision,
                ],
                cwd=self.stage,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("unexpected-systemctl", result.stdout)
            return result.stdout + result.stderr

        (self.stage / "scripts").mkdir()
        (self.stage / "scripts/deploy.sh").write_bytes(script.read_bytes())
        verifier = script.with_name("release_archive.py")
        (self.stage / "scripts/release_archive.py").write_bytes(verifier.read_bytes())
        self.assertIn("not the approved revision", deploy("b" * 40))
        with (self.output / ci.ARCHIVE).open("ab") as archive:
            archive.write(b"corrupted")
        self.assertIn("FAILED", deploy(self.commit))

"""Regression checks for release selection and packaging. No live hosts required."""

import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts import ci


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

    def test_deploy_rejects_wrong_revision_and_corruption(self):
        ci.package(self.release, self.output)
        script = ci.ROOT / "scripts/deploy.sh"
        env = {**os.environ, "PILOTDECK_HOME": "/unused-test-target", "LC_ALL": "C"}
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
        self.assertIn("not the approved revision", deploy("b" * 40))
        with (self.output / ci.ARCHIVE).open("ab") as archive:
            archive.write(b"corrupted")
        self.assertIn("FAILED", deploy(self.commit))

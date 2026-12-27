"""Local and Jenkins CI stages. No CI command connects to a deployment host."""

import argparse
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import release_archive
else:
    import release_archive


ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".ci"
ARTIFACTS = CI / "artifacts"
ARCHIVE = "pilotdeck.tar.gz"
WEB = CI / "frontend.tar.gz"
PYTHON = CI / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
INPUTS = (
    "frontend",
    "pilotdeck-skill",
    "scripts",
    "Jenkinsfile",
    ".nvmrc",
    "server/main.py",
    "server/requirements-cloud.txt",
    "server/mypm",
    "requirements.txt",
    "LICENSE",
)


def find_bash():
    # On Windows the first bash.exe may be a WSL launcher without a distribution.
    if os.name == "nt" and (git_exe := shutil.which("git")):
        git_bash = Path(git_exe).resolve().parents[1] / "usr/bin/bash.exe"
        if git_bash.is_file():
            return str(git_bash)
    return shutil.which("bash") or "bash"


BASH = find_bash()


def run(*args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().rstrip("\n")


def revision():
    commit = git("rev-parse", "--verify", "HEAD")
    if os.environ.get("GIT_COMMIT", commit) != commit:
        raise SystemExit("Jenkins checkout no longer matches HEAD")
    if git("status", "--porcelain", "--", *INPUTS):
        if os.environ.get("GIT_COMMIT"):
            raise SystemExit("Modified release inputs in Jenkins checkout")
        print(
            "Local build only: uncommitted inputs, untracked files excluded", flush=True
        )
        return commit + "-dirty"
    return commit


def node_tools():
    expected = (ROOT / ".nvmrc").read_text().strip()
    npm = shutil.which("npm")
    if not npm or not shutil.which("node"):
        raise SystemExit("Install Node.js and npm first")
    actual = subprocess.check_output(
        ["node", "-p", "process.versions.node"], text=True
    ).strip()
    version = subprocess.check_output([npm, "--version"], text=True).strip()
    if actual.split(".")[0] != expected or int(version.split(".")[0]) < 11:
        raise SystemExit(
            f"Need Node {expected}.x and npm 11+, found {actual} / {version}"
        )
    print(f"Node {actual}, npm {version}", flush=True)
    return npm


def preflight():
    if sys.version_info < (3, 10) or sqlite3.sqlite_version_info < (3, 31):
        raise SystemExit("Python 3.10+ and SQLite 3.31+ with JSON support required")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("SELECT json_valid('{}')")
    run(BASH, "-c", "exit 0")
    node_tools()
    print(
        f"Revision {revision()}, Python {sys.version.split()[0]}, SQLite {sqlite3.sqlite_version}"
    )


def dependencies():
    run(sys.executable, "-m", "venv", CI / "venv")
    run(
        PYTHON,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "-r",
        "requirements.txt",
        "-r",
        "scripts/requirements-ci.txt",
    )
    run(PYTHON, "-m", "pip", "check")


def lint():
    run(
        PYTHON,
        "-m",
        "ruff",
        "check",
        "server/main.py",
        "server/mypm",
        "pilotdeck-skill/scripts",
        "scripts/ci.py",
        "scripts/export_personal_library.py",
        "scripts/import_personal_library.py",
        "scripts/release_archive.py",
        "scripts/check_release.py",
        "scripts/smoke_test_api.py",
        "scripts/smoke_tasks_ui.py",
        "scripts/smoke_cloud_ui.py",
        *sorted(ROOT.glob("scripts/test_*.py")),
    )
    run(
        PYTHON,
        "-m",
        "mypy",
        "--cache-dir",
        CI / "mypy",
        "--ignore-missing-imports",
        "server/mypm",
    )
    for script in sorted(ROOT.glob("scripts/*.sh")):
        run(BASH, "-n", script.relative_to(ROOT).as_posix())


def isolated_env(temp):
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("PM_", "PILOTDECK_"))
    }
    env.update(PM_DB_FILE=str(Path(temp) / "test.db"), PYTHONUTF8="1")
    return env


def unit():
    with TemporaryDirectory(dir=CI) as temp:
        modules = [
            "scripts." + path.stem for path in sorted(ROOT.glob("scripts/test_*.py"))
        ]
        run(
            PYTHON,
            "-B",
            "-m",
            "unittest",
            "-v",
            *modules,
            "scripts.smoke_test_api",
            env=isolated_env(temp),
        )


def tracked(*paths, suffix=None):
    for name in git("ls-files", "-z", "--", *paths).split("\0"):
        if not name or (suffix and not name.endswith(suffix)):
            continue
        source = ROOT / name
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise SystemExit(f"Unexpected link in build inputs: {name}")
        # git ls-files includes files removed locally until the deletion is staged.
        if not source.exists() and not os.environ.get("GIT_COMMIT"):
            continue
        yield name, source


def copy_tracked(destination, *paths, suffix=None):
    for name, source in tracked(*paths, suffix=suffix):
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def web_revision(commit):
    # Two local edits may share HEAD-dirty. Bind the compiled assets to the actual files.
    digest = hashlib.sha256(commit.encode("ascii"))
    for name, path in tracked("frontend", ".nvmrc"):
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def verify_dist(dist):
    if not (dist / "index.html").read_bytes().strip() or not any(
        (dist / "assets").glob("*.js")
    ):
        raise SystemExit("Missing frontend entry point or JavaScript assets")


def frontend():
    npm = node_tools()
    source_id = web_revision(revision())
    with TemporaryDirectory(dir=CI) as temp:
        work = Path(temp)
        web = work / "frontend"
        copy_tracked(work, "frontend")
        run(npm, "ci", "--include=dev", "--no-audit", "--no-fund", cwd=web)
        run(npm, "run", "build", cwd=web)
        verify_dist(web / "dist")
        if web_revision(revision()) != source_id:
            raise SystemExit("Frontend inputs changed during compilation")
        stage = work / "stage"
        (stage / "frontend").mkdir(parents=True)
        (web / "dist").rename(stage / "frontend/dist")
        (stage / "REVISION").write_text(source_id + "\n", encoding="ascii")
        release_archive.pack(stage, WEB)


def package(release, output):
    release_archive.pack(release, output / ARCHIVE)


def assemble():
    commit = revision()
    with TemporaryDirectory(dir=CI) as temp:
        release = Path(temp) / "release"
        web = Path(temp) / "compiled"
        release_archive.verify(WEB, web_revision(commit), web)
        verify_dist(web / "frontend/dist")
        (release / "frontend").mkdir(parents=True)
        (web / "frontend/dist").rename(release / "frontend/dist")
        copy_tracked(
            release,
            "server/main.py",
            "server/mypm",
            "scripts/sqlite_backup.py",
            "scripts/export_personal_library.py",
            "scripts/import_personal_library.py",
            suffix=".py",
        )
        copy_tracked(release, "pilotdeck-skill", suffix=(".md", ".py"))
        copy_tracked(release, "requirements.txt", "server/requirements-cloud.txt", "LICENSE")
        (release / "REVISION").write_text(commit + "\n", encoding="ascii")
        if revision() != commit:
            raise SystemExit("Checkout changed during assembly")
        package(release, ARTIFACTS)


def verify():
    with TemporaryDirectory(dir=CI) as temp:
        release = Path(temp) / "release"
        release_archive.verify(
            ARTIFACTS / ARCHIVE,
            revision(),
            release,
            required=release_archive.RELEASE_FILES,
        )
        verify_dist(release / "frontend/dist")
        run(
            PYTHON,
            "-I",
            "-B",
            "scripts/check_release.py",
            release,
            env=isolated_env(temp),
        )


def ui():
    with TemporaryDirectory(dir=CI) as temp:
        release = Path(temp) / "release"
        release_archive.verify(
            ARTIFACTS / ARCHIVE,
            revision(),
            release,
            required=release_archive.RELEASE_FILES,
        )
        env = isolated_env(temp)
        env["PILOTDECK_UI_DIST"] = str(release / "frontend/dist")
        # Playwright and Edge are optional and stay outside the CI virtual environment.
        local = (
            ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        browser_python = os.environ.get("PILOTDECK_UI_PYTHON") or (
            local if local.is_file() else sys.executable
        )
        run(browser_python, "-B", "-m", "scripts.smoke_tasks_ui", env=env)
        run(browser_python, "-B", "-m", "scripts.smoke_cloud_ui", env=env)


def publish_check():
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("PILOTDECK_SSH_"):
            del env[key]
    if os.name == "nt":
        env["PATH"] = str(Path(BASH).parent) + os.pathsep + env["PATH"]
    run(BASH, "scripts/publish.sh", "--check", env=env)


STAGES = {
    "preflight": preflight,
    "deps": dependencies,
    "lint": lint,
    "unit": unit,
    "frontend": frontend,
    "package": assemble,
    "verify": verify,
    "ui": ui,
    "publish-check": publish_check,
}
GROUPS = {
    "prepare": ("preflight", "deps"),
    "test": ("lint", "unit"),
    "build": ("frontend", "package", "verify"),
}
GROUPS["all"] = GROUPS["prepare"] + GROUPS["test"] + GROUPS["build"]


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="all = prepare + test + build. ui is optional."
    )
    parser.add_argument("stage", choices=[*STAGES, *GROUPS])
    name = parser.parse_args().stage
    CI.mkdir(exist_ok=True)
    # A local Windows toolchain can coexist with a different system Node version.
    tools = CI / "pd-toolchain/node_modules"
    node = tools / "node-win-x64/bin"
    if os.name == "nt" and (node / "node.exe").is_file():
        os.environ["PATH"] = os.pathsep.join(
            [str(node), str(tools / ".bin"), os.environ["PATH"]]
        )
    for stage in GROUPS.get(name, (name,)):
        print(f"\n=== PilotDeck: {stage} ===", flush=True)
        if stage in ("lint", "unit", "verify") and not PYTHON.is_file():
            raise SystemExit("Missing CI virtual environment. Run prepare first.")
        STAGES[stage]()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.returncode) from None
    except OSError as exc:
        raise SystemExit(str(exc)) from None

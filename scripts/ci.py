"""PilotDeck CI stages. Run from a Git checkout with Python 3.10+."""

import argparse
from contextlib import closing
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".ci"
ARTIFACTS = CI / "artifacts"
PYTHON = CI / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
ARCHIVE = "pilotdeck.tar.gz"
BASH = shutil.which("bash") or "bash"


def run(*args, cwd=ROOT, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def revision():
    commit = git("rev-parse", "--verify", "HEAD")
    if os.environ.get("GIT_COMMIT", commit) != commit:
        raise SystemExit("Jenkins checkout no longer matches HEAD")
    inputs = (
        "frontend",
        "pilotdeck-skill",
        "scripts",
        "Jenkinsfile",
        "server/main.py",
        "server/mypm",
        "requirements.txt",
        "LICENSE",
    )
    if git("status", "--porcelain", "--", *inputs):
        if os.environ.get("GIT_COMMIT"):
            raise SystemExit("Modified release inputs in Jenkins checkout")
        print(
            "Local build only: uncommitted inputs, untracked files excluded", flush=True
        )
        return commit + "-dirty"
    return commit


def prepare():
    if sys.version_info < (3, 10) or sqlite3.sqlite_version_info < (3, 31):
        raise SystemExit("Python 3.10+ and SQLite 3.31+ with JSON support required")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("SELECT json_valid('{}')")
    expected = (ROOT / ".nvmrc").read_text().strip()
    actual = subprocess.check_output(
        ["node", "-p", "process.versions.node"], text=True
    ).strip()
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("npm is required")
    npm_version = subprocess.check_output([npm, "--version"], text=True).strip()
    if actual.split(".")[0] != expected or int(npm_version.split(".")[0]) < 11:
        raise SystemExit(
            f"Need Node {expected}.x and npm 11+, found {actual} / {npm_version}"
        )
    print(
        f"Building {revision()} with Node {actual}, npm {npm_version}, Python {sys.version.split()[0]}",
        flush=True,
    )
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


def test():
    run(
        PYTHON,
        "-m",
        "ruff",
        "check",
        "server/mypm",
        "scripts/ci.py",
        "scripts/check_release.py",
        "scripts/test_ci.py",
        "scripts/smoke_test_api.py",
        "scripts/test_tasks.py",
        "scripts/test_access.py",
        "scripts/test_skill.py",
        "pilotdeck-skill/scripts",
        "scripts/smoke_tasks_ui.py",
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
    for script in ("scripts/publish.sh", "scripts/deploy.sh"):
        run(BASH, "-n", script)
    with TemporaryDirectory(dir=CI) as temp:
        env = os.environ.copy()
        for key in list(env):
            if key.startswith(("PM_", "PILOTDECK_")):
                del env[key]
        env["PM_DB_FILE"] = str(Path(temp) / "test.db")
        run(
            PYTHON,
            "-B",
            "-m",
            "unittest",
            "-v",
            "scripts.test_tasks",
            "scripts.test_access",
            "scripts.test_skill",
            "scripts.smoke_test_api",
            "scripts.test_ci",
            env=env,
        )


def copy_tracked(destination, *paths, suffix=None):
    for name in git("ls-files", "-z", "--", *paths).split("\0"):
        if not name or (suffix and not name.endswith(suffix)):
            continue
        source = ROOT / name
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise SystemExit(f"Unexpected link in build inputs: {name}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def verify_dist(dist):
    if not (dist / "index.html").read_bytes().strip() or not any(
        (dist / "assets").glob("*.js")
    ):
        raise SystemExit("Missing frontend entry point or JavaScript assets")


def build():
    commit = revision()
    with TemporaryDirectory(dir=CI) as temp:
        work = Path(temp)
        frontend = work / "frontend"
        # Isolate npm ci from developer node_modules and ignored .env files.
        copy_tracked(work, "frontend")
        npm = shutil.which("npm")
        run(npm, "ci", "--include=dev", "--no-audit", "--no-fund", cwd=frontend)
        run(npm, "run", "build", cwd=frontend)
        verify_dist(frontend / "dist")
        release = work / "release"
        copy_tracked(
            release,
            "server/main.py",
            "server/mypm",
            "scripts/sqlite_backup.py",
            suffix=".py",
        )
        copy_tracked(release, "pilotdeck-skill", suffix=(".md", ".py"))
        copy_tracked(release, "requirements.txt", "LICENSE")
        shutil.copytree(frontend / "dist", release / "frontend/dist", symlinks=True)
        (release / "REVISION").write_text(commit + "\n", encoding="ascii")
        run(PYTHON, "-I", "-B", "scripts/check_release.py", release)
        if revision() != commit:
            raise SystemExit("Checkout changed during build")
        package(release, ARTIFACTS)


def package(release, output):
    output.mkdir(parents=True, exist_ok=True)
    archive = output / ARCHIVE
    with tarfile.open(archive, "w:gz") as bundle:
        for path in sorted(release.rglob("*")):
            if path.is_symlink():
                raise SystemExit(f"Unexpected link: {path.name}")
            if path.is_file():
                bundle.add(
                    path, arcname=path.relative_to(release).as_posix(), recursive=False
                )
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (output / (ARCHIVE + ".sha256")).write_bytes(
        f"{digest}  {ARCHIVE}\n".encode("ascii")
    )
    print(f"{ARCHIVE} SHA256 {digest}")


if __name__ == "__main__":
    stages = {"prepare": prepare, "test": test, "build": build}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=[*stages, "all"])
    stage = parser.parse_args().stage
    for name, action in stages.items():
        if stage in ("all", name):
            action()

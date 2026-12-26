"""Create and verify the same archives on a build agent and a Linux host."""

import argparse
import hashlib
from pathlib import Path, PureWindowsPath
import shutil
import tarfile
from tempfile import TemporaryDirectory


RELEASE_FILES = {
    "server/main.py",
    "server/mypm/app.py",
    "requirements.txt",
    "LICENSE",
    "frontend/dist/index.html",
    "scripts/sqlite_backup.py",
    "pilotdeck-skill/SKILL.md",
    "pilotdeck-skill/scripts/pilotdeck.py",
}


def checksum(archive: Path) -> bytes:
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"{digest.hexdigest()}  {archive.name}\n".encode("ascii")


def pack(source: Path, archive: Path) -> None:
    """Publish complete files only. A partially replaced pair fails verification."""
    archive.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=archive.parent) as temp:
        draft = Path(temp) / archive.name
        with tarfile.open(draft, "w:gz") as bundle:
            for path in sorted(source.rglob("*")):
                if path.is_symlink():
                    raise SystemExit(f"Unexpected link: {path.name}")
                if path.is_file():
                    bundle.add(
                        path,
                        arcname=path.relative_to(source).as_posix(),
                        recursive=False,
                    )
        sidecar = draft.with_name(draft.name + ".sha256")
        sidecar.write_bytes(checksum(draft))
        draft.replace(archive)
        sidecar.replace(archive.parent / sidecar.name)
    print(f"Created {archive}", flush=True)


def verify(
    archive: Path, revision: str, destination: Path | None = None, *, required=()
) -> None:
    """Validate before extraction, including on Python 3.10 without tar extraction filters."""
    sidecar = archive.with_name(archive.name + ".sha256")
    if not archive.is_file() or not sidecar.is_file():
        raise SystemExit(f"Missing archive or checksum: {archive}")
    if sidecar.read_bytes() != checksum(archive):
        raise SystemExit(f"Checksum FAILED: {archive.name}")
    with tarfile.open(archive, "r:gz") as bundle:
        names = set()
        for entry in bundle.getmembers():
            name = entry.name
            if (
                not entry.isfile()
                or "\\" in name
                or ":" in name
                or any(
                    part in ("", ".", "..")
                    or part.endswith((" ", "."))
                    or PureWindowsPath(part).is_reserved()
                    for part in name.split("/")
                )
                or name.casefold() in names
            ):
                raise SystemExit(f"Invalid archive entry: {name!r}")
            names.add(name.casefold())
        if (
            "REVISION" not in bundle.getnames()
            or bundle.getmember("REVISION").size > 128
        ):
            raise SystemExit("Missing or invalid REVISION")
        if bundle.extractfile("REVISION").read().strip() != revision.encode("ascii"):
            raise SystemExit("Archive is not the approved revision or inputs changed")
        missing = set(required).difference(bundle.getnames())
        if missing:
            raise SystemExit("Incomplete archive: " + ", ".join(sorted(missing)))
        if destination is not None:
            destination.mkdir(parents=True, exist_ok=True)
            if destination.is_symlink() or any(destination.iterdir()):
                raise SystemExit("Expected an empty extraction directory")
            for entry in bundle.getmembers():
                target = destination / entry.name
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(entry) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    print(f"Verified {archive.name} ({revision})", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--extract", type=Path)
    args = parser.parse_args()
    verify(
        Path(".ci/artifacts/pilotdeck.tar.gz"),
        args.revision,
        args.extract,
        required=RELEASE_FILES,
    )

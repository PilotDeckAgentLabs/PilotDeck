"""Boot a packaged PilotDeck against an empty DB or a disposable snapshot copy."""

import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def check_cloud(root: Path):
    from server.mypm import Config, create_app

    config = Config()
    if not (Path(config.ROOT_DIR) / "server" / "requirements-cloud.txt").is_file():
        raise SystemExit("Missing Cloud dependency manifest")
    config.PILOTDECK_MODE = "cloud"
    config.CLOUD_LOCAL = True
    config.CLOUD_DIR = str(root / "cloud")
    config.DEBUG = False
    client = create_app(config).test_client()
    if client.get("/api/auth/config").json["data"]["mode"] != "cloud":
        raise SystemExit("Missing Cloud entry")
    signed = client.post(
        "/api/auth/register",
        json={
            "email": "smoke@example.test",
            "password": "temporary-cloud-smoke",
        },
    )
    if not signed.is_json or not signed.json.get("data", {}).get("user", {}).get(
        "libraryId"
    ):
        raise SystemExit("Could not provision a private Cloud library")
    if client.get("/api/projects").json.get("data") != []:
        raise SystemExit("New account must start with an empty project list")
    if client.get("/api/admin/backup").status_code != 404:
        raise SystemExit("Cloud must not expose operator APIs")
    print("Cloud release smoke test passed")


def check_release(release: Path, snapshot: Path | None = None):
    with TemporaryDirectory() as temp, patch.dict(os.environ):
        # This probe may also run on a configured host. Never use its accounts or SMTP.
        for key in list(os.environ):
            if key.startswith("PILOTDECK_"):
                del os.environ[key]
        database = Path(temp) / "smoke.db"
        if snapshot is not None:
            shutil.copyfile(snapshot, database)
        os.environ["PM_DB_FILE"] = str(database)
        sys.path.insert(0, str(release.resolve()))
        from server.mypm import create_app

        client = create_app().test_client()
        if client.get("/api/health").json["status"] != "healthy":
            raise SystemExit("Health probe failed")
        if not client.get("/api/meta").json["success"]:
            raise SystemExit("Metadata probe failed")
        if b'<div id="app">' not in client.get("/tasks").data:
            raise SystemExit("Missing task SPA entry")
        if client.get("/api/projects").status_code != 401:
            raise SystemExit("Anonymous project access must be denied")
        with client.session_transaction() as owner:
            owner.update(user_id="release-check", role="admin")
        if client.get("/api/access/skill.zip").status_code != 200:
            raise SystemExit("Missing packaged Skill")
        print("Release smoke test passed")
        check_cloud(Path(temp))


if __name__ == "__main__":
    check_release(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)

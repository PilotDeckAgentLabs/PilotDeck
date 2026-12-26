"""Boot a packaged PilotDeck against an empty DB or a disposable snapshot copy."""

import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory


def check_release(release: Path, snapshot: Path | None = None):
    with TemporaryDirectory() as temp:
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


if __name__ == "__main__":
    check_release(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)

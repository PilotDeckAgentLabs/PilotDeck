"""SQLite utilities shared by projects, the agent directory and telemetry."""
import json
from contextlib import closing
from datetime import datetime
from typing import Any, Optional
from .sqlite_db import connect, migrate


class Database:
    def __init__(self, path: str, *, library_id: str | None = None):
        self.path = path
        with closing(connect(path)) as db:
            if library_id is not None and _meta_get(db, "library_id") != library_id:
                raise ValueError("Library identity mismatch")
            migrate(db, local_users=library_id is None)


class Store:
    def __init__(self, db_path: str | Database):
        self.db_path = db_path.path if isinstance(db_path, Database) else Database(db_path).path


def _now() -> str:
    return datetime.now().isoformat()


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False)


def _json_loads(s: str) -> Any:
    return json.loads(s)


def _meta_get(conn, key: str) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return str(row["value"]) if row else None


def _meta_set(conn, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )

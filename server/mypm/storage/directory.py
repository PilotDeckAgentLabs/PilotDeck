"""Profiles and capabilities have one lifecycle and distinct normalization rules."""
from collections.abc import Callable
from contextlib import closing

from .base import Store, _json_dumps, _json_loads, _meta_set, _now
from .sqlite_db import connect
from ..domain.models import normalize_agent_profile, normalize_agent_capability


class DirectoryStore(Store):
    # Table/column identifiers are fixed by the two subclasses, never by API input.
    table: str
    normalize: Callable[[dict], tuple[dict, bool]]

    @staticmethod
    def _item(row):
        item = _json_loads(row["payload_json"])
        record = {k: row[k] for k in ("id", "name", "role") if k in row.keys()}
        return {**item, **record, "enabled": bool(row["enabled"]),
                "createdAt": row["created_at"], "updatedAt": row["updated_at"]}

    def list(self, *, enabled: bool | None = None):
        where = "" if enabled is None else " WHERE enabled=?"
        params = () if enabled is None else (int(enabled),)
        with closing(connect(self.db_path)) as db:
            rows = db.execute(f"SELECT * FROM {self.table}{where} ORDER BY updated_at DESC", params)
            return [self._item(row) for row in rows]

    def _get(self, db, key):
        row = db.execute(f"SELECT * FROM {self.table} WHERE id=?", (key,)).fetchone()
        return self._item(row) if row else None

    def get(self, key):
        with closing(connect(self.db_path)) as db:
            return self._get(db, key)

    def _save(self, db, item):
        values = dict(id=item["id"], name=item["name"], enabled=int(item["enabled"]),
                      created_at=item["createdAt"], updated_at=item["updatedAt"],
                      payload_json=_json_dumps(item))
        if self.table == "agent_profiles":
            values["role"] = str(item.get("role") or "")
        names = ", ".join(values)
        params = ", ".join(":" + name for name in values)
        changes = ", ".join(f"{k}=excluded.{k}" for k in values if k not in ("id", "created_at"))
        db.execute(f"INSERT INTO {self.table} ({names}) VALUES ({params}) ON CONFLICT(id) DO UPDATE SET {changes}", values)
        _meta_set(db, self.table + ".lastUpdated", _now())
        return item

    def create(self, payload):
        item, _ = self.normalize(payload)
        with closing(connect(self.db_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self._get(db, item["id"]) or self._save(db, item)

    def patch(self, key, patch):
        with closing(connect(self.db_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current = self._get(db, key)
            if not current:
                raise KeyError(key)
            updates = {k: v for k, v in patch.items() if k not in ("id", "createdAt")}
            item, _ = self.normalize({**current, **updates, "updatedAt": _now()})
            return self._save(db, item)

    def delete(self, key):
        with closing(connect(self.db_path)) as db, db:
            if not db.execute(f"DELETE FROM {self.table} WHERE id=?", (key,)).rowcount:
                raise KeyError(key)
            _meta_set(db, self.table + ".lastUpdated", _now())


class AgentProfilesStore(DirectoryStore):
    table = "agent_profiles"
    normalize = staticmethod(normalize_agent_profile)


class AgentCapabilitiesStore(DirectoryStore):
    table = "agent_capabilities"
    normalize = staticmethod(normalize_agent_capability)

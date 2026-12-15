from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple

from .base import Store, _now, _json_dumps, _json_loads, _meta_set
from .sqlite_db import connect
from ..domain.models import AgentRun, AgentEvent, normalize_agent_run, normalize_agent_event


class AgentRunsStore(Store):

    def _insert_run(self, conn, run: AgentRun) -> None:
        payload = dict(run)

        project_id = payload.get("projectId")
        if project_id:
            row = conn.execute(
                "SELECT 1 AS ok FROM projects WHERE id=?", (str(project_id),)
            ).fetchone()
            if not row:
                project_id = None

        conn.execute(
            (
                "INSERT INTO agent_runs(id, project_id, agent_id, status, created_at, updated_at, started_at, finished_at, payload_json) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                str(payload.get("id")),
                project_id,
                payload.get("agentId"),
                payload.get("status"),
                payload.get("createdAt"),
                payload.get("updatedAt"),
                payload.get("startedAt"),
                payload.get("finishedAt"),
                _json_dumps(payload),
            ),
        )

    def _row_to_run(self, row) -> AgentRun:
        payload = _json_loads(row["payload_json"])
        if isinstance(payload, dict):
            payload["id"] = row["id"]
            payload["projectId"] = row["project_id"]
            payload["agentId"] = row["agent_id"]
            payload["status"] = row["status"]
            payload["createdAt"] = row["created_at"]
            payload["updatedAt"] = row["updated_at"]
            payload["startedAt"] = row["started_at"]
            payload["finishedAt"] = row["finished_at"]
            return payload
        return {"id": row["id"]}

    def create(self, run_data: Dict[str, Any]) -> AgentRun:
        nr, _ = normalize_agent_run(run_data)
        conn = connect(self.db_path)
        try:
            with conn:
                existing = conn.execute(
                    "SELECT * FROM agent_runs WHERE id=?", (str(nr.get("id")),)
                ).fetchone()
                if existing:
                    return self._row_to_run(existing)
                self._insert_run(conn, nr)
                _meta_set(conn, "agent_runs.lastUpdated", _now())
                return nr
        finally:
            conn.close()

    def get(self, run_id: str) -> Optional[AgentRun]:
        conn = connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM agent_runs WHERE id=?", (run_id,)
            ).fetchone()
            return self._row_to_run(row) if row else None
        finally:
            conn.close()

    def list(
        self,
        *,
        project_id: Optional[str],
        agent_id: Optional[str],
        status: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[AgentRun], int]:
        conn = connect(self.db_path)
        try:
            where = []
            args: List[Any] = []
            if project_id:
                where.append("project_id=?")
                args.append(project_id)
            if agent_id:
                where.append("agent_id=?")
                args.append(agent_id)
            if status:
                where.append("status=?")
                args.append(status)

            sql_base = "FROM agent_runs"
            if where:
                sql_base += " WHERE " + " AND ".join(where)

            total_row = conn.execute(
                "SELECT COUNT(1) AS n " + sql_base, tuple(args)
            ).fetchone()
            total = int(total_row["n"] if total_row else 0)

            rows = conn.execute(
                "SELECT * " + sql_base + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
                tuple(args + [int(limit), int(offset)]),
            ).fetchall()
            return [self._row_to_run(r) for r in rows], total
        finally:
            conn.close()

    def patch(self, run_id: str, patch: Dict[str, Any]) -> AgentRun:
        conn = connect(self.db_path)
        try:
            with conn:
                row = conn.execute(
                    "SELECT * FROM agent_runs WHERE id=?", (run_id,)
                ).fetchone()
                if not row:
                    raise KeyError("not found")
                cur = self._row_to_run(row)

                protected = {"id", "createdAt"}
                for k, v in (patch or {}).items():
                    if k in protected:
                        continue
                    if k == "links" and not isinstance(v, list):
                        continue
                    if k == "metrics" and not isinstance(v, dict):
                        continue
                    if k == "tags" and not isinstance(v, list):
                        continue
                    if k == "meta" and not isinstance(v, dict):
                        continue
                    cur[k] = v

                cur["id"] = run_id
                cur["updatedAt"] = _now()
                nr, _ = normalize_agent_run(cur)

                conn.execute(
                    (
                        "UPDATE agent_runs SET project_id=?, agent_id=?, status=?, created_at=?, updated_at=?, started_at=?, finished_at=?, payload_json=? "
                        "WHERE id=?"
                    ),
                    (
                        nr.get("projectId"),
                        nr.get("agentId"),
                        nr.get("status"),
                        nr.get("createdAt"),
                        nr.get("updatedAt"),
                        nr.get("startedAt"),
                        nr.get("finishedAt"),
                        _json_dumps(nr),
                        run_id,
                    ),
                )
                _meta_set(conn, "agent_runs.lastUpdated", _now())
                return nr
        finally:
            conn.close()


class AgentEventsStore(Store):

    def _insert_event(self, conn, evt: AgentEvent) -> None:
        payload = dict(evt)
        conn.execute(
            (
                "INSERT OR IGNORE INTO agent_events(id, ts, type, level, project_id, run_id, agent_id, title, message, payload_json) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                payload.get("id"),
                payload.get("ts"),
                payload.get("type"),
                payload.get("level"),
                payload.get("projectId"),
                payload.get("runId"),
                payload.get("agentId"),
                payload.get("title"),
                payload.get("message"),
                _json_dumps(payload),
            ),
        )

    def append(self, event: Dict[str, Any]) -> None:
        evt = normalize_agent_event(event)
        conn = connect(self.db_path)
        try:
            with conn:
                self._insert_event(conn, evt)
        finally:
            conn.close()

    def exists(self, event_id: str) -> Optional[Dict[str, Any]]:
        if not event_id:
            return None
        conn = connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT payload_json FROM agent_events WHERE id=?", (event_id,)
            ).fetchone()
            if not row:
                return None
            obj = _json_loads(row["payload_json"])
            return obj if isinstance(obj, dict) else None
        finally:
            conn.close()

    def normalize_for_read(self, obj) -> Dict[str, Any]:
        return normalize_agent_event(obj)

    def list(
        self,
        *,
        project_id: Optional[str],
        run_id: Optional[str],
        agent_id: Optional[str],
        typ: Optional[str],
        since_dt,
        limit: int,
    ) -> List[Dict[str, Any]]:
        # since_dt is a datetime or None (parsed in API layer).
        since = since_dt.isoformat() if since_dt else None

        conn = connect(self.db_path)
        try:
            where = []
            args: List[Any] = []
            if project_id:
                where.append("project_id=?")
                args.append(project_id)
            if run_id:
                where.append("run_id=?")
                args.append(run_id)
            if agent_id:
                where.append("agent_id=?")
                args.append(agent_id)
            if typ:
                where.append("type=?")
                args.append(typ)
            if since:
                where.append("ts>=?")
                args.append(since)

            sql = "SELECT payload_json FROM agent_events"
            if where:
                sql += " WHERE " + " AND ".join(where)
            # Mimic legacy behavior: return the most recent N events, in ascending time order.
            sql += " ORDER BY ts DESC"
            sql += " LIMIT ?"
            args.append(int(limit))

            rows = conn.execute(sql, tuple(args)).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                try:
                    obj = _json_loads(r["payload_json"])
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                out.append(self.normalize_for_read(obj))
            out.reverse()
            return out
        finally:
            conn.close()

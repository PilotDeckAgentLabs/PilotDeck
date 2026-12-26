"""Private project routing directory. Host paths are metadata, never opened here."""

import json
from datetime import datetime, timezone
from sqlite3 import Connection

from .model import TaskError
from .validation import field


def directory(db: Connection, project_id: str | None = None) -> list[dict]:
    rows = db.execute(
        """
        SELECT p.id, p.name, w.payload_json FROM projects p
        LEFT JOIN project_workspaces w ON w.project_id=p.id
            AND w.version=(SELECT max(version) FROM project_workspaces WHERE project_id=p.id)
        WHERE ? IS NULL OR p.id=? ORDER BY p.sort_order,p.id
        """,
        (project_id, project_id),
    )
    return [
        {
            "projectId": row["id"],
            "name": row["name"],
            **(
                json.loads(row["payload_json"])
                if row["payload_json"]
                else {
                    "version": 0,
                    "area": "",
                    "workspace": "",
                    "notesPath": "",
                    "codexProjectId": "",
                    "evidence": "",
                    "sessions": [],
                }
            ),
        }
        for row in rows
    ]


def current(db: Connection, project_id: str) -> dict:
    rows = directory(db, project_id)
    if not rows:
        raise TaskError("项目不存在", 404)
    return rows[0]


def revisions(db: Connection, project_id: str) -> list[dict]:
    current(db, project_id)
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT payload_json FROM project_workspaces WHERE project_id=? ORDER BY version DESC",
            (project_id,),
        )
    ]


def save(db: Connection, project_id: str, body: dict, actor: str) -> dict:
    previous = current(db, project_id)
    version = body.get("version")
    if type(version) is not int or version != previous["version"]:
        raise TaskError("请重新读取工作空间并核对版本", 409)
    sessions = body.get("sessions")
    if not isinstance(sessions, list) or len(sessions) > 200:
        raise TaskError("需要完整的 sessions 列表，最多 200 项")
    entries = []
    seen = set()
    for session in sessions:
        if not isinstance(session, dict):
            raise TaskError("会话格式错误")
        sid = field(session, "sessionId", True, 200)
        status = field(session, "status", True, 16)
        if status not in ("candidate", "confirmed", "inactive") or sid in seen:
            raise TaskError("会话状态无效或 ID 重复")
        seen.add(sid)
        entries.append(
            dict(
                sessionId=sid,
                agent=field(session, "agent", True, 120),
                responsibility=field(session, "responsibility", True, 500),
                status=status,
            )
        )
    record: dict = dict(
        area=field(body, "area", limit=120),
        workspace=field(body, "workspace"),
        notesPath=field(body, "notesPath"),
        codexProjectId=field(body, "codexProjectId"),
        sessions=entries,
        evidence=field(body, "evidence", True, 1000),
    )
    if any(s["status"] == "confirmed" for s in entries) and not (
        record["workspace"] and record["codexProjectId"]
    ):
        raise TaskError("确认执行会话前请核对工程目录和 Codex 工程")
    if all(previous[key] == value for key, value in record.items()):
        return previous
    record.update(
        version=version + 1,
        updatedAt=datetime.now(timezone.utc).isoformat(),
        updatedBy=actor,
    )
    db.execute(
        "INSERT INTO project_workspaces VALUES (?,?,?)",
        (project_id, version + 1, json.dumps(record, ensure_ascii=False)),
    )
    return {**previous, **record}


def resolve_assignment(db: Connection, project_id: str, body: dict) -> dict:
    mapping = current(db, project_id)
    version = body.get("workspaceVersion")
    if "workspaceVersion" not in body and not mapping["version"]:
        return body  # Preserve manual assignments for projects without a directory.
    if type(version) is not int or version != mapping["version"]:
        raise TaskError("工作空间已更新，请重新核对会话", 409)
    sid = field(body, "sessionId", True, 200)
    for session in mapping["sessions"]:
        if session["sessionId"] == sid and session["status"] == "confirmed":
            expected = dict(
                projectId=project_id,
                agent=session["agent"],
                workspace=mapping["workspace"],
                codexProjectId=mapping["codexProjectId"],
            )
            if any(body.get(key, value) != value for key, value in expected.items()):
                raise TaskError("委派与工作空间不一致", 409)
            return {**body, **expected}
    raise TaskError("请选择该项目已确认的会话", 409)

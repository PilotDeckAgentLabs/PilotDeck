"""SQLite reads and writes. Callers own the transaction."""

import json
from contextlib import closing, contextmanager
from sqlite3 import Connection

from ..storage.sqlite_db import connect
from .model import TaskError, TaskEvent, TaskQuery, TaskSnapshot


@contextmanager
def transaction(path: str, *, write=False):
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def _read_payload(raw: str):
    # Legacy snapshots and events predate execution modes. Never rewrite audit history.
    payload = json.loads(raw)
    if payload.get("executionMode") is None:
        payload["executionMode"] = "agent"
    if payload.get("executionReason") is None:
        payload["executionReason"] = ""
    return payload


def get(db: Connection, task_id: str) -> TaskSnapshot:
    row = db.execute("SELECT payload_json FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise TaskError("任务不存在", 404)
    return _read_payload(row[0])


def history(db: Connection, task_id: str) -> list[TaskEvent]:
    return [
        _read_payload(row[0])
        for row in db.execute(
            "SELECT payload_json FROM task_events WHERE task_id=? ORDER BY version",
            (task_id,),
        )
    ]


def check_references(db: Connection, task: TaskSnapshot) -> None:
    pid = task["projectId"]
    if pid and not db.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        raise TaskError("项目不存在")
    if task["parentId"]:
        original = get(db, task["parentId"])
        if original["state"] != "done" or original["projectId"] != pid:
            raise TaskError("请从同项目的已完成任务创建后续任务")
    if (
        task["sourceKey"]
        and db.execute(
            "SELECT 1 FROM tasks WHERE source_key=? AND id<>?",
            (task["sourceKey"], task["id"]),
        ).fetchone()
    ):
        raise TaskError("该来源已登记，请核对已有任务", 409)


def save(db: Connection, task: TaskSnapshot, event: TaskEvent) -> None:
    db.execute(
        """
        INSERT INTO tasks(id, project_id, source_key, session_id, payload_json)
        VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET project_id=excluded.project_id,
        session_id=excluded.session_id, payload_json=excluded.payload_json
    """,
        (
            task["id"],
            task["projectId"],
            task["sourceKey"] or None,
            task["sessionId"],
            json.dumps(task, ensure_ascii=False),
        ),
    )
    db.execute(
        "INSERT INTO task_events(task_id,version,payload_json) VALUES(?,?,?)",
        (task["id"], task["version"], json.dumps(event, ensure_ascii=False)),
    )


# Compact projection for polling. Exclude delivery bodies, screenshots and audit logs.
BOARD_COLUMNS = """
    id, project_id AS projectId, state, priority, session_id AS sessionId, version,
    created_at AS createdAt, updated_at AS updatedAt, parent_id AS parentId,
    json_extract(payload_json,'$.title') AS title,
    json_extract(payload_json,'$.goal') AS goal,
    source_key AS sourceKey,
    json_extract(payload_json,'$.sourceDigest') AS sourceDigest,
    json_extract(payload_json,'$.area') AS area,
    json_extract(payload_json,'$.workspaceVersion') AS workspaceVersion,
    CASE WHEN state='assigned' AND json_extract(payload_json,'$.workspaceVersion') IS NOT NULL
         THEN json_extract(payload_json,'$.workspaceVersion') IS NOT
            (SELECT max(w.version) FROM project_workspaces w WHERE w.project_id=tasks.project_id)
         ELSE 0 END AS mappingChanged,
    json_extract(payload_json,'$.sentAt') AS sentAt,
    json_extract(payload_json,'$.finding') AS finding,
    json_extract(payload_json,'$.observedSessionId') AS observedSessionId,
    json_extract(payload_json,'$.reportVersion') AS reportVersion,
    json_extract(payload_json,'$.agent') AS agent,
    json_extract(payload_json,'$.stage') AS stage,
    json_extract(payload_json,'$.next') AS next,
    json_extract(payload_json,'$.lastAction') AS lastAction,
    json_extract(payload_json,'$.lastDetail') AS lastDetail,
    json_extract(payload_json,'$.reason') AS reason,
    coalesce(json_extract(payload_json,'$.executionMode'),'agent') AS executionMode,
    coalesce(json_extract(payload_json,'$.executionReason'),'') AS executionReason,
    json_extract(payload_json,'$.pending.kind') AS approvalKind,
    json_extract(payload_json,'$.pending.requestedAt') AS requestedAt,
    json_extract(payload_json,'$.report.summary') AS reportSummary
"""


def find(
    db: Connection, query: TaskQuery, *, worker=False, compact=False, worker_id=None
) -> list[dict]:
    columns = BOARD_COLUMNS if compact else "payload_json"
    sql = f"SELECT {columns} FROM tasks WHERE 1=1"
    params = []
    for column, value in (
        ("project_id", query.project_id),
        ("session_id", query.session_id),
        ("state", query.state),
    ):
        if value:
            sql += f" AND {column}=?"
            params.append(value)
    if worker:
        sql += " AND coalesce(json_extract(payload_json, '$.executionMode'),'agent')='agent'"
        sql += " AND coalesce(json_extract(payload_json, '$.workerTokenId'),'') IN ('', ?)"
        params.append(worker_id)
        sql += " AND state IN ('assigned','running','waiting')"
    sql += """ ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1
                WHEN 'medium' THEN 2 ELSE 3 END, created_at, rowid"""
    return [dict(r) if compact else _read_payload(r[0]) for r in db.execute(sql, params)]


def project_options(db: Connection, scope: str | None = None) -> list[dict]:
    return [
        dict(row)
        for row in db.execute(
            "SELECT id,name FROM projects WHERE ? IS NULL OR id=? ORDER BY sort_order,id",
            (scope, scope),
        )
    ]

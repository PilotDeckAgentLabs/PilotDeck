"""Task state and its append-only event log share a single SQLite transaction."""
import base64
import binascii
import json
import math
import struct
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from ..storage.sqlite_db import connect

# Supervisor may relay a structured worker receipt, but cannot decide approvals.
WORK = {"claim", "step", "milestone", "request", "pause", "deliver"}
ALLOWED = {
    "unrouted": {"route"},
    "todo": {"assign"},
    "assigned": {"claim", "recall"},
    "running": (WORK - {"claim"}) | {"recall"},
    "waiting": {"approve", "deny"},
    "paused": {"assign"},
    "review": {"finalize", "return"},
    "done": {"revise"},
}
PRIORITIES = ("urgent", "high", "medium", "low")


class TaskError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def field(body, name, required=False, limit=4000):
    value = body.get(name, "")
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise TaskError(f"{name} 格式不正确或超过 {limit} 字")
    if required and not value.strip():
        raise TaskError(f"请填写 {name}")
    return value.strip()


def get_record(db, task_id):
    row = db.execute("SELECT payload_json FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise TaskError("任务不存在", 404)
    return json.loads(row[0])


def check_assignment(task, body):
    if (not task["sessionId"] or body.get("sessionId") != task["sessionId"]
            or body.get("projectId") != task["projectId"]):
        raise TaskError("回报与当前项目或会话不匹配", 403)


def list_tasks(path, project=None, thread=None, role="supervisor"):
    sql = "SELECT payload_json FROM tasks WHERE 1=1"
    params = []
    for column, value in (("project_id", project), ("session_id", thread)):
        if value:
            sql += f" AND {column}=?"
            params.append(value)
    with closing(connect(path)) as db:
        tasks = [json.loads(row[0]) for row in db.execute(sql, params)]
    if role == "worker":
        tasks = [t for t in tasks if t["state"] in ("assigned", "running", "waiting")]
    return sorted(tasks, key=lambda t: (PRIORITIES.index(t["priority"]), t["createdAt"]))


def read_task(path, task_id, role, query):
    with closing(connect(path)) as db:
        db.execute("BEGIN")
        task = get_record(db, task_id)
        if role == "worker":
            check_assignment(task, query)
        task["events"] = [json.loads(row[0]) for row in db.execute(
            "SELECT payload_json FROM task_events WHERE task_id=? ORDER BY version", (task_id,))]
        return task


def project_id(db, body):
    pid = field(body, "projectId", True, 200)
    if not db.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        raise TaskError("项目不存在")
    return pid


def create_task(db, body, now):
    pid = project_id(db, body) if body.get("projectId") else None
    parent = field(body, "parentId")
    if parent:
        original = get_record(db, parent)
        if original["state"] != "done" or original["projectId"] != pid:
            raise TaskError("请从同项目的已完成任务创建后续任务")
    source_key = field(body, "sourceKey", limit=256)
    if source_key and db.execute("SELECT id FROM tasks WHERE source_key=?", (source_key,)).fetchone():
        raise TaskError("该来源已登记，请核对已有任务", 409)
    priority = body.get("priority", "medium")
    if priority not in PRIORITIES:
        raise TaskError("优先级无效")
    return dict(id=uuid4().hex, title=field(body, "title", True, 160),
                goal=field(body, "goal", True), acceptance=field(body, "acceptance"),
                priority=priority, parentId=parent, sourceKey=source_key,
                source=field(body, "source"), candidates=field(body, "candidates"),
                reason=field(body, "reason"), projectId=pid, sessionId="", agent="",
                workspace="", codexProjectId="", state="todo" if pid else "unrouted",
                stage="", next="", pending=None, report=None, reportVersion=0,
                createdAt=now, version=0)


def chart_data(body):
    chart = body.get("chart")
    if chart is None:
        return None
    if not isinstance(chart, dict):
        raise TaskError("图表格式无效")
    points = chart.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= 30:
        raise TaskError("请提供 1 至 30 个数据点")
    clean = []
    for point in points:
        value = point.get("value") if isinstance(point, dict) else None
        if type(value) not in (int, float) or not 0 <= value <= 1e15 or not math.isfinite(value):
            raise TaskError("柱状图需要非负数值")
        clean.append(dict(label=field(point, "label", True, 80), value=value))
    return dict(points=clean, **{k: field(chart, k, True) for k in ("unit", "period", "source")})


def preview_image(body):
    # Previews are supplied by the executor. Never fetch a URL or read a client path.
    value = field(body, "previewPng", limit=1400000)
    if not value:
        return None
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise TaskError("截图需要 PNG Base64 编码") from None
    if len(raw) < 33 or not raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        raise TaskError("仅支持 PNG 截图")
    width, height = struct.unpack(">II", raw[16:24])
    if not (0 < width <= 4096 and 0 < height <= 4096):
        raise TaskError("截图尺寸超出限制")
    return value


def transition(db, task, body, action, event):
    if action not in ALLOWED[task["state"]]:
        raise TaskError("当前阶段不允许此操作", 409)
    if action in WORK:
        check_assignment(task, body)
    detail = field(body, "detail", action in {"step", "milestone", "pause", "recall",
                                             "request", "deny", "return", "revise"})
    event["detail"] = detail
    if action == "route":
        task.update(projectId=project_id(db, body), state="todo")
        event["projectId"] = task["projectId"]
    elif action == "assign":
        task.update(state="assigned", sessionId=field(body, "sessionId", True, 200),
                    agent=field(body, "agent", True, 120),
                    workspace=field(body, "workspace"), codexProjectId=field(body, "codexProjectId"))
        event.update({k: task[k] for k in ("sessionId", "agent", "workspace", "codexProjectId")})
        task["next"] = field(body, "next") or "等待项目会话领取"
    elif action == "claim":
        task.update(state="running", next=field(body, "next"))
    elif action in ("step", "milestone"):
        task["stage"] = field(body, "stage") or task["stage"]
        task["next"] = field(body, "next")
        event.update(stage=task["stage"], next=task["next"], artifact=field(body, "artifact"))
    elif action in ("pause", "recall", "return"):
        task.update(state="paused", next=detail)
    elif action == "request":
        kind = field(body, "kind", True, 32)
        request = dict(id=uuid4().hex, kind=kind, detail=detail,
                       resume=field(body, "resume", True), requestedAt=event["at"])
        task.update(state="waiting", pending=request, next=detail)
        event["approval"] = request
    elif action in ("approve", "deny"):
        pending = task["pending"]
        if body.get("approvalId") != pending["id"]:
            raise TaskError("审批编号与待处理事项不匹配", 409)
        event["approval"] = dict(pending, decision=action, decidedAt=event["at"], reason=detail)
        task.update(pending=None, state="assigned" if action == "approve" else "paused",
                    next=pending["resume"] if action == "approve" else detail)
    elif action == "deliver":
        result = {k: field(body, k, True) for k in ("work", "result", "artifact", "verification")}
        result.update(value=field(body, "value"), limits=field(body, "limits"), chart=chart_data(body))
        event["delivery"] = result
        event["previewPng"] = preview_image(body)
        task.update(state="review", delivery=result, next="主管核验制品和验收标准")
    elif action in ("finalize", "revise"):
        version = task["reportVersion"] + 1
        report = {**task["delivery"], "version": version, "at": event["at"],
                  "summary": field(body, "summary", True), "checks": field(body, "checks", True),
                  "followup": field(body, "followup"), "change": detail}
        event["report"] = report
        task.update(report=report, reportVersion=version, state="done", next="")


def mutate(path, task_id, body, role):
    action = field(body, "action", True, 40) if task_id else "create"
    if role == "worker" and action not in WORK:
        raise TaskError("执行会话只能回报任务", 403)
    if role != "owner" and action in {"approve", "deny", "route"}:
        raise TaskError("仅 Owner 可以决定", 403)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        now = datetime.now(timezone.utc).isoformat()
        event = dict(at=now, action=action, actor=role)
        if task_id:
            task = get_record(db, task_id)
            if type(body.get("version")) is not int or body["version"] != task["version"]:
                raise TaskError("任务版本已变化，请重新读取", 409)
            transition(db, task, body, action, event)
        else:
            task = create_task(db, body, now)
            event.update(detail=task["goal"], projectId=task["projectId"])
        task.update(version=task["version"] + 1, updatedAt=now, lastAction=action,
                    lastDetail=event.get("detail", ""))
        event.update(version=task["version"], sessionId=task["sessionId"], agent=task["agent"])
        db.execute("""
            INSERT INTO tasks(id, project_id, source_key, session_id, payload_json)
            VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET project_id=excluded.project_id,
            session_id=excluded.session_id, payload_json=excluded.payload_json
        """, (task["id"], task["projectId"], task["sourceKey"] or None,
              task["sessionId"], json.dumps(task, ensure_ascii=False)))
        db.execute("INSERT INTO task_events VALUES(?,?,?)",
                   (task["id"], task["version"], json.dumps(event, ensure_ascii=False)))
        return task

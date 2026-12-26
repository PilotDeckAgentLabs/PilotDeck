"""Pure state transitions shared by the web owner and both Agent roles."""

from uuid import uuid4

from ..domain.enums import PROJECT_PRIORITIES
from .model import (
    Approval,
    ApprovalDecision,
    Assignment,
    Delivery,
    Report,
    Role,
    TaskAction,
    TaskError,
    TaskEvent,
    TaskSnapshot,
    TaskState,
)
from .validation import chart_data, field, preview_image

# Insertion order is also the order of actions offered in the console.
TRANSITIONS: dict[TaskState, dict[TaskAction, TaskState]] = {
    "unrouted": {"route": "todo", "assess": "unrouted"},
    "todo": {
        "assign": "assigned",
        "assess": "todo",
        "recover": "review",
        "request": "waiting",
    },
    "assigned": {"claim": "running", "recall": "paused", "sent": "assigned"},
    "running": {
        "step": "running",
        "milestone": "running",
        "request": "waiting",
        "deliver": "review",
        "pause": "paused",
        "recall": "paused",
    },
    "waiting": {"approve": "assigned", "deny": "paused"},
    "paused": {"assign": "assigned"},
    "review": {"finalize": "done", "return": "paused"},
    "done": {"revise": "done"},
}
RECEIPTS = {"claim", "step", "milestone", "request", "pause", "deliver"}
OWNER_ONLY = {"route", "approve", "deny"}
DETAIL_REQUIRED = {
    "sent",
    "assess",
    "recover",
    "step",
    "milestone",
    "pause",
    "recall",
    "request",
    "deny",
    "return",
    "revise",
}


def permitted(action: str, role: Role) -> bool:
    if role == "worker":
        return action in RECEIPTS
    return role == "owner" or action not in OWNER_ONLY


def available_actions(state: TaskState, role: Role) -> list[TaskAction]:
    return [a for a in TRANSITIONS[state] if permitted(a, role)]


def check_assignment(task: TaskSnapshot, body) -> None:
    if (
        not task["sessionId"]
        or body.get("sessionId") != task["sessionId"]
        or body.get("projectId") != task["projectId"]
    ):
        raise TaskError("回报与当前项目或会话不匹配", 403)


def new_task(body: dict, now: str) -> TaskSnapshot:
    project_id = field(body, "projectId", True, 200) if body.get("projectId") else None
    parent_id = field(body, "parentId")
    source_key = field(body, "sourceKey", limit=256)
    priority = body.get("priority", "medium")
    if priority not in PROJECT_PRIORITIES:
        raise TaskError("优先级无效")
    return TaskSnapshot(
        id=uuid4().hex,
        title=field(body, "title", True, 160),
        goal=field(body, "goal", True),
        acceptance=field(body, "acceptance"),
        priority=priority,
        parentId=parent_id,
        sourceKey=source_key,
        source=field(body, "source"),
        candidates=field(body, "candidates"),
        area=field(body, "area", limit=120),
        sourceDigest=field(body, "sourceDigest", limit=64),
        reason=field(body, "reason"),
        projectId=project_id,
        sessionId="",
        agent="",
        workspace="",
        codexProjectId="",
        state="todo" if project_id else "unrouted",
        stage="",
        next="",
        pending=None,
        report=None,
        reportVersion=0,
        createdAt=now,
        updatedAt=now,
        version=0,
        lastAction="create",
        lastDetail="",
    )


def transition(
    task: TaskSnapshot, body: dict, action: TaskAction, event: TaskEvent
) -> None:
    target = TRANSITIONS[task["state"]].get(action)
    if target is None:
        raise TaskError("当前阶段不允许此操作", 409)
    if action in RECEIPTS and not (action == "request" and task["state"] == "todo"):
        check_assignment(task, body)
    detail = field(body, "detail", action in DETAIL_REQUIRED)
    event["detail"] = detail
    if action == "route":
        task["projectId"] = field(body, "projectId", True, 200)
        event["projectId"] = task["projectId"]
    elif action == "assess":
        finding = field(body, "finding", True, 24)
        if finding not in ("open", "uncertain", "in_progress"):
            raise TaskError("核查状态应为 open、uncertain 或 in_progress")
        task["finding"] = event["finding"] = finding
        # Inspecting a thread does not assign it or grant access to the worker.
        observed = field(body, "observedSessionId", limit=200)
        task["observedSessionId"] = event["observedSessionId"] = observed
        task["next"] = event["next"] = field(body, "next")
    elif action == "sent":
        check_assignment(task, body)
        if task.get("sentAt"):
            raise TaskError("本轮委派已记录通知", 409)
        task["sentAt"] = event["at"]
    elif action == "assign":
        assignment = Assignment(
            sessionId=field(body, "sessionId", True, 200),
            agent=field(body, "agent", True, 120),
            workspace=field(body, "workspace"),
            codexProjectId=field(body, "codexProjectId"),
        )
        if task.get("finding") in ("uncertain", "in_progress"):
            raise TaskError("请先核实原工作是否仍在进行，确认可委派后再登记", 409)
        task.pop("finding", None)
        task.pop("observedSessionId", None)
        task.pop("recovered", None)
        task.pop("sentAt", None)
        task.pop("workspaceVersion", None)
        if "workspaceVersion" in body:
            task["workspaceVersion"] = event["workspaceVersion"] = body[
                "workspaceVersion"
            ]
        task.update(assignment)
        event.update(assignment)
        task["next"] = field(body, "next") or "等待项目会话领取"
    elif action == "claim":
        task["next"] = field(body, "next")
    elif action in ("step", "milestone"):
        task["stage"] = field(body, "stage") or task["stage"]
        task["next"] = field(body, "next")
        event["stage"] = task["stage"]
        event["next"] = task["next"]

    elif action in ("pause", "recall", "return"):
        task["next"] = detail
    elif action == "request":
        kind = field(body, "kind", True, 32)
        request = Approval(
            id=uuid4().hex,
            kind=kind,
            detail=detail,
            resume=field(body, "resume", True),
            requestedAt=event["at"],
        )
        task["pending"] = request
        task["next"] = detail
        event["approval"] = request
    elif action in ("approve", "deny"):
        pending = task["pending"]
        if pending is None:
            raise TaskError("缺少待审批记录", 409)
        if body.get("approvalId") != pending["id"]:
            raise TaskError("审批编号与待处理事项不匹配", 409)
        decision: ApprovalDecision = {
            **pending,
            "decision": action,
            "decidedAt": event["at"],
            "reason": detail,
        }
        event["approval"] = decision
        task["pending"] = None
        task["next"] = pending["resume"] if action == "approve" else detail
        if action == "approve":
            task.pop("sentAt", None)
            if not task["sessionId"]:
                target = "todo"
        elif not task["sessionId"]:
            task.pop("finding", None)
    elif action in ("deliver", "recover"):
        if action == "recover":
            # A past result needs independent review, without a fictitious claim.
            task.pop("finding", None)
            task.pop("observedSessionId", None)
            task["recovered"] = True
            if "workspaceVersion" in body:
                task["workspaceVersion"] = event["workspaceVersion"] = body[
                    "workspaceVersion"
                ]
            if body.get("sessionId"):
                task["sessionId"] = field(body, "sessionId", True, 200)
                task["agent"] = field(body, "agent", True, 120)
                task["workspace"] = event["workspace"] = field(body, "workspace")
                task["codexProjectId"] = event["codexProjectId"] = field(
                    body, "codexProjectId"
                )
        delivery = Delivery(
            work=field(body, "work", True),
            result=field(body, "result", True),
            artifact=field(body, "artifact", True),
            verification=field(body, "verification", True),
            value=field(body, "value"),
            limits=field(body, "limits"),
            chart=chart_data(body),
        )
        event["delivery"] = delivery
        event["previewPng"] = preview_image(body)
        task["delivery"] = delivery
        task["next"] = "主管核验制品和验收标准"
    elif action in ("finalize", "revise"):
        version = task["reportVersion"] + 1
        report: Report = {
            **task["delivery"],
            "version": version,
            "at": event["at"],
            "summary": field(body, "summary", True),
            "checks": field(body, "checks", True),
            "followup": field(body, "followup"),
            "change": detail,
        }
        event["report"] = report
        task["report"] = report
        task["reportVersion"] = version
        task["next"] = ""
    if action in ("step", "milestone", "assess", "request"):
        event["artifact"] = field(body, "artifact")
        event["effect"] = field(body, "effect")
        event["chart"] = chart_data(body)
        event["previewPng"] = preview_image(body)
    task["state"] = target

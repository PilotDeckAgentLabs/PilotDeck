"""Coordinate one read snapshot or one atomic command per request."""

from dataclasses import replace
from datetime import datetime, timezone, timedelta
from typing import cast

from ..storage.agent_tokens import AgentIdentity
from . import repository as repo, workspaces
from .model import Role, TaskAction, TaskError, TaskEvent, TaskQuery, TaskSnapshot
from .validation import field
from .workflow import (
    TRANSITIONS,
    available_actions,
    check_assignment,
    new_task,
    permitted,
    transition,
)


def check_scope(task: TaskSnapshot, agent: AgentIdentity | None) -> None:
    if not agent:
        return
    if agent.project_id and agent.project_id != task["projectId"]:
        raise TaskError("任务不在授权项目内", 403)
    if agent.role == "worker" and task.get("recovered"):
        raise TaskError("历史补录不是执行委派", 403)
    binding = task.get("workerTokenId")
    if agent.role == "worker" and binding and agent.id != binding:
        raise TaskError("任务已指定其他执行方", 403)


def list_tasks(
    path: str,
    query: TaskQuery,
    role: Role,
    *,
    board=False,
    agent: AgentIdentity | None = None,
):
    if role == "worker" and (board or not (query.project_id and query.session_id)):
        raise TaskError("执行方仅可查询指定项目与会话的收件箱", 403)
    scope = agent.project_id if agent else None
    if scope:
        if query.project_id and query.project_id != scope:
            raise TaskError("项目不在授权范围内", 403)
        query = replace(query, project_id=scope)
    if query.state and query.state not in TRANSITIONS:
        raise TaskError("未知任务阶段")
    with repo.transaction(path) as db:
        tasks = repo.find(
            db,
            query,
            worker=role == "worker",
            compact=board,
            worker_id=agent.id if agent else None,
        )
        if board:
            return {"tasks": tasks, "projects": repo.project_options(db, scope)}
        return tasks


def supervisor_round(path: str, scope: str | None) -> dict:
    """One consistent, read-only snapshot. A queue never constitutes dispatch authority."""
    now = datetime.now(timezone.utc)
    with repo.transaction(path) as db:
        tasks = repo.find(db, TaskQuery(project_id=scope), compact=True)
        mappings = workspaces.directory(db, scope)
    queues: dict[str, list[str]] = {
        key: []
        for key in (
            "ownerExecution",
            "mappingChanged",
            "clarification",
            "route",
            "investigate",
            "ready",
            "notify",
            "resume",
            "awaitClaim",
            "running",
            "approval",
            "paused",
            "review",
            "done",
            "stale",
        )
    }
    for task in tasks:
        state = task["state"]
        if state != "done" and task["executionMode"] == "owner":
            queues["ownerExecution"].append(task["id"])
            continue
        if task["lastAction"] == "clarify":
            queue = "clarification"
        elif state == "todo":
            queue = (
                "investigate"
                if task["finding"] in ("uncertain", "in_progress")
                else "ready"
            )
        elif task["mappingChanged"]:
            queue = "mappingChanged"
        elif state == "assigned":
            queue = (
                "awaitClaim"
                if task["sentAt"]
                else ("resume" if task["lastAction"] == "approve" else "notify")
            )
        else:
            queue = {"unrouted": "route", "waiting": "approval"}.get(state, state)
        queues[queue].append(task["id"])
        if state in ("assigned", "running") and datetime.fromisoformat(
            task["updatedAt"]
        ) <= now - timedelta(days=1):
            queues["stale"].append(task["id"])
    return dict(
        asOf=now.isoformat(),
        workspaces=mappings,
        tasks=tasks,
        queues=queues,
        recommended=next(iter(queues["ready"]), None),
    )


def read_task(
    path: str, task_id: str, role: Role, query, *, agent: AgentIdentity | None = None
) -> dict:
    with repo.transaction(path) as db:
        task = repo.get(db, task_id)
        check_scope(task, agent)
        if role == "worker":
            check_assignment(task, query)
        changed = bool(
            task["state"] == "assigned"
            and task["projectId"]
            and task.get("workspaceVersion")
            and workspaces.current(db, task["projectId"])["version"]
            != task["workspaceVersion"]
        )
        return {
            **task,
            "mappingChanged": changed,
            "events": repo.history(db, task_id),
            "availableActions": [
                a
                for a in available_actions(task, role)
                if not (
                    a == "assign"
                    and task.get("finding") in ("in_progress", "uncertain")
                )
                and not (changed and a == "claim")
                and not (a == "sent" and task.get("sentAt"))
                and not (a == "request" and role == "worker" and not task["sessionId"])
            ],
        }


def mutate(
    path: str,
    task_id: str | None,
    body: dict,
    role: Role,
    *,
    agent: AgentIdentity | None = None,
    user_id: str | None = None,
) -> TaskSnapshot:
    action = field(body, "action", True, 40) if task_id else "create"
    if not permitted(action, role):
        raise TaskError("当前角色不能执行此操作", 403)
    with repo.transaction(path, write=True) as db:
        now = datetime.now(timezone.utc).isoformat()
        event = TaskEvent(at=now, action=action, actor=role)
        if user_id and role == "owner":
            event["userId"] = user_id
        if agent:
            event["tokenId"] = agent.id
            event["tokenName"] = agent.name
        if task_id:
            task = repo.get(db, task_id)
            check_scope(task, agent)
            if task["executionMode"] == "owner" and role != "owner":
                raise TaskError("本人执行的任务只允许 Owner 操作", 403)
            if role == "worker":
                check_assignment(task, body)
            if (
                type(body.get("version")) is not int
                or body["version"] != task["version"]
            ):
                raise TaskError("任务版本已变化，请重新读取", 409)
            if action not in available_actions(task, role):
                raise TaskError("当前阶段不允许此操作，请核对最新说明", 409)
            if action in ("assign", "recover"):
                if body.get("projectId", task["projectId"]) != task["projectId"]:
                    raise TaskError("当前任务与所选项目不一致", 409)
                if (action == "assign" or "workspaceVersion" in body) and task[
                    "projectId"
                ]:
                    body = workspaces.resolve_assignment(db, task["projectId"], body)
            if action == "claim" and task["projectId"] and task.get("workspaceVersion"):
                workspaces.resolve_assignment(db, task["projectId"], dict(task))
            transition(task, body, cast(TaskAction, action), event)
        else:
            task = new_task(body, now)
            check_scope(task, agent)
            event["detail"] = task["goal"]
            event["projectId"] = task["projectId"]
        if action == "assign":
            binding = field(body, "workerTokenId", limit=64)
            if (
                binding
                and not db.execute(
                    """SELECT 1 FROM agent_tokens WHERE id=? AND role='worker'
                    AND (project_id IS NULL OR project_id=?) AND revoked_at IS NULL
                    AND (expires_at IS NULL OR expires_at>?)""",
                    (binding, task["projectId"], now),
                ).fetchone()
            ):
                raise TaskError("请选择对该项目有效的执行方 Token")
            task["workerTokenId"] = binding
            event["workerTokenId"] = binding
        if action in {"route", "create"}:
            repo.check_references(db, task)
        task["version"] += 1
        task["updatedAt"] = now
        task["lastAction"] = action
        task["lastDetail"] = event.get("detail", "")
        event["version"] = task["version"]
        event["executionMode"] = task["executionMode"]
        event["executionReason"] = task["executionReason"]
        event["sessionId"] = task["sessionId"]
        event["agent"] = task["agent"]
        repo.save(db, task, event)
        return task

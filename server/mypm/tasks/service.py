"""Coordinate one read snapshot or one atomic command per request."""

from datetime import datetime, timezone
from typing import cast

from . import repository as repo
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


def list_tasks(path: str, query: TaskQuery, role: Role, *, board=False):
    if role == "worker" and (board or not (query.project_id and query.session_id)):
        raise TaskError("执行方仅可查询指定项目与会话的收件箱", 403)
    if query.state and query.state not in TRANSITIONS:
        raise TaskError("未知任务阶段")
    with repo.transaction(path) as db:
        tasks = repo.find(db, query, worker=role == "worker", compact=board)
        if board:
            return {"tasks": tasks, "projects": repo.project_options(db)}
        return tasks


def read_task(path: str, task_id: str, role: Role, query) -> dict:
    with repo.transaction(path) as db:
        task = repo.get(db, task_id)
        if role == "worker":
            check_assignment(task, query)
        return {
            **task,
            "events": repo.history(db, task_id),
            "availableActions": available_actions(task["state"], role),
        }


def mutate(path: str, task_id: str | None, body: dict, role: Role) -> TaskSnapshot:
    action = field(body, "action", True, 40) if task_id else "create"
    if not permitted(action, role):
        raise TaskError("当前角色不能执行此操作", 403)
    with repo.transaction(path, write=True) as db:
        now = datetime.now(timezone.utc).isoformat()
        event = TaskEvent(at=now, action=action, actor=role)
        if task_id:
            task = repo.get(db, task_id)
            if (
                type(body.get("version")) is not int
                or body["version"] != task["version"]
            ):
                raise TaskError("任务版本已变化，请重新读取", 409)
            transition(task, body, cast(TaskAction, action), event)
        else:
            task = new_task(body, now)
            event["detail"] = task["goal"]
            event["projectId"] = task["projectId"]
        if action in {"route", "create"}:
            repo.check_references(db, task)
        task["version"] += 1
        task["updatedAt"] = now
        task["lastAction"] = action
        task["lastDetail"] = event.get("detail", "")
        event["version"] = task["version"]
        event["sessionId"] = task["sessionId"]
        event["agent"] = task["agent"]
        repo.save(db, task, event)
        return task

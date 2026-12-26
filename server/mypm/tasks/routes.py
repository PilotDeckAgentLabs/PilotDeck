"""Authenticated task API. Human decisions always require an owner session."""

from typing import get_args

from flask import Blueprint, g, jsonify, request, session

from ..domain.auth import authenticate_agent, supplied_token
from ..libraries import database
from . import repository as repo, workspaces
from .model import TaskAction, TaskError, TaskQuery
from .service import list_tasks, read_task, mutate, supervisor_round

bp = Blueprint("tasks", __name__)


@bp.before_request
def authenticate():
    if (
        session.get("user_id")
        and session.get("role") == "admin"
        and not supplied_token()
    ):
        g.role = "owner"
        return None
    error = authenticate_agent()
    if error:
        return error
    g.role = g.agent.role
    return None


@bp.errorhandler(TaskError)
def invalid(exc):
    return jsonify(success=False, error=str(exc)), exc.status


@bp.get("", defaults={"board": False})
@bp.get("/board", defaults={"board": True})
def index(board):
    query = TaskQuery(
        request.args.get("projectId"),
        request.args.get("sessionId"),
        request.args.get("state"),
    )
    return jsonify(
        success=True,
        data=list_tasks(database(), query, g.role, board=board, agent=g.get("agent")),
    )


def supervisor_scope(project_id=None):
    if g.role == "worker":
        raise TaskError("执行方请使用任务收件箱", 403)
    scope = g.agent.project_id if "agent" in g else None
    if scope and project_id and scope != project_id:
        raise TaskError("项目不在授权范围内", 403)
    return scope or project_id


@bp.get("/workspaces")
def workspace_directory():
    scope = supervisor_scope(request.args.get("projectId") or None)
    with repo.transaction(database()) as db:
        return jsonify(success=True, data=workspaces.directory(db, scope))


@bp.get("/workspaces/<project_id>/history")
def workspace_history(project_id):
    supervisor_scope(project_id)
    with repo.transaction(database()) as db:
        return jsonify(success=True, data=workspaces.revisions(db, project_id))


@bp.put("/workspaces/<project_id>")
def save_workspace(project_id):
    supervisor_scope(project_id)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("projectId", project_id) != project_id:
        raise TaskError("请提交当前项目的工作空间对象")
    with repo.transaction(database(), write=True) as db:
        actor = g.agent.id if "agent" in g else g.get("cloud_user", {}).get("id", "owner")
        return jsonify(success=True, data=workspaces.save(db, project_id, body, actor))


@bp.get("/round")
def round_snapshot():
    scope = supervisor_scope(request.args.get("projectId") or None)
    return jsonify(success=True, data=supervisor_round(database(), scope))


@bp.get("/<task_id>")
def detail(task_id):
    return jsonify(
        success=True,
        data=read_task(database(), task_id, g.role, request.args, agent=g.get("agent")),
    )


@bp.post("")
@bp.post("/<task_id>/actions")
def change(task_id=None):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise TaskError("需要 JSON 对象")
    action = body.get("action")
    if not task_id:
        g.audit_action = "create"
    elif isinstance(action, str) and action in get_args(TaskAction):
        g.audit_action = body["action"]
    result = mutate(
        database(), task_id, body, g.role, agent=g.get("agent"),
        user_id=g.get("cloud_user", {}).get("id"),
    )
    return jsonify(success=True, data=result), (200 if task_id else 201)

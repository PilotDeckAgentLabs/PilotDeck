"""Authenticated task API. Human decisions always require an owner session."""

from flask import Blueprint, current_app, g, jsonify, request, session

from ..domain.auth import authenticate_agent, supplied_token
from .workflow import TRANSITIONS
from .model import TaskError, TaskQuery
from .service import list_tasks, read_task, mutate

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


def database():
    return current_app.config["DB_FILE"]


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
    elif isinstance(action, str) and any(
        action in actions for actions in TRANSITIONS.values()
    ):
        g.audit_action = body["action"]
    result = mutate(database(), task_id, body, g.role, agent=g.get("agent"))
    return jsonify(success=True, data=result), (200 if task_id else 201)

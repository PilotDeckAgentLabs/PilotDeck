"""Authenticated task API. Human decisions always require an owner session."""

import hmac
import os

from flask import Blueprint, current_app, g, jsonify, request, session

from .model import TaskError, TaskQuery
from .service import list_tasks, read_task, mutate

bp = Blueprint("tasks", __name__)


@bp.before_request
def authenticate():
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        return jsonify(success=False, error="请在本站操作"), 403
    origin = request.headers.get("Origin")
    if origin and origin != request.host_url.rstrip("/"):
        # Behind a TLS terminator set the explicit public origin.
        if origin != os.getenv("PM_WEB_ORIGIN"):
            return jsonify(success=False, error="来源不匹配"), 403
    if session.get("user_id") and session.get("role") == "admin":
        g.role = "owner"
        return
    supplied = request.headers.get("X-PM-Agent-Token", "").strip()
    worker = os.getenv("PM_TASK_WORKER_TOKEN", "").strip()
    if worker and worker == os.getenv("PM_AGENT_TOKEN", "").strip():
        return jsonify(success=False, error="主管与执行方需分别配置不同凭据"), 503
    for name, role in (
        ("PM_AGENT_TOKEN", "supervisor"),
        ("PM_TASK_WORKER_TOKEN", "worker"),
    ):
        expected = os.getenv(name, "").strip()
        if expected and hmac.compare_digest(expected.encode(), supplied.encode()):
            g.role = role
            return
    return jsonify(success=False, error="请登录或配置任务接口凭据"), 401


@bp.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response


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
        success=True, data=list_tasks(database(), query, g.role, board=board)
    )


@bp.get("/<task_id>")
def detail(task_id):
    return jsonify(
        success=True, data=read_task(database(), task_id, g.role, request.args)
    )


@bp.post("")
@bp.post("/<task_id>/actions")
def change(task_id=None):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise TaskError("需要 JSON 对象")
    result = mutate(database(), task_id, body, g.role)
    return jsonify(success=True, data=result), (200 if task_id else 201)

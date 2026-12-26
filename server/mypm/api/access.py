"""Private Owner controls and Agent self-identification."""

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from flask import Blueprint, current_app, g, jsonify, request, send_file, session

from ..domain.auth import authenticate_agent, supplied_token
from ..storage import agent_tokens

bp = Blueprint("access", __name__)


def database() -> str:
    return current_app.config["DB_FILE"]


@bp.before_request
def authorize():
    if request.endpoint == "access.whoami":
        return authenticate_agent()
    if not session.get("user_id") or supplied_token():
        return jsonify(success=False, error="请使用管理员会话"), 401
    if session.get("role") != "admin":
        return jsonify(success=False, error="需要管理员权限"), 403


@bp.get("/agent/me")
def whoami():
    agent = g.agent
    return jsonify(
        success=True,
        data=dict(
            id=agent.id,
            name=agent.name,
            role=agent.role,
            projectId=agent.project_id,
            expiresAt=agent.expires_at,
        ),
    )


@bp.get("/access/skill.zip")
def download_skill():
    # Only distribute the bundled client. Local settings and caches never belong in the ZIP.
    root = Path(current_app.config["ROOT_DIR"]).resolve() / "pilotdeck-skill"
    files = (
        "SKILL.md",
        "scripts/pilotdeck.py",
        "scripts/tasks.py",
        "references/authentication.md",
        "references/projects.md",
        "references/tasks.md",
        "references/supervision.md",
        "references/approvals.md",
        "references/reports.md",
    )
    archive = BytesIO()
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for name in files:
            source = root / name
            if not source.is_file() or source.resolve() != source.absolute():
                return jsonify(
                    success=False, error="当前发布包缺少完整 Skill，请核对部署"
                ), 503
            bundle.write(source, "pilotdeck-skill/" + name)
    archive.seek(0)
    return send_file(
        archive,
        as_attachment=True,
        download_name="pilotdeck-skill.zip",
        mimetype="application/zip",
    )


@bp.get("/access/tokens")
def tokens():
    return jsonify(success=True, data=agent_tokens.list_tokens(database()))


@bp.post("/access/tokens")
def create_token():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(success=False, error="需要 JSON 对象"), 400
    try:
        issued = agent_tokens.issue(database(), body)
    except ValueError as exc:
        return jsonify(success=False, error=str(exc)), 400
    return jsonify(success=True, data=issued), 201


@bp.post("/access/tokens/<token_id>/revoke")
def revoke_token(token_id):
    summary = agent_tokens.revoke(database(), token_id)
    if summary is None:
        return jsonify(success=False, error="Token 不存在"), 404
    return jsonify(success=True, data=summary)


@bp.get("/access/tokens/<token_id>/audit")
def audit(token_id):
    events = agent_tokens.history(database(), token_id)
    if events is None:
        return jsonify(success=False, error="Token 不存在"), 404
    return jsonify(success=True, data=events)


def record_usage(response):
    if request.blueprint in {"tasks", "access"} or "audit_token_id" in g:
        response.headers["Cache-Control"] = "no-store"
    if "audit_token_id" in g:
        # Store the route template, never raw parameters, query strings, headers or bodies.
        agent_tokens.record(
            database(),
            g.audit_token_id,
            request.method,
            request.url_rule.rule,
            response.status_code,
            g.get("audit_action", request.endpoint),
        )
    return response

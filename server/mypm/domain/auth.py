# -*- coding: utf-8 -*-
"""Authentication and authorization helpers."""

import os
import hmac
import secrets
from typing import Tuple, Optional, Any
from functools import wraps

from flask import request, jsonify, session, g, current_app

from ..storage.agent_tokens import TOKEN_PREFIX, AgentIdentity, identify


def require_admin() -> Tuple[bool, Optional[Any]]:
    """Check if request has valid admin token.
    
    Returns:
        (True, None) if authorized
        (False, (response, status_code)) if unauthorized or misconfigured
    """
    token = os.environ.get('PM_ADMIN_TOKEN', '').strip()
    if not token:
        return False, (jsonify({
            "success": False,
            "error": "Admin token not configured. Set PM_ADMIN_TOKEN in service environment."
        }), 503)

    got = request.headers.get('X-PM-Token', '').strip()
    if not got or not hmac.compare_digest(got.encode(), token.encode()):
        return False, (jsonify({
            "success": False,
            "error": "Unauthorized"
        }), 401)
    return True, None


def supplied_token() -> str:
    return (request.headers.get("X-PM-Agent-Token") or request.headers.get("X-PM-Token", "")).strip()


def authenticate_agent():
    """Resolve the presented identity, without granting any particular endpoint."""
    if "agent" in g:
        return None
    # Cloud credentials are verified when the request is bound to a library.
    if current_app.config["PILOTDECK_MODE"] == "cloud":
        return jsonify(success=False, error="请提供有效的 Agent Token"), 401
    supplied = supplied_token()
    if supplied:
        # A managed credential must never fall back to legacy permissions after revocation.
        if supplied.startswith(TOKEN_PREFIX) and len(supplied) == len(TOKEN_PREFIX) + 43:
            identity = identify(current_app.config["DB_FILE"], supplied)
            if identity:
                g.agent = identity
                g.audit_token_id = identity.id
                return None
        else:
            supervisor = os.getenv("PM_AGENT_TOKEN", "").strip()
            worker = os.getenv("PM_TASK_WORKER_TOKEN", "").strip()
            if worker and supervisor == worker:
                return jsonify(success=False, error="主管与执行方需分别配置不同凭据"), 503
            if supervisor and hmac.compare_digest(supervisor.encode(), supplied.encode()):
                g.agent = AgentIdentity("env-supervisor", "PM_AGENT_TOKEN", "supervisor")
                return None
            if worker and hmac.compare_digest(worker.encode(), supplied.encode()):
                g.agent = AgentIdentity("env-worker", "PM_TASK_WORKER_TOKEN", "worker")
                return None
    return jsonify(success=False, error="请提供有效的 Agent Token"), 401


def require_agent() -> Tuple[bool, Optional[Any]]:
    """Legacy APIs require a supervisor. Scope-safe project operations are allowlisted."""
    error = authenticate_agent()
    if error:
        return False, error
    agent: AgentIdentity = g.agent
    if agent.role == "supervisor":
        if agent.project_id is None or request.endpoint == "projects.list_projects":
            return True, None
        if request.endpoint in {"projects.get_project", "projects.update_project", "projects.patch_project"}:
            if (request.view_args or {}).get("project_id") == agent.project_id:
                return True, None
    return False, (jsonify(success=False, error="超出 Agent 授权范围"), 403)


def require_login(f):
    """Decorator to require login for a route."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({
                'success': False,
                'error': '未登录'
            }), 401
        return f(*args, **kwargs)
    return decorated_function


def require_login_or_agent(f):
    """Decorator to require either web login (session) or agent token.
    
    This allows endpoints to be accessed by both:
    1. Web UI users (authenticated via session cookie)
    2. Agents (authenticated via X-PM-Agent-Token header)
    
    Use this for APIs that need to be accessible from both contexts,
    such as /api/projects endpoints that agents need to update.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" in session and not supplied_token():
            return f(*args, **kwargs)
        ok, err = require_agent()
        if not ok:
            return err
        return f(*args, **kwargs)
    return decorated_function


def generate_secret_key() -> str:
    """Generate a secure secret key for Flask session."""
    return secrets.token_hex(32)

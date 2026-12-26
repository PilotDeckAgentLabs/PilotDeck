# -*- coding: utf-8 -*-
"""Statistics API endpoints."""

from flask import Blueprint, jsonify, request

from ..libraries import library

from ..domain.auth import require_login_or_agent


bp = Blueprint("stats", __name__)


@bp.route("", methods=["GET"])
@require_login_or_agent
def get_statistics():
    """Get project statistics."""
    try:
        stats = library().projects.get_statistics()

        return jsonify({"success": True, "data": stats})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route("/tokens", methods=["GET"])
@require_login_or_agent
def get_token_statistics():
    """Get token/cost aggregation for web dashboards."""
    try:
        data = library().usage.aggregate(
            project_id=request.args.get("projectId"),
            agent_id=request.args.get("agentId"),
            workspace=request.args.get("workspace"),
            source=request.args.get("source"),
            since=request.args.get("since"),
            until=request.args.get("until"),
        )
        return jsonify({"success": True, "data": data})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

# -*- coding: utf-8 -*-
"""Meta/health API endpoints."""

import os
from datetime import datetime
from flask import Blueprint, jsonify, current_app

from ..domain.enums import PROJECT_STATUSES, PROJECT_PRIORITIES
from ..libraries import library


bp = Blueprint('meta', __name__)


@bp.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({
        "success": True,
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    })


@bp.route('/meta', methods=['GET'])
def api_meta():
    """Lightweight, agent-friendly metadata about the service."""
    try:
        if current_app.config["PILOTDECK_MODE"] == "cloud":
            return jsonify(success=True, data={
                "service": "PilotDeck Cloud",
                "apiBase": "/api",
                "auth": {"agentTokenRequired": True, "agentHeader": "X-PM-Agent-Token"},
                "capabilities": {"tasks": True, "projects": True, "agentTokens": True},
            })
        projects, meta = library().project_store.list()
        
        return jsonify({
            "success": True,
            "data": {
                "service": "PilotDeck",
                "apiBase": "/api",
                "dataLastUpdated": meta.get("lastUpdated"),
                "projectCount": len(projects),
                "enums": {
                    "status": PROJECT_STATUSES,
                    "priority": PROJECT_PRIORITIES,
                },
                "auth": {
                    "agentTokenRequired": True,
                    "adminTokenRequired": bool(os.environ.get('PM_ADMIN_TOKEN', '').strip()),
                    "agentHeader": "X-PM-Agent-Token",
                    "adminHeader": "X-PM-Token",
                },
                "capabilities": {
                    "tasks": True,
                    "agentTokens": True,
                    "projects": True,
                    "stats": True,
                    "agentRuns": True,
                    "agentEvents": True,
                    "agentActions": True,
                    "agentProfiles": True,
                    "agentCapabilities": True,
                    "tokenUsage": True,
                    "projectsBatch": True,
                    "projectsPatch": True,
                }
            }
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

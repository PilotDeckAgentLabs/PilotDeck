# -*- coding: utf-8 -*-
import uuid
from datetime import datetime
from typing import Optional, cast

from ..domain.auth import require_agent, require_login_or_agent
from ..services.agent_service import AgentService
from ..services.project_actions import apply_project_actions
from flask import Blueprint, current_app, jsonify, request


bp = Blueprint('agent_api', __name__)


def _stores():
    return current_app.extensions.get('stores', {})


def _project_service():
    return current_app.extensions.get('project_service')


def _agent_service() -> AgentService:
    # create_app registers the service before mounting this blueprint.
    return cast(AgentService, current_app.extensions.get('agent_service'))


def _parse_iso(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except Exception:
        return None


@bp.route('/actions', methods=['POST'])
def agent_actions():
    ok, err = require_agent()
    if not ok:
        return err

    try:
        body = request.get_json(silent=True) or {}
        agent_id = body.get('agentId')
        run_id = body.get('runId')
        default_project_id = body.get('projectId')
        actions = body.get('actions')
        if not isinstance(actions, list) or not actions:
            return jsonify({"success": False, "error": "actions must be a non-empty array"}), 400

        stores = _stores()
        events_store = stores.get('agent_events_store')
        project_service = _project_service()
        if not events_store or not project_service:
            return jsonify({"success": False, "error": "stores not configured"}), 500

        results, changed = apply_project_actions(
            actions,
            default_project_id=default_project_id,
            agent_id=agent_id,
            run_id=run_id,
            project_service=project_service,
            events_store=events_store,
        )

        return jsonify({
            "success": True,
            "data": {
                "results": results,
                "changed": changed,
                "lastUpdated": getattr(stores.get('projects_store'), 'last_updated', lambda: None)(),
            }
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/events', methods=['POST'])
def agent_create_event():
    ok, err = require_agent()
    if not ok:
        return err

    stores = _stores()
    events_store = stores.get('agent_events_store')
    if not events_store:
        return jsonify({"success": False, "error": "stores not configured"}), 500

    try:
        body = request.get_json(silent=True) or {}
        event_id = str(body.get('id') or '').strip()
        if event_id:
            existing = events_store.exists(event_id)
            if existing:
                return jsonify({"success": True, "data": existing, "message": "event exists"})
        else:
            event_id = f"evt-{str(uuid.uuid4())[:8]}"

        now = datetime.now().isoformat()
        event = {
            "id": event_id,
            "ts": now,
            "type": str(body.get('type') or 'note').strip(),
            "level": str(body.get('level') or 'info').strip(),
            "projectId": body.get('projectId'),
            "runId": body.get('runId'),
            "agentId": body.get('agentId'),
            "title": body.get('title'),
            "message": body.get('message'),
            "data": body.get('data'),
        }
        events_store.append(event)
        return jsonify({"success": True, "data": event}), 201
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/events', methods=['GET'])
@require_login_or_agent
def agent_list_events():

    stores = _stores()
    events_store = stores.get('agent_events_store')
    if not events_store:
        return jsonify({"success": False, "error": "stores not configured"}), 500

    try:
        project_id = request.args.get('projectId')
        run_id = request.args.get('runId')
        agent_id = request.args.get('agentId')
        typ = request.args.get('type')
        since = request.args.get('since')
        limit = request.args.get('limit')

        since_dt = _parse_iso(str(since or '').strip())
        lim = 200
        if limit:
            try:
                lim = max(1, min(2000, int(limit)))
            except Exception:
                lim = 200

        events = events_store.list(
            project_id=project_id,
            run_id=run_id,
            agent_id=agent_id,
            typ=typ,
            since_dt=since_dt,
            limit=lim,
        )

        return jsonify({"success": True, "data": events, "total": len(events)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# === Agent Runs Endpoints ===

@bp.route('/runs', methods=['POST'])
def agent_create_run():
    """Create new agent run (idempotent)."""
    ok, err = require_agent()
    if not ok:
        return err

    try:
        agent_service = _agent_service()
        
        body = request.get_json(silent=True) or {}
        run = agent_service.create_run(body)
        
        # Check if this was existing run (idempotency)
        message = "run exists" if run.get('createdAt') != run.get('updatedAt') else None
        
        return jsonify({
            "success": True,
            "data": run,
            "message": message
        }), 201 if not message else 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/runs', methods=['GET'])
@require_login_or_agent
def agent_list_runs():
    """List agent runs with filtering."""

    try:
        agent_service = _agent_service()
        
        project_id = request.args.get('projectId')
        agent_id = request.args.get('agentId')
        status = request.args.get('status')
        limit = request.args.get('limit')
        offset = request.args.get('offset')

        lim = 50
        off = 0
        if limit:
            try:
                lim = max(1, min(500, int(limit)))
            except Exception:
                lim = 50
        if offset:
            try:
                off = max(0, int(offset))
            except Exception:
                off = 0

        runs, total = agent_service.list_runs(
            project_id=project_id,
            agent_id=agent_id,
            status=status,
            limit=lim,
            offset=off
        )

        return jsonify({
            "success": True,
            "data": runs,
            "total": total,
            "limit": lim,
            "offset": off,
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/runs/<run_id>', methods=['GET'])
def agent_get_run(run_id: str):
    """Get single run by ID."""
    ok, err = require_agent()
    if not ok:
        return err

    try:
        from ..domain.errors import AgentRunNotFoundError
        agent_service = _agent_service()
        
        run = agent_service.get_run(run_id)
        return jsonify({"success": True, "data": run})
    
    except AgentRunNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/runs/<run_id>', methods=['PATCH'])
def agent_patch_run(run_id: str):
    """Update agent run (PATCH)."""
    ok, err = require_agent()
    if not ok:
        return err

    try:
        from ..domain.errors import AgentRunNotFoundError
        agent_service = _agent_service()
        
        patch = request.get_json(silent=True) or {}
        run = agent_service.patch_run(run_id, patch)
        
        return jsonify({"success": True, "data": run})
    
    except AgentRunNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

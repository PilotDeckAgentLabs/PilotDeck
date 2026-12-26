# -*- coding: utf-8 -*-
"""Agent profiles/capabilities and token usage APIs."""

from ..domain.auth import require_agent, require_login_or_agent
from flask import Blueprint, jsonify, request, current_app


bp = Blueprint('agent_ops_api', __name__)


def _stores():
    return current_app.extensions.get('stores', {})


def _to_bool(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return None
    s = str(v).strip().lower()
    if s in ('1', 'true', 'yes', 'on'):
        return True
    if s in ('0', 'false', 'no', 'off'):
        return False
    return None


def register_directory(path: str, store_key: str, label: str):
    """Expose the same CRUD contract for both types of agent metadata."""
    @require_login_or_agent
    def collection():
        store = _stores()[store_key]
        if request.method in {"GET", "HEAD"}:
            items = store.list(enabled=_to_bool(request.args.get("enabled")))
            return jsonify(success=True, data=items, total=len(items))
        ok, err = require_agent()
        if not ok:
            return err
        item = store.create(request.get_json(silent=True) or {})
        return jsonify(success=True, data=item), 201

    @require_login_or_agent
    def resource(key):
        store = _stores()[store_key]
        if request.method in {"GET", "HEAD"}:
            item = store.get(key)
        else:
            ok, err = require_agent()
            if not ok:
                return err
            try:
                if request.method == "DELETE":
                    store.delete(key)
                    return jsonify(success=True, message=f"{label} deleted: {key}")
                item = store.patch(key, request.get_json(silent=True) or {})
            except KeyError:
                item = None
        if item is None:
            return jsonify(success=False, error=f"{label} not found: {key}"), 404
        return jsonify(success=True, data=item)

    bp.add_url_rule(path, store_key, collection, methods=["GET", "POST"])
    bp.add_url_rule(path + "/<key>", store_key + "_item", resource, methods=["GET", "PATCH", "DELETE"])


register_directory("/profiles", "agent_profiles_store", "Agent profile")
register_directory("/capabilities", "agent_capabilities_store", "Capability")


@bp.route('/usage', methods=['POST'])
def ingest_usage():
    ok, err = require_agent()
    if not ok:
        return err
    try:
        store = _stores().get('token_usage_store')
        if not store:
            return jsonify({"success": False, "error": "stores not configured"}), 500

        body = request.get_json(silent=True) or {}
        records = body.get('records') if isinstance(body.get('records'), list) else [body]
        results = []
        created = 0
        for r in records:
            if not isinstance(r, dict):
                results.append({"success": False, "error": "record must be an object", "record": r})
                continue
            rec, was_created = store.ingest(r)
            results.append({"success": True, "created": was_created, "data": rec})
            if was_created:
                created += 1

        return jsonify({
            "success": True,
            "data": {
                "results": results,
                "received": len(records),
                "created": created,
            },
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@bp.route('/usage', methods=['GET'])
@require_login_or_agent
def list_usage():
    try:
        store = _stores().get('token_usage_store')
        if not store:
            return jsonify({"success": False, "error": "stores not configured"}), 500
        limit = request.args.get('limit')
        lim = 200
        if limit:
            try:
                lim = max(1, min(5000, int(limit)))
            except Exception:
                lim = 200

        items = store.list(
            project_id=request.args.get('projectId'),
            agent_id=request.args.get('agentId'),
            workspace=request.args.get('workspace'),
            source=request.args.get('source'),
            since=request.args.get('since'),
            until=request.args.get('until'),
            limit=lim,
        )
        return jsonify({"success": True, "data": items, "total": len(items)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

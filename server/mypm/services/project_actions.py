"""Apply Agent project actions in order, keeping individual failures in the batch."""

import uuid
from datetime import datetime
from typing import Any

from ..domain.enums import PROJECT_PRIORITIES, PROJECT_STATUSES
from ..domain.models import AgentEvent, Project, project_get_tags
from ..storage import AgentEventsStore
from .project_service import ProjectService


def _progress_percent(value: Any) -> int:
    try:
        return min(100, max(0, int(value)))
    except Exception:
        return 0


def _plan_project_change(
    project: Project, action_type: str, params: dict, agent_id: str | None
) -> tuple[dict, str]:
    """Compute the patch and event text without modifying the stored project."""
    patch: dict = {}
    if action_type in ("set_status", "set_priority"):
        field = "status" if action_type == "set_status" else "priority"
        allowed = PROJECT_STATUSES if field == "status" else PROJECT_PRIORITIES
        value = str(params.get(field) or "").strip()
        if value not in allowed:
            raise ValueError(f"invalid {field}: {value}")
        if project.get(field) != value:
            patch[field] = value
        return patch, f"set {field} -> {value}"

    if action_type == "set_progress":
        progress = _progress_percent(params.get("progress"))
        if int(project.get("progress") or 0) != progress:
            patch["progress"] = progress
        return patch, f"set progress -> {progress}%"

    if action_type == "bump_progress":
        raw_delta = params.get("delta", "")
        try:
            delta = int(raw_delta)
        except Exception:
            raise ValueError("delta must be an integer")
        current = int(project.get("progress") or 0)
        progress = _progress_percent(current + delta)
        if current != progress:
            patch["progress"] = progress
        return patch, f"bump progress {delta} -> {progress}%"

    if action_type == "append_note":
        note = str(params.get("note") or "").strip()
        if not note:
            raise ValueError("note is required")
        if params.get("alsoWriteToProjectNotes"):
            notes = str(project.get("notes") or "").rstrip()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            author = str(agent_id or "agent")
            line = f"[{timestamp}] ({author}) {note}"
            patch["notes"] = (notes + "\n" + line).lstrip() if notes else line
        return patch, note

    if action_type in ("add_tag", "remove_tag"):
        tag = str(params.get("tag") or "").strip()
        if not tag:
            raise ValueError("tag is required")
        tags = project_get_tags(project)
        if action_type == "add_tag":
            if tag not in tags:
                patch["tags"] = [*tags, tag]
            return patch, f"add tag: {tag}"
        if tag in tags:
            patch["tags"] = [existing for existing in tags if existing != tag]
        return patch, f"remove tag: {tag}"

    raise ValueError(f"unknown action type: {action_type}")


def apply_project_actions(
    actions: list,
    *,
    default_project_id: str | None,
    agent_id: str | None,
    run_id: str | None,
    project_service: ProjectService,
    events_store: AgentEventsStore,
) -> tuple[list[dict], bool]:
    changed = False
    results: list[dict] = []

    for action in actions:
        try:
            if not isinstance(action, dict):
                raise ValueError("action must be an object")

            action_id = str(action.get("id") or "").strip()
            if not action_id:
                action_id = f"act-{str(uuid.uuid4())[:8]}"

            existing = events_store.exists(action_id)
            if existing:
                existing_project_id = existing.get("projectId") or (
                    action.get("projectId") or default_project_id
                )
                project = None
                if existing_project_id:
                    try:
                        project = project_service.get_project(str(existing_project_id))
                    except Exception:
                        project = None
                results.append(
                    {
                        "id": action_id,
                        "success": True,
                        "status": 200,
                        "projectId": existing_project_id,
                        "event": existing,
                        "project": project,
                        "message": "action exists",
                    }
                )
                continue

            project_id = action.get("projectId") or default_project_id
            if not project_id or not isinstance(project_id, str):
                raise ValueError("projectId is required")

            try:
                project = project_service.get_project(project_id)
            except Exception:
                results.append(
                    {
                        "id": action_id,
                        "success": False,
                        "status": 404,
                        "projectId": project_id,
                        "error": f"项目未找到: {project_id}",
                    }
                )
                continue

            if_updated_at = action.get("ifUpdatedAt")
            if if_updated_at and str(project.get("updatedAt") or "") != str(
                if_updated_at
            ):
                results.append(
                    {
                        "id": action_id,
                        "success": False,
                        "status": 409,
                        "projectId": project_id,
                        "error": "Conflict: updatedAt mismatch",
                        "data": {
                            "expectedUpdatedAt": if_updated_at,
                            "actualUpdatedAt": project.get("updatedAt"),
                        },
                    }
                )
                continue

            action_type = str(action.get("type") or "").strip()
            raw_params = action.get("params")
            params = raw_params if isinstance(raw_params, dict) else {}
            record_only = bool(action.get("recordOnly"))

            before = {
                "status": project.get("status"),
                "priority": project.get("priority"),
                "progress": project.get("progress"),
                "tags": project_get_tags(project),
            }
            patch, event_message = _plan_project_change(
                project, action_type, params, agent_id
            )
            # recordOnly events include the proposed values even when no write follows.
            after = {key: patch.get(key, value) for key, value in before.items()}

            if (not record_only) and patch:
                try:
                    project = project_service.patch_project(
                        project_id, patch, if_updated_at=if_updated_at
                    )
                    changed = True
                except Exception as e:
                    # Keep the existing API behavior for conflicts.
                    msg = str(e)
                    if "mismatch" in msg or "Conflict" in msg:
                        results.append(
                            {
                                "id": action_id,
                                "success": False,
                                "status": 409,
                                "projectId": project_id,
                                "error": "Conflict: updatedAt mismatch",
                                "data": {"message": msg},
                            }
                        )
                        continue
                    raise

            event: AgentEvent = {
                "id": action_id,
                "ts": datetime.now().isoformat(),
                "type": f"action.{action_type}",
                "level": "info",
                "projectId": project_id,
                "runId": run_id,
                "agentId": agent_id,
                "title": action_type,
                "message": event_message,
                "data": {
                    "action": {
                        "type": action_type,
                        "params": params,
                        "recordOnly": record_only,
                        "ifUpdatedAt": if_updated_at,
                    },
                    "before": before,
                    "after": after,
                    "projectUpdatedAt": project.get("updatedAt"),
                },
            }
            events_store.append(event)

            results.append(
                {
                    "id": action_id,
                    "success": True,
                    "status": 200,
                    "projectId": project_id,
                    "changed": bool((not record_only) and patch),
                    "project": project,
                    "event": event,
                }
            )
        except Exception as e:
            results.append(
                {
                    "success": False,
                    "status": 400,
                    "error": str(e),
                    "action": action,
                }
            )

    return results, changed

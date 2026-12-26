from __future__ import annotations
from sqlite3 import Connection
from typing import Any, Dict, List, Optional, Tuple

from .base import Store, _now, _json_dumps, _json_loads, _meta_get, _meta_set
from .sqlite_db import connect
from ..domain.models import Project, normalize_project


class ProjectsStore(Store):
    def _insert_project(self, conn, project: Project, *, sort_order: int) -> None:
        payload = dict(project)
        name = str(payload.get("name") or "")
        status = str(payload.get("status") or "planning")
        priority = str(payload.get("priority") or "medium")
        category = payload.get("category")
        category = str(category) if category is not None else None
        try:
            progress = int(payload.get("progress") or 0)
        except Exception:
            progress = 0

        created_at = str(payload.get("createdAt") or _now())
        updated_at = str(payload.get("updatedAt") or created_at)

        try:
            budget = float(payload.get("budget") or 0)
        except Exception:
            budget = 0.0
        if budget < 0:
            budget = 0.0

        try:
            actual_cost = float(payload.get("actualCost") or 0)
        except Exception:
            actual_cost = 0.0
        if actual_cost < 0:
            actual_cost = 0.0

        conn.execute(
            (
                "INSERT INTO projects(id, sort_order, name, status, priority, category, progress, created_at, updated_at, budget, actual_cost, payload_json) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                str(payload.get("id")),
                int(sort_order),
                name,
                status,
                priority,
                category,
                int(progress),
                created_at,
                updated_at,
                float(budget),
                float(actual_cost),
                _json_dumps(payload),
            ),
        )

    def _row_to_project(self, row) -> Project:
        try:
            payload = _json_loads(row["payload_json"])
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        # Indexed columns take precedence over values in legacy JSON.
        payload.update(
            {
                "id": row["id"],
                "name": row["name"],
                "status": row["status"],
                "priority": row["priority"],
                "category": row["category"],
                "progress": row["progress"],
                "createdAt": row["created_at"],
                "updatedAt": row["updated_at"],
                "budget": row["budget"],
                "actualCost": row["actual_cost"],
            }
        )
        return payload

    def last_updated(self) -> Optional[str]:
        conn = connect(self.db_path)
        try:
            return _meta_get(conn, "projects.lastUpdated")
        finally:
            conn.close()

    def list(
        self,
        *,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> Tuple[List[Project], Dict]:
        conn = connect(self.db_path)
        try:
            where = []
            args: List[Any] = []
            if project_id is not None:
                where.append("id=?")
                args.append(project_id)
            if status:
                where.append("status=?")
                args.append(status)
            if priority:
                where.append("priority=?")
                args.append(priority)
            if category:
                where.append("category=?")
                args.append(category)

            sql = "SELECT * FROM projects"
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " ORDER BY sort_order ASC, created_at ASC"

            rows = conn.execute(sql, tuple(args)).fetchall()
            projects = [self._row_to_project(r) for r in rows]
            if project_id is None:
                updated = _meta_get(conn, "projects.lastUpdated")
            else:
                updated = projects[0]["updatedAt"] if projects else None
            meta = {"total": len(projects), "lastUpdated": updated}
            return projects, meta
        finally:
            conn.close()

    def get(self, project_id: str) -> Optional[Project]:
        conn = connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM projects WHERE id=?", (project_id,)
            ).fetchone()
            return self._row_to_project(row) if row else None
        finally:
            conn.close()

    def create(self, project_data: Dict[str, Any]) -> Project:
        np, _ = normalize_project(project_data)
        # Business rule: require a non-empty name.
        if not str(np.get("name") or "").strip():
            raise ValueError("Project name cannot be empty")

        conn = connect(self.db_path)
        try:
            with conn:
                row = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) AS m FROM projects"
                ).fetchone()
                max_sort = int(row["m"] if row and row["m"] is not None else -1)
                self._insert_project(conn, np, sort_order=max_sort + 1)
                _meta_set(conn, "projects.lastUpdated", _now())
            return np
        finally:
            conn.close()

    def update(self, project_id: str, updates: Dict[str, Any]) -> Project:
        # Full PUT semantics in this codebase are basically a patch excluding protected fields.
        return self.patch(project_id, updates, if_updated_at=None)

    @staticmethod
    def _write_project_update(
        conn: Connection, project_id: str, current: Project
    ) -> Project:
        """Write the same normalized values to query columns and JSON in the caller's transaction."""
        current["updatedAt"] = _now()
        project, _ = normalize_project(current)
        category = project.get("category")
        conn.execute(
            """UPDATE projects SET name=?, status=?, priority=?, category=?, progress=?,
               updated_at=?, budget=?, actual_cost=?, payload_json=? WHERE id=?""",
            (
                str(project.get("name") or ""),
                str(project.get("status") or "planning"),
                str(project.get("priority") or "medium"),
                str(category) if category is not None else None,
                int(project.get("progress") or 0),
                str(project.get("updatedAt") or _now()),
                float(project.get("budget") or 0),
                float(project.get("actualCost") or 0),
                _json_dumps(project),
                project_id,
            ),
        )
        return project

    def patch(
        self, project_id: str, patch: Dict[str, Any], *, if_updated_at: Optional[str]
    ) -> Project:
        conn = connect(self.db_path)
        try:
            with conn:
                row = conn.execute(
                    "SELECT * FROM projects WHERE id=?", (project_id,)
                ).fetchone()
                if not row:
                    raise KeyError("not found")

                current = self._row_to_project(row)
                if if_updated_at and str(current.get("updatedAt") or "") != str(
                    if_updated_at
                ):
                    raise RuntimeError(
                        f"updatedAt mismatch: expected={if_updated_at}, actual={current.get('updatedAt')}"
                    )

                protected = {"id", "createdAt"}
                for k, v in (patch or {}).items():
                    if k in protected or k == "ifUpdatedAt":
                        continue
                    current[k] = v

                # Normalize to keep backward-compatible defaults.
                current["id"] = project_id
                updated = self._write_project_update(conn, project_id, current)
                _meta_set(conn, "projects.lastUpdated", _now())
                return updated
        finally:
            conn.close()

    def delete(self, project_id: str) -> None:
        conn = connect(self.db_path)
        try:
            with conn:
                cur = conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
                if cur.rowcount == 0:
                    raise KeyError("not found")
                _meta_set(conn, "projects.lastUpdated", _now())
        finally:
            conn.close()

    def reorder(self, ids: List[str]) -> List[Project]:
        conn = connect(self.db_path)
        try:
            with conn:
                # Map existing ids to current sort.
                rows = conn.execute(
                    "SELECT id FROM projects ORDER BY sort_order ASC, created_at ASC"
                ).fetchall()
                existing = [str(r["id"]) for r in rows]
                by_set = set(existing)

                new_order: List[str] = []
                seen = set()
                for pid in ids or []:
                    if pid in by_set and pid not in seen:
                        new_order.append(pid)
                        seen.add(pid)
                for pid in existing:
                    if pid not in seen:
                        new_order.append(pid)
                        seen.add(pid)

                for idx, pid in enumerate(new_order):
                    conn.execute(
                        "UPDATE projects SET sort_order=? WHERE id=?", (idx, pid)
                    )

                _meta_set(conn, "projects.lastUpdated", _now())

            # Return reordered list.
            return self.list()[0]
        finally:
            conn.close()

    def batch_update(
        self, ops: List[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], bool]:
        conn = connect(self.db_path)
        try:
            results: List[Dict[str, Any]] = []
            changed = False
            with conn:
                for op in ops or []:
                    op_id = op.get("opId") if isinstance(op, dict) else None
                    try:
                        if not isinstance(op, dict):
                            raise ValueError("op must be an object")
                        project_id = op.get("id")
                        patch = op.get("patch")
                        if_updated_at = op.get("ifUpdatedAt")
                        if not project_id or not isinstance(project_id, str):
                            raise ValueError("id is required")
                        if not isinstance(patch, dict):
                            raise ValueError("patch must be an object")

                        conn.execute("SAVEPOINT sp")
                        try:
                            row = conn.execute(
                                "SELECT * FROM projects WHERE id=?", (project_id,)
                            ).fetchone()
                            if not row:
                                results.append(
                                    {
                                        "opId": op_id,
                                        "id": project_id,
                                        "success": False,
                                        "error": f"Project not found: {project_id}",
                                        "status": 404,
                                    }
                                )
                                conn.execute("RELEASE sp")
                                continue

                            current = self._row_to_project(row)
                            if if_updated_at and str(
                                current.get("updatedAt") or ""
                            ) != str(if_updated_at):
                                results.append(
                                    {
                                        "opId": op_id,
                                        "id": project_id,
                                        "success": False,
                                        "error": "Conflict: updatedAt mismatch",
                                        "status": 409,
                                        "data": {
                                            "expectedUpdatedAt": if_updated_at,
                                            "actualUpdatedAt": current.get("updatedAt"),
                                        },
                                    }
                                )
                                conn.execute("RELEASE sp")
                                continue

                            # Unlike a single patch, a nested ifUpdatedAt is payload here.
                            protected = {"id", "createdAt"}
                            for k, v in patch.items():
                                if k in protected:
                                    continue
                                current[k] = v
                            updated = self._write_project_update(
                                conn, project_id, current
                            )
                            results.append(
                                {
                                    "opId": op_id,
                                    "id": project_id,
                                    "success": True,
                                    "data": updated,
                                    "status": 200,
                                }
                            )
                            changed = True
                            conn.execute("RELEASE sp")
                        except Exception:
                            conn.execute("ROLLBACK TO sp")
                            conn.execute("RELEASE sp")
                            raise
                    except Exception as e:
                        results.append(
                            {
                                "opId": op_id,
                                "success": False,
                                "error": str(e),
                                "status": 400,
                            }
                        )

                if changed:
                    _meta_set(conn, "projects.lastUpdated", _now())
            return results, changed
        finally:
            conn.close()

    def get_statistics(self) -> Dict[str, Any]:
        # Keep semantics identical to ProjectService.get_statistics().
        projects, _meta = self.list()
        stats: Dict[str, Any] = {
            "total": len(projects),
            "byStatus": {},
            "byPriority": {},
            "byCategory": {},
            "financial": {
                "totalBudget": 0,
                "totalCost": 0,
                "totalRevenue": 0,
                "netProfit": 0,
            },
        }

        for p in projects:
            if not isinstance(p, dict):
                continue
            st = p.get("status") or "unknown"
            stats["byStatus"][st] = stats["byStatus"].get(st, 0) + 1
            pr = p.get("priority") or "unknown"
            stats["byPriority"][pr] = stats["byPriority"].get(pr, 0) + 1
            cat = p.get("category") or "未分类"
            stats["byCategory"][cat] = stats["byCategory"].get(cat, 0) + 1

            try:
                budget = p.get("budget")
                if isinstance(budget, dict) and "planned" in budget:
                    stats["financial"]["totalBudget"] += float(
                        budget.get("planned") or 0
                    )
                elif isinstance(budget, (int, float)):
                    stats["financial"]["totalBudget"] += float(budget)
            except Exception:
                pass

            try:
                cost = p.get("cost")
                if isinstance(cost, dict) and "total" in cost:
                    stats["financial"]["totalCost"] += float(cost.get("total") or 0)
                elif isinstance(cost, (int, float)):
                    stats["financial"]["totalCost"] += float(cost)
            except Exception:
                pass

            try:
                revenue = p.get("revenue")
                if isinstance(revenue, dict) and "total" in revenue:
                    stats["financial"]["totalRevenue"] += float(
                        revenue.get("total") or 0
                    )
                elif isinstance(revenue, (int, float)):
                    stats["financial"]["totalRevenue"] += float(revenue)
            except Exception:
                pass

        stats["financial"]["netProfit"] = (
            stats["financial"]["totalRevenue"] - stats["financial"]["totalCost"]
        )
        return stats

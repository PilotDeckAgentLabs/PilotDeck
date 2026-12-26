#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQLite connection + migrations.

Design goals:
- Single-file deployment (data/pm.db)
- Stronger concurrency than JSON (WAL + busy_timeout)
- Zero new dependencies (stdlib sqlite3)
"""

from __future__ import annotations

import json
import os
import sqlite3
from typing import Callable, List


MIGRATIONS: List[Callable[[sqlite3.Connection], None]] = []


def migration(fn: Callable[[sqlite3.Connection], None]) -> Callable[[sqlite3.Connection], None]:
    MIGRATIONS.append(fn)
    return fn


def connect(db_path: str) -> sqlite3.Connection:
    # Cloud connections use a server-generated file URI with mode=rw. A missing
    # library must never be recreated by a read or an Agent request.
    uri = db_path.startswith("file:")
    if not uri:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

    # timeout is in seconds (float). This controls how long sqlite3 waits on database locks.
    conn = sqlite3.connect(db_path, timeout=5.0, uri=uri)
    conn.row_factory = sqlite3.Row

    # Pragmas: applied per-connection.
    # WAL enables concurrent readers/writers, and is the recommended mode for this workload.
    conn.execute('PRAGMA journal_mode=WAL;')
    conn.execute('PRAGMA synchronous=NORMAL;')
    conn.execute('PRAGMA foreign_keys=ON;')
    conn.execute('PRAGMA busy_timeout=5000;')
    return conn


def get_user_version(conn: sqlite3.Connection) -> int:
    row = conn.execute('PRAGMA user_version;').fetchone()
    if not row:
        return 0
    try:
        return int(row[0])
    except Exception:
        return 0


def set_user_version(conn: sqlite3.Connection, v: int) -> None:
    conn.execute(f'PRAGMA user_version={int(v)};')


def migrate(conn: sqlite3.Connection, *, local_users: bool = True) -> None:
    """Apply schema migrations up to latest."""
    current = get_user_version(conn)
    target = len(MIGRATIONS)
    if current > target:
        raise RuntimeError(f"DB user_version ({current}) is newer than code migrations ({target})")

    if current == target:
        return

    # Apply migrations sequentially; each migration bumps user_version by 1.
    with conn:
        for idx in range(current, target):
            MIGRATIONS[idx](conn)
            if local_users and MIGRATIONS[idx] is _v4_add_users_table:
                _seed_local_admin(conn)
            set_user_version(conn, idx + 1)


@migration
def _v1_init(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
          id TEXT PRIMARY KEY,
          sort_order INTEGER NOT NULL DEFAULT 0,
          name TEXT NOT NULL,
          status TEXT NOT NULL,
          priority TEXT NOT NULL,
          category TEXT,
          progress INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          payload_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_projects_sort_order ON projects(sort_order);
        CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
        CREATE INDEX IF NOT EXISTS idx_projects_priority ON projects(priority);
        CREATE INDEX IF NOT EXISTS idx_projects_category ON projects(category);
        CREATE INDEX IF NOT EXISTS idx_projects_updated_at ON projects(updated_at);

        CREATE TABLE IF NOT EXISTS agent_runs (
          id TEXT PRIMARY KEY,
          project_id TEXT,
          agent_id TEXT,
          status TEXT,
          created_at TEXT,
          updated_at TEXT,
          started_at TEXT,
          finished_at TEXT,
          payload_json TEXT NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE SET NULL
        );

        CREATE INDEX IF NOT EXISTS idx_runs_created_at ON agent_runs(created_at);
        CREATE INDEX IF NOT EXISTS idx_runs_project_id ON agent_runs(project_id);
        CREATE INDEX IF NOT EXISTS idx_runs_agent_id ON agent_runs(agent_id);
        CREATE INDEX IF NOT EXISTS idx_runs_status ON agent_runs(status);

        CREATE TABLE IF NOT EXISTS agent_events (
          id TEXT PRIMARY KEY,
          ts TEXT,
          type TEXT,
          level TEXT,
          project_id TEXT,
          run_id TEXT,
          agent_id TEXT,
          title TEXT,
          message TEXT,
          payload_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_events_ts ON agent_events(ts);
        CREATE INDEX IF NOT EXISTS idx_events_project_id ON agent_events(project_id);
        CREATE INDEX IF NOT EXISTS idx_events_run_id ON agent_events(run_id);
        CREATE INDEX IF NOT EXISTS idx_events_agent_id ON agent_events(agent_id);
        CREATE INDEX IF NOT EXISTS idx_events_type ON agent_events(type);
        """
    )


@migration
def _v2_add_project_budget_fields(conn: sqlite3.Connection) -> None:
    conn.execute('ALTER TABLE projects ADD COLUMN budget REAL NOT NULL DEFAULT 0')
    conn.execute('ALTER TABLE projects ADD COLUMN actual_cost REAL NOT NULL DEFAULT 0')

    rows = conn.execute('SELECT id, payload_json FROM projects').fetchall()
    for row in rows:
        try:
            payload = json.loads(row['payload_json'])
        except Exception:
            payload = {}

        budget = 0.0
        raw_budget = payload.get('budget') if isinstance(payload, dict) else None
        if isinstance(raw_budget, dict):
            planned = raw_budget.get('planned')
            if planned is None:
                planned = raw_budget.get('total')
            if planned is None:
                planned = raw_budget.get('amount')
            try:
                budget = float(planned) if planned is not None else 0.0
            except Exception:
                budget = 0.0
        elif isinstance(raw_budget, (int, float)):
            budget = float(raw_budget)
        elif raw_budget is not None:
            try:
                budget = float(raw_budget)
            except Exception:
                budget = 0.0
        if budget < 0:
            budget = 0.0

        actual_cost = 0.0
        raw_actual = None
        if isinstance(payload, dict):
            raw_actual = payload.get('actualCost')
            if raw_actual is None:
                raw_actual = payload.get('actual_cost')
            if raw_actual is None:
                cost_obj = payload.get('cost')
                if isinstance(cost_obj, dict):
                    raw_actual = cost_obj.get('total')
                elif isinstance(cost_obj, (int, float)):
                    raw_actual = cost_obj
        if isinstance(raw_actual, (int, float)):
            actual_cost = float(raw_actual)
        elif raw_actual is not None:
            try:
                actual_cost = float(raw_actual)
            except Exception:
                actual_cost = 0.0
        if actual_cost < 0:
            actual_cost = 0.0

        conn.execute(
            'UPDATE projects SET budget=?, actual_cost=? WHERE id=?',
            (budget, actual_cost, row['id'])
        )


@migration
def _v3_add_agentops_and_usage(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS agent_profiles (
          id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          role TEXT,
          enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          payload_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_agent_profiles_updated_at ON agent_profiles(updated_at);
        CREATE INDEX IF NOT EXISTS idx_agent_profiles_name ON agent_profiles(name);

        CREATE TABLE IF NOT EXISTS agent_capabilities (
          id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          payload_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_agent_capabilities_updated_at ON agent_capabilities(updated_at);
        CREATE INDEX IF NOT EXISTS idx_agent_capabilities_name ON agent_capabilities(name);

        CREATE TABLE IF NOT EXISTS token_usage_records (
          id TEXT PRIMARY KEY,
          ts TEXT NOT NULL,
          project_id TEXT,
          run_id TEXT,
          agent_id TEXT,
          workspace TEXT,
          session_id TEXT,
          source TEXT,
          model TEXT,
          prompt_tokens INTEGER NOT NULL DEFAULT 0,
          completion_tokens INTEGER NOT NULL DEFAULT 0,
          total_tokens INTEGER NOT NULL DEFAULT 0,
          cost REAL NOT NULL DEFAULT 0,
          payload_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_usage_ts ON token_usage_records(ts);
        CREATE INDEX IF NOT EXISTS idx_usage_project ON token_usage_records(project_id);
        CREATE INDEX IF NOT EXISTS idx_usage_agent ON token_usage_records(agent_id);
        CREATE INDEX IF NOT EXISTS idx_usage_workspace ON token_usage_records(workspace);
        CREATE INDEX IF NOT EXISTS idx_usage_source ON token_usage_records(source);
        CREATE INDEX IF NOT EXISTS idx_usage_session ON token_usage_records(session_id);
        """
    )


@migration
def _v4_add_users_table(conn: sqlite3.Connection) -> None:
    """Add users table for authentication."""
    
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY,
          username TEXT NOT NULL UNIQUE,
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT 'admin',
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          last_login_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
        """
    )
    

def _seed_local_admin(conn: sqlite3.Connection) -> None:
    """Preserve the original self-hosted bootstrap contract only."""
    import hashlib
    import secrets
    from datetime import datetime, timezone

    admin_password = "admin"
    password_hash = hashlib.sha256(admin_password.encode()).hexdigest()
    
    now = datetime.now(timezone.utc).isoformat()
    admin_id = secrets.token_urlsafe(16)
    
    conn.execute(
        """
        INSERT OR IGNORE INTO users (id, username, password_hash, role, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (admin_id, "admin", password_hash, "admin", now, now)
    )


@migration
def _v5_tasks(conn: sqlite3.Connection) -> None:
    _create_task_tables(conn)


def _create_task_tables(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            project_id TEXT REFERENCES projects(id) ON DELETE RESTRICT,
            source_key TEXT UNIQUE,
            session_id TEXT,
            payload_json TEXT NOT NULL
        );
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS task_inbox ON tasks(project_id, session_id)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS task_events (
            task_id TEXT NOT NULL REFERENCES tasks(id),
            version INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY(task_id, version)
        );
    """)

@migration
def _v6_task_projections(conn: sqlite3.Connection) -> None:
    """Index the existing v5 snapshots without rewriting historical JSON.

    Virtual columns cannot drift from the payload. Only one version of an
    approval decision or numbered report can be committed for each task.
    """
    # Keep DDL, validation and the user_version bump in one transaction.
    # executescript would implicitly commit the caller's pending transaction.
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if get_user_version(conn) >= 6:
        return
    if sqlite3.sqlite_version_info < (3, 31, 0):
        raise RuntimeError("PilotDeck requires SQLite 3.31+ with JSON functions")
    conn.execute("SELECT json_valid('{}')")
    _task_projections(conn, owner_completion=False)


def _task_projections(conn: sqlite3.Connection, *, owner_completion: bool) -> None:
    project_check = "(state='unrouted')=(project_id IS NULL)"
    decisions = "'approve','deny'"
    if owner_completion:
        project_check += " OR (state='done' AND json_extract(payload_json,'$.ownerCompleted') IS 1)"
        decisions += ",'complete'"
    columns = {
        "tasks": {
            "state": "TEXT AS (json_extract(payload_json,'$.state')) NOT NULL",
            "priority": "TEXT AS (json_extract(payload_json,'$.priority')) NOT NULL",
            "created_at": "TEXT AS (json_extract(payload_json,'$.createdAt')) NOT NULL",
            "updated_at": "TEXT AS (json_extract(payload_json,'$.updatedAt')) NOT NULL",
            "version": "INTEGER AS (json_extract(payload_json,'$.version')) NOT NULL CHECK(version>0)",
            "parent_id": "TEXT AS (nullif(json_extract(payload_json,'$.parentId'),'')) REFERENCES tasks(id)",
            "pending_id": f"""TEXT AS (json_extract(payload_json,'$.pending.id'))
                CHECK ((state='waiting')=(pending_id IS NOT NULL))
                CHECK ({project_check})""",
        },
        "task_events": {
            "action": "TEXT AS (json_extract(payload_json,'$.action')) NOT NULL",
            "occurred_at": "TEXT AS (json_extract(payload_json,'$.at')) NOT NULL",
            "approval_id": "TEXT AS (json_extract(payload_json,'$.approval.id'))",
            "report_version": "INTEGER AS (json_extract(payload_json,'$.report.version'))",
        },
    }
    for table, definitions in columns.items():
        for name, definition in definitions.items():
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
    conn.execute("CREATE INDEX task_queue ON tasks(state, priority, created_at)")
    conn.execute("CREATE INDEX task_followups ON tasks(parent_id) WHERE parent_id IS NOT NULL")
    conn.execute("CREATE UNIQUE INDEX task_pending ON tasks(pending_id) WHERE pending_id IS NOT NULL")
    conn.execute(f"""CREATE UNIQUE INDEX task_decision ON task_events(task_id, approval_id)
                    WHERE action IN ({decisions})""")
    conn.execute("""CREATE UNIQUE INDEX task_report_revision ON task_events(task_id, report_version)
                    WHERE report_version IS NOT NULL""")
    conn.execute(f"""CREATE VIEW task_approvals AS
        SELECT r.task_id, r.approval_id, r.occurred_at AS requested_at,
               json_extract(r.payload_json,'$.approval.kind') AS kind,
               d.action AS decision, d.occurred_at AS decided_at
        FROM task_events r LEFT JOIN task_events d
          ON r.task_id=d.task_id AND r.approval_id=d.approval_id
          AND d.action IN ({decisions})
        WHERE r.action='request'""")
    conn.execute("""CREATE VIEW task_reports AS
        SELECT task_id, report_version, occurred_at, json_extract(payload_json,'$.report') AS report
        FROM task_events WHERE report_version IS NOT NULL""")
    if conn.execute("PRAGMA foreign_key_check(tasks)").fetchone():
        raise RuntimeError("Cannot migrate a task with a missing project or parent")
    # The composite primary key makes count + bounds sufficient for continuity.
    if conn.execute("""SELECT 1 FROM tasks t LEFT JOIN task_events e ON e.task_id=t.id
        GROUP BY t.id HAVING count(e.version) != t.version
            OR min(e.version) != 1 OR max(e.version) != t.version
            OR sum(e.version IS NOT json_extract(e.payload_json, '$.version')) > 0
        LIMIT 1""").fetchone():
        raise RuntimeError("Task version does not match its event history")


@migration
def _v7_agent_access(conn: sqlite3.Connection) -> None:
    """Keep audit identities even after a project is removed."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if get_user_version(conn) >= 7:
        return
    conn.execute("""
        CREATE TABLE agent_tokens (
            id TEXT PRIMARY KEY, name TEXT NOT NULL,
            digest TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('supervisor','worker')),
            project_id TEXT, created_at TEXT NOT NULL, expires_at TEXT,
            revoked_at TEXT, last_used_at TEXT
        )""")
    conn.execute("""
        CREATE TABLE agent_token_audit (
            id INTEGER PRIMARY KEY,
            token_id TEXT NOT NULL REFERENCES agent_tokens(id),
            at TEXT NOT NULL, method TEXT NOT NULL, path TEXT NOT NULL,
            status INTEGER NOT NULL, action TEXT NOT NULL
        )""")
    conn.execute("CREATE INDEX token_history ON agent_token_audit(token_id,id DESC)")
    # Never turn a scoped token into a global one, even if the id is later reused.
    conn.execute("""
        CREATE TRIGGER revoke_project_tokens AFTER DELETE ON projects BEGIN
            UPDATE agent_tokens SET revoked_at=strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
            WHERE project_id=OLD.id AND revoked_at IS NULL;
        END""")


@migration
def _v8_project_workspaces(conn: sqlite3.Connection) -> None:
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if get_user_version(conn) >= 8:
        return
    conn.execute("""
        CREATE TABLE project_workspaces (
            project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY(project_id, version)
        )""")


@migration
def _v9_owner_completion(conn: sqlite3.Connection) -> None:
    """Allow an Owner to close an unassigned task without inventing a project."""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if get_user_version(conn) >= 9:
        return
    # SQLite 3.31 cannot replace a CHECK in place. Keep both tables and their
    # foreign keys together, preserving raw JSON and FIFO order.
    for view in ("task_reports", "task_approvals"):
        conn.execute(f"DROP VIEW {view}")
    for index in ("task_inbox", "task_queue", "task_followups", "task_pending",
                  "task_decision", "task_report_revision"):
        conn.execute(f"DROP INDEX {index}")
    conn.execute("ALTER TABLE task_events RENAME TO task_events_v8")
    conn.execute("ALTER TABLE tasks RENAME TO tasks_v8")
    _create_task_tables(conn)
    conn.execute("""INSERT INTO tasks SELECT id,project_id,source_key,session_id,payload_json
                    FROM tasks_v8 ORDER BY rowid""")
    conn.execute("""INSERT INTO task_events SELECT task_id,version,payload_json
                    FROM task_events_v8 ORDER BY rowid""")
    _task_projections(conn, owner_completion=True)
    conn.execute("DROP TABLE task_events_v8")
    conn.execute("DROP TABLE tasks_v8")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Task migration left a broken reference")

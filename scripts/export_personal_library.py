#!/usr/bin/env python3
"""Export one trusted, frozen v9 self-hosted snapshot to a new Cloud library.

Use a standalone SQLite backup as input. The Cloud identity, library ownership
record and routing for pre-Cloud Agent tokens are handled separately.
"""

import argparse
from contextlib import closing
from itertools import zip_longest
import os
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory


BUSINESS_TABLES = (
    "meta",
    "projects",
    "agent_runs",
    "agent_events",
    "agent_profiles",
    "agent_capabilities",
    "token_usage_records",
    "tasks",
    "task_events",
    "agent_tokens",
    "agent_token_audit",
    "project_workspaces",
)


class ExportError(ValueError):
    """Only fixed, non-sensitive messages are safe to report to the operator."""


def _check_database(db: sqlite3.Connection, schema: str) -> None:
    if db.execute(f"PRAGMA {schema}.integrity_check").fetchone() != ("ok",):
        raise ExportError("SQLite integrity check failed")
    if db.execute(f"PRAGMA {schema}.foreign_key_check").fetchone():
        raise ExportError("Broken foreign key")
    if db.execute(f"""
        SELECT 1 FROM {schema}.tasks t LEFT JOIN {schema}.task_events e ON e.task_id=t.id
        GROUP BY t.id HAVING count(e.version) != t.version
        OR min(e.version) != 1 OR max(e.version) != t.version
        OR sum(e.version IS NOT json_extract(e.payload_json, '$.version')) > 0
        LIMIT 1
    """).fetchone():
        raise ExportError("Inconsistent task event history")


def _copy_library(db: sqlite3.Connection, library_id: str) -> None:
    if db.execute("PRAGMA source.user_version").fetchone() != (9,):
        raise ExportError("Expected a v9 self-hosted snapshot")
    tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM source.sqlite_master WHERE type='table'"
        )
    }
    if {t for t in tables if not t.startswith("sqlite_")} != {
        *BUSINESS_TABLES,
        "users",
    }:
        raise ExportError("Unexpected snapshot tables")
    if db.execute("SELECT count(*) FROM source.users").fetchone() != (1,):
        raise ExportError("Expected exactly one self-hosted owner")
    if db.execute("SELECT 1 FROM source.meta WHERE key='library_id'").fetchone():
        raise ExportError("Source already belongs to a Cloud library")
    _check_database(db, "source")

    # Rebuild instead of deleting users from a clone. This keeps password
    # hashes and discarded pages out of the exported file altogether.
    schema = db.execute("""
        SELECT type, sql FROM source.sqlite_master
        WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*' ORDER BY rowid
    """).fetchall()
    for kind, sql in schema:
        if kind == "table":
            db.execute(sql)
    db.execute("PRAGMA defer_foreign_keys=ON")
    for table in BUSINESS_TABLES:
        # table_info omits generated columns. rowid breaks ties in the task queue.
        fields = ["rowid"] + [
            '"' + row[1].replace('"', '""') + '"'
            for row in db.execute(f"PRAGMA main.table_info({table})")
        ]
        columns = ",".join(fields)
        db.execute(
            f"INSERT INTO main.{table} ({columns}) "
            f"SELECT {columns} FROM source.{table} ORDER BY rowid"
        )
        before = db.execute(f"SELECT rowid, * FROM source.{table} ORDER BY rowid")
        after = db.execute(f"SELECT rowid, * FROM main.{table} ORDER BY rowid")
        if any(a != b for a, b in zip_longest(before, after)):
            raise ExportError("Business records changed during export")
    if "sqlite_sequence" in tables:
        # A previously deleted high ID must not be reused.
        for name, seq in db.execute("SELECT name, seq FROM source.sqlite_sequence"):
            if name in BUSINESS_TABLES:
                db.execute(
                    "INSERT INTO main.sqlite_sequence(name, seq) "
                    "SELECT ?, ? WHERE NOT EXISTS "
                    "(SELECT 1 FROM main.sqlite_sequence WHERE name=?)",
                    (name, seq, name),
                )
                db.execute(
                    "UPDATE main.sqlite_sequence SET seq=max(seq, ?) WHERE name=?",
                    (seq, name),
                )
    db.execute(
        "INSERT INTO main.meta(key, value) VALUES('library_id', ?)", (library_id,)
    )
    for kind, sql in schema:
        if kind != "table":
            db.execute(sql)
    db.execute("PRAGMA main.user_version=9")
    if db.execute("SELECT 1 FROM main.users").fetchone():
        raise ExportError("Unexpected local login in Cloud library")
    _check_database(db, "main")


def export_personal_library(source: Path, output: Path, library_id: str) -> None:
    if not re.fullmatch(r"[a-f0-9]{32}", library_id):
        raise ExportError("Invalid Cloud library ID")
    source, output = Path(source).absolute(), Path(output).absolute()
    if not source.is_file() or source.is_symlink():
        raise ExportError("Expected a regular snapshot file")
    if os.path.lexists(output):
        raise ExportError("Output already exists")
    for path in (source, output):
        if any(
            os.path.lexists(str(path) + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        ):
            raise ExportError("Expected standalone files without SQLite sidecars")

    with TemporaryDirectory(dir=output.parent) as staging:
        candidate = Path(staging) / "library.db"
        candidate.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(candidate.as_uri(), uri=True)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute(
                "ATTACH DATABASE ? AS source",
                (source.as_uri() + "?mode=ro&immutable=1",),
            )
            db.execute("BEGIN")
            _copy_library(db, library_id)
        # Publish after commit and close, without replacing a concurrently created file.
        os.link(candidate, output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--library-id", required=True)
    args = parser.parse_args()
    try:
        export_personal_library(args.source, args.output, args.library_id)
    except ExportError as error:
        print(f"Export failed: {error}", file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error, ValueError, OverflowError):
        print("Export failed: check snapshot and destination", file=sys.stderr)
        return 1
    print("Cloud library exported and verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

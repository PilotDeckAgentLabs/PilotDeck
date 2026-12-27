"""Exercise personal library export with synthetic snapshots only."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.export_personal_library import ExportError, export_personal_library
from server.mypm.storage.sqlite_db import migrate


class PersonalLibraryExportTests(unittest.TestCase):
    library_id = "3b" * 16
    digest = sha256(b"test-agent-token").hexdigest()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "private snapshot.db"
        self.output = Path(folder.name) / "cloud.db"
        with closing(sqlite3.connect(self.source)) as db, db:
            migrate(db)
            db.execute("UPDATE users SET password_hash='local-only-test-hash'")
            db.executescript("""
                INSERT INTO meta VALUES('projects.lastUpdated', '2024-01-01');
                INSERT INTO projects(id,name,status,priority,created_at,updated_at,payload_json)
                    VALUES('p','test','active','high','a','a','{}');
                INSERT INTO project_workspaces VALUES('p',1,'{}');
                INSERT INTO tasks(rowid,id,project_id,source_key,session_id,payload_json)
                    VALUES(33,'t','p','source','session',
                    '{"version":1,"state":"done","priority":"high","createdAt":"a","updatedAt":"a"}');
                INSERT INTO task_events(task_id,version,payload_json)
                    VALUES('t',1,'{"version":1,"action":"finalize","at":"a","report":{"version":1}}');
            """)
            db.execute(
                """INSERT INTO agent_tokens(id,name,digest,role,project_id,created_at)
                VALUES('agent','test',?,'worker','p','a')""",
                (self.digest,),
            )
            db.execute("""INSERT INTO agent_token_audit
                VALUES(6,'agent','a','GET','/api/tasks',200,'read')""")

    def export(self):
        export_personal_library(self.source, self.output, self.library_id)

    def cli(self):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "scripts.export_personal_library",
                "--source",
                str(self.source),
                "--output",
                str(self.output),
                "--library-id",
                self.library_id,
            ],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
        )

    def test_cli_preserves_business_records_and_skips_private_login(self):
        original = self.source.read_bytes()
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(self.library_id, result.stdout)
        self.assertNotIn(self.digest, result.stdout)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotIn(b"local-only-test-hash", self.output.read_bytes())
        with closing(sqlite3.connect(self.output)) as db:
            self.assertFalse(db.execute("SELECT 1 FROM users").fetchone())
            self.assertEqual(
                dict(db.execute("SELECT * FROM meta")),
                {
                    "projects.lastUpdated": "2024-01-01",
                    "library_id": self.library_id,
                },
            )
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (9,))
            self.assertEqual(
                db.execute("SELECT rowid,version FROM tasks").fetchone(), (33, 1)
            )
            self.assertEqual(
                db.execute("SELECT report_version FROM task_reports").fetchone(), (1,)
            )
            self.assertEqual(
                db.execute("SELECT id,digest FROM agent_tokens").fetchone(),
                ("agent", self.digest),
            )
            self.assertEqual(
                db.execute("SELECT id FROM agent_token_audit").fetchone(), (6,)
            )
            db.execute("DELETE FROM tasks")
            db.execute("DELETE FROM projects")
            self.assertTrue(
                db.execute("SELECT revoked_at FROM agent_tokens").fetchone()[0]
            )

    def test_never_replaces_destination(self):
        self.export()
        prior = self.output.read_bytes()
        result = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(str(self.output), result.stderr)
        self.assertEqual(self.output.read_bytes(), prior)

    def test_rejects_ambiguous_owner_and_cloud_source(self):
        for change in (
            "INSERT INTO users VALUES('other','other','x','admin','a','a',NULL)",
            "DELETE FROM users",
            "INSERT INTO meta VALUES('library_id','already-assigned')",
            "DELETE FROM task_events",
            "UPDATE agent_token_audit SET token_id='missing'",
            "PRAGMA user_version=8",
        ):
            with self.subTest(change=change):
                original = self.source.read_bytes()
                with closing(sqlite3.connect(self.source)) as db, db:
                    db.execute(change)
                with self.assertRaises(ExportError):
                    self.export()
                self.assertFalse(self.output.exists())
                self.source.write_bytes(original)

    def test_rejects_sidecars_and_invalid_destination_id(self):
        with self.assertRaises(ExportError):
            export_personal_library(self.source, self.output, "not-a-library")
        self.source.with_suffix(".db-wal").touch()
        with self.assertRaises(ExportError):
            self.export()
        self.assertFalse(self.output.exists())

    def test_preserves_deleted_autoincrement_high_water_mark(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript("""
                ALTER TABLE agent_token_audit RENAME TO old_audit;
                CREATE TABLE agent_token_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    token_id TEXT NOT NULL REFERENCES agent_tokens(id),
                    at TEXT, method TEXT, path TEXT, status INTEGER, action TEXT);
                INSERT INTO agent_token_audit SELECT * FROM old_audit;
                DROP TABLE old_audit;
                INSERT INTO agent_token_audit(id,token_id) VALUES(42,'agent');
                DELETE FROM agent_token_audit WHERE id=42;
            """)
        self.export()
        with closing(sqlite3.connect(self.output)) as db:
            cursor = db.execute(
                "INSERT INTO agent_token_audit(token_id) VALUES('agent')"
            )
            self.assertEqual(cursor.lastrowid, 43)


if __name__ == "__main__":
    unittest.main()

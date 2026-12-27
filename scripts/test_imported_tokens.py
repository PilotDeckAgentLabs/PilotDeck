"""Only explicitly imported self-hosted credentials can address a Cloud library."""

from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server.mypm.app import create_app
from server.mypm.config import Config
from server.mypm.storage import agent_tokens


class ImportedTokenTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, PM_SECRET_KEY="test-only-" * 4, clear=True)
        env.start()
        self.addCleanup(env.stop)
        config = Config()
        config.DEBUG = False
        config.PILOTDECK_MODE = "cloud"
        config.CLOUD_LOCAL = True
        config.CLOUD_DIR = str(self.root)
        self.app = create_app(config)
        self.owner, self.library = self.register("alice")
        self.path = self.root / "libraries" / f"{self.library}.db"
        # Omitting library_id reproduces the exact self-hosted token and stored row.
        self.issued = agent_tokens.issue(
            str(self.path), dict(name="Imported", role="supervisor")
        )
        self.token = self.issued["token"]
        self.agent = self.app.test_client()
        self.agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = self.token

    def register(self, name):
        owner = self.app.test_client()
        response = owner.post(
            "/api/auth/register",
            json=dict(email=f"{name}@example.test", password="temporary-test-password"),
        )
        self.assertEqual(response.status_code, 200)
        library = response.json["data"]["user"]["libraryId"]
        owner.environ_base["HTTP_X_PILOTDECK_LIBRARY"] = library
        return owner, library

    def route(self, token, library):
        with closing(sqlite3.connect(self.root / "accounts.db")) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS imported_agent_tokens (
                digest TEXT PRIMARY KEY, library_id TEXT NOT NULL REFERENCES libraries(id)
            )""")
            db.execute(
                "INSERT INTO imported_agent_tokens(digest,library_id) VALUES (?,?)",
                (sha256(token.encode()).hexdigest(), library),
            )

    def test_missing_route_table_and_unlisted_digest_fail_closed(self):
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)
        self.route("pd_" + "A" * 43, self.library)
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)

    def test_route_alone_never_authenticates_a_forged_or_misdirected_token(self):
        _, other = self.register("bob")
        self.route(self.token, other)
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)
        forged = "pd_" + "B" * 43
        self.route(forged, self.library)
        self.agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = forged
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)

    def test_import_preserves_identity_library_audit_and_revocation(self):
        self.route(self.token, self.library)
        bob, other = self.register("bob")
        for owner, name in ((self.owner, "Alice"), (bob, "Bob")):
            result = owner.post("/api/projects", json=dict(id="shared", name=name))
            self.assertIn(result.status_code, (200, 201))
        identity = self.agent.get("/api/agent/me").json["data"]
        self.assertEqual(identity["id"], self.issued["id"])
        self.assertEqual(identity["role"], "supervisor")
        projects = self.agent.get("/api/projects").json["data"]
        self.assertEqual([p["name"] for p in projects], ["Alice"])
        stale = self.agent.get("/api/projects", headers={"X-PilotDeck-Library": other})
        self.assertEqual(stale.status_code, 409)
        for owner in (self.owner, bob):
            mixed = owner.get("/api/projects", headers={"X-PM-Agent-Token": self.token})
            self.assertEqual(mixed.status_code, 401)
        path = "/api/access/tokens/" + self.issued["id"]
        self.assertEqual(bob.get(path + "/audit").status_code, 404)
        audit = self.owner.get(path + "/audit").json["data"]
        self.assertIn("/api/agent/me", [event["path"] for event in audit])
        self.assertEqual(self.owner.post(path + "/revoke").status_code, 200)
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)

    def test_expiration_is_checked_in_the_library(self):
        self.route(self.token, self.library)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "UPDATE agent_tokens SET expires_at=? WHERE id=?",
                ("2000-01-01T00:00:00+00:00", self.issued["id"]),
            )
        self.assertEqual(self.agent.get("/api/agent/me").status_code, 401)

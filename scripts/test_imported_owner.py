"""A closed Cloud instance may link only an explicitly imported owner."""

from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
from time import time
import unittest
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from scripts import test_google_auth
from scripts.import_personal_library import register_import
from server.mypm import cloud_accounts
from server.mypm.google_oidc import GoogleIdentity
from server.mypm.storage import Database, ProjectsStore, agent_tokens


class ImportedOwnerTests(unittest.TestCase):
    owner_id = "imported-test-owner-01"
    library_id = "a1" * 16
    email = "pilotdeck.test.owner@gmail.com"

    def setUp(self):
        # Reuse the isolated Flask app and mock provider without inheriting its tests.
        self.auth = test_google_auth.GoogleAuthTests()
        self.addCleanup(self.auth.doCleanups)
        self.auth.setUp()
        self.auth.google.exchange.return_value = GoogleIdentity(
            "owner-subject", self.email, True
        )
        app = self.auth.app
        app.config["CLOUD_REGISTRATION"] = "closed"
        self.root = Path(app.config["CLOUD_DIR"])
        app.extensions["provision_library"](self.library_id)
        path = str(self.root / "libraries" / f"{self.library_id}.db")
        store = ProjectsStore(Database(path, library_id=self.library_id))
        self.project = store.create({"name": "Original project"})
        issued = agent_tokens.issue(path, {"name": "Supervisor", "role": "supervisor"})
        self.agent_id = issued["id"]
        self.agent = app.test_client()
        self.agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = issued["token"]

    def import_owner(self):
        register_import(
            self.root,
            self.library_id,
            owner_id=self.owner_id,
            created_at=1700000000,
            email=self.email,
            local=True,
        )

    def assert_binding(self, *, claimed):
        with closing(sqlite3.connect(self.root / "accounts.db")) as db:
            self.assertEqual(
                db.execute("SELECT id, library_id FROM accounts").fetchall(),
                [(self.owner_id, self.library_id)],
            )
            self.assertEqual(
                db.execute("SELECT account_id FROM pending_google_imports").fetchall(),
                [] if claimed else [(self.owner_id,)],
            )
            self.assertEqual(
                db.execute(
                    "SELECT account_id, subject FROM google_identities"
                ).fetchall(),
                [(self.owner_id, "owner-subject")] if claimed else [],
            )
        if not claimed:
            self.assertEqual(self.auth.client.get("/api/auth/me").status_code, 401)

    def test_claim_preserves_owner_library_and_existing_agent(self):
        self.import_owner()
        self.assert_binding(claimed=False)
        auth = self.auth
        self.assertFalse(
            auth.data(auth.client.get("/api/auth/config"))["registrationOpen"]
        )
        self.assertEqual(auth.post("google/start", purpose="register").status_code, 403)
        self.assertEqual(
            auth.post("register", email=self.email, password=auth.password).status_code,
            403,
        )
        self.assertEqual(
            auth.data(self.agent.get("/api/agent/me"))["id"], self.agent_id
        )
        state = auth.start("login")
        auth.callback(state, "/login?google=expired", client=auth.app.test_client())
        auth.google.exchange.assert_not_called()
        auth.callback(state, "/login?google=signed-in")
        user = auth.user()
        self.assertEqual(user["id"], self.owner_id)
        self.assertEqual(user["libraryId"], self.library_id)
        self.assertTrue(user["googleLinked"])
        self.assertFalse(user["hasPassword"])
        self.assert_binding(claimed=True)
        for client in (auth.client, self.agent):
            projects = auth.data(client.get("/api/projects"))
            self.assertEqual([p["id"] for p in projects], [self.project["id"]])
        self.assertEqual(
            auth.data(self.agent.get("/api/agent/me"))["id"], self.agent_id
        )
        auth.logout()
        auth.callback(state, "/login?google=expired")
        auth.google.exchange.assert_called_once()
        auth.callback(auth.start("login"), "/login?google=signed-in")
        self.assertEqual(auth.user(), user)
        self.assertFalse(
            auth.data(auth.client.get("/api/auth/config"))["registrationOpen"]
        )
        auth.logout()
        auth.google.exchange.return_value = GoogleIdentity(
            "other-subject", self.email, True
        )
        auth.callback(auth.start("login"), "/login?google=password-required")
        self.assertEqual(auth.client.get("/api/auth/me").status_code, 401)
        self.assert_binding(claimed=True)

    def test_other_email_and_non_authoritative_identity_cannot_claim(self):
        self.import_owner()
        auth = self.auth
        auth.google.exchange.return_value = GoogleIdentity(
            "other-subject", "other.owner@gmail.com", True
        )
        auth.callback(auth.start("login"), "/login?google=not-linked")
        self.assert_binding(claimed=False)
        auth.google.exchange.return_value = GoogleIdentity(
            "owner-subject", self.email, False
        )
        auth.callback(auth.start("login"), "/login?google=password-required")
        self.assert_binding(claimed=False)

    def test_duplicate_token_aborts_the_entire_second_import(self):
        self.import_owner()
        second_id = "b2" * 16
        files = self.root / "libraries"
        second = files / f"{second_id}.db"
        shutil.copyfile(files / f"{self.library_id}.db", second)
        with closing(sqlite3.connect(second)) as db, db:
            db.execute("UPDATE meta SET value=? WHERE key='library_id'", (second_id,))
        with self.assertRaises(sqlite3.IntegrityError):
            register_import(
                self.root,
                second_id,
                owner_id="another-owner",
                created_at=1700000000,
                email="another.owner@gmail.com",
                local=True,
            )
        self.assert_binding(claimed=False)
        with closing(sqlite3.connect(self.root / "accounts.db")) as db:
            self.assertEqual(
                db.execute("SELECT id FROM libraries").fetchall(), [(self.library_id,)]
            )
            self.assertEqual(
                db.execute("SELECT library_id FROM imported_agent_tokens").fetchall(),
                [(self.library_id,)],
            )

    def test_password_owner_cannot_be_claimed_even_with_a_pending_import(self):
        self.import_owner()
        with closing(sqlite3.connect(self.root / "accounts.db")) as db, db:
            db.execute(
                "UPDATE accounts SET password_hash=? WHERE id=?",
                (generate_password_hash(self.auth.password), self.owner_id),
            )
        self.auth.callback(self.auth.start("login"), "/login?google=password-required")
        self.assert_binding(claimed=False)
        self.auth.data(
            self.auth.post("login", email=self.email, password=self.auth.password)
        )
        self.assertEqual(self.auth.user()["id"], self.owner_id)

    def test_login_started_before_approval_cannot_claim(self):
        with patch.object(cloud_accounts, "time", return_value=time() - 60):
            state = self.auth.start("login")
        self.import_owner()
        self.auth.callback(state, "/login?google=password-required")
        self.assert_binding(claimed=False)

    def test_expired_import_rejects_a_fresh_google_login(self):
        self.import_owner()
        with closing(sqlite3.connect(self.root / "accounts.db")) as db:
            expiry = db.execute(
                "SELECT expires_at FROM pending_google_imports"
            ).fetchone()[0]
        with patch.object(cloud_accounts, "time", return_value=expiry):
            self.auth.callback(
                self.auth.start("login"), "/login?google=password-required"
            )
        self.assert_binding(claimed=False)

    def test_open_registration_cannot_redeem_the_offline_grant(self):
        self.import_owner()
        self.auth.app.config["CLOUD_REGISTRATION"] = "open"
        for purpose in ("login", "register"):
            self.auth.callback(
                self.auth.start(purpose), "/login?google=password-required"
            )
            self.assert_binding(claimed=False)

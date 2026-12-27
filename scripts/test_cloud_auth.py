"""Cloud account lifecycle with temporary storage and no external delivery."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server.mypm import cloud_accounts
from server.mypm.app import create_app
from server.mypm.cloud_mail import Mailer, configured_mailer
from server.mypm.config import Config


class CloudAuthTests(unittest.TestCase):
    email = "owner+demo@example.test"
    password = "  example passphrase  "
    replacement = "another-test-passphrase"

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        env = patch.dict(os.environ, PM_SECRET_KEY="unit-test-only-" * 3)
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith("PILOTDECK_"):
                del os.environ[key]
        self.config = Config()
        self.config.PILOTDECK_MODE = "cloud"
        self.config.CLOUD_LOCAL = True
        self.config.DEBUG = False
        self.config.CLOUD_DIR = str(self.root / "cloud")
        self.config.DB_FILE = str(self.root / "unused.db")
        self.database = Path(self.config.CLOUD_DIR) / "accounts.db"
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        delivery = patch.object(Mailer, "send_code", autospec=True)
        self.delivery = delivery.start()
        self.addCleanup(delivery.stop)

    def enable_mail(self):
        os.environ.update(
            PILOTDECK_SMTP_HOST="smtp.example.test",
            PILOTDECK_SMTP_FROM="no-reply@example.test",
        )
        self.app = create_app(self.config)
        self.client = self.app.test_client()

    def post(self, route, status=200, **body):
        origin = None if self.config.CLOUD_LOCAL else self.config.WEB_ORIGIN
        response = self.client.post("/api/auth/" + route, base_url=origin, json=body)
        self.assertEqual(response.status_code, status, route)
        self.assertIs(response.json["success"], status == 200)
        return response.json

    def code(self, email, purpose):
        self.assertEqual(
            self.post("code", email=email, purpose=purpose), {"success": True}
        )
        _, to, action, code = self.delivery.call_args.args
        self.assertEqual((to, action), (email, purpose))
        self.assertRegex(code, r"^[0-9]{6}$")
        return code

    def test_config_and_input_validation(self):
        config = self.client.get("/api/auth/config").json["data"]
        self.assertEqual(
            config, dict(mode="cloud", emailVerification=False, passwordReset=False)
        )
        self.post("code", 403, email=self.email, purpose="reset")
        self.post("reset-password", 403, email=self.email, password=self.password)
        self.post("change-password", 401)
        self.post(
            "register", 400, email="owner@exam\r\nple.test", password=self.password
        )
        for invalid in ["a" * 11, " " * 12, "b" * 129, None, ["invalid"]]:
            self.post("register", 400, email=self.email, password=invalid)
        self.post("login", 413, username=self.email, password="a" * 8192)
        self.delivery.assert_not_called()

    def test_v1_upgrade_keeps_password_session_library_and_agent_token(self):
        original = self.post("register", email=self.email, password=self.password)
        owner = original["data"]["user"]
        project = self.client.post("/api/projects", json={"name": "Existing"}).json[
            "data"
        ]
        token = self.client.post(
            "/api/access/tokens", json=dict(name="Existing", role="supervisor")
        ).json["data"]
        cookie_name = self.app.config["SESSION_COOKIE_NAME"]
        cookie = self.client.get_cookie(cookie_name)
        library = self.database.parent / "libraries" / (owner["libraryId"] + ".db")
        snapshot = library.read_bytes()
        # Rebuild the three-column v1 session table in the disposable fixture.
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executescript("""
                DROP TABLE google_flows;
                DROP TABLE google_identities;
                ALTER TABLE browser_sessions RENAME TO sessions_v2;
                CREATE TABLE browser_sessions (
                    digest TEXT PRIMARY KEY NOT NULL,
                    account_id TEXT NOT NULL REFERENCES accounts(id),
                    expires_at INTEGER NOT NULL
                );
                INSERT INTO browser_sessions SELECT digest, account_id, expires_at FROM sessions_v2;
                DROP TABLE sessions_v2;
                CREATE INDEX sessions_by_account ON browser_sessions(account_id);
                CREATE INDEX sessions_expiry ON browser_sessions(expires_at);
                PRAGMA user_version=1;
            """)
            accounts = db.execute("SELECT * FROM accounts").fetchall()
        with patch.dict(os.environ, PILOTDECK_GOOGLE_CLIENT_ID="test-only"):
            with self.assertRaisesRegex(RuntimeError, "PILOTDECK_GOOGLE_CLIENT_SECRET"):
                create_app(self.config)
            with closing(sqlite3.connect(self.database)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
        create_app(self.config)
        self.app = create_app(self.config)
        self.assertEqual(snapshot, library.read_bytes())
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(accounts, db.execute("SELECT * FROM accounts").fetchall())
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.client = self.app.test_client()
        self.client.set_cookie(cookie_name, cookie.value)
        self.assertEqual(self.client.get("/api/auth/me").json, original)
        self.post("logout")
        self.assertEqual(
            self.post("login", email=self.email, password=self.password), original
        )
        agent = self.app.test_client()
        agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = token["token"]
        self.assertEqual(agent.get("/api/agent/me").json["data"]["id"], token["id"])
        self.assertEqual(
            agent.get("/api/projects").json["data"][0]["id"], project["id"]
        )

    def test_registration_login_and_logout_replay(self):
        user = self.post("register", email=self.email.upper(), password=self.password)[
            "data"
        ]["user"]
        self.assertEqual(user["email"], self.email)
        self.assertEqual(user["username"], self.email)
        self.assertRegex(user["libraryId"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(user["id"], user["libraryId"])
        self.assertEqual(self.client.get("/api/auth/me").json["data"]["user"], user)
        self.post("register", 409, email=self.email, password=self.replacement)
        with closing(sqlite3.connect(self.database)) as db:
            (encoded,) = db.execute("SELECT password_hash FROM accounts").fetchone()
            self.assertTrue(encoded.startswith("scrypt:"))
            self.assertNotIn(self.password, encoded)
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM libraries").fetchone()[0], 1
            )
        name = self.app.config["SESSION_COOKIE_NAME"]
        cookie = self.client.get_cookie(name)
        self.post("logout")
        self.client.set_cookie(name, cookie.value)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        failure = self.post(
            "login", 401, username=self.email, password=self.password.strip()
        )
        unknown = self.post(
            "login", 401, username="unknown@example.test", password=self.password
        )
        self.assertEqual(failure, unknown)
        signed = self.post("login", username=self.email, password=self.password)
        self.assertEqual(signed["data"]["user"], user)
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 86401
        ):
            self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_password_change_rotates_session_and_revokes_other_clients(self):
        original = self.post("register", email=self.email, password=self.password)
        other = self.app.test_client()
        login = other.post(
            "/api/auth/login", json=dict(username=self.email, password=self.password)
        )
        self.assertEqual(login.json, original)
        self.post(
            "change-password",
            400,
            currentPassword=self.password.strip(),
            password=self.replacement,
        )
        changed = self.post(
            "change-password", currentPassword=self.password, password=self.replacement
        )
        self.assertEqual(changed, original)
        self.assertEqual(self.client.get("/api/auth/me").json, original)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)
        self.post("login", 401, username=self.email, password=self.password)
        self.assertEqual(
            self.post("login", username=self.email, password=self.replacement), original
        )

    def test_email_verification_and_reset(self):
        self.enable_mail()
        config = self.client.get("/api/auth/config").json["data"]
        self.assertEqual(
            config, dict(mode="cloud", emailVerification=True, passwordReset=True)
        )
        self.post("register", 400, email=self.email, password=self.password)
        code = self.code(self.email, "register")
        self.post("code", 429, email=self.email, purpose="reset")
        self.post(
            "reset-password",
            400,
            email=self.email,
            password=self.replacement,
            code=code,
        )
        signed = self.post(
            "register", email=self.email, password=self.password, code=code
        )
        self.post("register", 400, email=self.email, password=self.password, code=code)
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 61
        ):
            reset = self.code(self.email, "reset")
            self.code("unknown@example.test", "reset")
            self.post(
                "reset-password",
                email=self.email,
                password=self.replacement,
                code=reset,
            )
            self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
            self.post(
                "reset-password",
                400,
                email=self.email,
                password=self.password,
                code=reset,
            )
            self.post("login", 401, username=self.email, password=self.password)
            self.assertEqual(
                self.post("login", username=self.email, password=self.replacement),
                signed,
            )

    def test_invalid_attempts_and_expiry(self):
        self.enable_mail()
        code = self.code(self.email, "register")
        wrong = f"{(int(code) + 1) % 1000000:06d}"
        for _ in range(5):
            self.post(
                "register", 400, email=self.email, password=self.password, code=wrong
            )
        self.post("register", 400, email=self.email, password=self.password, code=code)
        other = "other@example.test"
        code = self.code(other, "register")
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 601
        ):
            self.post("register", 400, email=other, password=self.password, code=code)

    def test_delivery_failure_invalidates_code_without_exposing_details(self):
        self.enable_mail()
        self.delivery.side_effect = OSError("private delivery error")
        failure = self.post("code", 503, email=self.email, purpose="register")
        self.assertNotIn("private delivery error", failure["error"])
        code = self.delivery.call_args.args[-1]
        self.post("register", 400, email=self.email, password=self.password, code=code)

    def test_failed_provision_rolls_back_registration(self):
        self.app.testing = True
        with patch.dict(self.app.extensions, provision_library=unavailable_library):
            with self.assertRaises(OSError):
                self.post("register", email=self.email, password=self.password)
        with closing(sqlite3.connect(self.database)) as db:
            for table in ["accounts", "libraries", "browser_sessions"]:
                self.assertEqual(
                    db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0
                )
        self.post("register", email=self.email, password=self.password)

    def test_local_and_production_databases_are_not_interchangeable(self):
        self.config.CLOUD_LOCAL = False
        self.config.WEB_ORIGIN = "https://example.test"
        with self.assertRaisesRegex(RuntimeError, "deployment mode"):
            create_app(self.config)
        self.config.CLOUD_DIR = str(self.root / "production")
        with self.assertRaisesRegex(RuntimeError, "PILOTDECK_SMTP_HOST"):
            create_app(self.config)
        self.enable_mail()
        response = self.client.get("/api/auth/config", base_url=self.config.WEB_ORIGIN)
        self.assertTrue(response.json["data"]["emailVerification"])
        self.config.CLOUD_LOCAL = True
        with self.assertRaisesRegex(RuntimeError, "deployment mode"):
            create_app(self.config)

    def test_rejects_unrelated_database(self):
        with closing(sqlite3.connect(self.root / "accounts.db")) as db:
            db.execute("CREATE TABLE unrelated (id TEXT)")
        with self.assertRaisesRegex(RuntimeError, "account database"):
            cloud_accounts.initialize(self.root, local=True)

    def test_closed_production_without_smtp_preserves_existing_access(self):
        self.config.CLOUD_LOCAL = False
        self.config.CLOUD_DIR = str(self.root / "production")
        origin = self.config.WEB_ORIGIN = "https://example.test"
        with patch.dict(os.environ):
            self.enable_mail()
            code = self.code(self.email, "register")
            signed = self.post(
                "register", email=self.email, password=self.password, code=code
            )
        self.delivery.reset_mock()
        self.config.CLOUD_REGISTRATION = "closed"
        self.client = create_app(self.config).test_client()
        settings = self.client.get("/api/auth/config", base_url=origin).json["data"]
        self.assertEqual(
            settings,
            dict(
                mode="cloud",
                registrationOpen=False,
                emailVerification=False,
                passwordReset=False,
            ),
        )
        self.post("register", 403, email=self.email, password=self.password)
        for purpose in ("register", "reset"):
            self.post("code", 403, email=self.email, purpose=purpose)
        self.post("reset-password", 403, email=self.email, password=self.password)
        self.delivery.assert_not_called()
        self.assertEqual(
            self.post("login", username=self.email, password=self.password), signed
        )
        self.client.environ_base["HTTP_X_PILOTDECK_LIBRARY"] = signed["data"]["user"][
            "libraryId"
        ]
        self.post(
            "change-password", currentPassword=self.password, password=self.replacement
        )
        self.assertEqual(
            self.post("login", username=self.email, password=self.replacement), signed
        )
        with patch.dict(os.environ, PILOTDECK_SMTP_PORT="465"):
            with self.assertRaisesRegex(RuntimeError, "PILOTDECK_SMTP_HOST"):
                create_app(self.config)
        self.config.CLOUD_REGISTRATION = "open"
        with self.assertRaisesRegex(RuntimeError, "PILOTDECK_SMTP_HOST"):
            create_app(self.config)

    def test_closed_production_with_smtp_allows_reset_and_can_reopen(self):
        self.config.CLOUD_LOCAL = False
        self.config.CLOUD_DIR = str(self.root / "production")
        origin = self.config.WEB_ORIGIN = "https://example.test"
        self.enable_mail()
        code = self.code(self.email, "register")
        self.post("register", email=self.email, password=self.password, code=code)
        applicant = "new@example.test"
        pending = self.code(applicant, "register")
        self.delivery.reset_mock()
        self.config.CLOUD_REGISTRATION = "closed"
        self.client = create_app(self.config).test_client()
        settings = self.client.get("/api/auth/config", base_url=origin).json["data"]
        self.assertFalse(settings["registrationOpen"])
        self.assertTrue(settings["passwordReset"])
        self.post(
            "register", 403, email=applicant, password=self.password, code=pending
        )
        self.post("code", 403, email=applicant, purpose="register")
        self.delivery.assert_not_called()
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 61
        ):
            reset = self.code(self.email, "reset")
            self.post(
                "reset-password",
                email=self.email,
                password=self.replacement,
                code=reset,
            )
            self.post("login", username=self.email, password=self.replacement)
            self.config.CLOUD_REGISTRATION = "open"
            self.client = create_app(self.config).test_client()
            settings = self.client.get("/api/auth/config", base_url=origin).json["data"]
            self.assertNotIn("registrationOpen", settings)
            fresh = self.code(applicant, "register")
            self.post("register", email=applicant, password=self.password, code=fresh)

    def test_registration_environment_rejects_unknown_modes(self):
        with patch.dict(os.environ, PILOTDECK_CLOUD_REGISTRATION="invalid"):
            self.config.CLOUD_REGISTRATION = Config().CLOUD_REGISTRATION
        with self.assertRaisesRegex(RuntimeError, "PILOTDECK_CLOUD_REGISTRATION"):
            create_app(self.config)

    def test_local_access_requires_loopback_and_no_proxy(self):
        self.assertEqual(self.client.get("/api/auth/config").status_code, 200)
        for overrides in [
            {"REMOTE_ADDR": "192.0.2.1"},
            {"HTTP_HOST": "example.test"},
            {"HTTP_X_FORWARDED_FOR": "192.0.2.1"},
        ]:
            response = self.client.get("/api/auth/config", environ_overrides=overrides)
            self.assertEqual(response.status_code, 403)

    def test_production_origin_session_and_browser_writes(self):
        self.config.CLOUD_LOCAL = False
        self.config.CLOUD_DIR = str(self.root / "production")
        with self.assertRaisesRegex(RuntimeError, "PM_WEB_ORIGIN"):
            self.config.WEB_ORIGIN = "http://example.test"
            create_app(self.config)
        origin = self.config.WEB_ORIGIN = "https://example.test"
        with patch.dict(os.environ, PM_SECRET_KEY="short"):
            with self.assertRaisesRegex(RuntimeError, "PM_SECRET_KEY"):
                create_app(self.config)
        self.enable_mail()
        self.assertEqual(self.client.get("/api/auth/config").status_code, 403)
        self.client.environ_base.update(HTTP_ORIGIN=origin)

        def submit(path, **body):
            return self.client.post(path, base_url=origin, json=body)

        code = submit("/api/auth/code", email=self.email, purpose="register")
        self.assertEqual(code.status_code, 200)
        signed = submit(
            "/api/auth/register",
            email=self.email,
            password=self.password,
            code=self.delivery.call_args.args[-1],
        )
        self.assertEqual(signed.status_code, 200)
        self.assertEqual(signed.headers["Cache-Control"], "no-store")
        for attribute in ("HttpOnly", "Secure", "SameSite=Lax"):
            self.assertIn(attribute, signed.headers["Set-Cookie"])
        project = "/api/projects"
        self.assertEqual(submit(project, name="missing context").status_code, 409)
        library_id = signed.json["data"]["user"]["libraryId"]
        self.client.environ_base["HTTP_X_PILOTDECK_LIBRARY"] = library_id
        self.client.environ_base["HTTP_ORIGIN"] = "https://other.example.test"
        self.assertEqual(submit(project, name="foreign origin").status_code, 403)
        self.client.environ_base["HTTP_ORIGIN"] = origin
        self.assertEqual(submit(project, name="allowed").status_code, 201)
        projects = self.client.get(project, base_url=origin).json["data"]
        self.assertEqual([p["name"] for p in projects], ["allowed"])


def unavailable_library(library_id):
    raise OSError("library unavailable")


class CloudMailTests(unittest.TestCase):
    @patch("smtplib.SMTP")
    @patch("smtplib.SMTP_SSL")
    def test_tls_before_authentication_and_delivery(self, encrypted, upgrade):
        settings = dict(
            PILOTDECK_SMTP_HOST="smtp.example.test",
            PILOTDECK_SMTP_FROM="no-reply@example.test",
            PILOTDECK_SMTP_USER="test",
            PILOTDECK_SMTP_PASSWORD="synthetic",
        )
        with patch.dict(os.environ, settings, clear=True):
            for mode, transport, port in [
                ("ssl", encrypted, 465),
                ("starttls", upgrade, 587),
            ]:
                os.environ["PILOTDECK_SMTP_SECURITY"] = mode
                configured_mailer(local=False).send_code(
                    "user@example.test", "reset", "012345"
                )
                self.assertEqual(transport.call_args.args, ("smtp.example.test", port))
                smtp = transport.return_value
                calls = [call[0] for call in smtp.method_calls]
                expected = ["login", "send_message"]
                if mode == "starttls":
                    expected.insert(0, "starttls")
                self.assertEqual(calls, expected)
                message = smtp.send_message.call_args.args[0]
                self.assertEqual(message["To"], "user@example.test")
                self.assertIn("012345", message.get_content())


if __name__ == "__main__":
    unittest.main()

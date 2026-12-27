"""Google and password sign-in share one Cloud library. No network or live accounts."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from server.mypm import Config, cloud_accounts, create_app
from server.mypm.google_oidc import GoogleAuthError, GoogleIdentity


class GoogleAuthTests(unittest.TestCase):
    email = "owner@example.test"
    password = "temporary-test-password"

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        config_env = patch.dict(os.environ, PM_SECRET_KEY="unit-tests-only-" * 3)
        config_env.start()
        self.addCleanup(config_env.stop)
        for key in list(os.environ):
            if key.startswith(("PILOTDECK_", "GOOGLE_")):
                del os.environ[key]
        config = Config()
        config.DEBUG = False
        config.PILOTDECK_MODE = "cloud"
        config.CLOUD_LOCAL = True
        config.WEB_ORIGIN = "http://localhost"
        config.CLOUD_DIR = str(Path(root.name) / "cloud")
        config.DB_FILE = str(Path(root.name) / "unused.db")
        self.app = create_app(config)
        self.app.testing = True
        self.client = self.app.test_client()
        self.google = Mock(spec=["authorize_url", "exchange"])
        self.google.authorize_url.side_effect = lambda *, state, nonce, verifier: (
            f"https://provider.example.test/?state={state}"
        )
        self.google.exchange.return_value = GoogleIdentity(
            "subject-a", self.email, True
        )
        self.app.extensions["google_oidc"] = self.google

    def data(self, response):
        self.assertIn(response.status_code, (200, 201), response.request.path)
        return response.json["data"]

    def post(self, route, **body):
        return self.client.post(
            "/api/auth/" + route, json=body, headers={"Origin": "http://localhost"}
        )

    def user(self):
        user = self.data(self.client.get("/api/auth/me"))["user"]
        self.client.environ_base["HTTP_X_PILOTDECK_LIBRARY"] = user["libraryId"]
        return user

    def logout(self):
        self.assertEqual(self.post("logout").status_code, 200)
        self.client.environ_base.pop("HTTP_X_PILOTDECK_LIBRARY", None)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def password_account(self, email=None):
        self.data(
            self.post("register", email=email or self.email, password=self.password)
        )
        return self.user()

    def start(self, purpose):
        if purpose == "link":
            response = self.post("google/link", currentPassword=self.password)
        else:
            response = self.post("google/start", purpose=purpose)
        location = self.data(response)["url"]
        params = self.google.authorize_url.call_args.kwargs
        self.assertEqual(parse_qs(urlsplit(location).query)["state"], [params["state"]])
        self.assertTrue(params["nonce"] and params["verifier"])
        return params["state"]

    def callback(self, state, outcome, *, client=None, canceled=False):
        params = dict(error="access_denied") if canceled else dict(code="sample-code")
        response = (client or self.client).get(
            "/api/auth/google/callback",
            query_string=dict(state=state, **params),
            headers={"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"},
        )
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.location, outcome)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")

    def other_google_session(self, owner):
        other = self.app.test_client()
        with patch.object(self, "client", other):
            self.callback(self.start("login"), "/login?google=signed-in")
            self.assertEqual(self.user(), owner)
        return other

    def test_password_owner_links_then_unlinks_without_replacing_library_or_token(self):
        original = self.password_account()
        self.assertTrue(original["hasPassword"])
        self.assertFalse(original["googleLinked"])
        project = self.data(self.client.post("/api/projects", json={"name": "Studio"}))
        token = self.data(
            self.client.post(
                "/api/access/tokens", json=dict(name="Supervisor", role="supervisor")
            )
        )
        agent = self.app.test_client()
        agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = token["token"]
        task = self.data(
            agent.post(
                "/api/tasks",
                json=dict(
                    projectId=project["id"],
                    title="Review",
                    goal="Summary",
                    executionMode="agent",
                ),
            )
        )
        self.callback(self.start("link"), "/?google=linked")
        linked = dict(original, googleLinked=True)
        self.assertEqual(self.user(), linked)
        self.logout()
        self.callback(self.start("login"), "/login?google=signed-in")
        self.assertEqual(self.user(), linked)
        self.assertEqual(
            self.data(self.client.get("/api/projects"))[0]["id"], project["id"]
        )
        self.assertEqual(self.data(self.client.get("/api/tasks"))[0]["id"], task["id"])
        other = self.other_google_session(linked)
        unlinked = self.data(self.post("google/unlink", currentPassword=self.password))
        self.assertEqual(unlinked["user"], original)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)
        self.logout()
        self.callback(self.start("login"), "/login?google=password-required")
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.data(self.post("login", username=self.email, password=self.password))
        self.assertEqual(self.user(), original)
        self.assertEqual(self.data(agent.get("/api/agent/me"))["id"], token["id"])
        self.assertEqual(self.data(agent.get("/api/tasks"))[0]["id"], task["id"])

    def test_google_registration_sets_password_and_reuses_account(self):
        config = self.data(self.client.get("/api/auth/config"))
        self.assertTrue(config["googleLogin"])
        self.callback(self.start("register"), "/login?google=signed-in")
        args = self.google.authorize_url.call_args.kwargs
        self.google.exchange.assert_called_once_with(
            "sample-code", nonce=args["nonce"], verifier=args["verifier"]
        )
        original = self.user()
        self.assertTrue(original["googleLinked"])
        self.assertFalse(original["hasPassword"])
        self.assertEqual(original["email"], self.email)
        self.assertEqual(
            self.post("google/unlink", currentPassword=self.password).status_code,
            409,
        )
        self.assertEqual(self.user(), original)
        with_password = dict(original, hasPassword=True)
        other = self.other_google_session(original)
        updated = self.data(self.post("set-password", password=self.password))
        self.assertEqual(updated["user"], with_password)
        self.assertEqual(other.get("/api/auth/me").status_code, 401)
        self.logout()
        self.data(self.post("login", username=self.email, password=self.password))
        self.assertEqual(self.user(), with_password)
        self.logout()
        self.callback(self.start("register"), "/login?google=signed-in")
        self.assertEqual(self.user(), with_password)

    def test_matching_email_never_silently_links_a_password_account(self):
        owner = self.password_account()
        self.logout()
        self.callback(self.start("register"), "/login?google=password-required")
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.data(self.post("login", username=self.email, password=self.password))
        self.assertEqual(self.user(), owner)

    def test_only_authoritative_registration_can_create_a_new_account(self):
        self.callback(self.start("login"), "/login?google=not-linked")
        self.google.exchange.return_value = GoogleIdentity(
            "subject-a", self.email, False
        )
        self.callback(self.start("register"), "/login?google=email-unverified")
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertFalse(self.password_account()["googleLinked"])

    def test_closed_registration_rechecked_on_callback_but_linked_users_can_sign_in(
        self,
    ):
        self.callback(self.start("register"), "/login?google=signed-in")
        owner = self.user()
        self.logout()
        state = self.start("register")
        existing = self.google.exchange.return_value
        self.google.exchange.return_value = GoogleIdentity(
            "subject-b", "second@example.test", True
        )
        self.app.config["CLOUD_REGISTRATION"] = "closed"
        self.callback(state, "/login?google=closed")
        self.assertEqual(self.post("google/start", purpose="register").status_code, 403)
        self.google.exchange.return_value = existing
        self.callback(self.start("login"), "/login?google=signed-in")
        self.assertEqual(self.user(), owner)

    def test_cross_site_requests_only_allowed_for_a_valid_callback(self):
        headers = {
            "Origin": "https://other.example.test",
            "Sec-Fetch-Site": "cross-site",
        }
        response = self.client.post(
            "/api/auth/google/start", json={"purpose": "register"}, headers=headers
        )
        self.assertEqual(response.status_code, 403)
        self.google.authorize_url.assert_not_called()
        self.callback("invalid", "/login?google=expired")
        state = self.start("register")
        self.callback([state, state], "/login?google=expired")
        self.google.exchange.assert_not_called()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_https_client_configuration_keeps_closed_registration_and_origin_checks(
        self,
    ):
        config = Config()
        config.PILOTDECK_MODE = "cloud"
        config.CLOUD_DIR = str(Path(self.app.config["CLOUD_DIR"]).parent / "https")
        config.CLOUD_REGISTRATION = "closed"
        config.CLOUD_LOCAL = config.DEBUG = False
        origin = config.WEB_ORIGIN = "https://cloud.example.test"
        with patch.dict(
            os.environ,
            PILOTDECK_GOOGLE_CLIENT_ID="client.apps.googleusercontent.com",
            PILOTDECK_GOOGLE_CLIENT_SECRET="test-only-client-secret",
        ):
            client = create_app(config).test_client()
        info = self.data(client.get("/api/auth/config", base_url=origin))
        self.assertTrue(info["googleLogin"])
        self.assertFalse(info["registrationOpen"])
        self.assertFalse(info["passwordReset"])
        response = client.post(
            "/api/auth/google/start",
            base_url=origin,
            json=dict(purpose="login"),
            headers={"Origin": origin},
        )
        callback = "/api/auth/google/callback"
        url = self.data(response)["url"]
        self.assertNotIn("test-only-client-secret", url)
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["redirect_uri"], [origin + callback])
        for flag in ("Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(flag, response.headers["Set-Cookie"])
        params = dict(state=query["state"][0], error="access_denied")
        self.assertEqual(client.get(callback, query_string=params).status_code, 403)
        canceled = client.get(
            callback,
            base_url=origin,
            query_string=params,
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(canceled.location, "/login?google=canceled")

    def test_link_checks_password_email_and_subject_ownership(self):
        first = self.password_account()
        wrong = self.post("google/link", currentPassword="wrong-test-password")
        self.assertEqual(wrong.status_code, 400)
        self.google.authorize_url.assert_not_called()
        second_email = "second@example.test"
        self.google.exchange.return_value = GoogleIdentity(
            "subject-a", second_email, True
        )
        self.callback(self.start("link"), "/?google=email-mismatch")
        self.assertEqual(self.user(), first)
        self.logout()
        second = self.password_account(second_email)
        self.callback(self.start("link"), "/?google=linked")
        self.logout()
        self.data(self.post("login", username=self.email, password=self.password))
        self.assertEqual(self.user(), first)
        self.google.exchange.return_value = GoogleIdentity(
            "subject-a", self.email, True
        )
        self.callback(self.start("link"), "/?google=conflict")
        self.assertEqual(self.user(), first)
        self.logout()
        # The linked subject still identifies the second account after its email changes.
        self.callback(self.start("login"), "/login?google=signed-in")
        self.assertEqual(self.user(), dict(second, googleLinked=True))

    def test_account_changes_require_the_current_library_and_password(self):
        owner = self.password_account()
        for action in ("link", "unlink"):
            route = "google/" + action
            header = "HTTP_X_PILOTDECK_LIBRARY"
            self.client.environ_base.pop(header)
            for expected in (None, "different-library"):
                if expected:
                    self.client.environ_base[header] = expected
                response = self.post(route, currentPassword=self.password)
                self.assertEqual(response.status_code, 409)
            self.client.environ_base[header] = owner["libraryId"]
            if action == "link":
                self.google.authorize_url.assert_not_called()
                self.callback(self.start("link"), "/?google=linked")
            else:
                response = self.post(route, currentPassword="wrong-test-password")
                self.assertEqual(response.status_code, 400)
                self.assertTrue(self.user()["googleLinked"])

    def test_callback_is_bound_to_browser_and_state_is_single_use(self):
        state = self.start("register")
        cookie_name = self.app.config["SESSION_COOKIE_NAME"]
        before = self.client.get_cookie(cookie_name).value
        foreign = self.app.test_client()
        self.callback(state, "/login?google=expired", client=foreign)
        self.google.exchange.assert_not_called()
        self.assertEqual(foreign.get("/api/auth/me").status_code, 401)
        self.callback(state, "/login?google=signed-in")
        self.user()
        self.logout()
        self.client.set_cookie(cookie_name, before)
        self.callback(state, "/login?google=expired")
        self.google.exchange.assert_called_once()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_logout_invalidates_pending_link(self):
        original = self.password_account()
        state = self.start("link")
        cookie = self.client.get_cookie(self.app.config["SESSION_COOKIE_NAME"])
        self.logout()
        self.client.set_cookie(cookie.key, cookie.value)
        self.callback(state, "/login?google=expired")
        self.google.exchange.assert_not_called()
        self.data(self.post("login", username=self.email, password=self.password))
        self.assertEqual(self.user(), original)

    def test_expired_flow_never_exchanges_code(self):
        state = self.start("register")
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 301
        ):
            self.callback(state, "/login?google=expired")
        self.google.exchange.assert_not_called()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_anonymous_tabs_have_separate_flows_until_a_session_is_created(self):
        first, second = self.start("register"), self.start("login")
        self.assertNotEqual(first, second)
        self.callback(first, "/login?google=signed-in")
        owner = self.user()
        self.callback(second, "/login?google=expired")
        self.google.exchange.assert_called_once()
        self.assertEqual(self.user(), owner)

    def test_password_reset_cannot_create_a_first_password(self):
        self.app.extensions["cloud_mailer"] = mailbox = Mock()
        self.callback(self.start("register"), "/login?google=signed-in")
        self.assertFalse(self.user()["hasPassword"])
        self.logout()
        self.assertEqual(
            self.post("code", purpose="reset", email=self.email).status_code, 200
        )
        code = mailbox.send_code.call_args.args[-1]
        reset = self.post(
            "reset-password", password=self.password, email=self.email, code=code
        )
        self.assertEqual(reset.status_code, 400)
        self.assertEqual(
            self.post("login", email=self.email, password=self.password).status_code,
            401,
        )
        self.callback(self.start("login"), "/login?google=signed-in")
        self.assertFalse(self.user()["hasPassword"])

    def test_canceled_or_failed_provider_response_is_not_reusable(self):
        state = self.start("register")
        self.callback(state, "/login?google=canceled", canceled=True)
        self.callback(state, "/login?google=expired")
        self.google.exchange.assert_not_called()
        self.google.exchange.side_effect = GoogleAuthError("test failure")
        state = self.start("register")
        self.callback(state, "/login?google=failed")
        self.callback(state, "/login?google=expired")
        self.google.exchange.assert_called_once()
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_initial_password_requires_recent_google_login_and_library_header(self):
        self.callback(self.start("register"), "/login?google=signed-in")
        self.assertEqual(
            self.post("set-password", password=self.password).status_code, 409
        )
        user = self.user()
        with patch.object(
            cloud_accounts, "time", return_value=cloud_accounts.time() + 301
        ):
            stale = self.post("set-password", password=self.password)
            self.assertEqual(stale.status_code, 403)
        self.assertEqual(self.user(), user)
        self.logout()
        self.callback(self.start("login"), "/login?google=signed-in")
        self.assertEqual(self.user(), user)
        changed = self.data(self.post("set-password", password=self.password))
        self.assertTrue(changed["user"]["hasPassword"])
        again = self.post("set-password", password="different-passphrase")
        self.assertEqual(again.status_code, 409)


if __name__ == "__main__":
    unittest.main()

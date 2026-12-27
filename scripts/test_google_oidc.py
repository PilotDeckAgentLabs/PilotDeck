"""Exercise the Google verifier offline with ephemeral test keys and mocked HTTP."""

import json
import os
import sys
from time import time
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from server.mypm.google_oidc import (
    GoogleAuthError,
    GoogleIdentity,
    configured_google,
)


ORIGIN = "https://app.example.test"
CONFIG = dict(
    PILOTDECK_GOOGLE_CLIENT_ID="unit-test.apps.googleusercontent.com",
    PILOTDECK_GOOGLE_CLIENT_SECRET="synthetic-secret",
)
CLIENT_ID = CONFIG["PILOTDECK_GOOGLE_CLIENT_ID"]
# RFC 7636 Appendix B
VERIFIER = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
NONCE = "test-nonce"


class GoogleConfigTests(unittest.TestCase):
    def test_disabled_by_default_without_dependencies(self):
        with patch.dict(os.environ, clear=True), patch.dict(sys.modules, requests=None):
            self.assertIsNone(configured_google(local=False, origin=""))
            os.environ.update(CONFIG)
            with self.assertRaises(GoogleAuthError):
                configured_google(local=False, origin=ORIGIN)

    def test_partial_credentials_or_invalid_origins_fail_startup(self):
        for key, value in CONFIG.items():
            with patch.dict(os.environ, {key: value}, clear=True):
                with self.assertRaises(GoogleAuthError):
                    configured_google(local=False, origin=ORIGIN)
        with patch.dict(os.environ, CONFIG):
            for origin in (
                "",
                "http://app.example.test",
                ORIGIN + "/path",
                ORIGIN + "#fragment",
                ORIGIN + "?query",
                ORIGIN + ":99999",
                "https://user@app.example.test",
                "https://app.example.test\\other",
            ):
                with self.subTest(origin=origin), self.assertRaises(GoogleAuthError):
                    configured_google(local=False, origin=origin)
            with self.assertRaises(GoogleAuthError):
                configured_google(local=True, origin="http://external.example.test")
            with self.assertRaises(GoogleAuthError):
                configured_google(local=True, origin="http://[::1]extra")


class GoogleOidcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from google.auth.crypt import RSASigner

        private = generate_private_key(public_exponent=65537, key_size=2048)
        cls.signer = RSASigner(private, key_id="test")
        cls.certificate = (
            private.public_key()
            .public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )
        cls.unrelated_certificate = (
            generate_private_key(public_exponent=65537, key_size=2048)
            .public_key()
            .public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )

    def setUp(self):
        with patch.dict(os.environ, CONFIG):
            self.client = configured_google(local=False, origin=ORIGIN)
        http = patch("requests.Session.request")
        self.http = http.start()
        self.addCleanup(http.stop)

    def exchange(self):
        return self.client.exchange("single-use-code", nonce=NONCE, verifier=VERIFIER)

    def serve_token(self, **changes):
        from google.auth import jwt

        now = int(time())
        claims = dict(
            sub="user-123",
            email="Owner@Gmail.com",
            email_verified=True,
            iss="https://accounts.google.com",
            aud=CLIENT_ID,
            azp=CLIENT_ID,
            iat=now - 5,
            exp=now + 300,
            nonce=NONCE,
        )
        claims.update(changes)
        token = jwt.encode(self.signer, claims).decode()
        response = Mock(status_code=200)
        response.json.return_value = {"id_token": token}
        certs = Mock(
            status_code=200, content=json.dumps({"test": self.certificate}).encode()
        )
        self.http.side_effect = [response, certs]

    def test_authorization_scope_and_pkce(self):
        url = self.client.authorize_url(
            state="state&value", nonce=NONCE, verifier=VERIFIER
        )
        self.assertEqual(
            url.split("?")[0], "https://accounts.google.com/o/oauth2/v2/auth"
        )
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["scope"], ["openid email"])
        self.assertEqual(query["prompt"], ["select_account"])
        self.assertEqual(query["client_id"], [CLIENT_ID])
        self.assertEqual(query["state"], ["state&value"])
        self.assertEqual(query["nonce"], [NONCE])
        self.assertEqual(query["redirect_uri"], [ORIGIN + "/api/auth/google/callback"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(
            query["code_challenge"], ["E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"]
        )
        self.assertNotIn(VERIFIER, url)
        self.assertNotIn(
            CONFIG["PILOTDECK_GOOGLE_CLIENT_SECRET"], repr(self.client) + url
        )
        with patch.dict(os.environ, CONFIG):
            local = configured_google(local=True, origin="http://127.0.0.1:8080")
        self.assertEqual(
            local.redirect_uri, "http://127.0.0.1:8080/api/auth/google/callback"
        )
        with self.assertRaises(GoogleAuthError):
            local.authorize_url(state="ok", nonce=NONCE, verifier="invalid")

    def test_verifier_and_redirect_sent_only_to_token_endpoint(self):
        self.serve_token()
        self.assertEqual(
            self.exchange(), GoogleIdentity("user-123", "owner@gmail.com", True)
        )
        post, certificates = self.http.call_args_list
        self.assertEqual(post.args, ("POST", "https://oauth2.googleapis.com/token"))
        self.assertEqual(
            post.kwargs["data"],
            dict(
                grant_type="authorization_code",
                code="single-use-code",
                code_verifier=VERIFIER,
                client_id=CLIENT_ID,
                client_secret=CONFIG["PILOTDECK_GOOGLE_CLIENT_SECRET"],
                redirect_uri=ORIGIN + "/api/auth/google/callback",
            ),
        )
        self.assertEqual(certificates.args[0], "GET")
        self.assertIsNone(certificates.kwargs["data"])
        for call in (post, certificates):
            self.assertFalse(call.kwargs["allow_redirects"])
            self.assertTrue(call.kwargs["timeout"])

    def test_google_authority_requires_gmail_or_workspace(self):
        for domain, hosted, authoritative in [
            ("example.test", "example.test", True),
            ("example.test", None, False),
            ("notgmail.com", "", False),
            ("gmail.com.example.test", None, False),
        ]:
            with self.subTest(domain=domain, hosted=hosted):
                self.serve_token(email="user@" + domain, hd=hosted)
                self.assertIs(self.exchange().authoritative, authoritative)

    def test_reject_invalid_claims_or_untrusted_signer(self):
        for claim in [
            dict(iss="https://other.example.test"),
            dict(aud="other"),
            dict(azp="other"),
            dict(nonce="other"),
            dict(iat=int(time()) + 300),
            dict(exp=int(time()) - 60),
            dict(sub=""),
            dict(sub="  "),
            dict(sub=123),
            dict(email="not-an-email"),
            dict(email_verified=False),
            dict(email_verified="true"),
        ]:
            with self.subTest(claim=claim), self.assertRaises(GoogleAuthError):
                self.serve_token(**claim)
                self.exchange()
        with (
            patch.object(self, "certificate", self.unrelated_certificate),
            self.assertRaises(GoogleAuthError),
        ):
            self.serve_token()
            self.exchange()

    def test_provider_errors_and_redirects_are_never_exposed(self):
        for fault in (Mock(status_code=302), TimeoutError("private-error")):
            self.http.reset_mock()
            self.http.side_effect = [fault]
            with self.assertRaises(GoogleAuthError) as raised:
                self.exchange()
            self.assertNotIn("private-error", str(raised.exception))
            self.assertTrue(raised.exception.__suppress_context__)
            self.http.assert_called_once()


if __name__ == "__main__":
    unittest.main()

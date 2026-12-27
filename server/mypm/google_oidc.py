"""Google's authorization code flow. State and account linking belong to the caller."""

from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from functools import partial
from hashlib import sha256
import hmac
import os
import re
from urllib.parse import urlencode, urlsplit


_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
_TIMEOUT = (3, 7)
_DOMAIN_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


class GoogleAuthError(RuntimeError):
    """Safe to handle without exposing provider responses or credentials."""


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    authoritative: bool


def _valid_domain(domain: str) -> bool:
    return len(domain) <= 253 and all(
        _DOMAIN_LABEL.fullmatch(label) for label in domain.split(".")
    )


def _callback_url(origin: str, local: bool) -> str:
    try:
        parts = urlsplit(origin)
        host = parts.hostname or ""
        authority = "[::1]" if host == "::1" else host
        if parts.port:
            authority += f":{parts.port}"
        if local:
            valid = parts.scheme in ("http", "https") and host in {
                "localhost",
                "127.0.0.1",
                "::1",
            }
        else:
            valid = parts.scheme == "https" and _valid_domain(host)
        # Reject userinfo, paths, fragments, malformed ports and ambiguous hosts.
        valid = valid and origin == f"{parts.scheme}://{authority}"
    except ValueError:
        valid = False
    if not valid:
        raise GoogleAuthError("Google sign-in requires a valid PM_WEB_ORIGIN")
    return origin + "/api/auth/google/callback"


def _dependencies():
    # Keep the self-hosted install and Cloud without Google independent of this extra.
    try:
        import requests
        from google.auth.transport.requests import Request
        from google.oauth2.id_token import verify_oauth2_token
    except ImportError:
        raise GoogleAuthError(
            "Install server/requirements-cloud.txt to enable Google sign-in"
        ) from None
    return requests, Request, verify_oauth2_token


def _verify_flow(nonce: str, verifier: str) -> None:
    if (
        not isinstance(nonce, str)
        or not nonce.isascii()
        or not nonce.strip()
        or not isinstance(verifier, str)
        or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier)
    ):
        raise GoogleAuthError("Invalid Google sign-in flow")


def _identity(claims, client_id: str, nonce: str) -> GoogleIdentity:
    # google-auth verifies signature, issuer, audience and iat/exp. Check the
    # presenter and bind the verified claims to this one authorization request.
    if claims.get("azp", client_id) != client_id or not hmac.compare_digest(
        claims["nonce"], nonce
    ):
        raise GoogleAuthError("Invalid Google sign-in claims")
    subject = claims["sub"]
    email = claims["email"]
    if (
        claims.get("email_verified") is not True
        or not isinstance(subject, str)
        or not re.fullmatch(r"[!-~]{1,255}", subject)
        or not isinstance(email, str)
        or not email.isascii()
        or len(email) > 254
    ):
        raise GoogleAuthError("Invalid Google identity")
    email = email.lower()
    mailbox, _, domain = email.partition("@")
    if (
        len(mailbox) > 64
        or not re.fullmatch(r"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*", mailbox)
        or "." not in domain
        or not _valid_domain(domain)
    ):
        raise GoogleAuthError("Invalid Google email")
    hosted = claims.get("hd")
    # A verified third-party address without a signed hosted-domain claim
    # may have changed hands since the Google account was originally created.
    authoritative = domain == "gmail.com" or (
        isinstance(hosted, str) and _valid_domain(hosted)
    )
    return GoogleIdentity(subject, email, authoritative)


@dataclass(frozen=True)
class GoogleClient:
    client_id: str
    client_secret: str = field(repr=False)
    redirect_uri: str

    def authorize_url(self, *, state: str, nonce: str, verifier: str) -> str:
        _verify_flow(nonce, verifier)
        if not isinstance(state, str) or not state.isascii() or not state.strip():
            raise GoogleAuthError("Missing Google sign-in state")
        challenge = urlsafe_b64encode(sha256(verifier.encode("ascii")).digest())
        params = urlencode(
            dict(
                client_id=self.client_id,
                redirect_uri=self.redirect_uri,
                response_type="code",
                scope="openid email",
                prompt="select_account",
                state=state,
                nonce=nonce,
                code_challenge=challenge.rstrip(b"=").decode("ascii"),
                code_challenge_method="S256",
            )
        )
        return f"{_AUTHORIZATION_ENDPOINT}?{params}"

    def exchange(self, code: str, *, nonce: str, verifier: str) -> GoogleIdentity:
        _verify_flow(nonce, verifier)
        if not isinstance(code, str) or not code.strip():
            raise GoogleAuthError("Missing Google authorization code")
        requests, Request, verify = _dependencies()
        try:
            with requests.Session() as session:
                response = session.post(
                    _TOKEN_ENDPOINT,
                    data=dict(
                        grant_type="authorization_code",
                        client_id=self.client_id,
                        client_secret=self.client_secret,
                        redirect_uri=self.redirect_uri,
                        code=code,
                        code_verifier=verifier,
                    ),
                    timeout=_TIMEOUT,
                    allow_redirects=False,
                )
                if response.status_code != 200:
                    raise GoogleAuthError("Google token exchange failed")
                token = response.json()["id_token"]
                if not isinstance(token, str) or not token:
                    raise GoogleAuthError("Missing Google ID token")
                certificates = partial(
                    Request(session=session), timeout=_TIMEOUT, allow_redirects=False
                )
                claims = verify(token, certificates, audience=self.client_id)
                return _identity(claims, self.client_id, nonce)
        except Exception:
            # Provider errors can contain the response body, claims or token.
            raise GoogleAuthError("Google sign-in failed") from None


def configured_google(*, local: bool, origin: str) -> GoogleClient | None:
    client_id = os.getenv("PILOTDECK_GOOGLE_CLIENT_ID", "").strip()
    secret = os.getenv("PILOTDECK_GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id and not secret:
        return None
    if not client_id or not secret:
        raise GoogleAuthError(
            "Set both PILOTDECK_GOOGLE_CLIENT_ID and PILOTDECK_GOOGLE_CLIENT_SECRET"
        )
    redirect_uri = _callback_url(origin, local)
    _dependencies()
    return GoogleClient(client_id, secret, redirect_uri)

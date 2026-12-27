"""Cloud email and Google sign-in, with explicit linking to an existing account."""

import re
from flask import Blueprint, current_app, g, jsonify, redirect, request

from .. import cloud_accounts as accounts
from ..cloud_mail import configured_mailer
from ..google_oidc import GoogleAuthError


bp = Blueprint("cloud_auth", __name__)


@bp.record_once
def configure(state):
    app = state.app
    app.extensions["cloud_mailer"] = configured_mailer(
        app.config["CLOUD_LOCAL"],
        registration_closed=app.config["CLOUD_REGISTRATION"] == "closed",
    )


@bp.errorhandler(accounts.AccountError)
def account_error(error):
    return jsonify(success=False, error=str(error)), error.status


@bp.get("/config")
def config():
    enabled = current_app.extensions["cloud_mailer"] is not None
    data = dict(mode="cloud", emailVerification=enabled, passwordReset=enabled)
    if current_app.config["CLOUD_REGISTRATION"] == "closed":
        data["registrationOpen"] = False
    if current_app.extensions["google_oidc"]:
        data["googleLogin"] = True
    return jsonify(success=True, data=data)


def _require_registration():
    if current_app.config["CLOUD_REGISTRATION"] != "open":
        raise accounts.AccountError("暂未开放注册", 403)


def _body() -> dict:
    if request.content_length and request.content_length > 8192:
        raise accounts.AccountError("请求过大", 413)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise accounts.AccountError("请提交 JSON 对象")
    return body


def _email(value: object) -> str:
    if not isinstance(value, str) or not value.isascii() or len(value) > 254:
        raise accounts.AccountError("请填写有效邮箱")
    address = value.strip().lower()
    local, _, domain = address.partition("@")
    labels = domain.split(".")
    if (
        len(local) > 64
        or not re.fullmatch(r"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*", local)
        or len(labels) < 2
        or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in labels
        )
    ):
        raise accounts.AccountError("请填写有效邮箱")
    return address


def _password(body: dict, field: str = "password") -> str:
    text = body.get(field)
    if (
        not isinstance(text, str)
        or not 12 <= len(text) <= 128
        or not text.strip()
        or re.search(r"[\ud800-\udfff]", text)
    ):
        raise accounts.AccountError("密码须为 12 至 128 个字符，不能全为空格")
    return text


def _code(body: dict) -> str:
    code = body.get("code", "")
    if current_app.extensions["cloud_mailer"] is not None and (
        not isinstance(code, str) or not re.fullmatch("[0-9]{6}", code)
    ):
        raise accounts.AccountError("请输入 6 位验证码")
    return code


def _credentials() -> tuple[dict, str]:
    body = _body()
    email = _email(body.get("email", body.get("username")))
    accounts.limit("auth-ip", request.remote_addr or "", 120, 600)
    accounts.limit("auth-email", email, 20, 600)
    return body, email


def _signed_in(user: dict):
    return jsonify(success=True, data=dict(user=user))


@bp.post("/register")
def register():
    _require_registration()
    body, email = _credentials()
    return _signed_in(accounts.register(email, _password(body), _code(body)))


@bp.post("/code")
def send_code():
    body = _body()
    purpose = body.get("purpose")
    if purpose not in ("register", "reset"):
        raise accounts.AccountError("验证码用途无效")
    if purpose == "register":
        _require_registration()
    email = _email(body.get("email"))
    accounts.limit("mail-ip", request.remote_addr or "", 30, 3600)
    accounts.send_code(email, purpose)
    return jsonify(success=True)


@bp.post("/login")
def login():
    body, email = _credentials()
    return _signed_in(accounts.login(email, _password(body)))


@bp.get("/me")
def me():
    user = accounts.session_user()
    if not user:
        raise accounts.AccountError("未登录", 401)
    return _signed_in(user)


@bp.post("/logout")
def logout():
    accounts.logout()
    return jsonify(success=True)


@bp.post("/change-password")
def change_password():
    body = _body()
    user = g.cloud_user
    accounts.limit("password-change", user["id"], 10, 600)
    return _signed_in(
        accounts.change_password(
            user, _password(body, "currentPassword"), _password(body)
        )
    )


@bp.post("/reset-password")
def reset_password():
    body, email = _credentials()
    accounts.reset_password(email, _password(body), _code(body))
    return jsonify(success=True)


def _google_redirect(purpose: str, **credentials):
    google = current_app.extensions["google_oidc"]
    if not google:
        raise accounts.AccountError("当前环境未启用 Google 登录", 403)
    accounts.limit("google-ip", request.remote_addr or "", 60, 600)
    params = accounts.begin_google(purpose, **credentials)
    return jsonify(success=True, data=dict(url=google.authorize_url(**params)))


@bp.post("/google/start")
def google_start():
    purpose = _body().get("purpose")
    if purpose not in ("login", "register"):
        raise accounts.AccountError("请选择登录或注册")
    if purpose == "register":
        _require_registration()
    return _google_redirect(purpose)


@bp.post("/google/link")
def google_link():
    accounts.limit("password-change", g.cloud_user["id"], 10, 600)
    return _google_redirect(
        "link", user=g.cloud_user, password=_password(_body(), "currentPassword")
    )


@bp.get("/google/callback")
def google_callback():
    if request.method != "GET":
        return "", 405
    google = current_app.extensions["google_oidc"]
    states = request.args.getlist("state")
    if not google or len(states) != 1:
        return redirect("/login?google=expired", 303)
    flow = accounts.consume_google_flow(states[0])
    if not flow:
        return redirect("/login?google=expired", 303)
    target = "/" if flow["purpose"] == "link" else "/login"
    codes = request.args.getlist("code")
    result = "failed"
    if (
        flow["purpose"] == "register"
        and current_app.config["CLOUD_REGISTRATION"] != "open"
    ):
        result = "closed"
    elif request.args.get("error") == "access_denied":
        result = "canceled"
    elif "error" not in request.args and len(codes) == 1 and codes[0]:
        try:
            identity = google.exchange(
                codes[0], nonce=flow["nonce"], verifier=flow["verifier"]
            )
            result = accounts.complete_google(
                flow, identity.subject, _email(identity.email), identity.authoritative
            )
        except (GoogleAuthError, accounts.AccountError):
            result = "failed"
    # Only fixed local routes and result codes. Never forward OAuth arguments.
    return redirect(f"{target}?google={result}", 303)


@bp.post("/google/unlink")
def google_unlink():
    accounts.limit("password-change", g.cloud_user["id"], 10, 600)
    return _signed_in(
        accounts.unlink_google(g.cloud_user, _password(_body(), "currentPassword"))
    )


@bp.post("/set-password")
def set_password():
    accounts.limit("password-change", g.cloud_user["id"], 10, 600)
    return _signed_in(accounts.set_password(g.cloud_user, _password(_body())))

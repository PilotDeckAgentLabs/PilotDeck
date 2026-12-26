"""Email accounts for the Cloud deployment only."""

import re
from flask import Blueprint, current_app, g, jsonify, request

from .. import cloud_accounts as accounts
from ..cloud_mail import configured_mailer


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

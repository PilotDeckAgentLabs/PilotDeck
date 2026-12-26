"""SMTP delivery for Cloud's short-lived, purpose-bound email codes."""

from dataclasses import dataclass, field
from email.message import EmailMessage
import os
import smtplib
import ssl


@dataclass(frozen=True)
class Mailer:
    host: str
    port: int
    sender: str
    security: str
    user: str = field(repr=False)
    password: str = field(repr=False)

    def send_code(self, email: str, purpose: str, code: str) -> None:
        action = "注册账号" if purpose == "register" else "重置密码"
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = email
        message["Subject"] = f"PilotDeck Cloud · {action}"
        message.set_content(
            f"你正在申请{action}。验证码为 {code}，10 分钟内有效。"
            "请勿转发或提供给他人。如非本人操作，请忽略此邮件。"
        )
        context = ssl.create_default_context()
        smtp: smtplib.SMTP
        if self.security == "ssl":
            smtp = smtplib.SMTP_SSL(self.host, self.port, timeout=10, context=context)
        else:
            smtp = smtplib.SMTP(self.host, self.port, timeout=10)
        with smtp:
            if self.security == "starttls":
                smtp.starttls(context=context)
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(message)


def configured_mailer(
    local: bool, *, registration_closed: bool = False
) -> Mailer | None:
    if registration_closed and not any(
        key.startswith("PILOTDECK_SMTP_") and value for key, value in os.environ.items()
    ):
        return None
    host = os.getenv("PILOTDECK_SMTP_HOST", "").strip()
    sender = os.getenv("PILOTDECK_SMTP_FROM", "").strip()
    user = os.getenv("PILOTDECK_SMTP_USER", "").strip()
    password = os.getenv("PILOTDECK_SMTP_PASSWORD", "")
    security = (os.getenv("PILOTDECK_SMTP_SECURITY") or "ssl").lower()
    if local and not any((host, sender, user, password)):
        return None
    if not host or "@" not in sender or "\r" in sender or "\n" in sender:
        raise RuntimeError("Cloud requires PILOTDECK_SMTP_HOST and PILOTDECK_SMTP_FROM")
    if bool(user) != bool(password):
        raise RuntimeError(
            "Set PILOTDECK_SMTP_USER and PILOTDECK_SMTP_PASSWORD together"
        )
    if security not in ("ssl", "starttls"):
        raise RuntimeError("PILOTDECK_SMTP_SECURITY must be ssl or starttls")
    try:
        port = int(
            os.getenv("PILOTDECK_SMTP_PORT") or (465 if security == "ssl" else 587)
        )
    except ValueError:
        raise RuntimeError("Invalid PILOTDECK_SMTP_PORT") from None
    if not 1 <= port <= 65535:
        raise RuntimeError("Invalid PILOTDECK_SMTP_PORT")
    return Mailer(host, port, sender, security, user, password)

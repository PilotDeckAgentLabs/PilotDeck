"""Owner-issued Agent identities and request history. Never persist a raw secret."""

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import uuid4

from .sqlite_db import connect


@dataclass(frozen=True)
class AgentIdentity:
    id: str
    name: str
    role: Literal["supervisor", "worker"]
    project_id: str | None = None
    expires_at: str | None = None


TOKEN_PREFIX = "pd_"
SUMMARY = """id, name, role, project_id AS projectId, created_at AS createdAt,
    expires_at AS expiresAt, revoked_at AS revokedAt, last_used_at AS lastUsedAt"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def expiration(value: object) -> str | None:
    if value is None:
        return None
    try:
        if not isinstance(value, str):
            raise ValueError
        timestamp = datetime.fromisoformat(
            value[:-1] + "+00:00" if value.endswith("Z") else value
        )
        if timestamp.tzinfo is None:
            raise ValueError
        result = timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (OverflowError, ValueError):
        raise ValueError("有效期需要带时区的 ISO 8601 时间") from None
    if result <= now():
        raise ValueError("有效期必须晚于当前时间")
    return result


def issue(path: str, body: dict, *, library_id: str | None = None) -> dict:
    name = body.get("name")
    role = body.get("role")
    project = body.get("projectId")
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 80
        or not name.strip().isprintable()
    ):
        raise ValueError("名称需要 1–80 个可显示字符")
    if role not in ("supervisor", "worker"):
        raise ValueError("请选择主管或执行方")
    if project is not None and (not isinstance(project, str) or not project.strip()):
        raise ValueError("项目 ID 无效")
    expires = expiration(body.get("expiresAt"))
    # The routing prefix is public. The digest covers both the prefix and secret.
    prefix = f"{TOKEN_PREFIX}{library_id}." if library_id else TOKEN_PREFIX
    secret = prefix + token_urlsafe(32)
    digest = sha256(secret.encode()).hexdigest()
    token_id = uuid4().hex
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if (
            project
            and not db.execute(
                "SELECT 1 FROM projects WHERE id=?", (project,)
            ).fetchone()
        ):
            raise ValueError("项目不存在")
        db.execute(
            """INSERT INTO agent_tokens(id,name,digest,role,project_id,created_at,expires_at)
                      VALUES(?,?,?,?,?,?,?)""",
            (token_id, name.strip(), digest, role, project, now(), expires),
        )
        return dict(
            db.execute(
                f"SELECT {SUMMARY} FROM agent_tokens WHERE id=?", (token_id,)
            ).fetchone(),
            token=secret,
        )


def list_tokens(path: str) -> list[dict]:
    with closing(connect(path)) as db:
        return [
            dict(r)
            for r in db.execute(
                f"SELECT {SUMMARY} FROM agent_tokens ORDER BY created_at DESC"
            )
        ]


def revoke(path: str, token_id: str) -> dict | None:
    with closing(connect(path)) as db, db:
        db.execute(
            "UPDATE agent_tokens SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
            (now(), token_id),
        )
        row = db.execute(
            f"SELECT {SUMMARY} FROM agent_tokens WHERE id=?", (token_id,)
        ).fetchone()
        return dict(row) if row else None


def identify(path: str, secret: str) -> AgentIdentity | None:
    digest = sha256(secret.encode()).hexdigest()
    with closing(connect(path)) as db:
        row = db.execute(
            """SELECT id,name,role,project_id,expires_at FROM agent_tokens
            WHERE digest=? AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at>?)""",
            (digest, now()),
        ).fetchone()
        return AgentIdentity(*row) if row else None


def record(
    path: str, token_id: str, method: str, route: str, status: int, action: str
) -> None:
    with closing(connect(path)) as db, db:
        at = now()
        db.execute("UPDATE agent_tokens SET last_used_at=? WHERE id=?", (at, token_id))
        db.execute(
            """INSERT INTO agent_token_audit(token_id,at,method,path,status,action)
                      VALUES(?,?,?,?,?,?)""",
            (token_id, at, method, route, status, action),
        )


def history(path: str, token_id: str) -> list[dict] | None:
    with closing(connect(path)) as db:
        if not db.execute(
            "SELECT 1 FROM agent_tokens WHERE id=?", (token_id,)
        ).fetchone():
            return None
        return [
            dict(r)
            for r in db.execute(
                """SELECT at,method,path,status,action
            FROM agent_token_audit WHERE token_id=? ORDER BY id DESC LIMIT 100""",
                (token_id,),
            )
        ]

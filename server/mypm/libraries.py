"""Bind all project and task operations to one verified library per request."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

from flask import Flask, current_app, g, jsonify, request, session

from .domain.auth import supplied_token
from .services import AgentService, ProjectService
from .storage import (
    AgentCapabilitiesStore,
    AgentEventsStore,
    AgentProfilesStore,
    AgentRunsStore,
    Database,
    ProjectsStore,
    TokenUsageStore,
    agent_tokens,
)
from .storage.sqlite_db import connect, migrate


class ProjectLibrary:
    """Stores keep paths, not live connections. Tasks share the same path."""

    def __init__(self, db: Database):
        self.path = db.path
        self.project_store = ProjectsStore(db)
        self.events = AgentEventsStore(db)
        self.usage = TokenUsageStore(db)
        self.directories = {
            "agent_profiles_store": AgentProfilesStore(db),
            "agent_capabilities_store": AgentCapabilitiesStore(db),
        }
        self.projects = ProjectService(self.project_store)
        self.agents = AgentService(AgentRunsStore(db))


def library() -> ProjectLibrary:
    return g.library


def database() -> str:
    return library().path


def _library_path(root: Path, library_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{32}", library_id):
        raise ValueError("Invalid library ID")
    path = root / "libraries" / f"{library_id}.db"
    if path.resolve() != path:
        raise ValueError("Unexpected link in library directory")
    return path


def configure_libraries(app: Flask) -> None:
    if app.config["PILOTDECK_MODE"] == "self_hosted":
        local = ProjectLibrary(Database(app.config["DB_FILE"]))

        @app.before_request
        def bind_local_library():
            g.library = local

        return

    from . import cloud_accounts

    if not app.config["CLOUD_DIR"]:
        raise RuntimeError("Missing PILOTDECK_CLOUD_DIR")
    root = Path(app.config["CLOUD_DIR"]).resolve()
    if any(
        root.is_relative_to(Path(app.config[name]).resolve())
        for name in ("STATIC_FOLDER", "FRONTEND_DIST_DIR")
    ):
        raise RuntimeError("Cloud data cannot be inside public assets")
    if (root / "accounts.db").is_symlink() or (root / "libraries").is_symlink():
        raise RuntimeError("Unexpected link in Cloud data directory")
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    (root / "libraries").mkdir(mode=0o700, exist_ok=True)
    if not (root / "accounts.db").is_file() and any((root / "libraries").glob("*.db")):
        raise RuntimeError("Missing Cloud account database for existing libraries")
    app.config["CLOUD_DIR"] = str(root)
    cloud_accounts.initialize(root, local=app.config["CLOUD_LOCAL"])

    def provision(library_id: str) -> None:
        path = _library_path(root, library_id)
        path.touch(mode=0o600, exist_ok=False)
        with closing(connect(str(path))) as db, db:
            migrate(db, local_users=False)
            db.execute(
                "INSERT INTO meta(key, value) VALUES ('library_id', ?)", (library_id,)
            )

    app.extensions["provision_library"] = provision
    app.before_request(bind_cloud_library)


def _agent_library_id(token: str) -> str | None:
    from . import cloud_accounts

    match = re.fullmatch(r"pd_([a-f0-9]{32})\.[a-zA-Z0-9_-]{43}", token)
    if match:
        return match[1] if cloud_accounts.library_exists(match[1]) else None
    if not re.fullmatch(r"pd_[a-zA-Z0-9_-]{43}", token):
        return None

    # Only an offline import can route a self-hosted token. The library still
    # verifies the original secret, expiration and revocation on every request.
    with cloud_accounts._database() as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='imported_agent_tokens'"
        ).fetchone():
            return None
        row = db.execute(
            """SELECT l.id FROM imported_agent_tokens t
               JOIN libraries l ON l.id=t.library_id WHERE t.digest=?""",
            (sha256(token.encode()).hexdigest(),),
        ).fetchone()
        return row["id"] if row else None


def bind_cloud_library():
    from . import cloud_accounts

    if not request.blueprint or request.blueprint == "meta":
        return None
    if request.blueprint == "cloud_auth" and request.endpoint not in {
        "cloud_auth.logout",
        "cloud_auth.change_password",
        "cloud_auth.google_link",
        "cloud_auth.google_unlink",
        "cloud_auth.set_password",
    }:
        return None

    token = supplied_token()
    if token:
        if session.get("user_id") or request.blueprint == "cloud_auth":
            return jsonify(success=False, error="请提供有效的 Agent Token"), 401
        library_id = _agent_library_id(token)
        if not library_id:
            return jsonify(success=False, error="请提供有效的 Agent Token"), 401
    else:
        user = cloud_accounts.session_user()
        if not user:
            return jsonify(success=False, error="请重新登录"), 401
        g.cloud_user = user
        library_id = user["libraryId"]

    expected = request.headers.get("X-PilotDeck-Library")
    browser_write = (
        not token
        and request.method not in {"GET", "HEAD", "OPTIONS"}
        and ("Origin" in request.headers or "Sec-Fetch-Site" in request.headers)
    )
    if (expected is not None or browser_write) and expected != library_id:
        return jsonify(
            success=False, code="ACCOUNT_CHANGED", error="账号已切换，请刷新页面"
        ), 409
    if request.blueprint == "cloud_auth":
        return None

    try:
        path = _library_path(Path(current_app.config["CLOUD_DIR"]), library_id)
        if not path.is_file():
            raise ValueError("Library not found")
        uri = path.as_uri() + "?mode=rw"
        if token:
            identity = agent_tokens.identify(uri, token)
            if not identity:
                return jsonify(success=False, error="请提供有效的 Agent Token"), 401
            g.agent = identity
        g.library = ProjectLibrary(Database(uri, library_id=library_id))
        g.library_id = library_id
        if token:
            g.audit_token_id = g.agent.id
    except (ValueError, OSError, sqlite3.Error, RuntimeError):
        current_app.logger.exception("Cannot open Cloud library")
        return jsonify(success=False, error="数据暂不可用，请稍后重试"), 503
    return None

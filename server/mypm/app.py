# -*- coding: utf-8 -*-
"""Application factory."""

import os
from urllib.parse import urlsplit

from flask import Flask, send_from_directory, request, jsonify
from flask.sessions import SecureCookieSessionInterface
from flask_cors import CORS

from .config import Config
from .libraries import configure_libraries
from .services import DeployService
from .domain.auth import generate_secret_key


def create_app(config: Config | None = None) -> Flask:
    """Create and configure Flask application.

    Args:
        config: Configuration object (defaults to Config())

    Returns:
        Configured Flask app
    """
    if config is None:
        config = Config()

    # Create Flask app
    app = Flask(
        __name__,
        static_folder=config.STATIC_FOLDER,
        static_url_path=config.STATIC_URL_PATH,
    )

    app.config.from_object(config)
    if config.PILOTDECK_MODE not in ("self_hosted", "cloud"):
        raise RuntimeError("PILOTDECK_MODE must be self_hosted or cloud")
    cloud = config.PILOTDECK_MODE == "cloud"
    if cloud and config.CLOUD_REGISTRATION not in ("open", "closed"):
        raise RuntimeError("PILOTDECK_CLOUD_REGISTRATION must be open or closed")
    secure = cloud and not config.CLOUD_LOCAL
    secret = os.getenv("PM_SECRET_KEY", "")
    if secure:
        origin = urlsplit(config.WEB_ORIGIN)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username is not None
            or origin.path
            or origin.query
            or origin.fragment
        ):
            raise RuntimeError("Cloud requires an HTTPS PM_WEB_ORIGIN")
        if len(secret.strip()) < 32:
            raise RuntimeError(
                "Cloud requires a stable random PM_SECRET_KEY (32+ characters)"
            )
    if cloud and config.DEBUG:
        raise RuntimeError("Do not enable debug mode in Cloud")
    app.config.update(
        SECRET_KEY=secret or generate_secret_key(),
        SESSION_COOKIE_NAME="pilotdeck_cloud" if cloud else "pilotdeck_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure,
        PERMANENT_SESSION_LIFETIME=86400,
    )
    if not cloud:
        CORS(app, supports_credentials=True)
        app.extensions["deploy_service"] = DeployService(
            root_dir=config.ROOT_DIR,
            state_file=config.DEPLOY_STATE_FILE,
            log_file=config.DEPLOY_LOG_FILE,
            unit_prefix=config.DEPLOY_UNIT_PREFIX,
        )
    else:
        # Keep Cloud cookies invalid in a self-hosted app even if a key is reused.
        cloud_sessions = SecureCookieSessionInterface()
        cloud_sessions.salt = "pilotdeck-cloud-session"
        app.session_interface = cloud_sessions
        # No accidental fallback to the operator's self-hosted database.
        for key in ("DB_FILE", "ADMIN_TOKEN", "AGENT_TOKEN"):
            app.config.pop(key, None)
        app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

        @app.after_request
        def cloud_response(response):
            if request.path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
                if response.status_code == 500:
                    response.set_data(
                        app.json.dumps({"success": False, "error": "服务暂不可用"})
                    )
                    response.mimetype = "application/json"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = (
                "no-referrer"
                if request.endpoint == "cloud_auth.google_callback"
                else "same-origin"
            )
            response.headers["X-Frame-Options"] = "DENY"
            return response

    # Maintenance flags (used for DB restore).
    app.extensions.setdefault("maintenance", {})
    app.extensions["maintenance"].setdefault("restoring_db", False)

    @app.before_request
    def _block_during_restore():
        # Keep admin endpoints available to complete restore request.
        maint = app.extensions.get("maintenance") or {}
        if not maint.get("restoring_db"):
            return None

        path = str(request.path or "")
        if path.startswith("/api/admin"):
            return None
        if path.startswith("/api/health") or path.startswith("/api/meta"):
            return None

        return jsonify(
            {
                "success": False,
                "error": "Service is restoring database. Please retry shortly.",
            }
        ), 503

    @app.before_request
    def check_browser_origin():
        if secure and request.path not in {"/api/health", "/api/meta"}:
            if request.host_url.rstrip("/") != config.WEB_ORIGIN:
                return jsonify(success=False, error="请使用配置的 HTTPS 地址"), 403
        if cloud and config.CLOUD_LOCAL:
            if (
                request.remote_addr not in {"127.0.0.1", "::1"}
                or urlsplit(request.host_url).hostname
                not in {"localhost", "127.0.0.1", "::1"}
                or request.headers.get("X-Forwarded-For")
            ):
                return jsonify(success=False, error="本地测试模式仅允许回环访问"), 403
        if not request.blueprint or request.blueprint in {"meta", "admin_ops"}:
            return None
        origin = request.headers.get("Origin")
        if cloud:
            # The provider redirects across sites. Only this GET authenticates the
            # request with a single-use state tied to the initiating browser instead.
            if (
                request.endpoint == "cloud_auth.google_callback"
                and request.method == "GET"
            ):
                return None
            allowed = config.WEB_ORIGIN if secure else request.host_url.rstrip("/")
            if (origin and origin != allowed) or request.headers.get(
                "Sec-Fetch-Site"
            ) in {"cross-site", "same-site"}:
                return jsonify(success=False, error="请在本站操作"), 403
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                if (
                    not origin
                    and request.headers.get("Sec-Fetch-Site")
                    and not request.headers.get("X-PilotDeck-Library")
                ):
                    return jsonify(success=False, error="缺少来源信息"), 403
                if request.content_length and not request.is_json:
                    return jsonify(success=False, error="需要 JSON 请求"), 415
        elif request.headers.get("Sec-Fetch-Site") == "cross-site" or (
            origin
            and origin not in {request.host_url.rstrip("/"), os.getenv("PM_WEB_ORIGIN")}
        ):
            return jsonify(success=False, error="请在本站操作"), 403
        return None

    if cloud:
        from .google_oidc import configured_google

        # Reject partial Google configuration before migrating accounts.db.
        app.extensions["google_oidc"] = configured_google(
            local=config.CLOUD_LOCAL, origin=config.WEB_ORIGIN
        )
    configure_libraries(app)

    # Register blueprints
    from .api import projects, stats, meta, agent, agent_ops, admin_ops, auth, access
    from .tasks import routes as tasks

    app.register_blueprint(access.bp, url_prefix="/api")
    app.after_request(access.record_usage)
    if cloud:
        from .api import cloud_auth

        app.register_blueprint(cloud_auth.bp, url_prefix="/api/auth")
    else:
        app.register_blueprint(auth.bp, url_prefix="/api/auth")
        app.register_blueprint(admin_ops.bp, url_prefix="/api/admin")
    app.register_blueprint(tasks.bp, url_prefix="/api/tasks")
    app.register_blueprint(projects.bp, url_prefix="/api/projects")
    app.register_blueprint(stats.bp, url_prefix="/api/stats")
    app.register_blueprint(meta.bp, url_prefix="/api")
    app.register_blueprint(agent.bp, url_prefix="/api/agent")
    app.register_blueprint(agent_ops.bp, url_prefix="/api/agent")

    # Register static routes
    @app.route("/")
    @app.route("/<path:filename>")
    def index_app_root(filename: str = "index.html"):
        """Serve built Vue SPA at '/'.

        - API is served under /api/*.
        - Any non-file route should fall back to SPA index.html.
        """
        # Never handle API routes here.
        if str(filename or "").startswith("api/") or str(filename or "") == "api":
            from flask import abort

            abort(404)

        if not os.path.isdir(config.FRONTEND_DIST_DIR):
            return (
                "<h2>Frontend not built</h2>"
                "<p>Run <code>npm install</code> and <code>npm run build</code> in <code>frontend/</code>.</p>",
                200,
                {"Content-Type": "text/html; charset=utf-8"},
            )

        path = str(filename or "").strip() or "index.html"

        # If a static file exists in dist, serve it.
        full = os.path.join(config.FRONTEND_DIST_DIR, path)
        if path != "index.html" and os.path.exists(full):
            return send_from_directory(config.FRONTEND_DIST_DIR, path)

        # Otherwise serve SPA index.html (deep-link fallback).
        response = send_from_directory(config.FRONTEND_DIST_DIR, "index.html")
        # Cache but always revalidate with server (ETag).
        # Browser will send If-None-Match, server responds 304 if unchanged.
        response.headers["Cache-Control"] = "no-cache"
        return response

    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"success": False, "error": "资源未找到"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({"success": False, "error": "服务器内部错误"}), 500

    return app

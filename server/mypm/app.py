# -*- coding: utf-8 -*-
"""Application factory."""

import os
from flask import Flask, send_from_directory, request, jsonify
from flask_cors import CORS

from .config import Config
from .storage import (
    Database,
    ProjectsStore,
    AgentRunsStore,
    AgentEventsStore,
    AgentProfilesStore,
    AgentCapabilitiesStore,
    TokenUsageStore,
)
from .services import ProjectService, AgentService, DeployService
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
        static_url_path=config.STATIC_URL_PATH
    )
    
    # Configure session
    app.config['SECRET_KEY'] = os.environ.get('PM_SECRET_KEY') or generate_secret_key()
    app.config['SESSION_COOKIE_NAME'] = 'pilotdeck_session'
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
    app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours
    
    CORS(app, supports_credentials=True)  # Allow CORS with credentials
    
    # Store config in app
    app.config.from_object(config)
    app.config['ROOT_DIR'] = config.ROOT_DIR
    app.config['DB_FILE'] = config.DB_FILE
    
    # Migrate once per app, then use short-lived connections for each operation.
    db = Database(config.DB_FILE)
    projects_store = ProjectsStore(db)
    agent_runs_store = AgentRunsStore(db)
    stores = {
        "projects_store": projects_store,
        "agent_runs_store": agent_runs_store,
        "agent_events_store": AgentEventsStore(db),
        "agent_profiles_store": AgentProfilesStore(db),
        "agent_capabilities_store": AgentCapabilitiesStore(db),
        "token_usage_store": TokenUsageStore(db),
    }
    app.extensions["stores"] = stores
    app.extensions["project_service"] = ProjectService(projects_store)
    app.extensions["agent_service"] = AgentService(agent_runs_store)
    app.extensions["deploy_service"] = DeployService(
        root_dir=config.ROOT_DIR,
        state_file=config.DEPLOY_STATE_FILE,
        log_file=config.DEPLOY_LOG_FILE,
        unit_prefix=config.DEPLOY_UNIT_PREFIX
    )

    # Maintenance flags (used for DB restore).
    app.extensions.setdefault('maintenance', {})
    app.extensions['maintenance'].setdefault('restoring_db', False)

    @app.before_request
    def _block_during_restore():
        # Keep admin endpoints available to complete restore request.
        maint = app.extensions.get('maintenance') or {}
        if not maint.get('restoring_db'):
            return None

        path = str(request.path or '')
        if path.startswith('/api/admin'):
            return None
        if path.startswith('/api/health') or path.startswith('/api/meta'):
            return None

        return jsonify({
            "success": False,
            "error": "Service is restoring database. Please retry shortly.",
        }), 503
    
    @app.before_request
    def check_browser_origin():
        if not request.blueprint or request.blueprint in {"meta", "admin_ops"}:
            return None
        origin = request.headers.get("Origin")
        if (request.headers.get("Sec-Fetch-Site") == "cross-site"
                or (origin and origin not in {request.host_url.rstrip("/"), os.getenv("PM_WEB_ORIGIN")})):
            return jsonify(success=False, error="请在本站操作"), 403
        return None

    # Register blueprints
    from .api import projects, stats, meta, agent, agent_ops, admin_ops, auth, access
    from .tasks import routes as tasks
    
    app.register_blueprint(access.bp, url_prefix='/api')
    app.after_request(access.record_usage)
    app.register_blueprint(auth.bp, url_prefix='/api/auth')
    app.register_blueprint(tasks.bp, url_prefix='/api/tasks')
    app.register_blueprint(projects.bp, url_prefix='/api/projects')
    app.register_blueprint(stats.bp, url_prefix='/api/stats')
    app.register_blueprint(meta.bp, url_prefix='/api')
    app.register_blueprint(agent.bp, url_prefix='/api/agent')
    app.register_blueprint(agent_ops.bp, url_prefix='/api/agent')
    app.register_blueprint(admin_ops.bp, url_prefix='/api/admin')
    
    # Register static routes
    @app.route('/')
    @app.route('/<path:filename>')
    def index_app_root(filename: str = 'index.html'):
        """Serve built Vue SPA at '/'.

        - API is served under /api/*.
        - Any non-file route should fall back to SPA index.html.
        """
        # Never handle API routes here.
        if str(filename or '').startswith('api/') or str(filename or '') == 'api':
            from flask import abort
            abort(404)

        if not os.path.isdir(config.FRONTEND_DIST_DIR):
            return (
                "<h2>Frontend not built</h2>"
                "<p>Run <code>npm install</code> and <code>npm run build</code> in <code>frontend/</code>.</p>",
                200,
                {'Content-Type': 'text/html; charset=utf-8'}
            )

        path = str(filename or '').strip() or 'index.html'

        # If a static file exists in dist, serve it.
        full = os.path.join(config.FRONTEND_DIST_DIR, path)
        if path != 'index.html' and os.path.exists(full):
            return send_from_directory(config.FRONTEND_DIST_DIR, path)

        # Otherwise serve SPA index.html (deep-link fallback).
        response = send_from_directory(config.FRONTEND_DIST_DIR, 'index.html')
        # Cache but always revalidate with server (ETag).
        # Browser will send If-None-Match, server responds 304 if unchanged.
        response.headers['Cache-Control'] = 'no-cache'
        return response
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({
            "success": False,
            "error": "资源未找到"
        }), 404

    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({
            "success": False,
            "error": "服务器内部错误"
        }), 500
    
    return app

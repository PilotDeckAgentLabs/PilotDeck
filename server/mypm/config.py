# -*- coding: utf-8 -*-
"""Configuration management."""

import os


class Config:
    """Application configuration."""

    def __init__(self):
        self.PILOTDECK_MODE = os.getenv("PILOTDECK_MODE", "self_hosted")
        self.CLOUD_LOCAL = os.getenv("PILOTDECK_CLOUD_LOCAL") == "1"
        self.CLOUD_REGISTRATION = os.getenv("PILOTDECK_CLOUD_REGISTRATION", "open")
        default_dir = "cloud-local" if self.CLOUD_LOCAL else "cloud"
        self.CLOUD_DIR = os.getenv("PILOTDECK_CLOUD_DIR", os.path.join(self.DATA_DIR, default_dir))
        self.WEB_ORIGIN = os.getenv("PM_WEB_ORIGIN", "").rstrip("/")
    
    # Paths
    ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    DATA_DIR = os.path.join(ROOT_DIR, 'data')

    # SQLite runtime storage
    DB_FILE = os.environ.get('PM_DB_FILE') or os.path.join(DATA_DIR, 'pm.db')
    
    DEPLOY_LOG_FILE = os.path.join(ROOT_DIR, 'deploy_run.log')
    DEPLOY_STATE_FILE = os.path.join(ROOT_DIR, 'deploy_state.json')
    DEPLOY_UNIT_PREFIX = 'pilotdeck-deploy-'
    
    FRONTEND_DIST_DIR = os.path.join(ROOT_DIR, 'frontend', 'dist')
    
    # Server
    PORT = int(os.environ.get('PM_PORT', '8689'))
    DEBUG = bool(int(os.environ.get('PM_DEBUG', '0')))
    
    # Auth tokens
    ADMIN_TOKEN = os.environ.get('PM_ADMIN_TOKEN', '').strip()
    AGENT_TOKEN = os.environ.get('PM_AGENT_TOKEN', '').strip()
    
    # Static files
    # We serve the built Vue app from frontend/dist at the root path '/'.
    STATIC_FOLDER = FRONTEND_DIST_DIR
    # Avoid clashing with our SPA catch-all routes at '/'.
    STATIC_URL_PATH = '/__static'

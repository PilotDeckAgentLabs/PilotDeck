#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PilotDeck HTTP server

Usage:
    python server/main.py
    
Environment variables:
    PM_PORT: Server port (default: 8689)
    PM_DEBUG: Debug mode (default: 0)
    PILOTDECK_MODE: self_hosted (default) or cloud
    PILOTDECK_CLOUD_LOCAL: 1 for a separate loopback-only development instance
"""

import sys
import os

# Add server directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mypm import create_app, Config  # noqa: E402


def main():
    """Application entry point."""
    config = Config()
    app = create_app(config)
    cloud = config.PILOTDECK_MODE == "cloud"
    if cloud and not config.CLOUD_LOCAL:
        from waitress import serve

        # Only the same-host HTTPS proxy may supply the client IP and scheme.
        serve(
            app,
            host="127.0.0.1",
            port=config.PORT,
            trusted_proxy="127.0.0.1",
            trusted_proxy_count=1,
            trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"},
            max_request_body_size=8 * 1024 * 1024,
        )
        return

    print("=" * 60)
    print("PilotDeck Cloud · 本机测试" if cloud else "PilotDeck")
    print("=" * 60)
    if not cloud:
        print(f"数据库: {config.DB_FILE}")
    print(f"API地址: http://localhost:{config.PORT}/api")
    print(f"Web界面: http://localhost:{config.PORT}")
    print(f"调试模式: {'开启' if config.DEBUG else '关闭'}")
    print("=" * 60)
    
    app.run(
        host="127.0.0.1" if cloud else "0.0.0.0",
        port=config.PORT,
        debug=config.DEBUG
    )


if __name__ == '__main__':
    main()

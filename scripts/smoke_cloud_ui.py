"""End-to-end Cloud checks with a temporary database and an in-memory mailbox."""

import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import Mock, patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from server.mypm import Config, cloud_accounts, create_app


def exercise(browser, base, mailbox):
    context = browser.new_context(viewport={"width": 390, "height": 860})
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(base + "/login")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def confirm_code(email, purpose):
        page.fill("#username", email)
        with page.expect_response("**/api/auth/code") as sent:
            click("发送验证码")
        assert sent.value.ok
        recipient, operation, code = mailbox.send_code.call_args.args
        assert (recipient, operation) == (email, purpose)
        page.fill("#code", code)
        assert page.evaluate("document.body.scrollWidth <= innerWidth")

    def register(email):
        click("注册账号")
        confirm_code(email, "register")
        page.fill("#password", "cloud-test-password")
        page.fill("#confirm-password", "cloud-test-password")
        click("创建账号")
        page.wait_for_url(base + "/tasks")
        page.get_by_role("link", name="项目管理").click()
        page.get_by_text("暂无项目", exact=True).wait_for()
        assert not page.get_by_role("button", name="运维", include_hidden=True).count()

    first = "alpha@example.test"
    register(first)
    click("创建新项目")
    page.fill("#name", "个人项目 A")
    click("保存")
    page.get_by_text("个人项目 A", exact=True).first.wait_for()
    page.set_viewport_size({"width": 1440, "height": 900})
    click("我的账号")
    page.get_by_text(first, exact=True).first.wait_for()
    page.fill("#current-password", "cloud-test-password")
    page.fill("#new-password", "changed-test-password")
    page.fill("#confirm-new-password", "changed-test-password")
    click("修改密码")
    page.locator("#current-password").wait_for(state="detached")
    tab = page.context.new_page()
    tab.set_default_timeout(8000)
    tab.goto(base + "/projects")
    tab.get_by_text("个人项目 A", exact=True).first.wait_for()
    click("退出")
    tab.wait_for_url(base + "/login")
    assert "个人项目 A" not in tab.content()
    register("beta@example.test")
    tab.wait_for_url(base + "/tasks")
    assert "个人项目 A" not in page.content() and "个人项目 A" not in tab.content()
    tab.close()
    click("退出")
    click("忘记密码")
    # Move the test clock past the per-address resend limit.
    with patch.object(cloud_accounts, "time", return_value=cloud_accounts.time() + 65):
        confirm_code(first, "reset")
        page.fill("#password", "reset-test-password")
        page.fill("#confirm-password", "reset-test-password")
        click("重置密码")
        page.get_by_text("密码已重置，请使用新密码登录。").wait_for()
    page.fill("#password", "reset-test-password")
    click("登录")
    page.get_by_role("link", name="项目管理").click()
    page.get_by_text("个人项目 A", exact=True).first.wait_for()
    assert not errors, errors


def run():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory() as temp, patch.dict(os.environ):
        for key in list(os.environ):
            if key.startswith(("PILOTDECK_SMTP_", "PM_")):
                del os.environ[key]
        config = Config()
        config.PILOTDECK_MODE = "cloud"
        config.CLOUD_LOCAL = True
        config.DEBUG = False
        config.CLOUD_DIR = str(Path(temp) / "cloud")
        if dist := os.environ.get("PILOTDECK_UI_DIST"):
            config.STATIC_FOLDER = config.FRONTEND_DIST_DIR = dist
        app = create_app(config)
        mailbox = Mock()
        app.extensions["cloud_mailer"] = mailbox
        with make_server("127.0.0.1", 0, app) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(channel="msedge", headless=True)
                    exercise(browser, f"http://127.0.0.1:{server.server_port}", mailbox)
                    browser.close()
            finally:
                server.shutdown()
    print("PilotDeck Cloud account UI and library isolation OK")


if __name__ == "__main__":
    run()

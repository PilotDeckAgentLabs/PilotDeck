"""Optional end-to-end test. Build frontend first, install Playwright and Edge.
Run python -m scripts.smoke_tasks_ui [screenshot-directory] from the repository root.
"""
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from server.mypm.app import create_app
from server.mypm.config import Config
from scripts.test_tasks import SKILL


def cli(*args, **body):
    raw = subprocess.check_output([sys.executable, "-B", str(SKILL), *args],
                                  input=json.dumps(body).encode())
    return json.loads(raw)


def seed():
    project = cli("project", name="内容工作室")["id"]
    research = cli("project", name="用户研究")["id"]

    def new(title, goal, pid=project, priority="medium", **other):
        return cli("create", title=title, goal=goal, projectId=pid, priority=priority, **other)

    def start(task):
        t = cli("act", task["id"], action="assign", agent="编辑", sessionId="demo-editor",
                version=task["version"], workspace="studio")
        return act(t, "claim", next="查看本周样本")

    def act(t, action, **data):
        return cli("act", t["id"], "--worker", "--project", project, "--session", "demo-editor",
                   version=t["version"], action=action, **data)

    new("整理下期访谈提纲", "按读者反馈列出三个待验证的问题，整理成一页访谈提纲。", research, "high")
    new("整理素材授权范围", "确认对应的项目。", None, candidates="内容工作室或用户研究")
    new("更新每周通讯", "补充本周精选文章链接。")
    t = start(new("导出后台阅读数据", "核对本周发布内容的阅读趋势。", project, "urgent"))
    act(t, "request", kind="人工登录", detail="请在内容平台完成登录", resume="继续导出本周数据")
    start(new("起草社区答疑", "整理重复率较高的问题。"))
    t = start(new("本周读者反馈分析", "从社区留言中找出下一期值得展开的主题。", acceptance="附分类依据和来源表"))
    t = act(t, "milestone", stage="分析", detail="已完成去重与主题分类", artifact="studio/feedback.csv")
    t = act(t, "deliver", work="筛选留言，按主要诉求归类。", verification="复核样本共 36 条。",
            result="整理了三类反馈和一份选题候选清单。", artifact="studio/summary.csv\nhttps://example.org/",
            value="适合作为访谈线索。", chart=dict(unit="条", period="本周", source="studio/summary.csv",
            points=[dict(label=k, value=v) for k, v in [("上手指南", 18), ("案例分析", 12), ("工具比较", 6)]]))
    cli("act", t["id"], action="finalize", version=t["version"], summary="一半读者反馈希望看到上手指南",
        checks="已核对分类总数与来源表，统计范围仅限本周留言。", followup="准备一篇入门教程。")
    assert cli("recommend")["projectId"] == research
    assert len(cli("inbox", "--worker", "--project", project, "--session", "demo-editor")) == 2
    return project


def check_order_compatibility(page, project):
    page.get_by_text("财务记录", exact=True).click()
    assert page.locator(".order-title").all_text_contents() == ["历史收入", "历史成本"]
    totals = page.locator(".orders-summary .summary-value").all_text_contents()
    assert [value.strip() for value in totals] == ["2", "¥30", "¥12", "¥18"], totals
    page.get_by_role("button", name="新增记录").click()
    page.locator("#orderTitle").fill("新增支出")
    page.locator("#orderType").select_option("expense")
    page.locator("#orderAmount").fill("2.5")
    with page.expect_response(lambda r: r.url.endswith("/api/projects/" + project)
                              and r.request.method == "PUT") as saved:
        page.get_by_role("button", name="保存记录").click()
    assert saved.value.ok
    payload = saved.value.request.post_data_json
    assert payload["cost"]["total"] == 14.5 and payload["revenue"]["total"] == 30
    assert [order["kind"] for order in payload["orders"]] == ["expense", "income", "expense"]
    page.locator(".orders-summary").get_by_text("¥15.5", exact=True).wait_for()


def inspect(page, base, project, output):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(5000)
    page.goto(base)
    page.wait_for_url(base + "/tasks")
    page.locator(".task-row").nth(5).wait_for()
    page.get_by_role("link", name="项目", exact=True).click()
    page.wait_for_url(base + "/projects")
    page.locator(f'[data-project-id="{project}"]').first.click()
    check_order_compatibility(page, project)
    page.get_by_text("Agent 时间线", exact=True).click()
    page.locator(".agent-timeline").get_by_text("样本整理完成", exact=True).wait_for()
    page.get_by_text("项目任务", exact=True).click()
    page.locator(".task-row").nth(3).wait_for()
    assert page.locator(".task-row").count() == 4
    page.get_by_label("项目筛选").select_option("")
    page.locator(".task-row").nth(5).wait_for()
    page.mouse.move(1, 1)
    if output:
        page.locator(".toast.show").wait_for(state="hidden")
    for width in (1366, 390, 768):
        page.set_viewport_size(dict(width=width, height=940))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if output:
            page.screenshot(path=output / f"pilotdeck-{width}.png", full_page=True, animations="disabled")
    page.set_viewport_size(dict(width=1366, height=940))
    page.get_by_label("按阶段筛选").select_option("todo")
    assert page.locator(".task-row").count() == 2
    page.get_by_label("排序").select_option("new")
    assert "更新每周通讯" in page.locator(".task-row").first.inner_text()
    assert page.locator(".spotlight h2").inner_text() == "整理下期访谈提纲"
    page.get_by_label("排序").select_option("old")
    assert "整理下期访谈提纲" in page.locator(".task-row").first.inner_text()
    page.get_by_label("按阶段筛选").select_option("")
    page.get_by_label("排序").select_option("updated")
    assert "本周读者反馈分析" in page.locator(".task-row").first.inner_text()
    page.get_by_label("搜索").fill("社区答疑")
    assert page.locator(".task-row").count() == 1
    page.get_by_label("搜索").fill("")
    page.get_by_label("排序").select_option("priority")
    assert "导出后台阅读数据" in page.locator(".task-row").first.inner_text()
    page.locator("nav button").nth(2).click()
    page.locator(".task-row").first.click()
    page.locator(".controls button").first.click()
    page.locator("article form .primary").click()
    page.locator("article .assigned").wait_for()
    page.locator("nav button").last.click()
    page.locator(".task-row").first.click()
    page.locator("figure progress").nth(2).wait_for()
    details = []
    page.on("request", lambda r: details.append(r.url) if "/api/tasks/" in r.url and "/board" not in r.url else None)
    with page.expect_response(lambda r: "/api/tasks/board" in r.url):
        page.get_by_role("button", name="刷新", exact=True).click()
    page.locator("figure progress").nth(2).wait_for()
    assert not details, "Unchanged report downloaded twice"
    page.mouse.move(1, 1)
    page.locator(".toast.show").wait_for(state="hidden")
    if output:
        page.screenshot(path=output / "pilotdeck-report.png", full_page=True, animations="disabled")
        page.pdf(path=output / "pilotdeck-report.pdf", format="A4")
    page.set_viewport_size(dict(width=390, height=920))
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator(".controls .primary").click()
    page.locator("dialog input").fill("跟进选题")
    page.locator("dialog textarea").first.fill("核对来源")
    page.locator("dialog .primary").click()
    page.get_by_text("查看原任务", exact=True).wait_for()
    page.locator("article .plain").click()
    page.locator(".task-row").filter(has_text="整理素材授权范围").click()
    page.locator(".controls button").first.click()
    page.locator("article form select").select_option(project)
    page.locator("article form .primary").click()
    page.locator("article .todo").wait_for()
    page.get_by_role("button", name="退出", exact=True).click()
    page.wait_for_url(base + "/login")
    assert not errors, errors


def run():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory() as temp, patch.dict(os.environ, PM_AGENT_TOKEN="demo-lead",
                                                 PM_TASK_WORKER_TOKEN="demo-worker"):
        cfg = Config()
        cfg.DB_FILE = str(Path(temp) / "demo.db")
        app = create_app(cfg)
        server = make_server("127.0.0.1", 0, app)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            os.environ["PILOTDECK_URL"] = base
            project = seed()
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                page = browser.new_page()
                with app.test_client() as owner:
                    event = owner.post("/api/agent/events", headers={"X-PM-Agent-Token": "demo-lead"},
                                       json={"projectId": project, "type": "milestone", "title": "样本整理完成"})
                    assert event.status_code == 201
                    with owner.session_transaction() as session:
                        session.update(user_id="demo", username="Demo", role="admin")
                    orders = [
                        dict(id="one", title="历史成本", amount=0, cost=12, createdAt="2025-04-01"),
                        dict(id="two", title="历史收入", amount=30, cost=5, createdAt="2025-04-02"),
                    ]
                    assert owner.patch(f"/api/projects/{project}", json={"orders": orders}).status_code == 200
                    # The signed test session exists only for this temporary app.
                    name = app.config["SESSION_COOKIE_NAME"]
                    page.context.add_cookies([dict(name=name, value=owner.get_cookie(name).value, url=base)])
                inspect(page, base, project, output)
                with app.test_client() as member:
                    with member.session_transaction() as session:
                        session.update(user_id="member", username="Member", role="user")
                    assert member.get("/api/tasks/board").status_code == 401
                    page.context.add_cookies([dict(name=name, value=member.get_cookie(name).value, url=base)])
                page.goto(base)
                page.wait_for_url(base + "/projects")
                page.locator(f'[data-project-id="{project}"]').first.click()
                page.get_by_text("Agent 时间线", exact=True).wait_for()
                assert not page.get_by_text("任务中心", exact=True).count()
                assert not page.get_by_text("项目任务", exact=True).count()
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
    print("PilotDeck task UI and Skill OK")


if __name__ == "__main__":
    run()

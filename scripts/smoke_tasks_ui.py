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
        return cli("create", title=title, goal=goal, projectId=pid, priority=priority,
                   executionMode="agent", **other)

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
    t = act(t, "milestone", stage="分析", detail="已完成去重与主题分类", artifact="studio/feedback.csv",
            effect="排除重复反馈", chart=dict(unit="条", period="本周", source="studio/feedback.csv",
            points=[dict(label="去重后", value=36)]))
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


def check_agent_access(page, base, project, output):
    page.get_by_role("link", name="Agent 接入", exact=True).click()
    page.wait_for_url(base + "/access")
    page.get_by_text("接入指引", exact=True).wait_for()
    with page.expect_download() as skill:
        page.get_by_role("link", name="下载 PilotDeck Skill").click()
    assert skill.value.suggested_filename == "pilotdeck-skill.zip" and not skill.value.failure()
    menu = page.get_by_role("button", name="更多操作", exact=True)
    if menu.is_visible():
        menu.click()
    page.get_by_role("button", name="深色", exact=True).click()
    assert page.locator("html").get_attribute("data-theme") == "dark"
    if menu.is_visible():
        menu.click()
    page.get_by_role("button", name="浅色", exact=True).click()
    page.get_by_role("button", name="＋ 创建 Token").click()
    dialog = page.locator("dialog[open]")
    dialog.get_by_label("名称").fill("项目执行方")
    dialog.get_by_label("角色").select_option("worker")
    dialog.get_by_label("项目范围").select_option(project)
    dialog.get_by_label("有效期").select_option("7")
    dialog.get_by_role("button", name="确认创建").click()
    # Only a temporary test credential. Never write it to screenshots or storage.
    secret = dialog.locator(".secret").inner_text()
    dialog.get_by_role("button", name="已保存，关闭").click()
    page.locator(".secret").wait_for(state="detached")
    page.reload()
    token = page.locator(".credentials article").filter(has_text="项目执行方")
    token.wait_for()
    assert secret and secret not in page.content()
    assert not page.evaluate("s => [localStorage, sessionStorage].some(x => JSON.stringify(x).includes(s))", secret)
    headers = {"X-PM-Agent-Token": secret}
    identity = page.request.get(base + "/api/agent/me", headers=headers).json()["data"]
    assert identity["role"] == "worker" and identity["projectId"] == project
    token.get_by_role("button", name="使用记录").click()
    dialog.get_by_text("GET /api/agent/me", exact=True).wait_for()
    dialog.get_by_role("button", name="关闭").click()
    for width in (390, 768, 1366):
        page.set_viewport_size(dict(width=width, height=940))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.get_by_role("button", name="刷新").click()
    token.get_by_text("有效", exact=True).wait_for()
    if output:
        page.set_viewport_size(dict(width=1440, height=900))
        page.mouse.move(1, 1)
        page.screenshot(path=output / "pilotdeck-access.png", animations="disabled")
    page.get_by_role("link", name="任务中心", exact=True).click()
    page.get_by_role("link", name="跨项目任务", exact=True).click()
    page.locator(".task-row").filter(has_text="更新每周通讯").click()
    page.get_by_role("button", name="登记委派", exact=True).click()
    form = page.locator("article form")
    form.get_by_label("执行 Agent").fill("编辑")
    thread = "00000000-0000-4000-8000-000000000001"
    form.get_by_label("执行会话 ID").fill(thread)
    form.get_by_label("Codex 项目 ID").fill("example-project")
    form.get_by_label("绑定执行方 Token").select_option(identity["id"])
    form.get_by_role("button", name="确认登记委派").click()
    page.locator("article .assigned").wait_for()
    assert identity["id"] not in page.locator("article").inner_text()
    page.locator("article .task-context summary").click()
    assert identity["id"] in page.locator("article").inner_text()
    link = page.get_by_role("link", name="在 Codex 中打开执行会话")
    assert link.get_attribute("href") == "codex://threads/" + thread
    page.get_by_role("button", name="手动干预").click()
    page.get_by_role("button", name="暂停委派", exact=True).click()
    form.get_by_label("说明 / 理由").fill("已确认原会话停止")
    form.get_by_role("button", name="确认暂停委派").click()
    page.get_by_role("button", name="重新委派").click()
    binding = form.get_by_label("绑定执行方 Token")
    binding.locator("option").filter(has_text="项目执行方").wait_for(state="attached")
    assert binding.input_value() == identity["id"]
    form.get_by_label("执行会话 ID").fill("changed-session")
    assert form.get_by_role("button", name="确认登记委派").is_disabled()
    form.get_by_label("执行会话 ID").fill(thread)
    assert binding.input_value() == identity["id"]
    form.get_by_role("button", name="取消").click()
    page.get_by_role("link", name="Agent 接入", exact=True).click()
    token.get_by_role("button", name="吊销").click()
    dialog.get_by_role("button", name="确认吊销").click()
    token.get_by_text("已吊销", exact=True).wait_for()
    assert page.request.get(base + "/api/agent/me", headers=headers).status == 401
    page.get_by_role("link", name="任务中心", exact=True).click()


def check_workspaces(page, base, project, output):
    page.goto(base + "/workspaces?project=" + project)
    page.get_by_role("button", name="配置执行会话").click()
    form = page.locator(".directory form")
    form.get_by_label("事项方向").fill("内容创作")
    form.get_by_label("本机工程目录").fill("/work/studio")
    form.get_by_label("项目笔记路径").fill("Notes/Studio")
    form.get_by_label("Codex 工程标识").fill("studio-local")
    form.get_by_label("核对依据").fill("已核对工程目录和会话职责")
    for i, status in enumerate(("confirmed", "candidate")):
        form.get_by_role("button", name="添加会话").click()
        row = form.locator("fieldset").nth(i)
        row.get_by_label("Agent 名称").fill(["编辑", "校对"][i])
        row.get_by_label("会话 ID").fill("00000000-0000-4000-8000-00000000000" + str(i + 2))
        row.get_by_label("负责事项").fill(["编辑每周通讯", "审核素材范围"][i])
        row.get_by_label("归属状态").select_option(status)
    form.get_by_role("button", name="保存工作空间").click()
    page.get_by_role("button", name="版本记录").click()
    page.locator("article details").first.wait_for()
    page.get_by_label("搜索工作空间").fill("校对")
    assert page.locator(".directory .task-row").count() == 1
    for width in (390, 1440):
        page.set_viewport_size(dict(width=width, height=980))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
    if output:
        page.locator(".toast.show").wait_for(state="hidden")
        page.screenshot(path=output / "pilotdeck-workspaces.png", full_page=True, animations="disabled")
    page.locator(".queues button").filter(has_text="可委派").click()
    page.locator(".queue a").filter(has_text="整理素材授权范围").click()
    page.get_by_role("button", name="登记委派", exact=True).click()
    form = page.locator("article form")
    selector = form.get_by_label("工作空间")
    selector.wait_for()
    assert selector.locator("option").count() == 2
    selector.select_option(index=1)
    assert form.get_by_label("执行 Agent").input_value() == "编辑"
    assert form.get_by_label("工程目录").input_value() == "/work/studio"
    form.get_by_role("button", name="确认登记委派").click()
    page.locator("article .assigned").wait_for()
    page.get_by_role("button", name="记录已通知", exact=True).click()
    form.get_by_label("说明 / 理由").fill("模拟宿主回执")
    form.get_by_role("button", name="确认记录已通知").click()
    page.get_by_text("模拟宿主回执", exact=True).wait_for()
    assert not page.get_by_role("button", name="记录已通知", exact=True).count()


def check_missing_session(page, base):
    pid = cli("project", name="尚无执行方的项目")["id"]
    task = cli("create", executionMode="agent", title="核实会话范围", goal="确认接收人", projectId=pid)
    candidate = dict(sessionId="demo", agent="校对", responsibility="审核", status="candidate")
    response = page.request.put(base + "/api/tasks/workspaces/" + pid, data=dict(
        version=0, workspace="/work", notesPath="notes", codexProjectId="pending",
        area="内容", sessions=[candidate], evidence="仅找到候选"))
    assert response.ok
    page.goto(base + "/tasks?task=" + task["id"])
    page.get_by_role("button", name="登记委派", exact=True).click()
    form = page.locator("article form")
    link = form.get_by_role("link", name="去确认执行会话")
    link.wait_for()
    assert not form.get_by_role("button", name="确认登记委派").count()
    link.click()
    page.locator(".return-task").click()
    page.locator("#task-heading").filter(has_text="核实会话范围").wait_for()
    assert cli("get", task["id"])["version"] == 1


def check_long_approval(page, base, project):
    requests = []
    for title in ("核对摘要", "核对图表"):
        task = cli("create", title=title, goal="核实授权", projectId=project, priority="urgent",
                   executionMode="agent")
        cli("act", task["id"], action="request", version=1, kind="单次核对",
            detail=title + "\n" + "仅核对匿名样本数据。\n" * 32, resume="核实范围后继续")
        requests.append(task)

    page.set_viewport_size(dict(width=1366, height=768))
    page.goto(base + "/tasks?task=" + requests[0]["id"])
    page.locator("#task-heading").filter(has_text="核对摘要").wait_for()
    page.evaluate("window.scrollTo(0,780)")
    page.locator(".task-row").filter(has_text="核对图表").click()
    page.locator("#task-heading").filter(has_text="核对图表").wait_for()
    assert page.locator("#task-heading").evaluate("el => el.getBoundingClientRect().top >= 0")
    page.set_viewport_size(dict(width=390, height=844))
    page.get_by_role("button", name="前往处理").click()
    assert page.get_by_role("button", name="批准本次申请").evaluate(
        "el => el === document.activeElement && el.getBoundingClientRect().bottom <= innerHeight")
    page.get_by_role("button", name="批准本次申请").click()
    form = page.locator("article form")
    assert "核对图表" in form.inner_text()
    assert form.locator("textarea").evaluate(
        "el => el === document.activeElement && el.getBoundingClientRect().top >= 0")
    assert form.locator(".primary").evaluate("el => el.getBoundingClientRect().bottom <= innerHeight")
    form.get_by_role("button", name="取消").click()
    assert cli("get", requests[1]["id"])["state"] == "waiting"
    page.get_by_role("button", name="驳回", exact=True).click()
    form.get_by_label("说明 / 理由").fill("本次不再执行")
    form.get_by_role("button", name="确认驳回本次申请").click()
    page.locator("article .paused").wait_for()
    page.get_by_role("button", name="← 列表").click()
    page.locator("nav button").filter(has_text="待我处理").click()
    page.locator(".task-row").filter(has_text="核对摘要").wait_for()
    assert not page.locator(".task-row").filter(has_text="核对图表").count()


def check_execution_modes(page, base, project):
    page.set_viewport_size(dict(width=1440, height=900))
    page.goto(base + "/tasks")
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    button("新建任务").click()
    dialog = page.locator("dialog")
    assert dialog.locator('input[name="executionMode"][value="owner"]').is_checked()
    title = "确认线下访谈时间"
    dialog.get_by_label("任务标题").fill(title)
    dialog.get_by_label("目标").fill("与参与人确认下周访谈安排")
    dialog.locator('[name="executionReason"]').fill("需要本人当面确认")
    dialog.get_by_label("所属项目").select_option(project)
    dialog.locator(".primary").click()
    page.locator("#task-heading").filter(has_text=title).wait_for()
    article = page.locator("article")
    assert "需要本人当面确认" in article.inner_text()
    assert not article.get_by_role("button", name="委派", exact=True).count()
    page.goto(base + "/tasks")
    page.locator(".mine-link").click()
    page.wait_for_url("**/tasks?view=mine")
    page.reload()
    row = page.locator(".task-row").filter(has_text=title)
    row.wait_for()
    assert page.locator(".task-row").count() == 1
    assert len(cli("round")["queues"]["ownerExecution"]) == 1
    page.set_viewport_size(dict(width=390, height=844))
    row.click()
    button("记录进度").click()
    form = article.locator("form")
    form.locator('[name="detail"]').fill("已确认周五上午有空")
    form.locator('[name="next"]').fill("确认会议室")
    form.get_by_role("button", name="保存进度").click()
    article.get_by_text("我的进度", exact=True).wait_for()
    assert "确认会议室" in article.inner_text()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    # Switch from the all-tasks list so both modes remain visible after saving.
    page.goto(base + "/tasks?view=all")
    row.click()
    for action, reason in [("交给 Agent 推进", "时间已确认，请整理纪要"), ("改由我推进", "由本人复核现场记录")]:
        button(action).click()
        form.locator('[name="detail"]').fill(reason)
        form.get_by_role("button", name="确认" + action).click()
        article.get_by_text(reason, exact=False).first.wait_for()
    button("标记为已完成").click()
    form.get_by_label("完成说明").fill("现场安排确认完毕")
    form.get_by_role("button", name="确认完成并生成报告").click()
    article.locator(".report").get_by_text("现场安排确认完毕", exact=True).wait_for()
    page.goto(base + "/tasks?view=mine")
    page.get_by_text("没有需要你亲自推进的任务", exact=True).wait_for()

    # Supervisor handoff from a local checklist to the personal workspace.
    with TemporaryDirectory() as folder:
        note = Path(folder) / "sample.md"
        note.write_text("- [ ] [Owner] 决定下期访谈主题", encoding="utf-8")
        candidate = cli("round", str(note))["checklist"][0]
        snapshot = cli("create", title=candidate["title"], goal="选出两组话题", projectId=project,
                       executionMode=candidate["executionMode"], executionReason=candidate["executionReason"],
                       sourceKey=candidate["sourceKey"], sourceDigest=candidate["sourceDigest"])
        result = cli("round", str(note))
        assert result["queues"]["ownerExecution"] == [snapshot["id"]]
        assert result["recommended"] != snapshot["id"]
    page.goto(base + "/workspaces?project=" + project)
    page.locator('[data-queue="ownerExecution"]').click()
    card = page.locator(".queue .attention")
    card.filter(has_text=candidate["title"]).click()
    page.locator("#task-heading").filter(has_text=candidate["title"]).wait_for()
    button("记录进度").wait_for()
    assert candidate["executionReason"] in article.inner_text()


def check_project_overview(page, base):
    for view, count in (("active", 1), ("done", 1), ("owner", 2), ("all", 6)):
        stat = page.locator(f".totals .total-{view}")
        assert stat.locator("strong").inner_text() == str(count)
        stat.focus()
        stat.press("Enter")
        page.wait_for_url(base + "/tasks?view=" + view)
        page.reload()
        page.locator(".task-row").first.wait_for()
        assert page.locator(".task-row").count() == count
        page.get_by_role("link", name="按项目", exact=True).click()
    page.locator(".quick-task").filter(has_text="导出后台阅读数据").click()
    page.locator("#task-heading").filter(has_text="导出后台阅读数据").wait_for()
    assert page.locator('nav button[aria-pressed=true]').inner_text().startswith("待我处理")
    page.go_back()
    page.locator(".project-group").first.wait_for()
    for width in (320, 390, 768, 1024, 1366):
        page.set_viewport_size(dict(width=width, height=850))
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator(".totals a").evaluate_all(
            "links => links.every(link => link.clientWidth >= link.scrollWidth)"
        )


def inspect(page, base, project, output):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(5000)
    page.goto(base)
    page.wait_for_url(base + "/tasks")
    cards = page.locator(".project-group")
    cards.nth(1).wait_for()
    assert cards.count() == 2
    check_project_overview(page, base)
    studio = cards.filter(has_text="内容工作室")
    assert "4 项任务" in studio.inner_text() and "1 待我处理" in studio.inner_text()
    page.get_by_label("搜索项目", exact=True).fill("内容")
    assert cards.count() == 1
    studio.click()
    page.locator(".task-row").nth(3).wait_for()
    assert page.locator(".task-row").count() == 4
    assert page.get_by_label("项目筛选").input_value() == project
    page.get_by_role("link", name="全部项目").click()
    assert page.get_by_label("搜索项目", exact=True).input_value() == "内容"
    page.get_by_label("搜索项目", exact=True).fill("")
    page.get_by_role("link", name="未归属任务").click()
    page.locator(".task-row").filter(has_text="整理素材授权范围").wait_for()
    assert page.locator(".task-row").count() == 1
    page.get_by_role("link", name="全部项目").click()
    page.get_by_role("link", name="待我处理 · 全部项目").click()
    page.locator(".task-row").nth(1).wait_for()
    assert page.locator(".task-row").count() == 2
    page.get_by_role("link", name="项目管理", exact=True).click()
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
    if output:
        page.set_viewport_size(dict(width=1440, height=900))
        page.screenshot(path=output / "pilotdeck-tasks.png", animations="disabled")
    for width in (1366, 390, 768):
        page.set_viewport_size(dict(width=width, height=940))
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if output:
            page.screenshot(path=output / f"pilotdeck-{width}.png", full_page=True, animations="disabled")
    page.set_viewport_size(dict(width=1366, height=768))
    assert page.locator(".decision-start h2").inner_text() == "导出后台阅读数据"
    assert "查看登录要求" in page.locator(".decision-start").inner_text()
    # Stage counts stay relative to the same set while switching between bars.
    meters = page.locator(".meter")
    stages = meters.count()
    meters.filter(has_text="待委派").click()
    assert page.locator(".task-row").count() == 2 and meters.count() == stages
    meters.filter(has_text="执行中").click()
    assert page.locator(".task-row").count() == 1 and meters.count() == stages
    page.get_by_role("button", name="显示全部阶段").click()
    page.locator(".task-row").filter(has_text="起草社区答疑").click()
    page.get_by_text("由 Agent 回报进展，暂无需你操作").wait_for()
    assert not page.get_by_role("button", name="更新进度", exact=True).count()
    assert not page.get_by_role("button", name="暂停委派").count()
    page.get_by_role("button", name="手动干预").click()
    page.get_by_role("button", name="暂停委派", exact=True).wait_for()
    page.get_by_role("button", name="更新进度", exact=True).click()
    page.locator("article form .primary").click()
    page.get_by_role("alert").filter(has_text="请填写说明").wait_for()
    page.locator("article form").get_by_role("button", name="取消").click()
    assert "已领取任务" in page.locator(".timeline li").first.inner_text()
    page.get_by_role("button", name="最新在前").click()
    assert "任务已创建" in page.locator(".timeline li").first.inner_text()
    page.get_by_role("button", name="最早在前").click()
    page.locator("article .detail-meta button").click()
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
    page.locator(".task-row").filter(has_text="导出后台阅读数据").click()
    page.get_by_role("button", name="我已完成登录").wait_for()
    page.route("**/api/tasks/board*", lambda route: route.abort(), times=1)
    page.get_by_role("button", name="刷新", exact=True).click()
    page.locator("article .action-area[inert]").wait_for()
    page.locator("article .controls button:disabled").filter(has_text="我已完成登录").wait_for()
    page.get_by_role("button", name="重新加载", exact=True).click()
    page.locator("article .controls button:enabled").filter(has_text="我已完成登录").wait_for()
    page.get_by_label("搜索").fill("社区答疑")
    page.locator("article").wait_for(state="detached")
    assert not page.get_by_role("button", name="我已完成登录").count()
    assert page.locator(".task-row").count() == 1
    page.get_by_label("搜索").fill("")
    page.get_by_label("排序").select_option("priority")
    assert "导出后台阅读数据" in page.locator(".task-row").first.inner_text()
    page.locator("nav button").nth(2).click()
    page.locator(".task-row").first.click()
    page.get_by_role("button", name="补充说明", exact=True).click()
    form = page.locator("article form")
    assert form.get_by_role("button", name="交给主管核对").is_disabled()
    assert form.locator("textarea").evaluate(
        "el => el === document.activeElement && el.getBoundingClientRect().bottom <= innerHeight")
    form.get_by_label("实际情况与处理要求").fill("请先核对数据范围，暂不登录。")
    form.get_by_role("button", name="交给主管核对").click()
    page.locator("article .reply").filter(has_text="等待主管核对").wait_for()
    assert not page.get_by_role("button", name="我已完成登录").count()
    assert "主管核对中" in page.locator("article .detail-meta").inner_text()
    assert "主管核对中" in page.locator(".task-row").first.inner_text()
    snapshot = cli("round")
    tid, = snapshot["queues"]["clarification"]
    assert not snapshot["queues"]["approval"]
    task = cli("get", tid)
    assert cli("approvals")[0]["ownerNote"] == task["lastDetail"]
    cli("act", tid, version=task["version"], approvalId=task["pending"]["id"],
        action="respond", detail="范围已核实，请确认是否登录。")
    page.get_by_role("button", name="刷新", exact=True).click()
    page.locator("article .reply").filter(has_text="主管已回复").wait_for()
    page.get_by_role("button", name="我已完成登录").click()
    assert "导出后台阅读数据" in form.locator(".confirm-scope").inner_text()
    page.locator("article form .primary").click()
    page.locator("article .assigned").wait_for()
    page.locator("nav button").last.click()
    page.locator(".task-row").first.click()
    page.locator("figure progress").nth(2).wait_for()
    page.locator(".timeline figure progress").first.wait_for()
    assert "排除重复反馈" in page.locator(".timeline").inner_text()
    events = page.locator(".timeline li:visible")
    count = events.count()
    page.get_by_role("button", name="只看里程碑").click()
    assert events.count() == 1 and "里程碑" in events.first.inner_text()
    page.emulate_media(media="print")
    assert events.count() == count
    page.emulate_media(media="screen")
    page.get_by_role("button", name="恢复全部").click()
    assert events.count() == count
    assert page.locator(".report .artifact a").get_attribute("href") == "https://example.org/"
    assert page.locator(".report .artifact code").inner_text() == "studio/summary.csv"
    details = []
    page.on("request", lambda r: details.append(r.url) if "/api/tasks/" in r.url and "/board" not in r.url else None)
    with page.expect_response(lambda r: "/api/tasks/board" in r.url):
        page.get_by_role("button", name="刷新", exact=True).click()
    page.locator("figure progress").nth(2).wait_for()
    assert not details, "Unchanged report downloaded twice"
    page.mouse.move(1, 1)
    page.locator(".toast.show").wait_for(state="hidden")
    if output:
        page.set_viewport_size(dict(width=1440, height=900))
        page.screenshot(path=output / "pilotdeck-report.png", animations="disabled")
        page.screenshot(path=output / "pilotdeck-report-full.png", full_page=True, animations="disabled")
        page.pdf(path=output / "pilotdeck-report.pdf", format="A4")
    page.emulate_media(media="print")
    assert page.locator("article .print-only").is_visible()
    page.emulate_media(media="screen")
    page.set_viewport_size(dict(width=390, height=920))
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.locator(".controls .primary").click()
    page.locator("dialog").get_by_label("任务标题").fill("跟进选题")
    page.locator('dialog input[name="executionMode"][value="agent"]').check()
    page.locator("dialog textarea").first.fill("核对来源")
    page.locator("dialog .primary").click()
    page.get_by_text("查看原任务", exact=True).wait_for()
    page.locator("article .detail-meta button").click()
    page.locator("nav button").last.click()
    page.locator(".task-row").filter(has_text="本周读者反馈分析").click()
    page.get_by_role("button", name="后续 · 跟进选题").click()
    page.locator("#task-heading").filter(has_text="跟进选题").wait_for()
    page.locator("article .detail-meta button").click()
    assert page.locator("nav button").first.get_attribute("aria-pressed") == "true"
    page.locator(".task-row").filter(has_text="整理素材授权范围").click()
    page.get_by_role("button", name="确认项目", exact=True).click()
    page.locator("article form select").select_option(project)
    page.locator("article form .primary").click()
    page.locator("article .todo").wait_for()
    check_agent_access(page, base, project, output)
    check_workspaces(page, base, project, output)
    task = cli("create", executionMode="agent", title="示例仓库上线", goal="核实发布情况")
    page.goto(base + "/tasks?task=" + task["id"])
    page.set_viewport_size(dict(width=390, height=920))
    page.get_by_role("button", name="补充说明", exact=True).click()
    note = "任务已完成，请将待办标记为完成。"
    form.get_by_label("实际情况与处理要求").fill(note)
    assert not form.locator("select").count()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    form.get_by_role("button", name="标记为已完成").click()
    assert form.get_by_label("完成说明").input_value() == note
    form.get_by_role("button", name="返回补充说明").click()
    assert form.get_by_label("实际情况与处理要求").input_value() == note
    assert cli("get", task["id"])["version"] == task["version"]
    form.get_by_role("button", name="标记为已完成").click()
    form.get_by_role("button", name="确认完成并生成报告").click()
    page.locator("article .done").wait_for()
    page.reload()
    page.locator("article .report").get_by_text(note, exact=True).wait_for()
    assert "待确认项目" not in page.locator("article").inner_text()
    assert cli("report", task["id"])["summary"] == note
    page.get_by_role("button", name="修订报告", exact=True).click()
    form.get_by_label("报告结论").fill("已验收上线")
    form.get_by_label("主管核验结果与证据").fill("复核上线记录")
    form.get_by_label("说明 / 理由").fill("补充核验结论")
    form.get_by_role("button", name="确认修订报告").click()
    page.get_by_label("报告版本").select_option("1")
    page.get_by_text("历史版本 · 只读", exact=True).wait_for()
    assert not page.get_by_role("button", name="修订报告", exact=True).count()
    page.get_by_role("button", name="返回最新版").click()
    page.locator(".report h2").filter(has_text="已验收上线").wait_for()
    page.goto(base + "/tasks?task=" + cli("create", executionMode="agent", title="已发布的公告", goal="核对历史")["id"])
    page.get_by_role("button", name="标记为已完成", exact=True).click()
    form.get_by_label("完成说明").fill("已完成，不再执行")
    form.get_by_role("button", name="确认完成并生成报告").click()
    page.locator("article .report").get_by_text("已完成，不再执行", exact=True).wait_for()
    check_missing_session(page, base)
    check_long_approval(page, base, project)
    check_execution_modes(page, base, project)
    page.get_by_role("button", name="更多操作", exact=True).click()
    page.get_by_role("button", name="退出", exact=True).click()
    page.wait_for_url(base + "/login")
    page.locator(".login-page .brand img").evaluate("image => image.decode()")
    assert not errors, errors


def run():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with TemporaryDirectory() as temp, patch.dict(os.environ, PM_AGENT_TOKEN="demo-lead",
                                                 PM_TASK_WORKER_TOKEN="demo-worker"):
        os.environ.pop("PILOTDECK_TOKEN", None)
        cfg = Config()
        cfg.PILOTDECK_MODE = "self_hosted"
        cfg.DB_FILE = str(Path(temp) / "demo.db")
        if dist := os.environ.get("PILOTDECK_UI_DIST"):
            cfg.STATIC_FOLDER = cfg.FRONTEND_DIST_DIR = dist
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
                page.goto(base + "/workspaces")
                page.wait_for_url(base + "/projects")
                page.goto(base + "/access")
                page.wait_for_url(base + "/projects")
                assert not page.get_by_role("link", name="Agent 接入").count()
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

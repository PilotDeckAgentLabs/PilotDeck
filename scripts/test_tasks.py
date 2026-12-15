"""Run with python -m unittest scripts.test_tasks. Uses only temporary databases."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server.mypm.app import create_app
from server.mypm.config import Config
from server.mypm.storage.sqlite_db import connect, MIGRATIONS, set_user_version

SKILL = Path(__file__).resolve().parents[1] / "pilotdeck-skill/scripts/tasks.py"
spec = importlib.util.spec_from_file_location("task_cli", SKILL)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class TaskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        auth = patch.dict(os.environ, PM_AGENT_TOKEN="test-lead", PM_TASK_WORKER_TOKEN="test-runner")
        auth.start()
        self.addCleanup(auth.stop)
        self.cfg = Config()
        self.cfg.DB_FILE = str(self.root / "test.db")
        self.app = create_app(self.cfg)
        self.owner = self.app.test_client()
        with self.owner.session_transaction() as s:
            s.update(user_id="human", role="admin")
        self.lead = self.app.test_client()
        self.lead.environ_base["HTTP_X_PM_AGENT_TOKEN"] = "test-lead"
        self.worker = self.app.test_client()
        self.worker.environ_base["HTTP_X_PM_AGENT_TOKEN"] = "test-runner"
        self.pid = self.lead.post("/api/projects", json={"name": "Studio"}).json["data"]["id"]
        self.assignment = dict(projectId=self.pid, sessionId="session")
        self.body = dict(title="题目", goal="汇总", projectId=self.pid)
        self.delivery = dict(work="分类", result="完成", verification="交叉检查", artifact="out.csv")

    def create(self, **overrides):
        response = self.lead.post("/api/tasks", json={**self.body, **overrides})
        self.assertEqual(response.status_code, 201, response.json)
        self.t = response.json["data"]
        self.path = "/api/tasks/" + self.t["id"]

    def act(self, action, status=200, client=None, **data):
        client = client or self.worker
        body = {**self.assignment, "action": action, "version": self.t["version"], **data}
        response = client.post(self.path + "/actions", json=body)
        self.assertEqual(response.status_code, status, response.json)
        if status == 200:
            self.t = response.json["data"]

    def start(self):
        self.create()
        self.act("assign", client=self.lead, agent="Editor")
        self.act("claim")

    def test_approval_roundtrip_and_history(self):
        self.start()
        self.act("milestone", stage="采集", detail="完成抽样", artifact="sample.csv")
        self.act("request", kind="登录", detail="去原应用登录", resume="检查列表")
        approval = self.t["pending"]["id"]
        self.act("deliver", 409, **self.delivery)
        for who in (self.lead, self.worker):
            self.act("approve", 403, client=who, approvalId=approval)
        self.act("approve", 409, client=self.owner, approvalId="wrong")
        self.act("approve", client=self.owner, approvalId=approval)
        self.assertEqual(self.t["state"], "assigned")
        self.act("claim")
        self.act("request", kind="外发", detail="发送明细", resume="核对")
        self.act("deny", 409, client=self.owner, approvalId=approval, detail="拒绝")
        self.act("deny", client=self.owner, approvalId=self.t["pending"]["id"], detail="拒绝")
        self.assertEqual(self.t["state"], "paused")
        events = self.owner.get(self.path).json["data"]["events"]
        self.assertEqual([e["version"] for e in events], list(range(1, 10)))
        self.assertEqual(events[3]["artifact"], "sample.csv")
        self.assertEqual(events[-1]["approval"]["reason"], "拒绝")

    def test_ownership_assignment_and_concurrency(self):
        self.create(projectId=None)
        self.act("assign", 409, client=self.lead, agent="Editor")
        self.act("route", 403, client=self.lead)
        self.act("route", 400, client=self.owner, projectId="missing")
        self.act("route", client=self.owner)
        self.act("assign", client=self.lead, agent="Editor")
        self.act("claim", 403, sessionId="different")
        self.act("claim", 403, projectId="foreign")
        self.act("claim", 409, version=1)
        self.act("claim")
        self.act("pause", detail="缺少数据")
        self.act("assign", client=self.lead, agent="Writer", sessionId="other")
        self.act("claim", 403)
        self.assertEqual(self.worker.get("/api/tasks", query_string=self.assignment).json["data"], [])

    def test_review_followup_and_versions(self):
        self.start()
        self.act("deliver", 400, chart={"points": []}, **self.delivery)
        self.act("deliver", **self.delivery)
        self.assertEqual(self.t["state"], "review")
        self.act("finalize", 403, summary="x", checks="x")
        self.act("return", client=self.lead, detail="补充来源")
        self.act("assign", client=self.lead, agent="Editor")
        self.act("claim")
        self.act("deliver", chart=dict(unit="篇", period="周", source="out.csv",
                                       points=[dict(label="文章", value=2)]), **self.delivery)
        self.act("finalize", client=self.lead, summary="通过", checks="核验")
        self.act("revise", client=self.lead, summary="通过核对", checks="核验", detail="补充")
        self.assertEqual(self.t["report"]["version"], 2)
        old = create_app(self.cfg).test_client()
        old.environ_base["HTTP_X_PM_AGENT_TOKEN"] = "test-lead"
        events = old.get(self.path).json["data"]["events"]
        self.assertEqual(events[-2]["report"]["summary"], "通过")
        self.create(parentId=self.t["id"])

    def test_preview_lives_only_in_detail_history(self):
        self.start()
        self.act("deliver", 400, previewPng="not-a-png", **self.delivery)
        png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
        self.act("deliver", previewPng=png, **self.delivery)
        self.assertNotIn("previewPng", self.t["delivery"])
        self.assertEqual(self.owner.get(self.path).json["data"]["events"][-1]["previewPng"], png)

    def test_private_and_deduplicated(self):
        anon = self.app.test_client()
        with patch.dict(os.environ, PM_AGENT_TOKEN=""):
            self.assertEqual(anon.get("/api/tasks").status_code, 401)
        self.assertEqual(self.owner.get("/api/tasks", headers={"Origin":"https://example.org"}).status_code, 403)
        with patch.dict(os.environ, PM_TASK_WORKER_TOKEN="test-lead"):
            self.assertEqual(self.lead.get("/api/tasks").status_code, 503)
        self.assertEqual(self.worker.get("/api/tasks").status_code, 403)
        self.assertEqual(self.worker.post("/api/tasks", json=self.body).status_code, 403)
        self.create(sourceKey="one")
        self.assertEqual(self.lead.post("/api/tasks", json={**self.body, "sourceKey":"one"}).status_code, 409)
        self.assertEqual(self.owner.delete("/api/projects/" + self.pid).status_code, 409)
        self.create(priority="urgent")
        self.assertEqual(self.lead.get("/api/tasks").json["data"][0]["priority"], "urgent")

    def test_scan(self):
        path = self.root / "notes.md"
        text = "# 工作\n- [ ] 汇总 ^stable\n  - [ ] 子项\n- [x] 结束\n~~~\n- [ ] 示例\n~~~\n> - [ ] 引用"
        path.write_text(text, encoding="utf8")
        items = cli.scan(path)
        self.assertEqual(len(items), 2)
        self.assertIn("工作 > 汇总", items[1]["source"])
        path.write_text("\n" + text.replace("汇总", "renamed"), encoding="utf8")
        self.assertEqual(items[0]["sourceKey"], cli.scan(path)[0]["sourceKey"])

    def test_upgrade_v4_preserves_project(self):
        self.cfg.DB_FILE = str(self.root / "legacy.db")
        db = connect(self.cfg.DB_FILE)
        try:
            with db:
                for migration in MIGRATIONS[:4]:
                    migration(db)
                set_user_version(db, 4)
                db.execute("""INSERT INTO projects(id,name,status,priority,created_at,updated_at,payload_json)
                              VALUES('old','Legacy','planning','high','a','b','{}')""")
        finally:
            db.close()
        client = create_app(self.cfg).test_client()
        client.environ_base["HTTP_X_PM_AGENT_TOKEN"] = "test-lead"
        self.assertEqual(client.get("/api/projects/old").json["data"]["name"], "Legacy")
        self.assertEqual(client.post("/api/tasks", json={**self.body,"projectId":"old"}).status_code, 201)

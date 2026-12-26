"""Run with python -m unittest scripts.test_tasks. Uses only temporary databases."""
import importlib.util
import json
import sqlite3
from contextlib import closing
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from server.mypm.app import create_app
from server.mypm.config import Config
from server.mypm.storage.sqlite_db import connect, MIGRATIONS, set_user_version, migrate
from server.mypm.api.admin_ops import _prepare_snapshot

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
        self.cfg.PILOTDECK_MODE = "self_hosted"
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
        self.body = dict(title="题目", goal="汇总", projectId=self.pid, executionMode="agent")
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

    def test_personal_execution_default_progress_and_report(self):
        self.body.pop("executionMode")
        self.create(projectId=None)
        self.assertEqual(self.t["executionMode"], "owner")
        self.assertTrue(self.t["executionReason"])
        self.assertEqual(self.lead.get(self.path).json["data"]["availableActions"], [])
        self.assertCountEqual(self.owner.get(self.path).json["data"]["availableActions"],
                              ["route", "ownerProgress", "complete", "changeExecution"])
        self.act("ownerProgress", 400, self.owner, detail=" ")
        self.act("ownerProgress", client=self.owner, detail="已确认范围", next="联系作者")
        self.assertEqual(self.t["state"], "unrouted")
        self.act("route", client=self.owner)
        self.act("ownerProgress", 409, self.owner, detail="过期", version=1)
        self.act("ownerProgress", client=self.owner, detail="已整理名单")
        self.assertEqual((self.t["state"], self.t["next"]), ("todo", "联系作者"))
        self.act("complete", client=self.owner, detail="已联系作者")
        self.assertEqual(self.t["state"], "done")
        self.assertTrue(self.t["ownerCompleted"])
        self.assertEqual(self.t["report"]["summary"], "已联系作者")
        self.assertEqual(self.t["sessionId"], "")
        self.assertEqual(self.owner.get(self.path).json["data"]["availableActions"], ["revise"])
        self.act("revise", 403, self.lead, detail="代填", summary="修改", checks="检查")
        self.act("revise", client=self.owner, detail="补充", summary="已回信", checks="已核对")
        events = self.owner.get(self.path).json["data"]["events"]
        self.assertEqual([e["detail"] for e in events if e["action"] == "ownerProgress"],
                         ["已确认范围", "已整理名单"])
        self.assertEqual(events[1]["next"], "联系作者")
        self.assertEqual(events[-2]["report"]["summary"], "已联系作者")
        self.assertEqual(events[-1]["report"]["version"], 2)
        self.assertTrue(all(e["executionMode"] == "owner" for e in events))
        self.assertTrue(all(e["executionReason"] == self.t["executionReason"] for e in events))

    def test_personal_execution_is_not_delegable(self):
        for invalid in ("", None, "auto", ["agent"]):
            response = self.lead.post("/api/tasks", json=dict(self.body, executionMode=invalid))
            self.assertEqual(response.status_code, 400)
        self.create(executionMode="owner", executionReason="本人现场确认")
        self.assertEqual(self.t["executionReason"], "本人现场确认")
        for client in (self.worker, self.lead):
            for action in ("assign", "claim", "sent", "assess", "recover", "request", "milestone",
                           "ownerProgress", "changeExecution", "route", "respond", "complete"):
                self.act(action, 403, client, executionMode="agent", agent="Other", detail="尝试代办")
        for action in ("assign", "assess", "request", "recover", "claim", "sent", "step", "pause"):
            self.act(action, 409, self.owner, agent="Other", detail="代记")
        self.act("changeExecution", 400, self.owner, detail="缺少模式")
        self.act("changeExecution", 400, self.owner, executionMode="agent", detail=" ")
        self.act("changeExecution", 409, self.owner, executionMode="owner", detail="重复")
        self.assertEqual(self.owner.get(self.path).json["data"]["version"], 1)
        self.act("changeExecution", client=self.owner, executionMode="agent", detail="范围已授权")
        self.assertEqual(self.t["executionReason"], "范围已授权")
        self.act("ownerProgress", 409, self.owner, detail="尚未执行")
        self.act("complete", 409, self.owner, detail="不能以本人执行绕过现有流程")
        self.act("changeExecution", client=self.lead, executionMode="owner", detail="需要本人到场")
        self.act("changeExecution", 403, self.lead, executionMode="agent", detail="改回")
        self.assertEqual(self.owner.get(self.path).json["data"]["executionMode"], "owner")

    def test_execution_change_keeps_approval_and_drops_old_assignment(self):
        self.create()
        self.act("assign", client=self.lead, agent="Editor", workspace="/work", codexProjectId="studio")
        self.act("sent", client=self.lead, detail="已确认送达")
        self.act("claim")
        self.act("changeExecution", 409, self.owner, executionMode="owner", detail="仍在执行")
        self.act("request", kind="发布", detail="申请发布", resume="发布内容")
        pending = self.t["pending"]["id"]
        self.act("changeExecution", 409, self.lead, executionMode="owner", detail="待批", approvalId=pending)
        self.act("deny", client=self.owner, approvalId=pending, detail="暂停")
        self.act("clarify", client=self.owner, detail="核对范围")
        self.act("changeExecution", 409, self.lead, executionMode="owner", detail="未核对")
        self.act("respond", client=self.lead, detail="已核对")
        self.act("changeExecution", client=self.lead, executionMode="owner", detail="需要本人确认")
        self.assertEqual(self.t["state"], "paused")
        self.assertEqual(self.t["next"], "")
        for key in ("agent", "sessionId", "workspace", "codexProjectId", "sentAt", "workerTokenId"):
            self.assertFalse(self.t.get(key))
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).status_code, 403)
        self.act("ownerProgress", client=self.owner, detail="已联系")
        self.act("changeExecution", client=self.owner, executionMode="agent", detail="可重新安排")
        self.act("claim", 403)
        self.assertNotIn("sentAt", self.t)
        events = self.owner.get(self.path).json["data"]["events"]
        self.assertEqual(events[1]["sessionId"], "session")
        self.assertEqual(events[5]["approval"]["decision"], "deny")
        self.assertEqual(events[5]["approval"]["id"], pending)
        self.assertEqual(events[-3]["executionMode"], "owner")
        self.assertEqual(events[-1]["executionMode"], "agent")
        self.act("assign", client=self.lead, agent="Writer", sessionId="new")

    def test_personal_tasks_are_separate_from_agent_recommendations(self):
        self.create(priority="low", executionMode="owner")
        low = self.t["id"]
        self.create(priority="urgent", executionMode="owner", projectId=None)
        urgent = self.t["id"]
        snapshot = self.lead.get("/api/tasks/round").json["data"]
        self.assertIsNone(snapshot["recommended"])
        self.assertEqual(snapshot["queues"]["ownerExecution"], [urgent, low])
        self.assertFalse(any(ids for key, ids in snapshot["queues"].items() if key != "ownerExecution"))
        self.act("complete", client=self.owner, detail="已办")
        self.create(priority="low")
        snapshot = self.lead.get("/api/tasks/round").json["data"]
        self.assertEqual(snapshot["recommended"], self.t["id"])
        self.assertEqual(snapshot["queues"]["ready"], [self.t["id"]])
        self.assertEqual(snapshot["queues"]["ownerExecution"], [low])
        self.assertEqual(snapshot["queues"]["done"], [urgent])

    def test_legacy_execution_reads_consistently_without_rewriting_history(self):
        self.start()
        with closing(connect(self.cfg.DB_FILE)) as db, db:
            for table in ("tasks", "task_events"):
                db.execute(f"""UPDATE {table} SET payload_json=json_remove(
                           payload_json, '$.executionMode', '$.executionReason')""")
        task = self.owner.get(self.path).json["data"]
        rows = [task, *task["events"], *self.lead.get("/api/tasks").json["data"],
                self.worker.get("/api/tasks", query_string=self.assignment).json["data"][0]]
        for endpoint in ("board", "round"):
            rows.extend(self.lead.get("/api/tasks/" + endpoint).json["data"]["tasks"])
        for row in rows:
            self.assertEqual((row["executionMode"], row["executionReason"]), ("agent", ""))
        self.act("step", detail="继续")
        with closing(connect(self.cfg.DB_FILE)) as db, db:
            first = db.execute("SELECT payload_json FROM task_events WHERE version=1").fetchone()
            self.assertNotIn("executionMode", json.loads(first[0]))
            # Even an imported inconsistent snapshot must not expose an Owner task to a worker.
            db.execute("UPDATE tasks SET payload_json=json_set(payload_json,'$.executionMode','owner')")
        self.assertEqual(self.worker.get("/api/tasks", query_string=self.assignment).json["data"], [])
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).status_code, 403)
        self.act("step", 403, detail="不应写入")

    def test_observation_does_not_assign_or_grant_worker_access(self):
        self.create()
        self.act("assess", client=self.lead, finding="in_progress",
                 observedSessionId="session", detail="检查已有进度")
        self.assertEqual(self.t["sessionId"], "")
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).status_code, 403)
        snapshot = self.lead.get("/api/tasks/round").json["data"]
        self.assertEqual(snapshot["tasks"][0]["observedSessionId"], "session")
        self.assertIsNone(snapshot["recommended"])
        self.act("recover", client=self.lead, agent="Editor", detail="发现已交付制品", **self.delivery)
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).status_code, 403)
        self.assertEqual(self.owner.get(self.path).json["data"]["events"][1]["observedSessionId"], "session")

    def test_supervisor_round_and_dispatch_receipt(self):
        def queues():
            return self.lead.get("/api/tasks/round").json["data"]["queues"]

        self.create(area="运营", priority="urgent")
        tid = self.t["id"]
        self.act("assess", client=self.lead, finding="in_progress", detail="发现原会话")
        self.assertEqual(queues()["investigate"], [tid])
        self.act("assign", 409, client=self.lead, agent="Other")
        self.act("assess", client=self.lead, finding="open", detail="已核对无并行执行")
        self.act("request", client=self.lead, kind="授权", detail="允许委派", resume="登记")
        self.assertEqual(queues()["approval"], [tid])
        self.act("approve", client=self.owner, approvalId=self.t["pending"]["id"])
        self.assertEqual(queues()["ready"], [tid])
        self.act("assign", client=self.lead, agent="Editor")
        self.assertEqual(queues()["notify"], [tid])
        self.act("sent", 403, detail="self")
        self.act("sent", 403, client=self.lead, sessionId="other", detail="wrong")
        self.act("sent", client=self.lead, detail="message-id")
        self.act("sent", 409, client=self.lead, detail="duplicate")
        self.assertEqual(queues()["awaitClaim"], [tid])
        self.act("claim")
        self.act("request", kind="登录", detail="请登录", resume="继续")
        self.act("approve", client=self.owner, approvalId=self.t["pending"]["id"])
        self.assertEqual(queues()["resume"], [tid])
        self.act("claim")
        with closing(connect(self.cfg.DB_FILE)) as db, db:
            db.execute("""UPDATE tasks SET payload_json=json_set(payload_json, '$.updatedAt',
                        '2020-01-01T00:00:00+00:00')""")
        self.assertEqual(queues()["stale"], [tid])
        self.assertEqual(queues()["running"], [tid])
        self.assertEqual(self.owner.get(self.path).json["data"]["version"], self.t["version"])

    def test_directory_assignment_version_and_history(self):
        path = "/api/tasks/workspaces/" + self.pid
        active = dict(sessionId="session", agent="Editor", responsibility="编辑", status="confirmed")
        candidate = dict(active, sessionId="alt", status="candidate")
        data = dict(version=0, workspace="/work", notesPath="notes", codexProjectId="studio",
                    area="内容", sessions=[active, candidate], evidence="核对过工程目录")
        self.assertEqual(self.lead.put(path, json=dict(data, sessions=[active, active])).status_code, 400)
        self.assertEqual(self.lead.put(path, json=dict(data, workspace="")).status_code, 400)
        first = self.lead.put(path, json=data).json["data"]
        self.assertEqual(first["version"], 1)
        self.assertEqual(self.lead.put(path, json=first).json["data"], first)
        self.assertEqual(self.lead.put(path, json=data).status_code, 409)
        self.create()
        self.act("assign", 409, client=self.lead, agent="Editor", sessionId="alt")
        self.act("assign", 409, client=self.lead, workspaceVersion=0)
        self.act("assign", 409, client=self.lead, workspaceVersion=1, sessionId="alt")
        self.act("assign", 409, client=self.lead, workspaceVersion=1, agent="Other")
        self.act("assign", client=self.lead, workspaceVersion=1)
        self.assertEqual(self.t["agent"], "Editor")
        self.assertEqual(self.t["workspace"], "/work")
        self.owner.put(path, json=dict(first, workspace="/moved"))
        self.assertTrue(self.owner.get(self.path).json["data"]["mappingChanged"])
        self.assertEqual(self.lead.get("/api/tasks/round").json["data"]["queues"]["mappingChanged"], [self.t["id"]])
        self.act("claim", 409)
        history = self.owner.get(path + "/history").json["data"]
        self.assertEqual([v["version"] for v in history], [2, 1])
        self.assertEqual(self.owner.get(self.path).json["data"]["workspace"], "/work")
        self.assertNotIn("notesPath", self.worker.get(self.path, query_string=self.assignment).json["data"])

    def test_milestone_evidence_is_detail_only(self):
        self.start()
        chart = dict(unit="条", period="本周", source="counts.csv", points=[dict(label="校对", value=3)])
        png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
        self.act("milestone", 400, detail="test", previewPng="invalid")
        self.act("milestone", 400, detail="test", chart=dict(chart, points=[]))
        self.act("milestone", detail="校对", effect="修复三处", previewPng=png, chart=chart)
        event = self.owner.get(self.path).json["data"]["events"][-1]
        self.assertEqual((event["effect"], event["chart"], event["previewPng"]), ("修复三处", chart, png))
        for route in ("board", "round"):
            task = self.owner.get("/api/tasks/" + route).json["data"]["tasks"][0]
            self.assertTrue({"previewPng", "chart", "events"}.isdisjoint(task))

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

    def test_restore_v1_project_budget(self):
        path = str(self.root / "legacy-v1.db")
        with closing(connect(path)) as db, db:
            MIGRATIONS[0](db)
            set_user_version(db, 1)
            db.execute("""INSERT INTO projects(id,name,status,priority,created_at,updated_at,payload_json)
                          VALUES('old','Legacy','planning','high','a','b',?)""",
                       (json.dumps({"budget": {"planned": 42}}),))
        self.assertTrue(_prepare_snapshot(path))
        with closing(connect(path)) as db:
            self.assertEqual(db.execute("SELECT budget FROM projects").fetchone()[0], 42)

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

    def test_board_is_scoped_and_excludes_report_bodies(self):
        self.start()
        self.act("deliver", **self.delivery)
        self.act("finalize", client=self.lead, summary="验收", checks="复核")
        done = self.t
        self.create(projectId=None)
        result = self.owner.get("/api/tasks/board", query_string={"projectId": self.pid})
        self.assertEqual(result.status_code, 200)
        board = result.json["data"]
        self.assertEqual(board["projects"], [{"id": self.pid, "name": "Studio"}])
        self.assertEqual(len(board["tasks"]), 1)
        row = board["tasks"][0]
        self.assertEqual(row["id"], done["id"])
        self.assertEqual(row["reportSummary"], "验收")
        self.assertTrue({"delivery", "report", "events", "previewPng"}.isdisjoint(row))
        self.assertEqual(self.owner.get("/api/tasks?state=unknown").status_code, 400)
        self.assertEqual(len(self.owner.get("/api/tasks?state=done").json["data"]), 1)
        self.assertEqual(self.worker.get("/api/tasks/board", query_string=self.assignment).status_code, 403)

    def test_available_actions_match_role_and_current_version(self):
        self.start()
        self.act("request", kind="登录", detail="核对平台", resume="确认结果")
        self.assertEqual(self.owner.get(self.path).json["data"]["availableActions"], ["approve", "deny", "clarify", "complete"])
        self.assertEqual(self.lead.get(self.path).json["data"]["availableActions"], [])
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).json["data"]["availableActions"], [])
        self.act("approve", client=self.owner, approvalId=self.t["pending"]["id"])
        self.assertEqual(self.worker.get(self.path, query_string=self.assignment).json["data"]["availableActions"], ["claim"])

    def test_owner_closes_unrouted_work_without_a_fictitious_assignment(self):
        self.create(projectId=None, sourceKey="existing-publication")
        note = "此前已上线，请将待办标记为完成。"
        for action in ("clarify", "complete"):
            for agent in (self.worker, self.lead):
                self.act(action, 403, agent, detail=note)
            self.act(action, 400, self.owner, detail="   ")
        self.act("clarify", client=self.owner, detail=note)
        self.assertEqual(self.t["state"], "unrouted")
        self.act("assess", 409, self.lead, detail="检查", finding="open")
        self.act("complete", 409, self.owner, version=1, detail=note)
        self.act("complete", client=self.owner, detail=note)
        self.assertEqual(self.t["state"], "done")
        self.assertIsNone(self.t["projectId"])
        self.assertEqual(self.t["sessionId"], "")
        self.assertEqual(self.t["report"]["summary"], note)
        self.assertEqual(self.t["report"]["artifact"], "")
        self.assertEqual(self.t["sourceKey"], "existing-publication")
        self.act("complete", 409, self.owner, detail=note)
        self.act("revise", client=self.lead, detail="校对", summary=note, checks="依据原说明")
        snapshot = self.lead.get("/api/tasks/round").json["data"]
        self.assertEqual(snapshot["queues"]["done"], [self.t["id"]])
        self.assertEqual(snapshot["queues"]["route"], [])
        self.assertEqual(snapshot["queues"]["clarification"], [])
        self.assertIsNone(snapshot["recommended"])
        self.assertEqual(snapshot["tasks"][0]["reportVersion"], 2)

    def test_owner_explanation_never_grants_approval(self):
        self.start()
        self.act("request", kind="登录", detail="请登录", resume="查收")
        pending = self.t["pending"]
        self.act("clarify", 409, self.owner, approvalId="wrong", detail="并未完成")
        self.act("clarify", client=self.owner, approvalId=pending["id"], detail="并未完成，请先核对范围")
        self.assertEqual(self.t["pending"], pending)
        self.assertEqual(self.lead.get(self.path).json["data"]["availableActions"], ["respond"])
        self.act("respond", 403, self.worker, approvalId=pending["id"], detail="自批")
        self.act("respond", 409, self.lead, approvalId="other", detail="已核对")
        self.act("respond", client=self.lead, approvalId=pending["id"], detail="已核对范围")
        self.assertEqual(self.t["pending"], pending)
        self.act("respond", 409, self.lead, approvalId=pending["id"], detail="重复")
        self.act("claim", 409)
        self.act("complete", 409, self.owner, detail="无需登录")
        self.act("complete", client=self.owner, approvalId=pending["id"], detail="无需登录，已完成")
        self.assertIsNone(self.t["pending"])
        self.act("claim", 409)
        events = self.owner.get(self.path).json["data"]["events"]
        self.assertEqual(events[-1]["approval"]["decision"], "complete")
        self.assertEqual(events[-1]["approval"]["id"], pending["id"])
        self.assertEqual(events[-3]["actor"], "owner")
        with closing(connect(self.cfg.DB_FILE)) as db:
            self.assertEqual([r[0] for r in db.execute("SELECT decision FROM task_approvals")], ["complete"])

    def test_owner_notes_before_assignment_on_pause_and_at_review(self):
        self.create()
        self.act("request", client=self.lead, kind="发布", detail="允许发布", resume="通知")
        approval = self.t["pending"]["id"]
        self.act("clarify", client=self.owner, approvalId=approval, detail="内容有误")
        self.act("deny", client=self.owner, approvalId=approval, detail="暂缓")
        self.act("clarify", client=self.owner, detail="先核实进度")
        self.act("assign", 409, self.lead, agent="Writer")
        self.act("respond", client=self.lead, detail="已核实")
        self.act("assign", client=self.lead, agent="Writer")
        self.act("claim")
        self.act("deliver", **self.delivery)
        self.act("clarify", client=self.owner, detail="已交付？")
        self.act("finalize", 409, self.lead, summary="ok", checks="ok")
        self.act("complete", client=self.owner, detail="已核对，完成")
        self.assertEqual(self.t["report"]["artifact"], self.delivery["artifact"])

    def test_directory_crud_and_authenticated_timeline(self):
        for name in ("profiles", "capabilities"):
            endpoint = "/api/agent/" + name
            item = self.lead.post(endpoint, json={"name": "Writer", "description": "Initial"}).json["data"]
            self.assertEqual(self.lead.post(endpoint, json={"id": item["id"], "name": "Other"}).json["data"]["name"], "Writer")
            url = endpoint + "/" + item["id"]
            self.assertEqual(self.lead.patch(url, json={"enabled": False, "name": "Editor"}).status_code, 200)
            self.assertEqual(self.lead.get(endpoint+"?enabled=false").json["total"], 1)
            self.assertEqual(self.lead.get(url).json["data"]["description"], "Initial")
            self.assertEqual(self.lead.delete(url).status_code, 200)
            self.assertEqual(self.lead.get(url).status_code, 404)
        for path in ("/api/agent/runs", "/api/agent/events"):
            self.assertEqual(self.owner.get(path).status_code, 200)
            self.assertEqual(self.app.test_client().get(path).status_code, 401)
            self.assertEqual(self.owner.post(path, json={}).status_code, 401)

    def legacy_snapshot(self):
        """Materialize a populated v5 DB using the historical schema and raw v5 wire records."""
        path = str(self.root / "v5.db")
        with closing(connect(self.cfg.DB_FILE)) as source, closing(connect(path)) as db, db:
            for migration in MIGRATIONS[:5]:
                migration(db)
            set_user_version(db, 5)
            for table in ("projects", "tasks", "task_events"):
                columns = ",".join(row["name"] for row in db.execute(f"PRAGMA table_info({table})"))
                rows = source.execute(f"SELECT {columns} FROM {table}")
                marks = ",".join("?" for _ in columns.split(","))
                db.executemany(f"INSERT INTO {table} VALUES({marks})", rows)
        return path

    def test_populated_v5_upgrade_preserves_history_and_views(self):
        self.start()
        self.act("request", kind="登录", detail="需要授权", resume="继续")
        self.act("approve", client=self.owner, approvalId=self.t["pending"]["id"])
        self.act("claim")
        self.act("deliver", **self.delivery)
        self.act("finalize", client=self.lead, summary="通过", checks="复核")
        self.act("revise", client=self.lead, summary="第二版", checks="复核", detail="补充")
        before = self.owner.get(self.path).json["data"]
        self.create(parentId=self.t["id"])
        self.start()
        self.act("request", kind="审核", detail="新申请", resume="继续")
        path = self.legacy_snapshot()
        self.assertTrue(_prepare_snapshot(path))
        self.cfg.DB_FILE = path
        app = create_app(self.cfg)
        with closing(connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual([r[0] for r in db.execute("SELECT decision FROM task_approvals ORDER BY requested_at")], ["approve", None])
            self.assertEqual([r[0] for r in db.execute("SELECT report_version FROM task_reports ORDER BY report_version")], [1, 2])
            self.assertEqual(db.execute("SELECT count(*) FROM tasks WHERE parent_id IS NOT NULL").fetchone()[0], 1)
            rows = db.execute("SELECT payload_json FROM task_events WHERE task_id=? ORDER BY version", (before["id"],))
            self.assertEqual([json.loads(r[0]) for r in rows], before["events"])
        with app.test_client() as client:
            with client.session_transaction() as session:
                session.update(user_id="human", role="admin")
            self.assertEqual(client.get("/api/tasks/" + before["id"]).json["data"], before)
            self.assertEqual(client.get(self.path).json["data"]["pending"], self.t["pending"])

    def test_v8_upgrade_preserves_tasks_and_rolls_back_on_failure(self):
        self.create(projectId=None, sourceKey="prior-work")
        self.start()
        self.act("request", kind="确认", detail="核实范围", resume="等待回报")
        path = self.legacy_snapshot()
        with closing(connect(path)) as db:
            with db:
                for version in range(6, 9):
                    MIGRATIONS[version - 1](db)
                    set_user_version(db, version)

            def snapshot():
                return [[r[0] for r in db.execute(f"SELECT payload_json FROM {table} ORDER BY rowid")]
                        for table in ("tasks", "task_events")]

            before = snapshot()
            with patch("server.mypm.storage.sqlite_db._task_projections", side_effect=RuntimeError("fail")):
                with self.assertRaisesRegex(RuntimeError, "fail"):
                    migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 8)
            self.assertEqual(snapshot(), before)
            self.assertEqual(db.execute("SELECT approval_id FROM task_approvals").fetchone()[0],
                             self.t["pending"]["id"])
            migrate(db)
            self.assertEqual(snapshot(), before)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            with self.assertRaises(sqlite3.IntegrityError), db:
                db.execute("""UPDATE tasks SET payload_json=json_set(payload_json,'$.state','done')
                              WHERE project_id IS NULL""")

    def test_restore_rejects_shifted_event_numbers(self):
        self.start()
        path = self.legacy_snapshot()
        with closing(connect(path)) as db, db:
            db.execute("UPDATE task_events SET version=version+10")
        self.assertFalse(_prepare_snapshot(path))
        with closing(connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)

    def test_invalid_history_rolls_back_schema_and_task(self):
        self.start()
        with closing(connect(self.legacy_snapshot())) as db:
            with db:
                db.execute("DELETE FROM task_events WHERE version=1")
            with self.assertRaises(RuntimeError):
                migrate(db)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertNotIn("state", [r[1] for r in db.execute("PRAGMA table_xinfo(tasks)")])
            self.assertEqual(json.loads(db.execute("SELECT payload_json FROM tasks").fetchone()[0]), self.t)

        with closing(connect(self.cfg.DB_FILE)) as db, db:
            db.execute("""CREATE TRIGGER fail_event BEFORE INSERT ON task_events BEGIN
                          SELECT RAISE(ABORT,'test rollback'); END""")
        from server.mypm.tasks.service import mutate
        with self.assertRaises(sqlite3.IntegrityError):
            mutate(self.cfg.DB_FILE, self.t["id"], dict(**self.assignment, action="step",
                   version=self.t["version"], detail="rollback"), "worker")
        result = self.owner.get(self.path).json["data"]
        self.assertEqual(result["version"], self.t["version"])
        self.assertEqual(len(result["events"]), self.t["version"])

"""Cloud library boundaries, exercised through HTTP with synthetic data only."""

import json
import os
import sqlite3
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from unittest.mock import patch

from werkzeug.serving import make_server

from scripts.test_skill import CLI, QuietRequests
from server.mypm.app import create_app
from server.mypm.config import Config


class CloudIsolationTests(unittest.TestCase):
    password = "temporary-test-password"
    tokens = "/api/access/tokens"

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        env = patch.dict(
            os.environ,
            PM_ADMIN_TOKEN="legacy-admin",
            PM_AGENT_TOKEN="legacy-lead",
            PM_TASK_WORKER_TOKEN="legacy-worker",
            PM_SECRET_KEY="test-only-" * 4,
        )
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith("PILOTDECK_"):
                del os.environ[key]
        self.config = Config()
        self.config.DEBUG = False
        self.config.DB_FILE = str(Path(root.name) / "legacy.db")
        self.config.PILOTDECK_MODE = "cloud"
        self.config.CLOUD_LOCAL = True
        self.config.CLOUD_DIR = str(Path(root.name) / "cloud")
        self.app = create_app(self.config)

    def data(self, response):
        self.assertIn(response.status_code, (200, 201), response.request.path)
        return response.json["data"]

    def register(self, name):
        client = self.app.test_client()
        body = dict(email=f"{name}@example.com", password=self.password)
        user = self.data(client.post("/api/auth/register", json=body))["user"]
        client.environ_base["HTTP_X_PILOTDECK_LIBRARY"] = user["libraryId"]
        return client

    def issue(self, owner, role="supervisor", project=None):
        body = dict(name="Test agent", role=role, projectId=project)
        issued = self.data(owner.post(self.tokens, json=body))
        agent = self.app.test_client()
        agent.environ_base["HTTP_X_PM_AGENT_TOKEN"] = issued["token"]
        return agent, issued["id"]

    def test_private_database_and_credentials_are_not_inherited(self):
        private = Config()
        private.DB_FILE = self.config.DB_FILE
        legacy = create_app(private).test_client()
        with legacy.session_transaction() as session:
            session.update(user_id="owner", role="admin")
        self.data(
            legacy.post("/api/projects", json={"name": "Existing private project"})
        )
        private_token = self.data(
            legacy.post(self.tokens, json=dict(name="Local", role="supervisor"))
        )["token"]

        self.app = create_app(self.config)
        owner = self.register("alice")
        self.assertEqual(self.data(owner.get("/api/projects")), [])
        self.assertEqual(self.data(owner.get(self.tokens)), [])
        self.assertEqual(self.data(legacy.get("/api/stats"))["total"], 1)
        anon = self.app.test_client()
        for token in (private_token, "legacy-lead", "legacy-worker"):
            headers = {"X-PM-Agent-Token": token}
            self.assertEqual(
                anon.get("/api/agent/me", headers=headers).status_code, 401
            )
        headers = {"X-PM-Token": "legacy-admin"}
        self.assertEqual(
            anon.get("/api/admin/backup", headers=headers).status_code, 404
        )
        meta = self.data(anon.get("/api/meta"))
        self.assertNotIn("projectCount", meta)
        self.assertNotIn("dataLastUpdated", meta)

    def test_switching_accounts_rejects_stale_tab_writes(self):
        alice = self.register("alice")
        bob = self.register("bob")
        header = "HTTP_X_PILOTDECK_LIBRARY"
        self.assertNotEqual(alice.environ_base[header], bob.environ_base[header])
        self.data(alice.post("/api/projects", json={"name": "Alice"}))
        self.assertEqual(alice.post("/api/auth/logout").status_code, 200)
        stale = alice.environ_base.pop(header)
        self.assertEqual(alice.get("/api/projects").status_code, 401)
        login = dict(username="bob@example.com", password=self.password)
        self.data(alice.post("/api/auth/login", json=login))
        response = alice.post(
            "/api/projects",
            json={"name": "Stale tab"},
            headers={"X-PilotDeck-Library": stale},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json["code"], "ACCOUNT_CHANGED")
        self.assertEqual(self.data(bob.get("/api/projects")), [])
        restored = create_app(self.config).test_client()
        self.data(
            restored.post(
                "/api/auth/login", json=dict(login, username="alice@example.com")
            )
        )
        self.assertEqual(
            [p["name"] for p in self.data(restored.get("/api/projects"))], ["Alice"]
        )

    def test_missing_or_mislabeled_library_never_falls_back_or_recreates(self):
        alice, bob = self.register("alice"), self.register("bob")
        lead, _ = self.issue(alice)
        self.data(bob.post("/api/projects", json={"name": "Bob"}))
        header = "HTTP_X_PILOTDECK_LIBRARY"
        root = Path(self.config.CLOUD_DIR).resolve()
        path = root / "libraries" / f"{alice.environ_base[header]}.db"
        self.assertTrue(path.is_file())
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(
                "UPDATE meta SET value=? WHERE key='library_id'",
                (bob.environ_base[header],),
            )

        for defect in ("mislabeled", "missing"):
            with self.subTest(defect=defect):
                if defect == "missing":
                    path.rename(path.with_suffix(".missing"))
                with self.assertLogs(self.app.logger, level="ERROR"):
                    self.assertEqual(alice.get("/api/projects").status_code, 503)
                    self.assertEqual(lead.get("/api/tasks/round").status_code, 503)
                    response = alice.post(
                        "/api/projects", json={"name": "Must not persist"}
                    )
                    self.assertEqual(response.status_code, 503)
                self.assertFalse(Path(self.config.DB_FILE).exists())
                self.assertEqual(path.exists(), defect != "missing")
                self.assertEqual(
                    [p["name"] for p in self.data(bob.get("/api/projects"))], ["Bob"]
                )

    def test_skill_doctor_whoami_and_round_use_the_issuing_library(self):
        alice, bob = self.register("alice"), self.register("bob")
        for owner, name in ((alice, "Alice"), (bob, "Bob")):
            self.data(
                owner.post(
                    "/api/tasks",
                    json=dict(title=name, goal="Review", executionMode="agent"),
                )
            )
        server = make_server("127.0.0.1", 0, self.app, request_handler=QuietRequests)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        env = {
            k: os.environ[k]
            for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP")
            if k in os.environ
        }
        env.update(
            NO_PROXY="*",
            PYTHONUTF8="1",
            PILOTDECK_URL=f"http://127.0.0.1:{server.server_port}",
        )

        def cli(command):
            output = subprocess.check_output(
                [sys.executable, "-B", str(CLI), command],
                cwd=self.config.CLOUD_DIR,
                env=env,
                timeout=20,
            )
            return json.loads(output)

        for owner, name in ((alice, "Alice"), (bob, "Bob")):
            lead, lead_id = self.issue(owner)
            env["PILOTDECK_TOKEN"] = lead.environ_base["HTTP_X_PM_AGENT_TOKEN"]
            self.assertEqual(cli("doctor")["health"], "healthy")
            self.assertEqual(cli("whoami")["id"], lead_id)
            snapshot = cli("round")
            self.assertTrue(snapshot["executionSupported"])
            self.assertEqual([t["title"] for t in snapshot["tasks"]], [name])

    def test_approvals_workspaces_and_reports_stay_in_the_task_library(self):
        alice, bob = self.register("alice"), self.register("bob")
        lead, _ = self.issue(alice)
        other, _ = self.issue(bob)
        pid = self.data(lead.post("/api/projects", json={"name": "Studio"}))["id"]
        workspace = "/api/tasks/workspaces/" + pid
        mapping = dict(version=0, sessions=[], evidence="Verified directory")
        self.data(lead.put(workspace, json=mapping))
        self.assertEqual(self.data(alice.get(workspace + "/history"))[0]["version"], 1)
        self.assertEqual(other.get(workspace + "/history").status_code, 404)
        self.assertEqual(bob.put(workspace, json=mapping).status_code, 404)
        self.assertEqual(
            other.patch("/api/projects/" + pid, json={"name": "Other"}).status_code, 404
        )
        self.assertEqual(self.data(bob.get("/api/stats"))["total"], 0)

        body = dict(title="Check", goal="Review", executionMode="agent", projectId=pid)
        tid = self.data(lead.post("/api/tasks", json=body))["id"]
        path = "/api/tasks/" + tid
        request = dict(
            action="request",
            version=1,
            kind="Approval",
            detail="Review",
            resume="Proceed",
        )
        pending = self.data(lead.post(path + "/actions", json=request))["pending"]
        snapshot = self.data(lead.get("/api/tasks/round"))
        self.assertEqual(snapshot["queues"]["approval"], [tid])
        foreign = self.data(other.get("/api/tasks/round"))
        self.assertEqual(foreign["queues"]["approval"], [])
        self.assertEqual(foreign["workspaces"], [])
        complete = dict(
            action="complete",
            version=2,
            approvalId=pending["id"],
            detail="Already done",
        )
        self.assertEqual(bob.post(path + "/actions", json=complete).status_code, 404)
        self.data(alice.post(path + "/actions", json=complete))
        task = self.data(lead.get(path))
        self.assertEqual(task["report"]["summary"], complete["detail"])
        self.assertEqual(task["events"][-1]["approval"]["id"], pending["id"])
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(self.data(bob.get("/api/tasks/board"))["tasks"], [])
        self.assertEqual(self.data(other.get("/api/tasks/round"))["queues"]["done"], [])

    def test_delegation_approval_and_acceptance_keep_actor_identities(self):
        owner, other = self.register("alice"), self.register("bob")
        owner_id = self.data(owner.get("/api/auth/me"))["user"]["id"]
        project = self.data(owner.post("/api/projects", json={"name": "Studio"}))["id"]
        lead, lead_id = self.issue(owner)
        worker, worker_id = self.issue(owner, "worker", project)
        task = self.data(
            lead.post(
                "/api/tasks",
                json=dict(
                    projectId=project,
                    title="Survey",
                    goal="Summary",
                    executionMode="agent",
                ),
            )
        )
        path = "/api/tasks/" + task["id"]

        def act(client, action, **fields):
            nonlocal task
            body = dict(
                action=action,
                version=task["version"],
                projectId=project,
                sessionId="writer",
                **fields,
            )
            task = self.data(client.post(path + "/actions", json=body))

        act(lead, "assign", agent="Researcher", workerTokenId=worker_id)
        act(worker, "claim")
        act(worker, "milestone", stage="Draft", detail="Ready for review")
        act(worker, "request", kind="Review", detail="Check sample", resume="Finish")
        approval = task["pending"]["id"]
        decision = dict(action="approve", version=task["version"], approvalId=approval)
        for client, status in [(lead, 403), (other, 404)]:
            response = client.post(path + "/actions", json=decision)
            self.assertEqual(response.status_code, status)
        act(owner, "approve", approvalId=approval)
        act(worker, "claim")
        act(
            worker,
            "deliver",
            work="Summarize",
            result="Done",
            verification="Reviewed",
            artifact="summary.md",
        )
        act(lead, "finalize", summary="Accepted", checks="Checked report")
        detail = self.data(owner.get(path))
        self.assertEqual(detail["report"]["summary"], "Accepted")
        events = {event["action"]: event for event in detail["events"]}
        self.assertEqual(events["approve"]["userId"], owner_id)
        self.assertEqual(events["milestone"]["tokenId"], worker_id)
        self.assertEqual(events["finalize"]["tokenId"], lead_id)
        self.assertEqual(other.get(path).status_code, 404)

    def test_worker_binding_audit_and_revocation_are_library_scoped(self):
        alice, bob = self.register("alice"), self.register("bob")
        for owner in (alice, bob):
            self.data(
                owner.post("/api/projects", json=dict(id="studio", name="Studio"))
            )
        lead, lead_id = self.issue(alice)
        worker, worker_id = self.issue(alice, "worker", "studio")
        other, other_id = self.issue(bob, "worker", "studio")
        mixed = {"X-PM-Agent-Token": lead.environ_base["HTTP_X_PM_AGENT_TOKEN"]}
        self.assertEqual(bob.get("/api/projects", headers=mixed).status_code, 401)
        body = dict(
            title="Task", goal="Check", projectId="studio", executionMode="agent"
        )
        task = self.data(lead.post("/api/tasks", json=body))
        actions = "/api/tasks/" + task["id"] + "/actions"
        query = dict(projectId="studio", sessionId="session")
        assign = dict(action="assign", version=1, agent="Editor", **query)
        self.assertEqual(
            lead.post(actions, json=dict(assign, workerTokenId=other_id)).status_code,
            400,
        )
        self.data(lead.post(actions, json=dict(assign, workerTokenId=worker_id)))
        self.assertEqual(
            len(self.data(worker.get("/api/tasks", query_string=query))), 1
        )
        self.assertEqual(self.data(other.get("/api/tasks", query_string=query)), [])
        token = f"{self.tokens}/{lead_id}"
        self.assertEqual(bob.get(token + "/audit").status_code, 404)
        self.assertEqual(bob.post(token + "/revoke").status_code, 404)
        self.assertIn(
            "assign", [row["action"] for row in self.data(alice.get(token + "/audit"))]
        )
        self.assertEqual(self.data(lead.get("/api/agent/me"))["id"], lead_id)
        self.assertEqual(
            [row["id"] for row in self.data(bob.get(self.tokens))], [other_id]
        )
        self.assertEqual(alice.post(token + "/revoke").status_code, 200)
        self.assertEqual(lead.get("/api/agent/me").status_code, 401)
        self.assertEqual(self.data(other.get("/api/agent/me"))["id"], other_id)

    def test_parallel_agents_can_reuse_ids_across_libraries(self):
        barrier = Barrier(2, timeout=10)

        def write(agent, name, count):
            barrier.wait()
            self.data(agent.post("/api/projects", json=dict(id="shared", name=name)))
            task = dict(
                title=name,
                goal="Check",
                sourceKey="same",
                projectId="shared",
                executionMode="agent",
            )
            self.data(agent.post("/api/tasks", json=task))
            for endpoint in ("events", "runs"):
                record = dict(id="record", projectId="shared", title=name)
                self.data(agent.post("/api/agent/" + endpoint, json=record))
            for endpoint in ("profiles", "capabilities"):
                self.data(
                    agent.post(
                        "/api/agent/" + endpoint, json=dict(id="editor", name=name)
                    )
                )
            usage = dict(
                id="usage",
                projectId="shared",
                agentId="editor",
                promptTokens=count,
                totalTokens=count,
                ts="2026-02-06T10:00:00",
            )
            self.data(agent.post("/api/agent/usage", json={"records": [usage]}))

        cases = [
            (self.register("alice"), "Alice", 7),
            (self.register("bob"), "Bob", 19),
        ]
        with ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(write, self.issue(owner)[0], name, count)
                for owner, name, count in cases
            ]
            for job in jobs:
                job.result()
        for owner, name, count in cases:
            for path, key in (
                ("projects", "name"),
                ("tasks", "title"),
                ("agent/events", "title"),
                ("agent/runs", "title"),
                ("agent/profiles", "name"),
                ("agent/capabilities", "name"),
            ):
                rows = self.data(owner.get("/api/" + path))
                self.assertEqual([row[key] for row in rows], [name])
            stats = self.data(owner.get("/api/stats/tokens"))
            self.assertEqual(stats["totals"]["totalTokens"], count)


if __name__ == "__main__":
    unittest.main()

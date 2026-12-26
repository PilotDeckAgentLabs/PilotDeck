"""Regression coverage for owner controls, task handoff, scope and restore."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
from io import BytesIO
from zipfile import ZipFile
import sys
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from server.mypm.api.admin_ops import _prepare_snapshot
from server.mypm.app import create_app
from server.mypm.config import Config
from server.mypm.storage.sqlite_db import connect


class AccessTests(unittest.TestCase):
    url = "/api/access/tokens"

    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        env = patch.dict(os.environ, PM_AGENT_TOKEN="", PM_TASK_WORKER_TOKEN="")
        env.start()
        self.addCleanup(env.stop)
        config = Config()
        config.PILOTDECK_MODE = "self_hosted"
        config.DB_FILE = self.db = str(Path(root.name) / "access.db")
        self.app = create_app(config)
        self.owner = self.app.test_client()
        with self.owner.session_transaction() as session:
            session.update(user_id="owner", role="admin")
        self.project, self.other = [
            self.owner.post("/api/projects", json={"name": name}).json["data"]["id"]
            for name in ("Studio", "Other")
        ]

    def issue(self, role="supervisor", project=None, **options):
        body = dict(name="Named agent", role=role, projectId=project, **options)
        response = self.owner.post(self.url, json=body)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        issued = response.json["data"]
        client = self.app.test_client()
        client.environ_base["HTTP_X_PM_AGENT_TOKEN"] = issued.pop("token")
        return client, issued["id"]

    def test_no_anonymous_fallback_or_owner_impersonation(self):
        anon = self.app.test_client()
        for path in (
            "/api/projects",
            "/api/tasks",
            "/api/agent/me",
            "/api/stats",
            "/api/agent/usage",
            "/api/agent/capabilities",
            "/api/agent/profiles",
            "/api/agent/events",
            "/api/agent/runs",
            self.url,
        ):
            self.assertEqual(anon.get(path).status_code, 401, path)
        self.assertEqual(anon.delete("/api/projects/" + self.project).status_code, 401)
        self.assertTrue(
            anon.get("/api/meta").json["data"]["auth"]["agentTokenRequired"]
        )
        with anon.session_transaction() as session:
            session.update(user_id="viewer", role="user")
        self.assertEqual(anon.get(self.url).status_code, 403)
        self.assertEqual(
            self.owner.post(
                self.url,
                headers={"Origin": "https://invalid.example"},
                json={"name": "x", "role": "worker"},
            ).status_code,
            403,
        )
        lead, key = self.issue()
        for path in (self.url, f"{self.url}/{key}/audit"):
            self.assertEqual(lead.get(path).status_code, 401)
        self.assertEqual(lead.post(self.url, json={}).status_code, 401)
        self.assertEqual(lead.post(f"{self.url}/{key}/revoke").status_code, 401)
        self.assertEqual(lead.get("/api/projects").json["total"], 2)
        self.assertEqual(lead.get("/api/agent/events").status_code, 200)

    def test_digest_identity_usage_and_revocation(self):
        client, key = self.issue(expiresAt="2099-02-03T08:00:00+08:00")
        secret = client.environ_base["HTTP_X_PM_AGENT_TOKEN"]
        response = client.get("/api/agent/me?private=do-not-record")
        identity = response.json["data"]
        self.assertEqual(identity["id"], key)
        self.assertEqual(identity["expiresAt"], "2099-02-03T00:00:00.000000+00:00")
        self.assertNotIn(secret, response.text)
        listing = self.owner.get(self.url)
        self.assertNotIn(secret, listing.text)
        self.assertNotIn("digest", listing.text)
        self.assertTrue(listing.json["data"][0]["lastUsedAt"])
        audit = self.owner.get(f"{self.url}/{key}/audit")
        self.assertNotIn("do-not-record", audit.text)
        self.assertEqual(audit.json["data"][0]["status"], 200)
        with closing(connect(self.db)) as db:
            self.assertNotIn(secret, "\n".join(db.iterdump()))
        revoke = f"{self.url}/{key}/revoke"
        stamp = self.owner.post(revoke).json["data"]["revokedAt"]
        self.assertTrue(stamp)
        self.assertEqual(self.owner.post(revoke).json["data"]["revokedAt"], stamp)
        self.assertEqual(client.get("/api/agent/me").status_code, 401)
        self.assertEqual(client.get("/api/tasks").status_code, 401)
        self.assertEqual(self.owner.post(self.url + "/missing/revoke").status_code, 404)

    def test_workspace_and_round_are_supervisor_scoped(self):
        lead, _ = self.issue(project=self.project)
        worker, _ = self.issue("worker", self.project)
        directory = "/api/tasks/workspaces"
        view = "/api/tasks/round"
        for url in (directory, view):
            self.assertEqual(self.app.test_client().get(url).status_code, 401)
            self.assertEqual(worker.get(url).status_code, 403)
            self.assertEqual(
                lead.get(url + "?projectId=" + self.other).status_code, 403
            )
        mapping = dict(version=0, sessions=[], evidence="pending")
        own = directory + "/" + self.project
        other = directory + "/" + self.other
        self.assertEqual(worker.put(own, json=mapping).status_code, 403)
        self.assertEqual(lead.put(other, json=mapping).status_code, 403)
        self.assertEqual(lead.get(other + "/history").status_code, 403)
        self.assertEqual(lead.put(own, json=mapping).status_code, 200)
        self.owner.post(
            "/api/tasks", json=dict(title="Private", goal="Test", projectId=self.other)
        )
        snapshot = lead.get(view).json["data"]
        self.assertFalse(snapshot["tasks"])
        self.assertEqual(
            [w["projectId"] for w in snapshot["workspaces"]], [self.project]
        )

    def test_downloaded_bundle_installs_offline(self):
        url = "/api/access/skill.zip"
        self.assertEqual(self.app.test_client().get(url).status_code, 401)
        self.assertEqual(self.issue()[0].get(url).status_code, 401)
        root = Path(self.db).parent
        response = self.owner.get(url)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        with ZipFile(BytesIO(response.data)) as bundle:
            for name in bundle.namelist():
                self.assertTrue(
                    name.startswith("pilotdeck-skill/")
                    and name.endswith((".md", ".py"))
                )
            bundle.extractall(root)
        command = [
            sys.executable,
            "-B",
            "pilotdeck-skill/scripts/pilotdeck.py",
            "install",
            "--skills-dir",
            "installed",
        ]
        subprocess.run(command, cwd=root, capture_output=True, check=True)
        self.assertTrue((root / "installed/pilotdeck-skill/SKILL.md").is_file())

    def test_invalid_inputs_and_expiry(self):
        for values in (
            {"name": ""},
            {"name": "x" * 81},
            {"role": "owner"},
            {"projectId": "missing"},
            {"projectId": ""},
            {"expiresAt": "2099-01-01"},
            {"expiresAt": "invalid"},
            {"expiresAt": "2000-01-01T00:00:00Z"},
        ):
            body = {"name": "test", "role": "worker", **values}
            self.assertEqual(self.owner.post(self.url, json=body).status_code, 400)
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        client, _ = self.issue(expiresAt=expires.isoformat())
        with patch(
            "server.mypm.storage.agent_tokens.now",
            return_value=expires.isoformat(timespec="microseconds"),
        ):
            self.assertEqual(client.get("/api/projects").status_code, 401)

    def test_scope_filters_lists_and_blocks_indirect_writes(self):
        client, key = self.issue(project=self.project)
        own = "/api/projects/" + self.project
        other = "/api/projects/" + self.other
        self.assertEqual(client.get("/api/projects").json["total"], 1)
        self.assertEqual(client.get(own).status_code, 200)
        self.assertEqual(client.patch(own, json={"name": "Updated"}).status_code, 200)
        for path in (other, "/api/stats", "/api/agent/profiles", "/api/agent/events"):
            self.assertEqual(client.get(path).status_code, 403)
        for path in (
            "/api/projects",
            "/api/projects/batch",
            "/api/projects/reorder",
            "/api/agent/actions",
        ):
            self.assertEqual(client.post(path, json={}).status_code, 403)
        self.assertEqual(client.delete(own).status_code, 403)
        self.assertEqual(client.patch(other, json={"name": "No"}).status_code, 403)
        work = dict(title="One", goal="Summary")
        for pid in (None, self.other):
            self.assertEqual(
                client.post("/api/tasks", json=dict(work, projectId=pid)).status_code,
                403,
            )
        hidden = self.owner.post(
            "/api/tasks", json=dict(work, projectId=self.other)
        ).json["data"]
        detail = "/api/tasks/" + hidden["id"]
        self.assertEqual(client.get(detail).status_code, 403)
        self.assertEqual(
            client.post(
                detail + "/actions", json=dict(version=1, action="assign")
            ).status_code,
            403,
        )
        self.assertEqual(
            client.get("/api/tasks?projectId=" + self.other).status_code, 403
        )
        self.assertEqual(client.get("/api/tasks").json["data"], [])
        board = client.get("/api/tasks/board").json["data"]
        self.assertEqual(
            board, {"tasks": [], "projects": [{"id": self.project, "name": "Updated"}]}
        )
        self.assertTrue(
            any(
                row["status"] == 403
                for row in self.owner.get(f"{self.url}/{key}/audit").json["data"]
            )
        )
        self.assertEqual(self.owner.delete(own).status_code, 200)
        self.assertEqual(client.get("/api/agent/me").status_code, 401)

    def test_named_worker_receipts_and_human_only_approval(self):
        lead, lead_id = self.issue(project=self.project)
        worker, worker_id = self.issue("worker", self.project)
        second, _ = self.issue("worker", self.project)
        _, wrong_id = self.issue("worker", self.other)
        self.assertEqual(worker.get("/api/projects").status_code, 403)
        task = lead.post(
            "/api/tasks", json=dict(title="A", goal="B", projectId=self.project, executionMode="agent")
        ).json["data"]
        path = "/api/tasks/" + task["id"]
        actions = path + "/actions"
        query = dict(projectId=self.project, sessionId="session")
        assign = dict(action="assign", version=1, agent="Studio", **query)
        for invalid in (wrong_id, lead_id, "missing"):
            self.assertEqual(
                lead.post(
                    actions, json=dict(assign, workerTokenId=invalid)
                ).status_code,
                400,
            )
        self.assertEqual(
            lead.post(actions, json=dict(assign, workerTokenId=worker_id)).status_code,
            200,
        )
        self.assertEqual(
            len(worker.get("/api/tasks", query_string=query).json["data"]), 1
        )
        self.assertEqual(second.get("/api/tasks", query_string=query).json["data"], [])
        self.assertEqual(second.get(path, query_string=query).status_code, 403)
        claim = dict(action="claim", version=2, tokenId=lead_id, **query)
        self.assertEqual(second.post(actions, json=claim).status_code, 403)
        self.assertEqual(worker.post(actions, json=claim).status_code, 200)
        request = dict(
            action="request",
            version=3,
            kind="login",
            detail="Need access",
            resume="Check",
            **query,
        )
        pending = worker.post(actions, json=request).json["data"]["pending"]
        approve = dict(action="approve", version=4, approvalId=pending["id"])
        for agent in (worker, lead):
            self.assertEqual(agent.post(actions, json=approve).status_code, 403)
        self.assertEqual(
            self.owner.post(
                actions,
                json=approve,
                headers={
                    "X-PM-Agent-Token": lead.environ_base["HTTP_X_PM_AGENT_TOKEN"]
                },
            ).status_code,
            403,
        )
        self.assertEqual(self.owner.post(actions, json=approve).status_code, 200)
        events = self.owner.get(path).json["data"]["events"]
        self.assertEqual(
            [e.get("tokenId") for e in events],
            [lead_id, lead_id, worker_id, worker_id, None],
        )
        audit = self.owner.get(f"{self.url}/{worker_id}/audit").json["data"]
        self.assertIn("claim", [a["action"] for a in audit])

    def test_restore_does_not_reactivate_credentials(self):
        agent, _ = self.issue()
        self.assertEqual(agent.get("/api/agent/me").status_code, 200)
        self.assertTrue(_prepare_snapshot(self.db))
        self.assertEqual(agent.get("/api/agent/me").status_code, 401)
        self.assertEqual(len(self.owner.get(self.url).json["data"]), 1)

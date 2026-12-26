"""Run the installed Skill against an isolated loopback server and temporary DB."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from werkzeug.serving import make_server, WSGIRequestHandler

from server.mypm.app import create_app
from server.mypm.config import Config


CLI = Path(__file__).resolve().parents[1] / "pilotdeck-skill/scripts/pilotdeck.py"


class QuietRequests(WSGIRequestHandler):
    def log_request(self, *args):
        pass


class SkillTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("PM_", "PILOTDECK_"))
        }
        self.env.update(CODEX_HOME=str(self.root), NO_PROXY="*", PYTHONUTF8="1")
        self.cli = CLI
        self.skill = self.root / "skills/pilotdeck-skill"

    def run_cli(self, *args, body=None, error=None, env=None):
        result = subprocess.run(
            [sys.executable, "-B", str(self.cli), *args],
            env={**self.env, **(env or {})},
            input=json.dumps(body).encode() if body is not None else b"",
            capture_output=True,
            cwd=self.root,
            timeout=20,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr.decode())
            self.assertFalse(result.stdout)
            return
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return json.loads(result.stdout)

    def test_offline_install_upgrade_and_legacy_scan(self):
        self.assertEqual(Path(self.run_cli("install")["directory"]), self.skill)
        self.assertEqual(self.run_cli("install")["updated"], 0)
        parent = self.root / "other skills"
        self.run_cli("install", "--skills-dir", str(parent))
        self.assertTrue((parent / "pilotdeck-skill/SKILL.md").is_file())
        extra = self.skill / "local.md"
        extra.write_text("keep")
        (self.skill / "SKILL.md").write_text("custom")
        self.run_cli("install", error="--upgrade")
        self.assertEqual((self.skill / "SKILL.md").read_text(), "custom")
        self.assertEqual(self.run_cli("install", "--upgrade")["updated"], 1)
        self.assertEqual(extra.read_text(), "keep")
        note = self.root / "今日.md"
        note.write_text("# 选题\n- [ ] 复核 ^key\n- [x] 已读", encoding="utf-8")
        self.cli = self.skill / "scripts/pilotdeck.py"
        self.assertEqual(self.run_cli("scan", str(note), "--count"), 1)
        self.cli = self.skill / "scripts/tasks.py"
        self.assertEqual(self.run_cli("scan", str(note))[0]["title"], "复核 ^key")

    def test_local_guards(self):
        self.run_cli("whoami", error="PILOTDECK_TOKEN")
        self.run_cli("inbox", "--worker", error="--project")
        self.run_cli("project", "wrong-target", error="does not take a target")
        self.run_cli(
            "act",
            "0" * 32,
            "--session",
            "wrong",
            body={"sessionId": "thread"},
            error="不一致",
        )
        self.run_cli(
            "update-project", "demo", body={"name": "demo"}, error="ifUpdatedAt"
        )
        for base in (
            "http://example.invalid",
            "https://user@example.invalid",
            "https://example.invalid/?x",
        ):
            self.run_cli("doctor", env={"PILOTDECK_URL": base}, error="HTTPS")

    def start_server(self):
        config = Config()
        config.DB_FILE = str(self.root / "pilotdeck.db")
        app = create_app(config)
        server = make_server("127.0.0.1", 0, app, request_handler=QuietRequests)
        thread = Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.env["PILOTDECK_URL"] = f"http://127.0.0.1:{server.server_port}"
        self.owner = app.test_client()
        with self.owner.session_transaction() as session:
            session.update(user_id="human", role="admin")

    def issue(self, role, project=None):
        response = self.owner.post(
            "/api/access/tokens", json=dict(name=role, role=role, projectId=project)
        )
        self.assertEqual(response.status_code, 201)
        return response.json["data"]

    def test_checklist_round_and_historical_delivery(self):
        self.run_cli("install")
        self.cli = self.skill / "scripts/pilotdeck.py"
        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "Studio"})["id"]
        self.run_cli(
            "set-workspace",
            pid,
            body=dict(version=0, sessions=[], notesPath="Studio.md", evidence="查阅"),
        )
        self.assertEqual(self.run_cli("workspace-history", pid)[0]["version"], 1)
        export = subprocess.check_output(
            [sys.executable, "-B", str(self.cli), "workspaces", "--markdown"],
            env=self.env,
        )
        self.assertIn("Studio.md", export.decode())
        original = "# Studio\n- [ ] regular\n## 高优先级\n- [ ] published ^story\n"
        note = self.root / "plan.md"
        note.write_text(original, encoding="utf8")

        def check():
            return self.run_cli("round", str(note))["checklist"][0]

        item = check()
        self.assertEqual(item["match"], "unmatched")
        self.assertEqual(item["projectHints"], [pid])
        self.assertEqual(item["priorityHint"], "high")
        tid = self.run_cli(
            "create",
            "--project",
            pid,
            body=dict(
                title="published",
                goal="verify",
                sourceKey=item["sourceKey"],
                sourceDigest=item["sourceDigest"],
            ),
        )["id"]
        self.assertEqual(check()["match"], "tracked")
        self.run_cli(
            "act",
            tid,
            body=dict(
                action="recover",
                version=1,
                detail="checked archive",
                agent="writer",
                sessionId="previous",
                work="wrote",
                result="published",
                artifact="post.md",
                verification="read",
            ),
        )
        self.assertEqual(check()["state"], "review")
        self.run_cli(
            "act",
            tid,
            body=dict(
                action="finalize", version=2, summary="accepted", checks="verified"
            ),
        )
        self.assertEqual(
            [e["action"] for e in self.run_cli("get", tid)["events"]],
            ["create", "recover", "finalize"],
        )
        self.assertEqual(check()["match"], "cleanup_review")
        self.assertEqual(note.read_text(encoding="utf8"), original)
        for changed, expected in (
            (original.replace("published", "changed"), "changed"),
            (original + "- [ ] other ^story", "duplicate"),
            (original + "  - [ ] child", "check_context"),
        ):
            note.write_text(changed, encoding="utf8")
            self.assertEqual(check()["match"], expected)

    def test_handoff_and_png(self):
        import base64

        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "A"})["id"]
        tid = self.run_cli(
            "create", "--project", pid, body=dict(title="test", goal="review")
        )["id"]
        self.run_cli(
            "act", tid, body=dict(action="assign", version=1, sessionId="a", agent="a")
        )
        message = self.run_cli(
            "handoff", tid, body=dict(scope="edit", stop="publish", replyTo="lead")
        )
        self.assertFalse(message["sent"])
        self.assertEqual(message["assignment"]["version"], 2)
        self.assertEqual(self.run_cli("round")["queues"]["notify"], [tid])
        query = ("--project", pid, "--session", "a")
        self.run_cli(
            "act", tid, *query, body=dict(action="sent", version=2, detail="receipt")
        )
        self.run_cli("handoff", tid, body={}, error="重复")
        self.run_cli("act", tid, *query, body=dict(action="claim", version=3))
        png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
        path = self.root / "demo.png"
        path.write_bytes(base64.b64decode(png))
        self.run_cli(
            "act",
            tid,
            *query,
            "--png",
            str(path),
            body=dict(action="milestone", version=4, detail="preview"),
        )
        self.assertEqual(self.run_cli("get", tid)["events"][-1]["previewPng"], png)

    def test_installed_client_lifecycle(self):
        self.run_cli("install")
        self.cli = self.skill / "scripts/pilotdeck.py"
        self.start_server()
        lead = self.issue("supervisor")
        self.env["PILOTDECK_TOKEN"] = lead["token"]
        check = self.run_cli("doctor")
        self.assertEqual(check["health"], "healthy")
        self.assertEqual(check["identity"]["id"], lead["id"])
        self.assertNotIn("token", check["identity"])
        project = self.run_cli("project", body={"name": "Research"})["id"]
        revision = self.run_cli("get-project", project)["updatedAt"]
        self.run_cli(
            "update-project",
            project,
            body={"ifUpdatedAt": revision, "priority": "high"},
        )
        self.assertEqual(self.run_cli("projects")[0]["priority"], "high")
        worker = self.issue("worker", project)
        worker_env = {"PILOTDECK_TOKEN": worker["token"]}
        identity = self.run_cli("whoami", env=worker_env)
        self.assertEqual(identity["role"], "worker")
        context = ("--worker", "--project", project, "--session", "test-thread")
        task = self.run_cli(
            "create",
            "--project",
            project,
            body={"title": "Analysis", "goal": "Compare"},
        )
        tid = task["id"]
        self.assertEqual(self.run_cli("recommend")["id"], tid)
        self.run_cli(
            "act",
            tid,
            body=dict(
                action="assign",
                version=1,
                agent="Writer",
                workerTokenId=identity["id"],
                sessionId="test-thread",
            ),
        )
        self.assertEqual(self.run_cli("inbox", *context, env=worker_env)[0]["id"], tid)

        def act(action, version, **kwargs):
            return self.run_cli(
                "act",
                tid,
                *context,
                env=worker_env,
                body=dict(action=action, version=version, **kwargs),
            )

        act("claim", 2)
        act("request", 3, kind="login", detail="please sign in", resume="review")
        request = self.run_cli("approvals", "--project", project)[0]
        self.assertEqual(request["taskId"], tid)
        approval = self.owner.post(
            f"/api/tasks/{tid}/actions",
            json=dict(action="approve", approvalId=request["id"], version=4),
        )
        self.assertEqual(approval.status_code, 200)
        act("claim", 5)
        act(
            "deliver",
            6,
            work="compared",
            result="two items",
            artifact="report.csv",
            verification="read",
        )
        self.run_cli(
            "act",
            tid,
            body=dict(action="finalize", version=7, summary="ok", checks="verified"),
        )
        self.run_cli(
            "act",
            tid,
            body=dict(
                action="revise",
                version=8,
                summary="reviewed",
                checks="verified",
                detail="edit",
            ),
        )
        self.assertEqual(self.run_cli("approvals"), [])
        self.assertEqual(self.run_cli("reports")[0]["version"], 2)
        self.assertEqual(self.run_cli("report", tid)["summary"], "reviewed")
        self.assertEqual(
            self.run_cli("report", tid, "--revision", "1")["summary"], "ok"
        )
        self.run_cli("report", tid, "--revision", "3", error="版本")
        self.owner.post(f"/api/access/tokens/{lead['id']}/revoke")
        self.run_cli("whoami", error="HTTP 401")

    def test_legacy_credentials_and_no_fallback(self):
        with patch.dict(
            os.environ, PM_AGENT_TOKEN="lead", PM_TASK_WORKER_TOKEN="runner"
        ):
            self.start_server()
            self.env.update(PM_AGENT_TOKEN="lead", PM_TASK_WORKER_TOKEN="runner")
            self.assertEqual(self.run_cli("whoami")["role"], "supervisor")
            self.assertEqual(self.run_cli("whoami", "--worker")["role"], "worker")
            self.run_cli("whoami", env={"PILOTDECK_TOKEN": "invalid"}, error="HTTP 401")

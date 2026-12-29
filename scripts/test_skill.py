"""Run the installed Skill against an isolated loopback server and temporary DB."""

import importlib.util
from http.client import IncompleteRead
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from werkzeug.serving import make_server, WSGIRequestHandler

from server.mypm.app import create_app
from server.mypm.config import Config


CLI = Path(__file__).resolve().parents[1] / "pilotdeck-skill/scripts/pilotdeck.py"


class QuietRequests(WSGIRequestHandler):
    def log_request(self, *args):
        pass


class RoundTransportTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("skill_cli", CLI)
        self.cli = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules), patch.object(
            sys, "path", [str(CLI.parent), *sys.path]
        ):
            spec.loader.exec_module(self.cli)
        self.stderr = StringIO()
        for change in (
            patch.dict(
                os.environ,
                PILOTDECK_TOKEN="private",
                PILOTDECK_URL="https://example.invalid",
            ),
            patch.object(sys, "stderr", self.stderr),
            patch.object(sys, "argv", ["cli", "round", "--project", "private"]),
            patch.object(self.cli.time, "sleep"),
        ):
            change.start()
            self.addCleanup(change.stop)
        opener = patch.object(self.cli, "build_opener")
        self.request = opener.start().return_value.open
        self.addCleanup(opener.stop)

    def snapshot(self):
        return BytesIO(
            b'{"success":true,"data":{"tasks":[],"queues":{"ownerExecution":[]}}}'
        )

    def test_transient_failure_retries_same_scoped_get_once(self):
        for error in (
            URLError(ConnectionResetError("private")),
            IncompleteRead(b"private"),
            URLError(socket.gaierror(socket.EAI_AGAIN, "private")),
        ):
            with self.subTest(error=type(error).__name__):
                self.request.reset_mock()
                self.request.side_effect = [error, self.snapshot()]
                self.assertTrue(self.cli.run()["executionSupported"])
                self.assertEqual(self.request.call_count, 2)
                for opened in self.request.call_args_list:
                    req = opened.args[0]
                    self.assertEqual(req.get_method(), "GET")
                    self.assertEqual(req.selector, "/api/tasks/round?projectId=private")
                    self.assertIsNone(req.data)
                    self.assertEqual(opened.kwargs["timeout"], 12)
        self.assertIn("stage=request attempt=1", self.stderr.getvalue())
        self.assertNotIn("private", self.stderr.getvalue())

    def test_retry_exhaustion_is_sanitized(self):
        self.request.side_effect = TimeoutError("private")
        with self.assertRaises(SystemExit) as exit_info:
            self.cli.main()
        self.assertEqual(self.request.call_count, 2)
        self.assertRegex(
            str(exit_info.exception),
            r"stage=request attempt=2 elapsed_ms=\d+ error=TimeoutError$",
        )
        self.assertNotIn("private", self.stderr.getvalue() + str(exit_info.exception))

    def test_http_tls_invalid_response_and_local_failures_do_not_retry(self):
        for response, expected in (
            (HTTPError("private", 401, "private", {}, None), "HTTP 401"),
            (HTTPError("private", 403, "private", {}, None), "HTTP 403"),
            (HTTPError("private", 302, "private", {}, None), "HTTP 302"),
            (URLError(ssl.SSLCertVerificationError("private")), "SSLCertVerificationError"),
            (BytesIO(b'{"private":'), "stage=decode"),
            (BytesIO(b'{"success":false,"error":"private"}'), "stage=validation"),
            (BytesIO(b'{"success":true,"data":{}}'), "stage=filter"),
        ):
            with self.subTest(expected=expected):
                self.request.reset_mock()
                self.stderr.seek(0)
                self.stderr.truncate()
                self.request.side_effect = [response]
                with self.assertRaises(SystemExit) as exit_info:
                    self.cli.main()
                message = self.stderr.getvalue() + str(exit_info.exception)
                self.assertIn(expected, message)
                self.assertNotIn("private", message)
                self.assertEqual(self.request.call_count, 1)
        self.request.reset_mock()
        self.request.side_effect = [self.snapshot()]
        with patch.object(sys, "argv", ["cli", "round", "private.md"]), patch.object(
            self.cli, "reconcile", side_effect=TimeoutError("private")
        ):
            with self.assertRaisesRegex(SystemExit, "stage=checklist") as exit_info:
                self.cli.main()
        self.assertNotIn("private", str(exit_info.exception))
        self.assertEqual(self.request.call_count, 1)

    def test_create_preflight_and_writes_never_retry(self):
        self.request.side_effect = ConnectionResetError("private")
        for command, method in (("create", "GET"), ("project", "POST")):
            self.request.reset_mock()
            with patch.object(sys, "argv", ["cli", command]), patch.object(
                self.cli, "read_body", return_value={}
            ):
                with self.assertRaises(SystemExit):
                    self.cli.main()
            self.assertEqual(self.request.call_count, 1)
            self.assertEqual(self.request.call_args.args[0].get_method(), method)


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

    def test_execution_hints_and_stable_sources(self):
        from hashlib import sha256

        note = self.root / "check.md"
        original = "# 工作\n- [ ] 资料\n  - [ ] 核对表格\n  - [ ] 核对摘要 ^stable\n"
        note.write_text(original, encoding="utf-8")
        previous = self.run_cli("scan", str(note))
        namespace = os.path.normcase(str(note.resolve()))
        for item, identity in zip(
            previous,
            (
                [namespace, ["工作"], "资料"],
                [namespace, ["工作", "资料"], "核对表格"],
                [namespace, "stable"],
            ),
        ):
            self.assertEqual(
                item["sourceKey"],
                sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest(),
            )
            digest = json.dumps([item["context"], item["original"]], ensure_ascii=False)
            self.assertEqual(item["sourceDigest"], sha256(digest.encode()).hexdigest())

        changed = original.replace("资料", "[oWneR] 资料").replace(
            "核对表格", "【智能体】核对表格"
        )
        note.write_text(changed, encoding="utf-8")
        for old, new in zip(previous, self.run_cli("scan", str(note))):
            self.assertEqual(old["sourceKey"], new["sourceKey"])
            self.assertEqual(old["sourceDigest"], new["sourceDigest"])
            self.assertNotEqual(old["sourceDigest"], new["legacySourceDigest"])
            self.assertEqual(new["executionMode"], "owner")
            self.assertEqual(new["original"], changed.splitlines()[new["line"] - 1])

        entries = [
            ("[aGeNt] 整理月报", "agent", True),
            ("[代理] 核对周报", "agent", True),
            ("[本人] 阅读周报", "owner", True),
            ("[Agent] [Owner] 核对任务", "owner", True),
            ("[Agent] 请先登录并审批", "owner", True),
            ("[Agent] 服务端由本人负责", "owner", True),
            ("[Agent] 目标不明确，待补充", "owner", True),
            ("[Agent] Missing permission", "owner", True),
            ("整理月度清单", "owner", False),
            ("只读核对已授权的本地附件，输出差异表", "agent", False),
            ("[Agent](local.md) 不是主导标记", "owner", False),
        ]
        text = "\n".join("- [ ] " + title for title, _, _ in entries)
        note.write_text(text, encoding="utf-8")
        rows = self.run_cli("scan", str(note))
        self.assertEqual(len(entries), len(rows))
        for item, (_, mode, explicit) in zip(rows, entries):
            self.assertEqual(item["executionMode"], mode, item["original"])
            self.assertEqual(item["executionExplicit"], explicit)
            self.assertTrue(item["executionReason"] and item["executionNext"])
        self.assertEqual(note.read_text(encoding="utf-8"), text)

    def test_round_requires_server_execution_support(self):
        spec = importlib.util.spec_from_file_location(
            "local_tasks", CLI.with_name("tasks.py")
        )
        local = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(local)
        for queues, fields in (
            ({}, {"executionMode": "agent"}),
            ({"ownerExecution": []}, {}),
            ({"ownerExecution": []}, {"executionMode": "unknown"}),
        ):
            snapshot = dict(
                tasks=[dict(id="opaque", state="todo", **fields)],
                queues=dict(ready=["opaque"], notify=["opaque"], **queues),
                recommended="opaque",
                checklist=[{"executionMode": "agent"}],
            )
            local.filter_round(snapshot)
            self.assertFalse(snapshot["executionSupported"])
            self.assertIsNone(snapshot["recommended"])
            self.assertEqual(snapshot["queues"]["notify"], [])
            self.assertEqual(snapshot["checklist"][0]["executionMode"], "owner")
        for queues, supported in (({}, False), ({"ownerExecution": []}, True)):
            snapshot = dict(tasks=[], queues=dict(ready=[], **queues))
            local.filter_round(snapshot)
            self.assertEqual(snapshot["executionSupported"], supported)

    def test_owner_control_and_recommendation(self):
        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "Studio"})["id"]
        default = self.run_cli(
            "create",
            "--project",
            pid,
            body=dict(title="确认目标", goal="确定范围", priority="urgent"),
        )
        self.assertEqual(default["executionMode"], "owner")
        self.assertIsNone(self.run_cli("recommend"))
        self.run_cli("handoff", default["id"], body={}, error="Owner")
        agent = self.run_cli(
            "create",
            "--project",
            pid,
            body=dict(
                title="整理附件",
                goal="汇总反馈",
                executionMode="agent",
                executionReason="已获只读授权",
            ),
        )
        self.assertEqual(self.run_cli("recommend")["id"], agent["id"])
        changed = self.run_cli(
            "act",
            agent["id"],
            body=dict(
                action="changeExecution",
                executionMode="owner",
                version=1,
                detail="需要本人确认来源",
            ),
        )
        self.assertEqual(changed["executionMode"], "owner")
        self.assertEqual(changed["executionReason"], "需要本人确认来源")
        self.assertIsNone(self.run_cli("recommend"))
        self.assertEqual(
            set(self.run_cli("round")["queues"]["ownerExecution"]),
            {default["id"], agent["id"]},
        )
        for action in ("ownerProgress", "changeExecution"):
            self.run_cli(
                "act",
                agent["id"],
                body=dict(
                    action=action, executionMode="agent", version=2, detail="test"
                ),
                error="HTTP 403",
            )

    def test_marker_only_handover_and_legacy_server_guard(self):
        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "Studio"})["id"]
        note = self.root / "private-local.md"
        title = "只读核对已授权的本地调查表，输出差异清单"

        def source(tag="", parent="", suffix=""):
            note.write_text(
                f"- [ ] {parent}周报\n  - [ ] {tag}{title}{suffix} ^weekly\n",
                encoding="utf8",
            )
            return self.run_cli("round", str(note))

        item = source()["checklist"][1]
        body = dict(
            projectId=pid,
            title=title,
            goal="核对差异",
            sourceKey=item["sourceKey"],
            sourceDigest=item["sourceDigest"],
            executionMode="agent",
        )
        unsupported = dict(queues=dict(ready=[]), tasks=[], workspaces=[])
        with patch(
            "server.mypm.tasks.routes.supervisor_round", return_value=unsupported
        ):
            self.assertFalse(self.run_cli("round", str(note))["executionSupported"])
            self.run_cli(
                "create", body={**body, "executionMode": "owner"}, error="已停止建档"
            )
        self.assertEqual(self.run_cli("tasks"), [])
        tid = self.run_cli("create", body=body)["id"]
        self.assertEqual(source()["recommended"], tid)
        for snapshot in (source("[Owner] "), source("[Agent] ", "[本人] ")):
            self.assertEqual(snapshot["checklist"][1]["match"], "tracked")
            self.assertIsNone(snapshot["recommended"])
            self.assertIn(tid, snapshot["queues"]["ownerExecution"])
        self.run_cli(
            "act",
            tid,
            body=dict(
                action="changeExecution",
                version=1,
                executionMode="owner",
                detail="由本人先核对调查范围",
            ),
        )
        self.assertIsNone(source("[Agent] ")["recommended"])
        self.assertEqual(
            self.owner.post(
                f"/api/tasks/{tid}/actions",
                json=dict(
                    action="changeExecution",
                    version=2,
                    executionMode="agent",
                    detail="已核实范围，交回执行方",
                ),
            ).status_code,
            200,
        )
        resumed = source("[Agent] ")
        self.assertEqual(resumed["recommended"], tid)
        self.assertEqual(resumed["checklist"][1]["match"], "tracked")
        edited = source("[Agent] ", suffix="及统计结果")
        self.assertEqual(edited["checklist"][1]["match"], "changed")
        self.assertIsNone(edited["recommended"])
        self.assertEqual(len(self.run_cli("tasks")), 1)

    def test_verified_context_only_resolves_soft_gaps(self):
        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "Studio"})["id"]
        note = self.root / "inputs.md"
        text = (
            "- [ ] 整理素材清单 ^materials\n"
            "- [ ] 核对表格\n"
            "- [ ] 登录账户\n"
            "- [ ] [Owner] 复核月报\n"
            "- [ ] [Owner] [Agent] 汇总摘要\n"
            "- [ ] [Agent] 输入数据缺失\n"
        )
        note.write_text(text, encoding="utf8")
        rows = self.run_cli("scan", str(note))
        self.assertEqual(
            [entry["executionNeedsReview"] for entry in rows],
            [True, True, False, False, False, False],
        )
        ids = []
        proof = "主管已核实授权与范围，只读核对本周数据，交付差异表。"
        for i, item in enumerate(rows):
            task = self.run_cli(
                "create",
                "--project",
                pid,
                body=dict(
                    title=item["title"],
                    goal="核查",
                    sourceKey=item["sourceKey"],
                    sourceDigest=item["sourceDigest"],
                    executionMode="agent",
                    executionReason="" if i == 1 else proof,
                ),
            )
            ids.append(task["id"])
        snapshot = self.run_cli("round", str(note))
        self.assertEqual(snapshot["queues"]["ready"], ids[:1])
        self.assertEqual(set(snapshot["queues"]["ownerExecution"]), set(ids[1:]))
        first = snapshot["checklist"][0]
        self.assertEqual(first["executionMode"], "agent")
        self.assertEqual(first["sourceExecutionMode"], "owner")
        self.assertEqual(first["executionReason"], proof)
        self.assertFalse(first["executionNeedsReview"])
        self.assertTrue(snapshot["checklist"][1]["executionNeedsReview"])
        for revised in (
            text.replace("整理素材清单", "整理新一批素材清单"),
            text.replace("整理素材清单", "[Owner] 整理素材清单"),
            text + "- [ ] 再核对 ^materials\n",
        ):
            note.write_text(revised, encoding="utf8")
            self.assertIsNone(self.run_cli("round", str(note))["recommended"])

        # A pre-existing Agent task can gain context without a new task or mode change.
        note.write_text(text, encoding="utf8")
        assessment = dict(action="assess", detail="核对资料范围", executionReason=proof, version=1)
        self.run_cli("act", ids[1], body=dict(assessment, finding="uncertain"), error="HTTP 400")
        checked = self.run_cli("act", ids[1], body=dict(assessment, finding="open"))
        self.assertEqual(checked["executionMode"], "agent")
        self.assertEqual(checked["executionReason"], proof)
        self.assertEqual(self.run_cli("round", str(note))["queues"]["ready"], ids[:2])
        note.write_text(text.replace("核对表格", "[Owner] 核对表格"), encoding="utf8")
        self.assertEqual(self.run_cli("round", str(note))["queues"]["ready"], ids[:1])

    def test_round_source_holds_and_legacy_identity(self):
        self.start_server()
        self.env["PILOTDECK_TOKEN"] = self.issue("supervisor")["token"]
        pid = self.run_cli("project", body={"name": "Studio"})["id"]
        note = self.root / "local.md"
        lines = [
            "[Owner] 保留给本人",
            "[Agent] 整理汇报提纲",
            "[Agent] 核对旧键",
            "[Agent] 汇总明细 ^anchor",
            "[Agent] 校对副本",
            "[Agent] 待匹配资料",
            "[Agent] 汇总主表",
            "[Agent] 核对手册",
            "[Agent] 检查数据源",
            "[Agent] 复核质量",
            "[Agent] 校对附录",
        ]

        def save(entries):
            note.write_text(
                "\n".join("- [ ] " + line for line in entries), encoding="utf-8"
            )

        save(lines)
        rows = self.run_cli("scan", str(note))
        ids = []
        for i, item in enumerate(rows):
            key = item["legacySourceKey"] if i == 2 else item["sourceKey"]
            if i == 9:
                key = "historical-key-other-path"
            created = self.run_cli(
                "create",
                "--project",
                pid,
                body=dict(
                    title=item["title"],
                    goal="verify",
                    sourceKey=key,
                    sourceDigest=""
                    if i == 5
                    else (
                        item["legacySourceDigest"] if i == 2 else item["sourceDigest"]
                    ),
                    executionMode="owner" if i == 1 else "agent",
                    priority="low" if i == 6 else "high",
                ),
            )
            ids.append(created["id"])
        # Historical assigned item has no notification yet.
        self.run_cli(
            "act",
            ids[7],
            body=dict(action="assign", version=1, sessionId="demo", agent="editor"),
        )
        lines[3] = "[Owner] 汇总明细 ^anchor"
        lines[7] = "[Owner] 核对手册"
        lines[8] = "[Owner] 检查数据源"
        lines[10] = "[Owner] 校对附录"
        save(lines + ["[Owner] 校对副本"])
        before = note.read_bytes()
        snapshot = self.run_cli("round", str(note))
        self.assertEqual(note.read_bytes(), before)
        self.assertTrue(snapshot["executionSupported"])
        self.assertEqual(len(snapshot["tasks"]), len(ids))
        local = snapshot["checklist"]
        self.assertEqual(local[0]["executionMode"], "owner")
        self.assertEqual(local[1]["sourceExecutionMode"], "agent")
        self.assertEqual(local[1]["serviceExecutionMode"], "owner")
        self.assertEqual(local[1]["executionMode"], "owner")
        self.assertEqual(local[2]["taskId"], ids[2])
        self.assertEqual(local[3]["match"], "tracked")
        self.assertEqual(local[3]["executionMode"], "owner")
        self.assertEqual(local[4]["match"], "duplicate")
        self.assertEqual(local[5]["match"], "unverified")
        self.assertEqual(local[9]["match"], "possible_duplicate")
        self.assertEqual(local[9]["candidateTaskIds"], [ids[9]])
        self.assertEqual(snapshot["recommended"], ids[2])
        self.assertEqual(snapshot["queues"]["ready"], [ids[2], ids[6]])
        self.assertEqual(snapshot["queues"]["notify"], [])
        self.assertEqual(
            set(snapshot["queues"]["ownerExecution"]), set(ids) - {ids[2], ids[6]}
        )
        save([])
        held = self.run_cli("round", str(note))
        self.assertIsNone(held["recommended"])
        self.assertIn(ids[2], held["queues"]["sourceReview"])
        self.assertEqual(self.run_cli("round")["queues"]["notify"], [ids[7]])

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
        config.PILOTDECK_MODE = "self_hosted"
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
                executionMode="agent",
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
            "create",
            "--project",
            pid,
            body=dict(title="test", goal="review", executionMode="agent"),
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
            body={"title": "Analysis", "goal": "Compare", "executionMode": "agent"},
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

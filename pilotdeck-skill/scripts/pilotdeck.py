"""PilotDeck Agent CLI. JSON on stdout, UTF-8 JSON objects on stdin for writes."""

import argparse
import json
import os
from http.client import HTTPException
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from tasks import scan

COMMANDS = {
    "install": "Install the bundled Skill locally (--skills-dir DIR, --upgrade)",
    "scan": "Read a Markdown checklist locally (FILE, optional --count)",
    "doctor": "Check service health and authenticated identity",
    "whoami": "Show identity, role, project scope and expiry",
    "projects": "List accessible projects",
    "project": "Create a project from stdin",
    "get-project": "Read one project (PROJECT_ID)",
    "update-project": "PATCH one project (PROJECT_ID, stdin including ifUpdatedAt)",
    "tasks": "List tasks (optional --project ID, --session ID)",
    "recommend": "Recommend one task ready for assignment",
    "create": "Create a task from stdin",
    "get": "Read task and complete history (TASK_ID)",
    "act": "Submit one versioned action from stdin (TASK_ID)",
    "inbox": "Read active assignments (--project ID --session ID)",
    "approvals": "List pending approval requests",
    "reports": "List completed task reports",
    "report": "Read one published report (TASK_ID, optional --revision N)",
}


def install(skills_dir, upgrade):
    """Install only known files. Never copy workspace state or delete unrelated files."""
    source = Path(__file__).resolve().parents[1]
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").expanduser()
    root = (skills_dir or home / "skills").expanduser().resolve()
    target = root / "pilotdeck-skill"
    files = [
        "SKILL.md",
        "scripts/pilotdeck.py",
        "scripts/tasks.py",
        "references/tasks.md",
        "references/authentication.md",
        "references/projects.md",
        "references/approvals.md",
        "references/reports.md",
    ]
    changes = {}
    for name in files:
        path = target / name
        if path.resolve() != path or path.is_symlink():
            raise ValueError("安装目标含链接，请选择其他 Skill 目录")
        content = (source / name).read_bytes()
        if path.exists():
            if path.read_bytes() == content:
                continue
            if not upgrade:
                raise ValueError(
                    "目标文件不同，请先核对和备份本地修改，确认后用 --upgrade 更新"
                )
        changes[path] = content
    for path, content in changes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return {"directory": str(target), "updated": len(changes)}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(args, path, body=None, method=None):
    base = os.getenv("PILOTDECK_URL", "http://127.0.0.1:8689").rstrip("/")
    url = urlsplit(base)
    local = url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost", "::1")
    if (
        not local
        and url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or "\\" in base
        or any(c.isspace() for c in base)
    ):
        raise ValueError("请使用本机地址或明确授权的 HTTPS 服务地址，不要嵌入凭据")
    legacy = "PM_TASK_WORKER_TOKEN" if args.worker else "PM_AGENT_TOKEN"
    token = os.getenv("PILOTDECK_TOKEN", os.getenv(legacy, "")).strip()
    if not token or not token.isascii() or not token.isprintable():
        raise ValueError("请配置有效的 PILOTDECK_TOKEN 环境凭据")
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if path != "health":
        headers["X-PM-Agent-Token"] = token
    req = Request(base + "/api/" + path, data=data, headers=headers, method=method)
    with build_opener(NoRedirect()).open(req, timeout=12) as response:
        result = json.load(response)
    if not isinstance(result, dict) or result.get("success") is not True:
        raise ValueError("服务未返回成功响应，请检查实例地址与版本")
    if path == "health":
        if result.get("status") != "healthy":
            raise ValueError("PilotDeck 健康检查未通过")
        return result["status"]
    if "data" not in result:
        raise ValueError("服务未返回数据，请检查实例地址与版本")
    return result["data"]


def identity(args):
    profile = call(args, "agent/me")
    if not isinstance(profile, dict) or profile.get("role") not in (
        "worker",
        "supervisor",
    ):
        raise ValueError("无法识别 Agent 身份")
    return {k: profile.get(k) for k in ("id", "name", "role", "projectId", "expiresAt")}


def read_body():
    body = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    if not isinstance(body, dict):
        raise ValueError("需要 JSON 对象")
    return body


def list_tasks(args, filters):
    state = {"approvals": "waiting", "reports": "done", "recommend": "todo"}.get(
        args.command
    )
    if state:
        filters = {**filters, "state": state}
    tasks = call(args, "tasks" + ("?" + urlencode(filters) if filters else ""))
    if args.command == "recommend":
        return next((t for t in tasks if t["state"] == "todo"), None)
    if args.command == "inbox":
        return [t for t in tasks if t["state"] in ("assigned", "running", "waiting")]
    if args.command == "approvals":
        return [
            {
                "taskId": t["id"],
                "title": t["title"],
                "projectId": t["projectId"],
                **t["pending"],
            }
            for t in tasks
            if t["pending"]
        ]
    if args.command == "reports":
        return [
            {
                "taskId": t["id"],
                "title": t["title"],
                "projectId": t["projectId"],
                "version": t["report"]["version"],
                "summary": t["report"]["summary"],
                "at": t["report"]["at"],
            }
            for t in tasks
            if t["report"]
        ]
    return tasks


def parse_args():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(
            f"{key:16} {description}" for key, description in COMMANDS.items()
        ),
        allow_abbrev=False,
    )
    parser.add_argument("command", choices=COMMANDS, metavar="COMMAND")
    parser.add_argument("target", nargs="?")
    parser.add_argument("--project")
    parser.add_argument("--session")
    parser.add_argument(
        "--worker", action="store_true", help="Use worker mode for inbox, get and act"
    )
    parser.add_argument("--count", action="store_true")
    parser.add_argument("--revision", type=int)
    parser.add_argument("--skills-dir", type=Path)
    parser.add_argument("--upgrade", action="store_true")
    args = parser.parse_args()
    command = args.command
    if args.target is not None and command not in (
        "scan",
        "get-project",
        "update-project",
        "get",
        "act",
        "report",
    ):
        parser.error(f"{command} does not take a target")
    if args.count and command != "scan":
        parser.error("--count requires scan")
    if command != "install" and (args.skills_dir or args.upgrade):
        parser.error("installation flags require install")
    if command != "report" and args.revision is not None:
        parser.error("--revision requires report")
    if args.worker and command not in ("inbox", "get", "act", "doctor", "whoami"):
        parser.error("worker mode supports inbox, get, act, doctor and whoami")
    if (command == "inbox" or args.worker and command in ("get", "act")) and not (
        args.project and args.session
    ):
        parser.error("specify --project and --session")
    if command in ("get", "act", "report") and not re.fullmatch(
        "[0-9a-f]{32}", args.target or ""
    ):
        parser.error("specify task ID")
    return args


def run():
    args = parse_args()
    command = args.command
    if command == "install":
        return install(args.skills_dir, args.upgrade)
    if command == "scan":
        if not args.target:
            raise ValueError("scan requires a Markdown file")
        items = scan(Path(args.target))
        return len(items) if args.count else items
    if command == "whoami":
        return identity(args)
    if command == "doctor":
        return {"health": call(args, "health"), "identity": identity(args)}
    if command == "projects":
        return call(args, "projects")
    if command == "project":
        return call(args, "projects", read_body())
    if command in ("get-project", "update-project"):
        if (
            not args.target
            or args.target in (".", "..")
            or re.search(r"[/\\]", args.target)
        ):
            raise ValueError("specify project ID")
        path = "projects/" + quote(args.target, safe="")
        if command == "get-project":
            return call(args, path)
        body = read_body()
        if (
            not isinstance(body.get("ifUpdatedAt"), str)
            or not body["ifUpdatedAt"].strip()
        ):
            raise ValueError("include ifUpdatedAt from get-project")
        return call(args, path, body, method="PATCH")
    if command == "create":
        body = read_body()
        if args.project:
            if body.get("projectId", args.project) != args.project:
                raise ValueError("projectId differs from --project")
            body["projectId"] = args.project
        return call(args, "tasks", body)
    query = {
        k: v for k, v in (("projectId", args.project), ("sessionId", args.session)) if v
    }
    if command in ("tasks", "recommend", "inbox", "approvals", "reports"):
        return list_tasks(args, query)
    path = "tasks/" + args.target
    if command == "act":
        body = read_body()
        if any(body.get(key, value) != value for key, value in query.items()):
            raise ValueError("操作中的项目或会话与命令选项不一致")
        return call(args, path + "/actions", {**body, **query})
    task = call(args, path + ("?" + urlencode(query) if query else ""))
    if any(task.get(key) != value for key, value in query.items()):
        raise ValueError("任务不属于指定项目或会话")
    if command == "get":
        return task
    if args.revision is None:
        return task["report"]
    for event in task["events"]:
        if event.get("report") and event["report"]["version"] == args.revision:
            return event["report"]
    raise ValueError("找不到指定报告版本")


def main():
    try:
        result = run()
        sys.stdout.buffer.write(
            (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
        )
    except HTTPError as exc:
        hints = {
            401: "检查实例、凭据、有效期和吊销状态",
            403: "核对角色、项目范围和执行会话",
            404: "检查实例版本、接口路径或资源 ID",
            409: "重读最新状态并核对历史，不要盲目重试",
        }
        sys.exit(
            f"HTTP {exc.code} {hints.get(exc.code, '请求失败，请检查输入和服务状态')}"
        )
    except (URLError, ConnectionError, TimeoutError, HTTPException):
        sys.exit("连接失败，请检查地址、网络与 HTTPS 证书。写入超时后先核对历史。")
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()

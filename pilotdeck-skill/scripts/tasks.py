"""Local checklist discovery and explicit PilotDeck API calls. Standard library only."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request


def scan(path):
    headings, parents, items = [], [], []
    fence = None
    namespace = os.path.normcase(str(path.resolve()))
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    frontmatter = bool(lines and lines[0] == "---")
    for index, line in enumerate(lines, 1):
        if frontmatter:
            if index > 1 and line == "---":
                frontmatter = False
            continue
        if fence:
            if re.fullmatch(r"\s*" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
            continue
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if marker:
            fence = marker[1]
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)", line)
        if heading:
            depth = len(heading[1])
            headings = [(d, h) for d, h in headings if d < depth] + [(depth, heading[2])]
            parents.clear()
            continue
        match = re.match(r"^(\s*)(?:[-+*]|\d+[.)])\s+\[(.)\]\s+(.+?)\s*$", line)
        if not match:
            if line and not line[0].isspace():
                parents.clear()
            continue
        indent = len(match[1].expandtabs(4))
        parents = [(d, h) for d, h in parents if d < indent]
        context = [h for _, h in headings + parents]
        title = match[3]
        parents.append((indent, title))
        if match[2] != " ":
            continue
        anchor = re.search(r"\s+\^([a-zA-Z0-9-]+)$", title)
        identity = [namespace, anchor[1]] if anchor else [namespace, context, title]
        key = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        items.append(dict(sourceKey=key, line=index, source=path.name + " / " + " > ".join(context)
                          + " / L" + str(index), title=title, original=line))
    return items


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(args, path, body=None):
    base = os.getenv("PILOTDECK_URL", "http://127.0.0.1:8689").rstrip("/")
    url = urlsplit(base)
    if (url.scheme != "https" and not (url.scheme == "http" and url.hostname in
            ("127.0.0.1", "localhost", "::1"))) or not url.hostname or url.username or url.query or url.fragment:
        raise ValueError("请使用本机地址或明确授权的 HTTPS 服务地址")
    token = os.getenv("PM_TASK_WORKER_TOKEN" if args.worker else "PM_AGENT_TOKEN")
    if not token:
        raise ValueError("未配置对应角色的环境凭据")
    data = json.dumps(body).encode() if body is not None else None
    req = Request(base + "/api/" + path, data=data, headers={
        "Content-Type": "application/json", "X-PM-Agent-Token": token})
    with build_opener(NoRedirect()).open(req, timeout=12) as response:
        return json.load(response)["data"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["scan", "projects", "project", "tasks", "recommend",
                                           "create", "get", "act", "inbox"])
    parser.add_argument("target", nargs="?")
    parser.add_argument("--project")
    parser.add_argument("--session")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--count", action="store_true")
    args = parser.parse_args()
    command = args.command
    if command == "scan":
        if not args.target:
            parser.error("scan requires a Markdown file")
        items = scan(Path(args.target))
        return len(items) if args.count else items
    if args.worker and command not in ("inbox", "get", "act"):
        parser.error("worker mode supports inbox, get and act")
    if (args.worker or command == "inbox") and not (args.project and args.session):
        parser.error("specify --project and --session")
    query = {k: v for k, v in (("projectId", args.project), ("sessionId", args.session)) if v}
    suffix = "?" + urlencode(query) if query else ""
    if command in ("tasks", "recommend", "inbox"):
        tasks = call(args, "tasks" + suffix)
        if command == "recommend":
            return next((t for t in tasks if t["state"] == "todo"), None)
        if command == "inbox":
            return [t for t in tasks if t["state"] in ("assigned", "running", "waiting")]
        return tasks
    if command == "projects":
        return call(args, "projects")
    if command in ("get", "act") and not re.fullmatch("[0-9a-f]{32}", args.target or ""):
        parser.error("specify task ID")
    if command == "get":
        return call(args, "tasks/" + args.target + suffix)
    body = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    if not isinstance(body, dict):
        raise ValueError("需要 JSON 对象")
    if command == "project":
        return call(args, "projects", body)
    if command == "create":
        return call(args, "tasks", body)
    return call(args, "tasks/" + args.target + "/actions", {**body, **query})


if __name__ == "__main__":
    try:
        result = main()
        sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    except HTTPError as exc:
        try:
            message = json.load(exc).get("error", "请求失败")
        except (ValueError, AttributeError):
            message = "请求失败"
        sys.exit(f"HTTP {exc.code} {message}")
    except (ValueError, OSError, URLError, KeyError) as exc:
        sys.exit(str(exc))

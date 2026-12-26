"""Local checklist discovery and backward-compatible PilotDeck entry point."""

from collections import Counter
from hashlib import sha256
import json
import os
import re


def priority_hint(title, context):
    # Prefer explicit item markers to inherited section labels.
    for text in [title, *reversed(context)]:
        for priority, pattern in (
            ("urgent", r"🔺|紧急|(?<!\w)P0(?!\w)"),
            ("high", r"⏫|高优先级|优先处理|(?<!\w)P1(?!\w)"),
            ("medium", r"🔼|中优先级|(?<!\w)P2(?!\w)"),
            ("low", r"🔽|⏬|低优先级|(?<!\w)P3(?!\w)"),
        ):
            if re.search(pattern, text, re.I):
                return priority
    return None


def scan(path, lines=None):
    headings, parents, items = [], [], []
    fence = None
    namespace = os.path.normcase(str(path.resolve()))
    if lines is None:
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
            headings = [(d, h) for d, h in headings if d < depth] + [
                (depth, heading[2])
            ]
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
        items.append(
            dict(
                sourceKey=key,
                sourceDigest=sha256(
                    json.dumps([context, line], ensure_ascii=False).encode()
                ).hexdigest(),
                priorityHint=priority_hint(title, context),
                context=context,
                line=index,
                source=path.name + " / " + " > ".join(context) + " / L" + str(index),
                title=title,
                original=line,
            )
        )
    return items


def reconcile(path, snapshot):
    """Match locally. Do not send checklist content, paths or hashes to the server."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    items = scan(path, lines)
    counts = Counter(item["sourceKey"] for item in items)
    known = {t["sourceKey"]: t for t in snapshot["tasks"] if t["sourceKey"]}
    for item in items:
        key = item["sourceKey"]
        task = known.get(key)
        if task:
            item.update(
                taskId=task["id"],
                state=task["state"],
                projectId=task["projectId"],
                sessionId=task["sessionId"],
                observedSessionId=task.get("observedSessionId"),
                finding=task.get("finding"),
                reportVersion=task["reportVersion"],
            )
        if counts[key] > 1:
            status = "duplicate"
        elif not task:
            status = "unmatched"
        elif not task["sourceDigest"]:
            status = "unverified"
        elif task["sourceDigest"] != item["sourceDigest"]:
            status = "changed"
        elif task["state"] != "done" or not task["reportVersion"]:
            status = "tracked"
        else:
            # Never propose deleting a parent, continuation, or indented subtree.
            following = next((s for s in lines[item["line"] :] if s.strip()), "")
            isolated = not following or re.match(
                r"^(?:#{1,6}\s|(?:[-+*]|\d+[.)])\s+\[.\]\s)", following
            )
            status = (
                "cleanup_review"
                if isolated and not item["original"][0].isspace()
                else "check_context"
            )
        item["match"] = status
        if not task:
            text = " ".join([*item["context"], item["title"]]).casefold()
            item["projectHints"] = [
                p["projectId"]
                for p in snapshot["workspaces"]
                if p["name"] and p["name"].casefold() in text
            ]
    order = {"urgent": 0, "high": 1, "medium": 2, None: 3, "low": 4}
    return sorted(items, key=lambda i: order[i["priorityHint"]])


def workspace_markdown(rows):
    def cell(value):
        return (
            str(value or "—")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("|", "&#124;")
            .replace("[", "&#91;")
            .replace("]", "&#93;")
            .replace("\r", " ")
            .replace("\n", " ")
        )

    lines = [
        "# 项目工作空间",
        "",
        "| 项目 | PilotDeck ID | 方向 | 本机目录 | 笔记路径 | Codex 工程 | 会话 ID | Agent | 职责 | 状态 | 核对依据 | 更新 |",
        "|" + " --- |" * 12,
    ]
    for project in rows:
        for session in project["sessions"] or [{}]:
            values = [
                project["name"],
                project["projectId"],
                project["area"],
                project["workspace"],
                project["notesPath"],
                project["codexProjectId"],
                session.get("sessionId"),
                session.get("agent"),
                session.get("responsibility"),
                session.get("status"),
                project["evidence"],
                project.get("updatedAt"),
            ]
            lines.append("| " + " | ".join(map(cell, values)) + " |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    from pilotdeck import main

    main()

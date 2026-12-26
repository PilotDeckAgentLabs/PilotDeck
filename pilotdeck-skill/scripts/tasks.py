"""Local checklist discovery and backward-compatible PilotDeck entry point."""

from collections import Counter, defaultdict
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


EXECUTION_TAG = re.compile(
    r"^(?:\[|【|［)\s*(owner|本人|人类|人工|agent|代理|智能体)\s*(?:\]|】|］)(?!\()"
    r"\s*",
    re.I,
)


def execution_tags(title):
    modes = set()
    while match := EXECUTION_TAG.match(title):
        modes.add(
            "owner"
            if match[1].casefold() in ("owner", "本人", "人类", "人工")
            else "agent"
        )
        title = title[match.end() :]
    return title, modes


def owner_review(item, reason, *, needs_review=False):
    item.update(
        executionMode="owner",
        executionReason=reason,
        executionNeedsReview=needs_review,
        executionNext="请 Owner 核对并推进，主管不得代为委派。",
    )


def classify(item, modes, parent_owner):
    """Local evidence hints only. No marker or phrase establishes permission."""
    item.update(executionExplicit=bool(modes), executionNeedsReview=False)
    if len(modes) > 1 or (parent_owner and "agent" in modes):
        return owner_review(item, "主导标记冲突，需本人确认。")
    if "owner" in modes or parent_owner:
        return owner_review(item, "事项或上级事项明确由 Owner 主导。")
    title = re.sub(r"(?:^|\s)\^[a-zA-Z0-9-]+$", "", item["title"]).strip()
    evidence = " ".join([*item["context"], title])
    if not title or re.search(
        r"待定|待确认|待补充|待提供|待明确|待授权|未明确|未确定|不确定|不明确|不清|不详|"
        r"未定|未知|模糊|尚未|缺少|缺失|不足|未获授权|暂缓|暂停|未经|没有权限|需要我|"
        r"未授权|无权限|未提供|由我|我来|本人|亲自|人工(?!智能)|登录|验证码|审批|签署|签字|支付|"
        r"购买|转账|删除|发送|发信|对外发布|发布到|上线|部署|提交到|推送|"
        r"\b(?:unclear|missing|unknown|tbd|pending|login|sign in|approval|owner|"
        r"purchase|pay|publish|delete|send|deploy|push)\b",
        evidence,
        re.I,
    ):
        return owner_review(item, "存在信息缺口、需本人操作或待核对的敏感步骤。")
    if "agent" in modes:
        if re.fullmatch(
            r"(?:处理|跟进|看看|再说|想想|do it|todo)[。！!]*", title, re.I
        ):
            return owner_review(item, "虽标记 Agent，具体目标或交付仍不明确。")
        reason = "明确标记 Agent，未发现明显冲突。执行前仍须核实边界。"
    else:
        # Require evidence for all five dimensions. A single action verb is insufficient.
        checks = {
            "目标": (
                title,
                r"核对|校对|汇总|整理|生成|对比|检查|统计|分析|编写|测试|summari[sz]e|compare|review|check|generate|test",
            ),
            "约束": (evidence, r"只读|仅限|范围[:：]|只在|不修改|read.only|limited to"),
            "信息": (
                evidence,
                r"根据|基于|依据|输入[:：]|已提供|本地|附件|[.](?:csv|md|json|txt)\b|provided|local|input:",
            ),
            "权限": (
                evidence,
                r"已授权|已批准|允许读取|允许访问|公开资料|authori[sz]ed|approved|public data",
            ),
            "验收": (
                evidence,
                r"验收[:：]|输出|交付|清单|报告|差异表|测试通过|output|report|checklist|acceptance:",
            ),
        }
        missing = [
            key
            for key, (text, pattern) in checks.items()
            if not re.search(pattern, text, re.I)
        ]
        if missing:
            owner_review(item, "需补核" + "、".join(missing) + "。", needs_review=True)
            item["executionNext"] = "主管核实上下文与独立授权，依据不全则保留本人主导。"
            return
        reason = "目标、约束、信息、权限和验收均有文字线索，建议主管复核。"
    item.update(
        executionMode="agent",
        executionReason=reason,
        executionNext="主管核实目标、约束、资料、真实授权和验收依据，再决定是否登记或委派。",
    )


def source_key(namespace, context, title):
    anchor = re.search(r"\s+\^([a-zA-Z0-9-]+)$", title)
    identity = [namespace, anchor[1]] if anchor else [namespace, context, title]
    return sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()


def source_digest(context, line):
    return sha256(json.dumps([context, line], ensure_ascii=False).encode()).hexdigest()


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
        raw = match[3]
        parents.append((indent, raw))
        if match[2] != " ":
            continue
        title, modes = execution_tags(raw)
        ancestors = [execution_tags(value) for value in context]
        clean = [value for value, _ in ancestors]
        key = source_key(namespace, clean, title)
        # A handover changes who leads, not the work. Preserve every other character.
        content = line[: match.start(3)] + title + line[match.end(3) :]
        item = dict(
            sourceKey=key,
            sourceDigest=source_digest(clean, content),
            priorityHint=priority_hint(title, context),
            context=context,
            line=index,
            source=path.name + " / " + " > ".join(context) + " / L" + str(index),
            title=title,
            original=line,
        )
        if modes or clean != context:
            item["legacySourceDigest"] = source_digest(context, line)
        legacy = source_key(namespace, context, raw)
        if legacy != key:
            item["legacySourceKey"] = legacy
        classify(item, modes, any("owner" in tags for _, tags in ancestors))
        items.append(item)
    counts = Counter(item["sourceKey"] for item in items)
    for item in items:
        if counts[item["sourceKey"]] > 1:
            owner_review(item, "清单内来源键重复，请核对原文与锚点。")
    return items


def reconcile(path, snapshot):
    """Match locally. Do not send checklist content, paths or hashes to the server."""
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    items = scan(path, lines)
    counts = Counter(item["sourceKey"] for item in items)
    known = defaultdict(list)
    by_title = defaultdict(list)
    for task in snapshot["tasks"]:
        if task.get("sourceKey"):
            known[task["sourceKey"]].append(task)
        if task.get("title"):
            by_title[execution_tags(task["title"])[0].casefold()].append(task)
    for item in items:
        key = item["sourceKey"]
        matches = known[key] + known.get(item.get("legacySourceKey"), [])
        # A moved file, edited marker or old title may have lost its historical key.
        similar = [] if matches else by_title.get(item["title"].casefold(), [])
        task = matches[0] if len(matches) == 1 else None
        item["sourceExecutionMode"] = item["executionMode"]
        if task:
            item.update(
                taskId=task["id"],
                state=task["state"],
                projectId=task["projectId"],
                sessionId=task["sessionId"],
                observedSessionId=task.get("observedSessionId"),
                finding=task.get("finding"),
                reportVersion=task["reportVersion"],
                serviceExecutionMode=task.get("executionMode"),
            )
        if counts[key] > 1 or len(matches) > 1:
            status = "duplicate"
        elif similar:
            status = "possible_duplicate"
        elif not task:
            status = "unmatched"
        elif not task["sourceDigest"]:
            status = "unverified"
        elif task["sourceDigest"] not in (
            item["sourceDigest"],
            item.get("legacySourceDigest"),
        ):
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
        if status in (
            "duplicate",
            "possible_duplicate",
            "unverified",
            "changed",
            "check_context",
        ):
            owner_review(item, "来源重复、已变更或证据不足，需核对历史。")
            item["executionNext"] = "核对原项与任务历史，暂停自动推进，不重复建档。"
            if not task:
                item["candidateTaskIds"] = [t["id"] for t in matches or similar]
        elif task and task.get("executionMode") != "agent":
            owner_review(item, "服务端由 Owner 主导或尚未确认主导权。")
        elif status == "tracked" and item["executionNeedsReview"]:
            # A verified service decision can resolve missing textual clues only.
            reason = task.get("executionReason")
            if isinstance(reason, str) and reason.strip():
                item.update(
                    executionMode="agent",
                    executionReason=reason,
                    executionNeedsReview=False,
                    executionNext="已核对登记依据，执行前仍须检查当前授权与审批。",
                )
        elif status == "tracked" and item["executionMode"] == "owner":
            item["executionNext"] = (
                "主管核实并获准后用 changeExecution 交回本人。"
                if task["state"] in ("todo", "unrouted", "paused")
                else "暂停推进，核对外部会话和审批后请本人处理。"
            )
        elif (
            status == "unmatched"
            and item["executionMode"] == "owner"
            and not item["executionNeedsReview"]
        ):
            item["executionNext"] = "先查重，获准后用 create 登记为本人待推进。"
        if status == "cleanup_review":
            item["executionNext"] = "核验交付与清单上下文，未经单独授权不改原文。"
        if not task:
            text = " ".join([*item["context"], item["title"]]).casefold()
            item["projectHints"] = [
                p["projectId"]
                for p in snapshot["workspaces"]
                if p["name"] and p["name"].casefold() in text
            ]
    order = {"urgent": 0, "high": 1, "medium": 2, None: 3, "low": 4}
    return sorted(items, key=lambda i: order[i["priorityHint"]])


def execution_supported(snapshot):
    """Check the server response before constructing any local queues."""
    return (
        isinstance(snapshot, dict)
        and isinstance(snapshot.get("queues"), dict)
        and isinstance(snapshot["queues"].get("ownerExecution"), list)
        and isinstance(snapshot.get("tasks"), list)
        and all(
            isinstance(t, dict) and t.get("executionMode") in ("agent", "owner")
            for t in snapshot["tasks"]
        )
    )


def filter_round(snapshot):
    """Intersect dispatch queues with the local checklist. Keep service history intact."""
    queues = snapshot["queues"]
    supported = execution_supported(snapshot)
    snapshot["executionSupported"] = supported
    source_ids = set()
    held = set(queues["ownerExecution"]) if supported else set()
    for item in snapshot.get("checklist", ()):
        if not supported:
            owner_review(item, "服务端未完整支持执行归属，暂停自动推进并核对版本。")
        if "taskId" in item:
            source_ids.add(item["taskId"])
            if item["executionMode"] != "agent":
                held.add(item["taskId"])
        held.update(item.get("candidateTaskIds", ()))

    owner, unverified, eligible = [], [], set()
    for task in snapshot["tasks"]:
        tid = task["id"]
        if task["state"] == "done":
            continue
        if not supported or task.get("executionMode") != "agent" or tid in held:
            owner.append(tid)
        elif (
            "checklist" in snapshot and task.get("sourceKey") and tid not in source_ids
        ):
            unverified.append(tid)
        else:
            eligible.add(tid)
    for key, ids in queues.items():
        if key not in ("approval", "clarification", "done"):
            queues[key] = [tid for tid in ids if tid in eligible]
    queues["ownerExecution"] = owner
    if "checklist" in snapshot:
        queues["sourceReview"] = unverified
    snapshot["recommended"] = next(iter(queues.get("ready", ())), None)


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

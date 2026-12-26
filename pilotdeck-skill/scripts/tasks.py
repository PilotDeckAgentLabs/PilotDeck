"""Local checklist discovery and backward-compatible PilotDeck entry point."""

from hashlib import sha256
import json
import os
import re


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
                line=index,
                source=path.name + " / " + " > ".join(context) + " / L" + str(index),
                title=title,
                original=line,
            )
        )
    return items


if __name__ == "__main__":
    from pilotdeck import main

    main()

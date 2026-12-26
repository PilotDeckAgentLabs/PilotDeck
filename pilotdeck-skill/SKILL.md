---
name: pilotdeck-skill
description: Use PilotDeck to scan Markdown TODOs locally, reconcile recurring supervisor rounds, maintain workspace and Codex session mappings, recommend and route tasks, coordinate project sessions, request human approvals, record milestones, verify deliveries and publish reports. 用于跨项目任务管理、人工审批、执行回报与成果验收。
---

# PilotDeck Skill

Work from the directory containing this file. Use Python 3.10+ and the bundled [CLI](scripts/pilotdeck.py). No third-party packages or source checkout are needed after installation. Commands return JSON except for explicit Markdown export. Writes read one UTF-8 JSON object on stdin. `scripts/tasks.py` remains an alternate entry point.

1. **Check authority.** Use [authentication](references/authentication.md) to configure the authorized instance and the Agent's individual Token. Run `python scripts/pilotdeck.py doctor` before remote work. Verify the returned role, project scope and expiry. Never request, print or transfer the secret in chat.
2. **Check who leads.** Run `python scripts/pilotdeck.py scan "checklist.md" --count` or omit `--count` for local candidates. Read [execution rules](references/tasks.md). Respect `[Owner]` and `[Agent]`. Verify the goal, constraints, inputs, permission and acceptance criteria. Gaps or conflicts go to the Owner. A label never grants permission or substitutes for approval. Never upload a vault or rewrite a checklist automatically.
3. **Supervise.** For project inventory, checklist audits, past results and scheduled runs, read [supervision](references/supervision.md). For a checklist run `round FILE` once per authorized invocation. Require `executionSupported: true` and use only filtered queues. Never dispatch `ownerExecution` or `sourceReview`. Distinguish a registered assignment, a confirmed notification and a claim. Follow [projects](references/projects.md) and [tasks](references/tasks.md). Deduplicate authorized items, recommend at most one verified Agent task, confirm the project and identify its actual execution session in the host. Register `assign` with the worker's non-secret `workerTokenId` when available. Send the handoff separately through the authorized host. Registration alone sends no message.
4. **Execute.** Workers use `inbox`, `get` and `act` with `--worker --project ID --session THREAD`. Claim the current assignment before logging milestones, requesting help or submitting a delivery. Report back to the supervisor with the task ID, version, evidence and limitations.
5. **Pause when blocked.** Follow [approval rules](references/approvals.md). Review the clarification queue before dispatch. Use respond to record a supervisor reply. Only the signed-in human Owner can resolve ambiguous projects, approve, deny, or close a task directly by explanation. Never collect login credentials. A decision changes the task record only.
6. **Verify and report.** Follow [reports](references/reports.md). Verify the artifacts and acceptance criteria before finalizing. Retain history and require separate authorization for external actions.

Use `python scripts/pilotdeck.py --help` for all commands. Leave scheduling and messaging to the authorized host. Never infer permission to contact sessions, write notes or start background jobs.

# PilotDeck — Lightweight Self-Hosted ProjectOps × AgentOps Console

English | [简体中文](README.zh-CN.md)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/icon-white.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/img/icon-black.png" />
    <img src="docs/img/icon-black.png" alt="PilotDeck — Self-Hosted ProjectOps and AgentOps Console" width="110" />
  </picture>
</p>

<p align="center">
  <a href="https://github.com/PilotDeckAgentLabs/PilotDeck/releases"><img src="https://img.shields.io/github/v/release/PilotDeckAgentLabs/PilotDeck?color=3b82f6" alt="GitHub Release" /></a>
  <img src="https://img.shields.io/badge/Stack-Flask%20%2B%20Vue%203%20%2B%20SQLite-10b981" alt="Flask + Vue 3 + SQLite" />
  <img src="https://img.shields.io/badge/Self--Hosted-Single--File%20DB-6366f1" alt="Single-File SQLite Self-Hosted" />
  <img src="https://img.shields.io/badge/Docker-Compose%20Ready-2496ED?logo=docker&amp;logoColor=white" alt="Docker Compose Ready" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <a href="https://pilotdeckagentlabs.github.io/PilotDeck/"><img src="https://img.shields.io/badge/Live_UI-Interactive_Preview-f59e0b" alt="Interactive UI Preview" /></a>
  <a href="https://github.com/PilotDeckAgentLabs/PilotDeck/stargazers"><img src="https://img.shields.io/github/stars/PilotDeckAgentLabs/PilotDeck?style=social" alt="GitHub Stars" /></a>
</p>

**PilotDeck** is a lightweight, self-hosted **ProjectOps × AgentOps web console** (`Flask + Vue 3 + single-file SQLite`) built for individual developers and engineering teams running multiple AI coding agents alongside real software projects.

It combines **multi-project progress tracking**, **idempotent Agent Action APIs**, **append-only audit timelines** (*who changed what, when, why, and during which run*), and **LLM token/cost observability** in one zero-telemetry, single-database operating layer.

> **Explore without deploying:** Open the **[Interactive Console Showcase (`pilotdeckagentlabs.github.io/PilotDeck`)](https://pilotdeckagentlabs.github.io/PilotDeck/)**, or give [PilotDeck a ⭐ Star](https://github.com/PilotDeckAgentLabs/PilotDeck) to bookmark it for your self-hosted AgentOps stack.

---

## Live Console Preview

### 1. Multi-Project Progress & Priority Board (`Card` & `Inline Table` Views)

![PilotDeck Projects Overview showing active AI engineering projects, statuses, priorities, progress bars, and tags](docs/img/pilotdeck-projects-overview.png)

### 2. Append-Only Agent Audit Timeline (`Runs -> Actions -> Structured State Diffs`)

![PilotDeck Agent Audit Timeline inspecting append-only agent runs, semantic actions, and before/after project state diffs](docs/img/pilotdeck-audit-timeline.png)

### 3. Project Portfolio & Token / Cost Observability (`/api/stats` & `/api/stats/tokens`)

![PilotDeck Statistics and Cost Summary showing portfolio status breakdown, priorities, and aggregated token cost metrics](docs/img/pilotdeck-token-cost-stats.png)

---

## Why PilotDeck? (Where Existing Tools Fall Short)

When you run several AI coding agents (`OpenCode`, `Claude Code`, `Codex`, custom scripts) across 5–20 active repositories, project state quickly fragments:

| Tool Category | What It Tracks Well | What Breaks in Multi-Agent Project Work | How PilotDeck Bridges the Gap |
| --- | --- | --- | --- |
| **LLM Tracing Platforms** (`LangSmith`, `Langfuse`, `Phoenix`) | Low-level prompt/response spans, latency, and raw model calls | Too granular to answer *"Which milestone moved today, what did the agent decide, and is the project blocked?"* | Groups work into **Projects → Agent Runs → Semantic Actions**, pairing project milestones with per-project/model token costs |
| **Human Task Boards** (`Linear`, `Jira`, `Notion`) | Manual human tickets and sprint boards | No optimistic concurrency guard for parallel agents, no idempotent action/audit envelope, and zero native LLM token accounting | Built-in **`updatedAt + ifUpdatedAt` (`HTTP 409` conflict safety)**, idempotent `POST /api/agent/actions`, and `/api/agent/usage` ingest |
| **Heavy Enterprise Stacks** | Multi-service Postgres + Redis + ClickHouse clusters | Overkill operational burden for solo builders or small internal teams | **Single-file SQLite (`data/pm.db`)**—zero external database daemons, one-click snapshot backup/restore, `<100MB` RAM footprint |

---

## Tasks

For administrators the console opens at `/tasks`. Browse `/projects` to open the same queue scoped to one project. The cross-project queue tracks ownership, handoffs, approval requests, milestones, delivery review and versioned reports. The [PilotDeck Skill](pilotdeck-skill/SKILL.md) scans Markdown checklists locally. Dispatch and execution remain with the host and project sessions.

Back up the database before upgrading to [schema v6](server/docs/DATABASE.md). SQLite 3.31+ with JSON functions is required. Task endpoints require an admin session or a configured supervisor token (`PM_AGENT_TOKEN`). Optionally set a different `PM_TASK_WORKER_TOKEN` for trusted workers. Only the signed-in owner resolves ambiguous projects and approval requests.

---

## Core Capabilities

- **ProjectOps State Engine**: Track `planning | in-progress | paused | completed | cancelled` states, priorities, `0–100%` progress, custom JSON metadata, and project cost/revenue in card or inline-editable table views (light & dark themes).
- **Semantic Agent Action API**: Unified write path (`POST /api/agent/actions`) that mutates project state (`set_status`, `bump_progress`, `append_note`, `add_tag`) **and** atomically writes an idempotent, before/after audit event.
- **Optimistic Concurrency Control**: Multi-agent safe writes via `ifUpdatedAt` exact version checks—preventing concurrent agents from silently overwriting each other's updates.
- **Append-Only Audit Timeline**: Immutable SQLite event log linking `projectId`, `runId`, `agentId`, and structured JSON diffs for handoff and post-incident review.
- **Token & Cost Observability**: Ingest single or batched usage records (`POST /api/agent/usage`) from [`opencode-pilotdeck`](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck) or any agent hook, aggregated by day, project, agent, workspace, and model (`GET /api/stats/tokens`).
- **Zero-Friction Operations**: Built-in Web Ops drawer for consistent SQLite snapshot download/restore and optional Linux `systemd` daily backup timers.

---

## 10-Line Agent Integration Preview

Any AI agent, webhook, or bundled [`pilotdeck-skill`](docs/agent/PILOTDECK_SKILL.md) can report progress, audit notes, and token spend over plain HTTP JSON:

```bash
# 1. Atomically advance project progress + record an idempotent append-only audit event
curl -s -X POST http://localhost:8689/api/agent/actions \
  -H "Content-Type: application/json" \
  -d '{
    "agentId": "opencode/coding-leader",
    "runId": "run-20261209-01",
    "actions": [
      { "id": "act-001", "projectId": "proj-crewbee", "type": "bump_progress", "params": { "delta": 15 } },
      { "id": "act-002", "projectId": "proj-crewbee", "type": "append_note", "params": { "note": "Passed 375 schema checks & independent review", "alsoWriteToProjectNotes": true } }
    ]
  }'

# 2. Report session token & cost usage (idempotent by record id)
curl -s -X POST http://localhost:8689/api/agent/usage \
  -H "Content-Type: application/json" \
  -d '{"id":"usage-ses-01","projectId":"proj-crewbee","runId":"run-20261209-01","agentId":"opencode/coding-leader","model":"anthropic/claude-sonnet-4-5","promptTokens":18400,"completionTokens":3200,"totalTokens":21600,"cost":0.11}'
```

Full schema and lifecycle guide: **[Agent API Manual (`docs/agent/AGENT_API.md`)](docs/agent/AGENT_API.md)**.

---

## Quick Start

### Option 1: One-Command Docker Compose (Recommended for Self-Hosting)

```bash
git clone https://github.com/PilotDeckAgentLabs/PilotDeck.git
cd PilotDeck
docker compose up --build -d
```

Open **[http://localhost:8689/](http://localhost:8689/)** (default local login: `admin` / `admin` — change or gate behind reverse-proxy/tokens in production; see [Authentication Guide](server/docs/AUTHENTICATION.md)). SQLite data persists automatically in `./data/pm.db`.

### Option 2: Run Directly from Source (Python 3.10+ & Node.js 22+)

```bash
# 1. Install lightweight Flask backend dependencies
python -m pip install -r requirements.txt

# 2. Build Vue 3 static frontend
cd frontend
npm ci
npm run build
cd ..

# 3. Start PilotDeck server on http://localhost:8689
python server/main.py
```

On Windows, you can also use `.\start_server.ps1` or `start_server.bat`.

### Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PM_PORT` | `8689` | HTTP port serving both Vue 3 Web UI and `/api` |
| `PM_DEBUG` | `0` | Flask debug mode (`0` in production) |
| `PM_DB_FILE` | `data/pm.db` | Single-file SQLite database path |
| `PM_AGENT_TOKEN` | *(unset / open locally)* | When set, requires `X-PM-Agent-Token` on `/api/agent/*` endpoints |
| `PM_ADMIN_TOKEN` | *(unset)* | Required token (`X-PM-Token`) for `/api/ops/*` backup, restore, and deploy routes |

### Linux Bare-Metal Deployment & Automated SQLite Snapshots

```bash
sudo ./deploy_pull_restart.sh
sudo ./setup_auto_backup.sh   # Optional systemd timer for daily consistent SQLite snapshots
```

---

## Jenkins CI/CD

[The Jenkinsfile](Jenkinsfile) orchestrates the same checks and packaging as `python3 scripts/ci.py all`. Use Python 3.10+, Node 22.x and npm 11+. CI archives a revision-stamped release and its SHA-256 checksum. Production deployment requires an explicit `DEPLOY` selection on main and approval. See the [Jenkins setup and recovery guide](scripts/README.md).

## Documentation Map

- **Architecture & Data Flow**: [System Architecture](docs/ARCHITECTURE.md) ([中文](docs/ARCHITECTURE.zh-CN.md)) · [Frontend Guide](frontend/docs/README.md) · [Backend & SQLite Design](server/docs/README.md)
- **Agent Integration & Skills**: [Agent API Reference](docs/agent/AGENT_API.md) · [Bundled PilotDeck Skill](docs/agent/PILOTDECK_SKILL.md) · [OpenCode Plugin (`opencode-pilotdeck`)](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck) · [Project Status Template](docs/product/PROJECT_STATUS_TEMPLATE.md)
- **Operations & Security**: [Production Deployment](server/docs/DEPLOYMENT.md) · [Database Backup & Migration](server/docs/DATABASE.md) · [Authentication & Tokens](server/docs/AUTHENTICATION.md)

---

## Companion Agent Engineering Stack

PilotDeck works standalone with any HTTP client or AI coding agent, and pairs naturally with:

- **[CrewBeeLab/CrewBee](https://github.com/CrewBeeLab/CrewBee)** — Reusable AI Agent Team asset layer for OpenCode (roles, rules, independent review, and completion criteria).
- **[PerrinYong/jops-for-jenkins](https://github.com/PerrinYong/jops-for-jenkins)** — Agent-first Skill, Plugin, and zero-dependency Go CLI (`jops`) for Jenkins CI/CD delivery ([featured guest post on `jenkins.io/blog`](https://www.jenkins.io/blog/2026/12/23/why-ai-agents-still-need-jenkins/)).
- **[CrewBeeLab/Waggle](https://github.com/CrewBeeLab/Waggle)** — Software-first governed Agent Harness & Control Plane (`RunPermissionBoundary`, `Tool Proxy`, confirmations, and audit evidence).
- **[PerrinYong/awesome-cli-for-agents](https://github.com/PerrinYong/awesome-cli-for-agents)** - Curated directory of 87 agent-friendly CLI tools, headless micro-engines, and shell output compressors ([searchable web directory](https://perrinyong.github.io/awesome-cli-for-agents/)).
- **Author's Engineering Blog & Knowledge Network**: [Perrin Yong (`perrinyong.com`)](https://perrinyong.com/en/profile/).

## Support & Feedback

If PilotDeck fits your multi-project agent workflow, please consider giving it a ⭐ **[Star on GitHub](https://github.com/PilotDeckAgentLabs/PilotDeck)** to help other self-hosters and agent builders find it. Feedback and feature ideas are welcome in [Issues](https://github.com/PilotDeckAgentLabs/PilotDeck/issues) and [Discussions](https://github.com/PilotDeckAgentLabs/PilotDeck/discussions).

## License

Released under the [MIT License](LICENSE).

# PilotDeck · An Agent task console for work from backlog to delivery

English | [简体中文](README.zh-CN.md)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/icon-white.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/img/icon-black.png" />
    <img src="docs/img/icon-black.png" alt="PilotDeck · An Agent task console for work from backlog to delivery" width="110" />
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

**PilotDeck** turns a Markdown backlog into work you can review. Use it to coordinate creative projects, outreach and research. Choose personal or Agent-led work for each task. A supervisor recommends one eligible task at a time, a project session executes it and the owner handles decisions and sign-ins.

The task center shows who has picked up each assignment, where it stalled and what was delivered. Review artifacts, charts and evidence before starting a follow-up. Model usage and cost remain optional project statistics.

**Deployment modes.** Self-hosted is the default and keeps your existing database and logins. [PilotDeck Cloud](server/docs/CLOUD.md) supports email and password plus optional Google sign-in. Link Google under My Account to use either method with the same private project and task library. Agent tokens stay scoped to the issuing library. Existing self-hosted data stays on its original instance.

> **Explore without deploying:** Open the **[Interactive Console Showcase (`pilotdeckagentlabs.github.io/PilotDeck`)](https://pilotdeckagentlabs.github.io/PilotDeck/)**, or give [PilotDeck a ⭐ Star](https://github.com/PilotDeckAgentLabs/PilotDeck) to bookmark it for your self-hosted AgentOps stack.

![Task queue, recommendation and owner requests with sample data](docs/img/pilotdeck-tasks.png)

[Delivery report](docs/img/pilotdeck-report.png) · [Agent access](docs/img/pilotdeck-access.png) · [Project board](docs/img/pilotdeck-projects-overview.png)

## Connect an Agent

1. Start the self-hosted service below and protect the owner account and network boundary. Sign in and open **Agent 接入** at `/access`. Issue separate credentials for supervisors and workers. Choose a project scope and expiration. Copy the secret once.
2. Download the matching Skill from that page and extract it. Run the installer from the directory containing `pilotdeck-skill/` or the repository root.
3. Inject `PILOTDECK_URL` (HTTPS for remote access) and `PILOTDECK_TOKEN` into the Agent process. After verification, supervisors can run `recommend`, `approvals` and `reports`. Workers use `inbox --worker --project ID --session THREAD`.

```sh
python pilotdeck-skill/scripts/pilotdeck.py install
python pilotdeck-skill/scripts/pilotdeck.py doctor
python pilotdeck-skill/scripts/pilotdeck.py whoami
```

[Install and verify](docs/agent/PILOTDECK_SKILL.md) · [API and access rules](server/docs/API_REFERENCE.md)

Use `- [ ] [Owner] …` for work you will do yourself and `- [ ] [Agent] …` for a delegation candidate. Without a marker, the supervisor checks the goal, constraints, inputs, authorization and acceptance criteria. Unclear work stays with you. Markers never grant permission.

Open **我来推进** (`/tasks?view=mine`) to see personal tasks and reasons, record progress, finish with a report or hand a task back to the Agent. New API clients should send `executionMode` (`owner` by default, `agent` for delegation) and `executionReason`. Older stored tasks keep their previous behavior.

Open `/workspaces` to verify local folders, note paths, Codex project identifiers and responsible sessions. Use `round checklist.md` for one read-only supervisor pass. The host controls scheduling, messaging and note edits. See [supervisor workflow](pilotdeck-skill/references/supervision.md).

A global supervisor can manage unrouted work. A scoped supervisor can only access its project and tasks. Bind assignments to a worker ID so the server checks the credential along with project and session. Existing shared credentials remain supported. Unconfigured Agent credentials no longer permit anonymous project or Agent access.

## Tasks

For administrators the console opens at `/tasks`. Browse `/projects` to open the same queue scoped to one project. The cross-project queue tracks ownership, handoffs, approval requests, milestones, delivery review and versioned reports. The [PilotDeck Skill](pilotdeck-skill/SKILL.md) scans Markdown checklists locally. The console and the Skill read the same task history from PilotDeck. Use the [project commands](pilotdeck-skill/references/projects.md) for authorized project changes. Dispatch and execution remain with the host and project sessions.

For pending project decisions, approvals, paused tasks and delivery reviews, an owner can send a clarification to the supervisor or explicitly mark the task complete with a note. Direct completion records a report even without a project. Neither choice grants the requested permission or edits the source checklist.

Back up the database before upgrading to [schema v9](server/docs/DATABASE.md). SQLite 3.31+ with JSON functions is required. Only the signed-in owner resolves ambiguous projects and approval requests. Set `PM_WEB_ORIGIN` to the public origin behind a reverse proxy. Reissue managed tokens after a console restore.

## Quick Start

### Option 1: One-Command Docker Compose (Recommended for Self-Hosting)

```bash
git clone https://github.com/PilotDeckAgentLabs/PilotDeck.git
cd PilotDeck
docker compose up --build -d
```

Open **[http://localhost:8689/](http://localhost:8689/)** (default local login: `admin` / `admin` — change or gate behind reverse-proxy/tokens in production; see [Authentication Guide](server/docs/AUTHENTICATION.md)). SQLite data persists automatically in `./data/pm.db`.

### Option 2: Run Directly from Source (Python 3.10+ & Node.js 22.x)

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
| `PM_AGENT_TOKEN` | *(unset)* | Legacy global supervisor. Use a distinct `PM_TASK_WORKER_TOKEN` for legacy workers. |
| `PM_ADMIN_TOKEN` | *(unset)* | Required token (`X-PM-Token`) for `/api/admin/*` backup, restore, and deploy routes |

### Linux Bare-Metal Deployment & Automated SQLite Snapshots

```bash
sudo ./deploy_pull_restart.sh
sudo ./setup_auto_backup.sh   # Optional systemd timer for daily consistent SQLite snapshots
```

---

## Jenkins CI/CD

[The Jenkinsfile](Jenkinsfile) orchestrates the same checks and packaging as `python3 scripts/ci.py all`. Run `scripts\ci.cmd all` on Windows or `bash scripts/ci.sh all` in Bash. Both stop after local archive verification. Use Python 3.10+, Node 22.x and npm 11+. CI archives a revision-stamped release and its SHA-256 checksum. Production deployment requires an explicit `DEPLOY` selection on main and approval. See the [Jenkins setup and recovery guide](scripts/README.md).

## Documentation Map

- **Architecture & Data Flow**: [System Architecture](docs/ARCHITECTURE.md) ([中文](docs/ARCHITECTURE.zh-CN.md)) · [Frontend Guide](frontend/docs/README.md) · [Backend & SQLite Design](server/docs/README.md)
- **Agent Integration & Skills**: [Agent API Reference](docs/agent/AGENT_API.md) · [Bundled PilotDeck Skill](docs/agent/PILOTDECK_SKILL.md) · [OpenCode Plugin (`opencode-pilotdeck`)](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck)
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

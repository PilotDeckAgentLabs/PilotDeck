# PilotDeck — 轻量自托管 ProjectOps × AgentOps 协作与审计控制台

[English](README.md) | 简体中文

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/icon-white.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/img/icon-black.png" />
    <img src="docs/img/icon-black.png" alt="PilotDeck — 轻量自托管 ProjectOps × AgentOps 控制台" width="110" />
  </picture>
</p>

<p align="center">
  <a href="https://github.com/PilotDeckAgentLabs/PilotDeck/releases"><img src="https://img.shields.io/github/v/release/PilotDeckAgentLabs/PilotDeck?color=3b82f6" alt="GitHub Release" /></a>
  <img src="https://img.shields.io/badge/Stack-Flask%20%2B%20Vue%203%20%2B%20SQLite-10b981" alt="Flask + Vue 3 + SQLite" />
  <img src="https://img.shields.io/badge/Self--Hosted-Single--File%20DB-6366f1" alt="单文件 SQLite 自托管" />
  <img src="https://img.shields.io/badge/Docker-Compose%20Ready-2496ED?logo=docker&amp;logoColor=white" alt="支持 Docker Compose" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License" /></a>
  <a href="https://pilotdeckagentlabs.github.io/PilotDeck/"><img src="https://img.shields.io/badge/Live_UI-在线界面预览-f59e0b" alt="在线界面预览" /></a>
  <a href="https://github.com/PilotDeckAgentLabs/PilotDeck/stargazers"><img src="https://img.shields.io/github/stars/PilotDeckAgentLabs/PilotDeck?style=social" alt="GitHub Stars" /></a>
</p>

**PilotDeck** 是面向个人开发者与小型研发团队的轻量级自托管 **ProjectOps × AgentOps Web 控制台**（`Flask + Vue 3 + 单文件 SQLite`）。

当你同时驱动多个 AI 编程智能体（`OpenCode`、`Claude Code`、`Codex` 或自建脚本）推进多个工程项目时，PilotDeck 在同一个极简面板内提供 **多项目进度追踪**、**幂等语义化 Agent 写入口**、**Append-only 不可篡改审计时间线**（*哪个 Agent 在哪次 Run 中因何改了什么*）以及 **Token 与成本聚合可观测能力**——无需部署任何外部重型数据库，无第三方遥测。

> **免部署直接查看界面**：点击打开 **[在线交互界面导览 (`pilotdeckagentlabs.github.io/PilotDeck`)](https://pilotdeckagentlabs.github.io/PilotDeck/)**；手头暂未部署也可先点右上角 ⭐ **[Star 收藏备查](https://github.com/PilotDeckAgentLabs/PilotDeck)**。

---

## 控制台实机界面预览

### 1. 多项目推进看板与行内编辑表格（原生支持亮色 / 暗色主题）

![PilotDeck 多项目总览看板：展示 AI 研发项目状态、优先级、进度条与分类标签](docs/img/pilotdeck-projects-overview.png)

### 2. Append-Only Agent 审计时间线（`Run -> 语义 Action -> 变更前后结构化 Diff`）

![PilotDeck Agent 审计时间线：可展开核查每次 Agent Run 的状态演进与结构化变更详情](docs/img/pilotdeck-audit-timeline.png)

### 3. 项目组合统计与 Token / 成本汇总（`/api/stats` & `/api/stats/tokens`）

![PilotDeck 统计信息面板：展示按状态、优先级的项目分布与成本收益聚合指标](docs/img/pilotdeck-token-cost-stats.png)

---

## 为什么做 PilotDeck？（填补 Trace 工具与传统看板之间的断层）

| 工具类型 | 擅长解决什么 | 多 Agent 并行研发时的痛点 | PilotDeck 的差异化定位 |
| --- | --- | --- | --- |
| **底层 LLM Trace 平台**（`LangSmith`、`Langfuse`） | 单次模型调用的 Prompt/Span 级调试与耗时追踪 | 粒度过细，难以一眼回答 *“今天哪几个项目里程碑推进了？Agent 为什么改状态？哪里卡住了？”* | 以 **Project → Agent Run → Semantic Action** 组织交付进度，并按项目/模型聚合 Token 账单 |
| **传统人工任务看板**（`Linear`、`Jira`、`Notion`） | 面向纯人类手工点击的工单流转 | 无多 Agent 并发写冲突保护、无幂等动作自动记审计、更没有原生 Token 成本统计 | 原生内置 **`updatedAt + ifUpdatedAt` 乐观并发锁（`HTTP 409` 防覆盖）**、幂等 `POST /api/agent/actions` 与 `/api/agent/usage` 上报 |
| **重型多组件运维栈** | Postgres + Redis + ClickHouse 集群 | 个人开发者或小团队维护成本过高 | **单文件 SQLite（`data/pm.db`）** 零外部数据库依赖，网页端一键导出/恢复一致性快照 |

---

## 从项目到任务

PilotDeck 是面向个人开发者与内部团队的 **项目与 Agent 任务控制台**。项目组织资源和长期进度，每个可验收的任务都有独立的负责人、审批、执行记录和交付报告。

管理员登录后默认进入 **任务中心**（`/tasks`）。也可先看 **项目**（`/projects`），再从项目详情进入 **项目任务**。按项目、阶段、时间或优先级浏览。综合排序先看待审批、归属、验收和阻塞，再看执行与待办。推荐只选可委派任务，同优先级先进先出。待领取和执行中的任务超过 24 小时未更新时显示“待跟进”，不自动改派。

1. 在网页建任务，或通过 [PilotDeck Skill](pilotdeck-skill/references/tasks.md) 在本地扫描 Markdown 待办，核对后逐项登记。项目不明时由 Owner 选择。原清单保持不变。
2. 主管记录目标项目和会话，通过宿主交接。项目会话领取后上报进展、里程碑和制品。登记委派、暂停、审批通过都不会直接启动或停止外部进程。
3. 待处理请求按任务排队。登录只在原应用进行。通过后由原会话重新领取，驳回后暂停。执行方交付后主管核验，生成可打印、可修订的报告，可附截图、数据图、链接和后续任务。

任务接口为 `GET /api/tasks/board`、`GET/POST /api/tasks`、`GET /api/tasks/<id>`、`POST /api/tasks/<id>/actions`。任务版本与项目 updatedAt 独立。项目进度仍由原有项目流程管理。升级前备份数据库，启动时自动迁移到 v6，要求 SQLite 3.31+ 并启用 JSON 函数。有任务的项目受删除保护。详见[任务模型与目录结构](docs/ARCHITECTURE.zh-CN.md)。

任务中心要求登录管理员会话。Skill 使用服务端与客户端约定的 `PM_AGENT_TOKEN`，可另配不同的 `PM_TASK_WORKER_TOKEN` 供可信执行方回报。仅在安全环境中配置，避免将令牌写进仓库。远程客户端需设置授权的 HTTPS `PILOTDECK_URL`，反向代理改变源时在服务端设置 `PM_WEB_ORIGIN` 为浏览器访问源。执行方共享身份不提供租户隔离。首次使用请先保护原有默认账号和服务网络边界。

验证命令为 `python -m unittest -v scripts.test_tasks scripts.smoke_test_api`。安装 Playwright 和 Edge 并构建前端后可执行 `python -m scripts.smoke_tasks_ui`，测试使用临时库。

---

## 核心能力

- **项目推进管理**：支持卡片视图拖拽排序与表格行内快速编辑，覆盖 `planning | in-progress | paused | completed | cancelled` 状态、`0–100%` 进度、优先级、标签与成本/收入账本。
- **语义化动作写入口（Agent Action）**：通过 `POST /api/agent/actions` 统一执行状态流转、进度递增（`bump_progress`）、追加备忘与标签变更，**单次调用自动写入带 `before/after` 快照的幂等审计事件**。
- **多 Agent 乐观并发安全**：支持 `ifUpdatedAt` 精确版本校验，防止多个并发 Agent 会话静默覆盖彼此的状态更新。
- **过程可审查（Append-only Timeline）**：按时间顺序完整留存 `projectId / runId / agentId` 关联轨迹，降低跨会话交接与排障摩擦。
- **Token 与成本可观测**：配合 [`opencode-pilotdeck`](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck) 插件或任意 HTTP 脚本上报 `usage`，通过 `/api/stats/tokens` 按天、项目、Agent、工作区与模型聚合成本趋势。

---

## 10 行代码接入任意 AI Agent

除了直接使用仓库内置的 [`pilotdeck-skill`](docs/agent/PILOTDECK_SKILL.md)，任何脚本或 Agent 均可通过标准 JSON HTTP 接口幂等上报进度与 Token 消耗：

```bash
# 1. 语义化推进项目进度并自动生成幂等审计时间线记录
curl -s -X POST http://localhost:8689/api/agent/actions \
  -H "Content-Type: application/json" \
  -d '{
    "agentId": "opencode/coding-leader",
    "runId": "run-20261209-01",
    "actions": [
      { "id": "act-001", "projectId": "proj-crewbee", "type": "bump_progress", "params": { "delta": 15 } },
      { "id": "act-002", "projectId": "proj-crewbee", "type": "append_note", "params": { "note": "完成 375 项契约测试与独立 Reviewer 验收", "alsoWriteToProjectNotes": true } }
    ]
  }'

# 2. 幂等上报当次会话 Token 与费用消耗
curl -s -X POST http://localhost:8689/api/agent/usage \
  -H "Content-Type: application/json" \
  -d '{"id":"usage-ses-01","projectId":"proj-crewbee","runId":"run-20261209-01","agentId":"opencode/coding-leader","model":"anthropic/claude-sonnet-4-5","promptTokens":18400,"completionTokens":3200,"totalTokens":21600,"cost":0.11}'
```

完整接口规范见 **[Agent API 集成指南 (`docs/agent/AGENT_API.md`)](docs/agent/AGENT_API.md)**。

---

## 快速开始

### 方式一：Docker Compose 一键自托管（推荐）

```bash
git clone https://github.com/PilotDeckAgentLabs/PilotDeck.git
cd PilotDeck
docker compose up --build -d
```

浏览器访问 **[http://localhost:8689/](http://localhost:8689/)**（本地初始账户：`admin` / `admin`，公网或团队环境请及时修改并配置反向代理与访问口令，详见 [认证系统说明](server/docs/AUTHENTICATION.md)）。SQLite 数据自动持久化至 `./data/pm.db`。

### 方式二：本地源码运行（Python 3.10+ & Node.js 22+）

```bash
# 1. 安装后端依赖
python -m pip install -r requirements.txt

# 2. 构建 Vue 3 前端静态产物
cd frontend
npm ci
npm run build
cd ..

# 3. 启动服务（默认监听 http://localhost:8689）
python server/main.py
```

Windows 环境也可直接运行 `.\start_server.ps1` 或 `start_server.bat`；Linux 服务器一键拉取更新与定时快照备份可运行 `sudo ./deploy_pull_restart.sh` 与 `sudo ./setup_auto_backup.sh`。

### 核心环境变量

- `PM_PORT`：服务监听端口（默认 `8689`）
- `PM_DEBUG`：调试开关（默认 `0`）
- `PM_DB_FILE`：单文件 SQLite 路径（默认 `data/pm.db`）
- `PM_AGENT_TOKEN`：可选 Agent 写入令牌（请求头 `X-PM-Agent-Token`）
- `PM_ADMIN_TOKEN`：运维备份/恢复/部署接口管理口令（请求头 `X-PM-Token`）

---

## Jenkins 构建与发布

[Jenkinsfile](Jenkinsfile) 编排阶段，具体命令由 [scripts/](scripts/README.md) 维护。使用 Python 3.10+、Node.js 22.x、npm 11+ 和 Bash，在仓库根目录执行 `python3 scripts/ci.py all` 即可完成本地检查、构建和打包。默认不发布。生产部署仅向 main 开放，需勾选 `DEPLOY` 并确认。部署端使用独立的 systemd 版本目录，原有手动更新入口继续保留。

## 文档导航与关联生态

- **架构与前后端手册**：[架构总览](docs/ARCHITECTURE.zh-CN.md)（[EN](docs/ARCHITECTURE.md)） · [前端指南](frontend/docs/README.md) · [后端与数据库设计](server/docs/README.md)
- **Agent 接入与运维**：[Agent API 指南](docs/agent/AGENT_API.md) · [PilotDeck Skill](docs/agent/PILOTDECK_SKILL.md) · [OpenCode 插件 (`opencode-pilotdeck`)](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck) · [生产部署](server/docs/DEPLOYMENT.md) · [数据库备份恢复](server/docs/DATABASE.md)
- **互补 Agent 工程生态**：
  - **[CrewBeeLab/CrewBee](https://github.com/CrewBeeLab/CrewBee)** —— 面向 OpenCode 起步的可复用 AI Agent Team 资产层（角色分工、规则、独立审查与验收标准）。
  - **[PerrinYong/jops-for-jenkins](https://github.com/PerrinYong/jops-for-jenkins)** —— 面向 AI Agent 的 Jenkins CI/CD 工程 Skill 与零依赖 Go CLI `jops`（[设计文章已刊载于 `jenkins.io/blog` 官方博客](https://www.jenkins.io/blog/2026/12/23/why-ai-agents-still-need-jenkins/)）。
  - **[CrewBeeLab/Waggle](https://github.com/CrewBeeLab/Waggle)** —— 软件产品优先的受控 Agent Harness 与控制面（权限边界、Tool Proxy、确认协议与审计证据）。
- **[PerrinYong/awesome-cli-for-agents](https://github.com/PerrinYong/awesome-cli-for-agents)**：精选 87 个面向 AI Coding Agent 的低 Token 命令行工具、无头微引擎与输出压缩器（附[在线可筛选目录](https://perrinyong.github.io/awesome-cli-for-agents/)）。
  - **作者博客与公开知识网络**：[石心 · Perrin Yong (`perrinyong.com`)](https://perrinyong.com/profile/)。

## 支持与反馈

如果 PilotDeck 契合你的多项目 Agent 管理需求，欢迎点亮右上角 ⭐ **[GitHub Star](https://github.com/PilotDeckAgentLabs/PilotDeck)**，帮助更多自托管与 Agent 开发者发现本项目。欢迎在 [Issues](https://github.com/PilotDeckAgentLabs/PilotDeck/issues) 或 [Discussions](https://github.com/PilotDeckAgentLabs/PilotDeck/discussions) 提出建议。

## 开源许可证

本项目采用 [MIT License](LICENSE) 开源。

# PilotDeck · 从待办到交付的 Agent 任务控制台

[English](README.md) | 简体中文

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/icon-white.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/img/icon-black.png" />
    <img src="docs/img/icon-black.png" alt="PilotDeck · 从待办到交付的 Agent 任务控制台" width="110" />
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

**PilotDeck** 帮你把创作、推广和调研清单里的想法逐项变成可以验收的成果。一个任务对应一个目标，项目提供执行环境。每条任务可由你本人推进，也可以由主管推荐、项目会话执行。登录和授权仍由你决定。

打开任务中心，查看现在能推进什么、哪些任务在等你、谁已经接手、上次做到了哪里。交付时直接查看结论、关键步骤、图表和制品，再决定是否启动后续研究、整理或对外触达。模型用量与费用保留为可选的项目统计。

**部署方式**　默认自托管，沿用原有数据库和登录方式。[PilotDeck Cloud](server/docs/CLOUD.md) 支持邮箱密码和可选的 Google 登录。在「我的账号」完成绑定后，两种方式进入同一个项目与任务库。Agent Token 只对签发它的库有效。自托管数据不会自动迁入 Cloud。

> **免部署直接查看界面**：点击打开 **[在线交互界面导览 (`pilotdeckagentlabs.github.io/PilotDeck`)](https://pilotdeckagentlabs.github.io/PilotDeck/)**；手头暂未部署也可先点右上角 ⭐ **[Star 收藏备查](https://github.com/PilotDeckAgentLabs/PilotDeck)**。

![任务中心演示数据，展示待办、推荐项和等待人工处理的事项](docs/img/pilotdeck-tasks.png)

[交付报告预览](docs/img/pilotdeck-report.png) · [Agent 接入预览](docs/img/pilotdeck-access.png) · [项目视图](docs/img/pilotdeck-projects-overview.png)

## Agent 接入

1. 启动下方的自托管服务，先保护管理员账号与访问入口。登录后打开 **Agent 接入**（`/access`）。分别给主管、项目执行方创建独立 Token，选择项目范围与有效期。明文仅显示一次。
2. 从接入页下载配套 Skill，解压后在包含 `pilotdeck-skill/` 的目录执行安装命令。也可在源码根目录运行。
3. 在每个 Agent 的进程环境中注入 `PILOTDECK_URL`（远程用 HTTPS）与 `PILOTDECK_TOKEN`。验证身份后，主管可用 `recommend`、`approvals`、`reports` 查下一项任务、待审批请求和报告。执行方使用 `inbox --worker --project ID --session THREAD` 查询委派。

```sh
python pilotdeck-skill/scripts/pilotdeck.py install
python pilotdeck-skill/scripts/pilotdeck.py doctor
python pilotdeck-skill/scripts/pilotdeck.py whoami
```

[安装与身份核对](pilotdeck-skill/references/authentication.md) · [任务协作](pilotdeck-skill/references/tasks.md) · [权限与接口](server/docs/API_REFERENCE.md)

在清单中写 `- [ ] [Owner] 事项` 表示自己推进，写 `- [ ] [Agent] 事项` 表示交给 Agent 评估。未标记时，主管根据目标、约束、资料、授权和验收标准判断。信息不足时交给你。标记本身不授予权限。

在 **我来推进**（`/tasks?view=mine`）查看原因、记录进度、完成并生成报告，或交给 Agent。自动巡检跳过本人任务。API 建档传 `executionMode`（默认 `owner`，委派用 `agent`）和 `executionReason`。旧任务保留原有行为。

在 **工作空间**（`/workspaces`）维护工程目录、笔记路径、Codex 工程和各会话职责。使用 `round 清单.md` 在本地核对高优先级待办与历史报告。定时调用、发送消息、授权后的笔记编辑由宿主执行。详见[主管巡检与存量核查](pilotdeck-skill/references/supervision.md)。

全局主管可以跨项目建档和管理未归属任务。项目主管仅能访问指定项目和该项目的任务。给执行方委派时建议选择具体的执行方 Token，服务端会同时校验凭据、项目与会话。旧的共享凭据仅作兼容，未配置时不再允许匿名访问项目或 Agent 接口。

## 从项目到任务

PilotDeck 是面向个人开发者与内部团队的 **项目与 Agent 任务控制台**。项目组织资源和长期进度，每个可验收的任务都有独立的负责人、审批、执行记录和交付报告。

管理员登录后默认进入 **任务中心**（`/tasks`）。也可先看 **项目**（`/projects`），再从项目详情进入 **项目任务**。按项目、阶段、时间或优先级浏览。综合排序先看待审批、归属、验收和阻塞，再看执行与待办。推荐只选可委派任务，同优先级先进先出。待领取和执行中的任务超过 24 小时未更新时显示“待跟进”，不自动改派。

1. 在网页建任务，或通过 [PilotDeck Skill](pilotdeck-skill/references/tasks.md) 在本地扫描 Markdown 待办，核对后逐项登记。项目不明时由 Owner 选择。原清单保持不变。
2. 主管记录目标项目和会话，通过宿主交接。项目会话领取后上报进展、里程碑和制品。登记委派、暂停、审批通过都不会直接启动或停止外部进程。
3. 待处理请求按任务排队。登录只在原应用进行。通过后由原会话重新领取，驳回后暂停。执行方交付后主管核验，生成可打印、可修订的报告，可附截图、数据图、链接和后续任务。

待确认项目、待审批、已暂停和待验收的任务都可以点 **补充说明**。选择 **交给主管核对** 会保留原申请，主管巡检时核对并回复。任务已在别处完成时，写明情况并点 **标记为已完成** 即可生成报告，无需指定项目。两种操作都不会批准原申请或修改源清单。

任务接口为 `GET /api/tasks/board`、`GET/POST /api/tasks`、`GET /api/tasks/<id>`、`POST /api/tasks/<id>/actions`。任务版本与项目 updatedAt 独立。控制台和 Skill 从服务端读取同一份任务历史。调整项目属性时使用[项目命令](pilotdeck-skill/references/projects.md)。升级前备份数据库，启动时自动迁移到 v9，要求 SQLite 3.31+ 并启用 JSON 函数。有任务的项目受删除保护。详见[任务模型与目录结构](docs/ARCHITECTURE.zh-CN.md)。

在反向代理后按浏览器实际访问源设置 `PM_WEB_ORIGIN`。通过控制台恢复备份会吊销快照中的所有独立 Token，恢复后请重新签发。

## 快速开始

### 方式一：Docker Compose 一键自托管（推荐）

```bash
git clone https://github.com/PilotDeckAgentLabs/PilotDeck.git
cd PilotDeck
docker compose up --build -d
```

浏览器访问 **[http://localhost:8689/](http://localhost:8689/)**（本地初始账户：`admin` / `admin`，公网或团队环境请及时修改并配置反向代理与访问口令，详见 [认证系统说明](server/docs/AUTHENTICATION.md)）。SQLite 数据自动持久化至 `./data/pm.db`。

### 方式二：本地源码运行（Python 3.10+ & Node.js 22.x）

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
- `PM_AGENT_TOKEN`：兼容旧版全局主管凭据，执行方使用不同的 `PM_TASK_WORKER_TOKEN`。新接入使用独立 Token。
- `PM_ADMIN_TOKEN`：运维备份/恢复/部署接口管理口令（请求头 `X-PM-Token`）

---

## Jenkins 构建与发布

[Jenkinsfile](Jenkinsfile) 编排阶段，具体命令由 [scripts/](scripts/README.md) 维护。使用 Python 3.10+、Node.js 22.x、npm 11+ 和 Bash，在仓库根目录执行 `scripts\ci.cmd all`（Windows）或 `bash scripts/ci.sh all`（Bash）即可完成本地检查、构建、打包与制品验证。也可以用 `python3 scripts/ci.py <阶段名>` 单步执行。默认不发布。生产部署仅向 main 开放，需勾选 `DEPLOY` 并确认。部署端使用独立的 systemd 版本目录，原有手动更新入口继续保留。

## 文档导航与关联生态

- **架构与前后端手册**：[架构总览](docs/ARCHITECTURE.zh-CN.md)（[EN](docs/ARCHITECTURE.md)） · [前端指南](frontend/docs/README.md) · [后端与数据库设计](server/docs/README.md)
- **Agent 接入与运维**：[Agent API 指南](docs/agent/AGENT_API.zh-CN.md) · [PilotDeck Skill](docs/agent/PILOTDECK_SKILL.zh-CN.md) · [OpenCode 插件 (`opencode-pilotdeck`)](https://github.com/PilotDeckAgentLabs/opencode-pilotdeck) · [生产部署](server/docs/DEPLOYMENT.md) · [数据库备份恢复](server/docs/DATABASE.md)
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

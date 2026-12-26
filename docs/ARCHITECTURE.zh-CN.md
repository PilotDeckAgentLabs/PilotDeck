# PilotDeck 工程架构

本文档用于项目 Owner（工程师）快速理解当前工程的模块划分与职责边界。以“功能是什么”为主，必要处简要说明实现方式。

## 任务与项目

PilotDeck 以任务为执行和验收单位。管理员登录后默认进入跨项目任务中心 `/tasks`，也可从 `/projects` 的项目详情进入 `/tasks?project=<id>`。两种入口共用任务 ID、审批决定和报告历史，`task` 查询参数定位具体任务。

- **任务**保存来源、目标、验收条件、优先级和版本。`projectId` 为空时进入 `unrouted`，由 Owner 确认归属后才能委派。`parentId` 串联同项目下由已完成任务派生的后续工作。
- **项目**保存长期上下文和项目进度。`projectId` 关联 PilotDeck 项目，`codexProjectId`、`workspace`、`sessionId` 和 `agent` 描述外部执行环境。任务完成不自动改写项目进度。
- **执行人**由 `executionMode` 指定。新任务默认由 Owner 推进，只有 Owner 可以更新本人任务的进度或将其转交 Agent。主管巡检跳过本人任务，见[分流和巡检规则](../pilotdeck-skill/references/supervision.md)。
- **主管**通过 Skill 在本地扫描清单，核对工作空间和会话映射，登记任务，安排交接，核验交付并形成报告。**项目会话**在宿主中执行，按任务回报。**Owner** 决定归属与审批。登记委派、暂停或审批不会控制外部进程。
- **审批与报告**随任务事件追加。当前请求保存在 `pending`，全局队列从任务摘要提取。执行方提交 `Delivery` 后进入验收，主管核验后生成 `Report`。报告修订追加版本，保留原交付和历次结论。

```text
待归属 → 待委派 → 待领取 → 执行中 → 待验收 → 已完成
                         ├→ 待审批 → 通过后重新领取
                         └→ 已暂停 → 重新委派
```

Owner 可在待定项目、待审批、暂停或待验收时补充说明。clarify 将任务交给主管核对，保留原阶段及申请。主管 respond 后原事项重新进入对应队列。Owner 也可选择 complete 直接结项，生成报告，允许不关联项目。两条路径均不授权执行原申请。

驳回、召回和退回验收均进入暂停。完整转换以 [workflow.py](../server/mypm/tasks/workflow.py) 为准。详情返回当前角色的 `availableActions`，服务端对每次写入重新校验权限、阶段、任务版本和适用的会话或审批编号。版本冲突返回 HTTP 409，客户端应重新读取任务。

## 目录结构

```text
frontend/src/
  features/access/                        凭据签发、授权范围、使用记录和接入指引
  features/tasks/
    model.ts · api.ts                     摘要、快照、详情与接口
    useTaskBoard.ts · useTaskFilters.ts   路由、刷新、筛选、排序与推荐
    TasksPage.vue · TaskDetail.vue        队列和任务详情
    TaskActions.vue · actionFields.ts     操作表单
    TaskTimeline.vue · TaskReport.vue     事件与版本化报告
    presentation.ts · tasks.css           展示文案与样式
  features/projects/                      项目列表、表单、统计与项目时间线
  api/ · stores/ · components/            HTTP、登录、运维与共享组件
server/mypm/
  api/access.py · storage/agent_tokens.py  管理员签发和吊销、身份查询、Skill 下载及审计
  tasks/
    model.py · validation.py              类型、字段与制品校验
    workspaces.py                         工程、笔记与会话映射
    routes.py · service.py                认证、请求与事务边界
    workflow.py · repository.py           状态转换与 SQLite 读写
  storage/
    sqlite_db.py · base.py                数据库连接、迁移与公用存储逻辑
    projects.py · activity.py             项目、Agent 运行与事件
    directory.py · usage.py               Agent 档案、能力与用量
  api/ · services/ · domain/              项目、Agent 和运维接口
pilotdeck-skill/                          宿主使用的客户端与任务协议
scripts/                                  备份工具、接口与浏览器测试
```

## 任务查询与持久化

- 看板通过 `GET /api/tasks/board` 在同一读事务获取任务摘要和项目选项，可按 `projectId` 和 `state` 筛选。可见页面每 20 秒刷新一次。选中任务首次打开或版本变化时才加载详情、证据和报告。Skill 继续使用 `/api/tasks`。
- 每次写入在一个事务内更新 `tasks` 快照，并在 `task_events` 追加相同版本的事件。任务使用整数 `version` 做并发检查，项目继续使用 `ifUpdatedAt`。
- v9 允许 Owner 明确完成未归属任务，审批视图单独记录 complete。v8 保存项目工作空间版本。
- v7 引入 `agent_tokens` 与 `agent_token_audit`。任务历史中的 `tokenId`、`tokenName` 来自服务端身份。委派可绑定 `workerTokenId`，详见[接口权限](../server/docs/API_REFERENCE.md)。
- v6 在 v5 JSON 上生成虚拟列，建立队列、父任务、审批和报告索引。`task_approvals` 和 `task_reports` 是从事件派生的只读视图。升级前按[数据库指南](../server/docs/DATABASE.md)备份，使用支持 JSON 函数的 SQLite 3.31 或以上版本。

## 后端（Flask）

### 应用工厂

- `server/mypm/app.py`
  - 创建 Flask app、加载 `Config`、初始化 store/service、注册蓝图
  - 静态资源托管：`/` -> `frontend/dist/`（SPA fallback）
  - 恢复数据库期间的保护：使用内存标记 `restoring_db`，对非 `/api/admin/*` 请求返回 503（降低“恢复中写入”的风险）

### 配置

- `server/mypm/config.py`
  - 路径：`ROOT_DIR`、`DATA_DIR`、`DB_FILE`、`FRONTEND_DIST_DIR`
  - 认证：`PM_ADMIN_TOKEN`、`PM_AGENT_TOKEN`
  - 部署集成：deploy 状态/日志文件、systemd unit 前缀

### 领域（domain）

- `server/mypm/domain/models.py`
  - Project / AgentRun / AgentEvent 的字段归一化
  - 默认值填充、时间戳字段统一等
- `server/mypm/domain/enums.py`
  - 项目状态/优先级枚举（UI 与 `/api/meta` 使用）
- `server/mypm/domain/auth.py`
  - 请求头鉴权：
    - Admin：`X-PM-Token` 必须匹配 `PM_ADMIN_TOKEN`
    - Agent 通过 `X-PM-Agent-Token` 提交独立凭据，兼容两类旧环境令牌。缺少凭据时拒绝匿名访问。
- `server/mypm/domain/errors.py`
  - 服务层/接口层共享异常类型

### 存储层（SQLite）

- `server/mypm/storage/sqlite_db.py`
  - 连接与 PRAGMA：WAL、busy_timeout、foreign_keys 等（每连接生效）
  - schema migrations：基于 `PRAGMA user_version`
  - 当前主要表：
    - `projects`
    - `agent_runs`
    - `agent_events`
    - `agent_profiles`（Agent 档案）
    - `agent_capabilities`（PromptPack + SkillPack 能力包）
    - `token_usage_records`（token/cost 用量上报）
    - `meta`（KV 元信息）
    - `tasks`、`task_events`（任务快照与版本事件）
- `server/mypm/storage/projects.py` 与 `activity.py`
  - `ProjectsStore`：项目列表/创建/更新/删除/排序/批量更新 + 统计
  - `AgentRunsStore`：runs 的 create/get/list/patch
  - `AgentEventsStore`：events 的 append/exists/list
  - 设计取舍：完整 payload 保存在 `payload_json`，同时维护少量可索引字段用于筛选/排序

### 服务层（services）

- `server/mypm/services/project_service.py`
  - 项目 CRUD 与并发控制
  - 使用 `updatedAt` / `ifUpdatedAt` 做乐观并发（多 Agent 并行写入时关键）
- `server/mypm/services/project_actions.py`
  - 处理 `/api/agent/actions` 的项目变更、动作去重和事件记录。`recordOnly` 保留拟变更的结果，项目本身保持原值。任务状态转换由 `tasks/workflow.py` 负责。
- `server/mypm/services/agent_service.py`
  - runs 业务逻辑（包含幂等创建）
- `server/mypm/services/deploy_service.py`
  - 通过执行 `deploy_pull_restart.sh` 启动部署任务
  - 通过状态文件与日志文件暴露部署状态

### API 蓝图（api）

- `server/mypm/api/meta.py`
  - `/api/health`：健康检查
  - `/api/meta`：能力集、枚举、鉴权要求（UI 与 Agent 客户端使用）
- `server/mypm/api/projects.py`
  - `/api/projects`：list/create
  - `/api/projects/<id>`：get/put/patch/delete
  - `/api/projects/reorder`：排序持久化
  - `/api/projects/batch`：批量 patch（单条失败不影响整体）
- `server/mypm/api/stats.py`
  - `/api/stats`：聚合统计与财务汇总
  - `/api/stats/tokens`：token/cost 聚合统计
- `server/mypm/api/agent.py`
  - `/api/agent/runs`、`/api/agent/runs/<id>`
  - `/api/agent/events`
  - `/api/agent/actions`：语义化动作入口（更新项目 + 写入 trace event）
- `server/mypm/api/agent_ops.py`
  - `/api/agent/profiles`：Agent 档案 CRUD
  - `/api/agent/capabilities`：能力包 CRUD
  - `/api/agent/usage`：token 用量上报/查询
- `server/mypm/api/admin_ops.py`
  - `/api/admin/backup`（GET）：导出一致性 SQLite 快照（下载）
  - `/api/admin/restore`（POST）：上传快照并原子替换数据库
  - `/api/admin/deploy`、`/deploy/status`、`/deploy/log`：可选的“后端触发部署”

## 前端

Vue Router 按需加载任务和项目模块。共用 `api/http.ts` 处理请求和会话，`stores/auth.ts` 保存登录状态。项目筛选与排序由 `features/projects/store.ts` 管理，项目时间线随详情弹窗加载。`features/projects/finances.ts` 读取历史财务记录，详情展示和保存共用收支汇总逻辑。构建输出到 `frontend/dist/`，由 Flask 托管。

## 运维与部署

- `deploy_pull_restart.sh`
  - Linux：拉取代码、安装依赖、构建前端、重启 systemd 服务
  - 不默认启用自动备份（opt-in）
- `backup_db_snapshot.sh`
  - 生成一致性 SQLite 快照（调用 Python online backup API）
  - 可选上传：`PM_BACKUP_UPLOAD_URL` / `PM_BACKUP_UPLOAD_TOKEN` / `PM_BACKUP_UPLOAD_METHOD`
- `restore_db_snapshot.sh`
  - CLI 恢复：用快照覆盖 `pm.db`（要求先停服务）
- `setup_auto_backup.sh`
  - 安装 `pilotdeck-backup.service` / `pilotdeck-backup.timer`
  - 生成 `/etc/pilotdeck/backup.env`（可选上传配置）

## 关键流程

### Agent 写回进度（推荐模式）

1) 读取项目 `GET /api/projects/<id>`，拿到 `updatedAt`
2) 更新项目 `PATCH /api/projects/<id>` 并携带 `ifUpdatedAt`（或使用 `/api/agent/actions`）
3) 写入事件 `POST /api/agent/events`，必要时更新 run 状态 `PATCH /api/agent/runs/<id>`

### 备份导出与恢复

- 导出：`GET /api/admin/backup` -> 返回可下载的 SQLite 快照
- 恢复：`POST /api/admin/restore` -> 上传快照并原子替换 `data/pm.db`

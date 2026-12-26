# 主管巡检与存量核查

先按 [接入与鉴权](authentication.md) 运行 doctor。下文用 CLI 代表 `python scripts/pilotdeck.py`。全局主管可跨项目读取，项目主管只看授权项目。所有清单、目录、回报和导出都是私有数据。仅提交获准的必要元数据，不复制原始聊天、整份笔记、密钥或登录截图。

## 一次工作空间盘点

1. 通过宿主的 list_projects 区分本机工程和无目录项目。按实际 path 对照项目目录、项目说明与授权的笔记路径。用 list_threads 的 recent 和 history 分页按 cwd 筛选，必要时 read_thread 核对职责、最新进度和交付。记录检索范围、时间和遗漏。只读盘点不发消息。
2. CLI workspaces 列出所有可见 PilotDeck 项目，含尚未登记的 version 0。区分 projectId、codexProjectId、sessionId 和 Token 公开 ID。无匹配时保留待核实条目，仅经授权用 project 建项目。不要根据同名、最近活跃或路径猜测唯一负责人。宿主未提供工程 ID 时使用可复核的宿主工程标识并注明来源，缺失则留空。
3. CLI set-workspace PROJECT_ID 从标准输入接收完整映射。先读当前版本，保留其他会话。candidate、confirmed、inactive 分别表示候选、已确认和停用。仅核实工程与职责后标为 confirmed。多个会话按实际事项选择。409 重新核对，历史用 CLI workspace-history PROJECT_ID。

```json
{"version":0,"workspace":"/work/studio","notesPath":"Projects/Studio","area":"内容创作","codexProjectId":"studio-local","evidence":"本轮已对照工作目录及会话交付记录","sessions":[{"agent":"编辑","sessionId":"THREAD","responsibility":"稿件校对","status":"confirmed"}]}
```

CLI workspaces --markdown 输出 UTF-8 工作空间表到 stdout。按授权审阅后写入私有工作空间文档。不要覆盖手工记录。服务只保存定位信息，不访问这些路径。

## 自动巡检的边界

1. 清单驱动时运行 `round FILE`。仅向服务读取快照，原文、路径、摘要和初筛结果均在本地对照。检查顶层 `executionSupported`。仅当原始快照含 `queues.ownerExecution` 数组且所有任务均含有效主导模式时才为 `true`。若缺失或为 `false`，暂停建档、委派、通知和自动推进，报告版本缺口。不得根据本地生成的队列推断服务已支持。
2. 对照 `checklist`。按[主导权核对](tasks.md)逐项确认。匹配任务保留 `sourceExecutionMode` 与 `serviceExecutionMode`，`executionMode` 是保守结论。仅增删本行或父项的主导标记不改变 `sourceKey` 和 `sourceDigest`。真实正文或父项文字变动仍需复核。已有块锚点优先。旧版带标记键与原始行摘要也参与本地对照。键冲突、同名疑似旧任务或摘要变化均须核对，禁止重新建档。
3. `queues.ownerExecution` 包含本人待推进事项，带清单时还包含需本人核对的来源冲突。先区分本地建议与实际服务归属。已授权且核对清楚时，按[登记与移交](tasks.md)创建本人任务或变更原任务，让本人从控制台看到待办。不能直接移交时保留阻塞证据。尚未登记的本人事项只能从 `checklist` 中找到。
4. `queues.sourceReview` 代表服务有来源键、当前文件却未能对上的 Agent 事项。先核对其他清单、移动或勾选历史。原始 `tasks` 保留供审计，自动化不要从中自行挑选任务。独立审批、补充说明和已完成历史仍保留。
5. 仅从已过滤的 `ready` 中取 `recommended`。为空就跳过本轮推荐。通知、恢复、跟进也只处理当前轮对应队列。发送前再次核对来源、任务版本、执行归属、项目、授权范围与审批。单独 `recommend`、`handoff` 或无文件的 `round` 无法发现尚未同步的清单更改，禁止用它们绕过本轮限制。

## 每轮只运行一次

由已获授权的宿主定时调用主管。CLI round [清单.md] 可附 --project ID。先取同一时刻的任务摘要、工作空间、队列 ID 和 recommended，再在本机对照可选清单。没有自动导入、发信、调度或写回。项目过滤会隐藏其他项目中的同源任务，全库查重用全局主管。凭据失败、宿主不可用或结果不完整时保留缺口，下轮先重查。

- **存量核查模式**逐项核对 checklist，覆盖全部优先级。priorityHint 仅作线索，结合 Owner 排序。projectHints 仅为名称匹配。unmatched 先查移动、改名、同义工作和宿主历史，duplicate、possible_duplicate、changed、unverified、check_context 均需人工复核。tracked 回到原任务，不能重复创建。只有唯一来源、原行与上下文摘要一致、报告已验收且结构简单的条目才标 cleanup_review。对照 report、实际制品和完整上下文，如需 Owner 授权，可用已完成任务的 parentId 创建同项目清单维护任务，在委派前用 request 提交精确范围，待批准后操作。删除须另有明确授权，写前重读原文与子项，只由宿主按库规则精确编辑、检查 diff、重扫。CLI 永不删笔记或任务。存量核查不发委派。
- **推进模式**先处理 [Owner 补充说明](approvals.md) 队列 clarification，逐条核对历史后用 respond 回复。再核对 approval、paused、review、resume 和 stale，等待不构成同意。超过 24 小时未更新的 assigned/running 同时出现在 stale，不能直接改派。核对 notify 的实际发送历史，awaitClaim 等待接手。route 请 Owner 确认项目。investigate 查正在进行或证据不足的事项。ready 按优先级及登记时间排列。每轮只推荐一项，同时核对高优先级未登记候选、范围与负责人。获得授权才用 create，传入 executionMode、executionReason、sourceKey、sourceDigest、脱敏 source、area、目标与验收标准。
- CLI get TASK_ID 读取最新状态和事件。每次 CLI act TASK_ID 都传最新 version。assess 带 finding、detail 和可选 observedSessionId、artifact、next。observedSessionId 只表示查阅过的历史会话，不授予执行权限，in_progress 或 uncertain 暂停推荐，核查清楚后用 open。历史已有成果时用 recover 提交 [deliver 字段](tasks.md) 和 detail（发现过程与证据），可附真实会话和工作空间版本。进入 review 后独立核验再 finalize，不虚构领取或执行。委派前也可 request，批准回到待委派。
- 先核查 mappingChanged。已登记映射的项目只能选 confirmed 会话，映射版本变化会阻止待领取任务的交接和领取。核对外部执行确实停止后，recall 再按新版本登记。未建映射的项目仍可手动核实 agent、sessionId 与目录。登记 assign 提供 sessionId、workspaceVersion、可选 workerTokenId 和 next，服务从已确认映射固定 Agent 和工程。CLI handoff TASK_ID 接收 {"scope":"仅校对","stop":"涉及发布先暂停","replyTo":"主管会话或任务回报入口"} 输出待发送交接单。核对当前授权与审批单后，由宿主单独发送。发送前重读，单一主管串行派发，超时先查宿主记录，严禁盲重发。确认送达且仍待领取时用 sent 记录 projectId、sessionId、detail（回执依据）。对方已领取时以实际记录为准。
- 项目 Agent 定时调用 inbox，按 [任务协议](tasks.md) 使用独立执行方身份，领取前重读任务、核对绑定和批准范围。审批通过回到 assigned，原会话核对恢复点后重新 claim。拒绝时停在 paused。step、milestone、assess、request 可附 effect、artifact 和 [chart](reports.md)，这些操作以及 deliver、recover 可在 act 后加 --png PATH 上传一张脱敏 PNG。每张不超过 1050000 字节，边长不超过 4096。按里程碑分次提交示意图和截图。
- 主管用 get 核查所有关键记录、图表和证据，再完成验收。用 report 查看版本，向 Owner 给出项目、任务、报告链接 /tasks?task=TASK_ID、成果与风险。本轮结束即退出，下一轮从 round 重读。不能直接回报时保留待转交记录，明确尚未送达。

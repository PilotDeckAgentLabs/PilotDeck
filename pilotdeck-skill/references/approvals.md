# 待我处理与审批

主管用 `python scripts/pilotdeck.py approvals` 查看待审列表，可加 `--project PROJECT_ID`。每项返回任务 ID、标题、项目 ID、请求 ID、类型、请求内容、恢复条件和发起时间。`python scripts/pilotdeck.py get TASK_ID` 查询完整上下文和历史决定。归属待确认的任务另在 `tasks` 中查看 `unrouted` 状态。

## 主导权与审批

本人主导的任务留在本人待推进队列。Agent 主导的任务如涉及登录、发布或其他受限动作，仍须单独暂停并申请授权。标记、移交和补充说明都不会自动通过审批。需更改主导权时遵循[登记与移交](tasks.md)。

## Owner 补充说明

待确认项目、待审批、暂停和待验收均可由 Owner 在任务详情选择「补充说明」。填写事实、更正或处理要求，勿包含凭据。

- 「交给主管核对」保留任务阶段及原审批。主管先处理 `round` 的 `queues.clarification`，用 `get TASK_ID` 查看全部说明、版本及原请求。审批清单的 `ownerNote` 只显示待核对的最新说明。说明不会授权登录、发布或继续执行。
- 主管核对实际情况，在已有授权范围内处理，使用 `act TASK_ID` 提交 `respond`，说明处理结果、依据或还需确认的事项。使用最新版本，存在 pending 时必须带其 id。回复后原事项回到对应队列。重复说明和回复都保留在历史中。
- 「标记为已完成」由 Owner 直接结项，允许无项目、无委派，保留原说明和已有的待验收交付。原审批以 `complete` 关闭，不得据此执行申请中的操作。主管核对结项报告，避免重复委派。只有获得独立授权才能改动源清单或停止外部会话。

```json
{"action":"respond","version":5,"approvalId":"REQUEST_ID","detail":"已核对本次请求，仅需查看现有报表，未执行发布。"}
```

## 发起审批

执行方遇到人工操作时，核对任务当前版本。将以下对象作为 `act TASK_ID --worker --project PROJECT_ID --session THREAD` 的 UTF-8 标准输入。详细写明请求范围、风险、恢复条件。版本示例需按实际更新。

```json
{"action":"request","version":3,"kind":"人工登录","detail":"请在原应用登录，仅用于读取本周反馈。未授权对外发送。","resume":"核对当前账号后继续导出反馈"}
```

任务进入 `waiting`，保留返回的 `pending.id`。立即停止相关操作并向主管说明卡点。只能由 Owner 在登录的 Web 控制台确认归属、批准或驳回。不要提交密码、验证码、签名 URL 或 Token。委派前的审批由主管在 todo 发起，批准回到 todo。执行中的审批批准后任务回到 `assigned`，核对请求 ID、批准范围和最新版本，再由原会话重新 `claim`。驳回后保持 `paused`。审批记录不操作外部进程，等待不代表批准。

# 待我处理与审批

主管用 `python scripts/pilotdeck.py approvals` 查看待审列表，可加 `--project PROJECT_ID`。每项返回任务 ID、标题、项目 ID、请求 ID、类型、请求内容、恢复条件和发起时间。`python scripts/pilotdeck.py get TASK_ID` 查询完整上下文和历史决定。归属待确认的任务另在 `tasks` 中查看 `unrouted` 状态。

执行方遇到人工操作时，核对任务当前版本。将以下对象作为 `act TASK_ID --worker --project PROJECT_ID --session THREAD` 的 UTF-8 标准输入。详细写明请求范围、风险、恢复条件。版本示例需按实际更新。

```json
{"action":"request","version":3,"kind":"人工登录","detail":"请在原应用登录，仅用于读取本周反馈。未授权对外发送。","resume":"核对当前账号后继续导出反馈"}
```

任务进入 `waiting`，保留返回的 `pending.id`。立即停止相关操作并向主管说明卡点。只能由 Owner 在登录的 Web 控制台确认归属、批准或驳回。不要提交密码、验证码、签名 URL 或 Token。委派前的审批由主管在 todo 发起，批准回到 todo。执行中的审批批准后任务回到 `assigned`，核对请求 ID、批准范围和最新版本，再由原会话重新 `claim`。驳回后保持 `paused`。审批记录不操作外部进程，等待不代表批准。

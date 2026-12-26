# 项目发现与授权更新

项目用于归属和权限管理。一个 PilotDeck 项目可有多个任务，Codex 工程、项目会话和 PilotDeck 项目的 ID 分开保存。

从 Skill 根目录运行。以下写入示例使用 Bash，PowerShell 可用 UTF-8 JSON 字符串通过管道传入同一命令。命令中的示例 ID 和时间需替换为上一步返回值。

```sh
python scripts/pilotdeck.py projects
python scripts/pilotdeck.py get-project proj-example
echo '{"name":"Research"}' | python scripts/pilotdeck.py project
echo '{"priority":"high","ifUpdatedAt":"2026-01-01T00:00:00"}' | python scripts/pilotdeck.py update-project proj-example
```

- `projects`、`get-project` 仅供主管查看授权项目。`project` 新建项目需要全局主管身份及明确批准。`update-project` 用 `PATCH`，必须附读取所得的精确 `updatedAt` 字符串作为 `ifUpdatedAt`。冲突时重新读取、合并并核对意图。
- 按 ID、工程目录、项目职责和历史映射核对项目。用宿主的工程与会话检索能力定位真实执行者。仅凭名称相似或最近使用不能确认归属。存在疑点时交由 Owner 选择。受限主管不得越过项目范围创建未归属任务。
- 任务委派只改变记录。经授权后，通过宿主交接任务 ID、目标、验收标准、操作范围、需暂停的情形、交付物和回报通道。记录接手确认。没有宿主能力时报告未送达并保留交接单。不得把记录视为已经执行。

## 在 Codex 中定位与交接

宿主暴露相应工具时，先用 `list_projects` 核对工程目录，再用 `list_threads` 按工作目录检索已有会话，必要时通过 `read_thread` 核实职责。记录真实的 `codexProjectId`、`workspace`、`sessionId` 和 `agent`，不要用 PilotDeck 项目 ID 代替。待确认归属时保留候选与依据。缺少项目或会话权限时，向主管说明缺口。

用 `assign` 登记后，仅在有授权时由宿主 `send_message_to_thread` 派发，注明主管会话和回报通道。执行方先领取，关键节点写入任务并向主管同步。完成、部分完成、阻塞时都需回报。主管按任务 ID、当前委派、版本和制品核验后再生成报告。没有宿主工具时可复制委派单人工交接，未收到回执前保持待领取。

## 独立的项目状态同步（按需）

仅在明确要求同步状态文件时使用此流程，普通任务不需要 YAML。旧版 `/api/agent/*` 项目同步接口需全局主管身份。以下 HTTP 端点通过 `X-PM-Agent-Token` 鉴权。

1. 按工程约定读取 `pilotdeck/status.yaml` 或 `pilotdeck/status/<project-id>.yaml`。核对 `project.id`、`project.name`、`pilotdeck.base_url`、`status.*`，以 Owner 授权的实例为准。缺失时先确认，避免自动新建重复项目。
2. 用 `get-project` 核对 ID，找不到再用 `projects` 核对名称。仅在授权后新建并写回正确 ID。
3. `POST /api/agent/runs` 记录 `projectId`、运行时 `agentId` 与 `title`。`POST /api/agent/actions` 同步生命周期、优先级、进度和标签，其他字段用 `update-project`。
4. `POST /api/agent/events` 记录变更理由、`data.before` 和 `data.after`。类型可用 `status-change`、`milestone`、`risk`、`note`，级别为 `info`、`warn`、`error`。
5. `PATCH /api/agent/runs/<id>` 提交 `summary`、`status` 与 `finishedAt`。核对成功后更新状态文件的 `sync_state` 和 `activity_log`。

# 项目发现与授权更新

项目决定任务归属和访问范围。用 `projects` 核对项目 ID，用 `workspaces` 核对[工程与会话映射](supervision.md)。跟进任务时用 `get TASK_ID` 读取最新版本和历史，按[任务协议](tasks.md)上报进度、审批和交付。任务进度与项目进度分别维护。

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

仅对已确认由 Agent 执行、允许委派的任务，用 `assign` 登记。登记后，仅在有授权时由宿主 `send_message_to_thread` 派发，注明主管会话和回报通道。执行方先领取，关键节点写入任务并向主管同步。完成、部分完成、阻塞时都需回报。主管按任务 ID、当前委派、版本和制品核验后再生成报告。没有宿主工具时可复制委派单人工交接，未收到回执前保持待领取。

# 安装、配置与身份核对

## 一次安装

在「Agent 接入」页下载 Skill ZIP，解压后从包含 `pilotdeck-skill/` 的目录执行，也可在可信的 PilotDeck 源码根目录执行。需要 Python 3.10+，仅用标准库。

```sh
python pilotdeck-skill/scripts/pilotdeck.py install
```

默认目录为 `$CODEX_HOME/skills/pilotdeck-skill`，未设置 `CODEX_HOME` 时用 `~/.codex/skills/pilotdeck-skill`。其他宿主用 `install --skills-dir DIR` 指定父目录，或复制整个 `pilotdeck-skill` 目录。成功输出 `directory` 和更新文件数 `updated`。同版本重复安装不改文件。目标文件有差异时先备份并核对修改，再从新版源码执行 `install --upgrade`，仅覆盖清单内文件。让宿主重新载入 Skills，或直接进入输出目录调用脚本。

## 为每个 Agent 配置一次

在 PilotDeck Cloud 中，用目标账号创建 Token。“全部项目”仅覆盖这个账号的库。切换账号或实例时，同时更换服务地址和对应的 Token，重新核对身份。客户端原样传入完整 Token，无需指定账号或库 ID。Cloud 不接受自托管版的共享凭据。

1. Owner 登录控制台的 Agent 接入页，按实际执行者创建独立 API Token，选择主管或执行方、项目范围和有效期。明文只显示一次。泄漏或遗失时吊销并重新创建。
2. 通过宿主的凭据管理器或进程环境注入 `PILOTDECK_TOKEN` 和 `PILOTDECK_URL`。不用命令参数、聊天、笔记、仓库、日志、交接单或状态文件传递 Token。一个进程只配置当前角色的凭据。API Token 用于身份鉴别，与模型的 Token 消耗无关。
3. 地址填服务根地址，省略 `/api`。只访问 Owner 授权的实例。默认 `http://127.0.0.1:8689`，HTTP 仅限回环地址，远程用 HTTPS。客户端拒绝重定向和 URL 内嵌凭据。
4. 在安装目录验证。`doctor` 先读 `GET /api/health`，再验证 `GET /api/agent/me`。`whoami` 仅返回公开标识 `id`、名称、角色、项目范围与过期时间。`projectId` 为空表示全项目范围，仍受角色权限约束。不要把公开标识误作凭据。

```sh
python scripts/pilotdeck.py doctor
python scripts/pilotdeck.py whoami
```

客户端优先使用 `PILOTDECK_TOKEN`，经 `X-PM-Agent-Token` 发送。未设置时兼容 `PM_AGENT_TOKEN`，加 `--worker` 则兼容 `PM_TASK_WORKER_TOKEN`。`--worker` 不改变服务端角色。使用旧执行方环境变量时，身份检查也加 `--worker`。不要使用运维管理员令牌。每次委派优先绑定执行方凭据的公开 ID。

## 排查

| 现象 | 动作 |
| --- | --- |
| 连接失败、重定向或证书错误 | 核对服务根地址、证书链和反向代理。不要改用远程 HTTP |
| 401 | 核对凭据注入、实例、过期和吊销状态 |
| 403 | 核对角色、范围、会话标识及被委派的执行方 |
| 404 | 核对服务版本、路径或资源 ID |
| 409 | 先重新读取任务历史或项目最新版本，核实动作是否已生效 |
| 写入超时或响应异常 | 先查服务端实际记录，确认是否需要重试。单次 HTTP 请求超时为 12 秒 |

身份核对失败时停止远程操作。`scan` 和 `install` 不需要服务或 Token。

### 定时巡检异常

执行 `round [FILE]` 时，若读取快照超时、DNS 暂时不可用、连接中断或响应未收完，客户端等待 0.5 秒后用原身份和项目范围再试一次。HTTP 错误、证书校验失败、解析和本地文件错误不重试。写入命令及其预检不重试。宿主不要叠加整轮重试。

宿主依据退出码判断结果。成功时只解析 stdout 的 JSON。stderr 中可保留如下格式的诊断行，包含失败阶段、尝试序号、累计毫秒和错误类别。禁止转发原始输出、清单路径或凭据。

```text
pilotdeck-round stage=request attempt=1 elapsed_ms=812 error=ConnectionResetError
```

用 Python `subprocess.run(..., capture_output=True)` 调用时，可按行筛选 `result.stderr`，只保留满足以下格式的诊断。首次失败后重试成功时也可能产生诊断行。

```python
import re

pattern = rb"pilotdeck-round stage=(request|decode|validation|checklist|filter) attempt=[12] elapsed_ms=\d+ error=[A-Za-z0-9_]{1,64}"
diagnostics = [line.decode("ascii") for line in result.stderr.splitlines() if re.fullmatch(pattern, line)]
```

`request` 对照服务端访问日志与身份审计，`decode` 和 `validation` 检查响应格式及配置，`checklist` 核对本地文件和返回的任务、工作空间字段，`filter` 核对队列结构。最终失败则停止本轮，不用旧快照推进。

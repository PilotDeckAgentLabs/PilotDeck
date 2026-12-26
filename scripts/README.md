# PilotDeck CI/CD

[Jenkinsfile](../Jenkinsfile) 管理检出、阶段顺序、归档、审批、超时和凭据范围。构建及部署命令与源码一起维护。修改测试、依赖、打包清单和发布操作时，优先修改下表中的脚本。

## 本地入口

在仓库根目录选择一个入口即可。Windows 使用 [ci.cmd](ci.cmd)，Bash 使用 [ci.sh](ci.sh)，两者都调用 [ci.py](ci.py)。任一阶段失败会返回非零退出码并停止后续阶段。不要在同一个工作区并行执行多次流水线。

```powershell
.\scripts\ci.cmd all
```

```bash
bash scripts/ci.sh all
# 也可直接使用 Python
python3 scripts/ci.py all
```

需要 Python 3.10+、venv、pip、带 JSON 函数的 SQLite 3.31+、Node.js 22.x、npm 11+、Git、Bash。Node 主版本跟随 [.nvmrc](../.nvmrc)。Windows 优先选用 Git for Windows 自带的 Bash，避免误用 WSL 启动器。若已在 `.ci/pd-toolchain/` 用 npm 安装本地 `node-win-x64` 和 `npm`，Windows 入口优先使用这套工具。如需在 Windows 单独准备这套工具，可在仓库根目录运行 `npm install --prefix .ci/pd-toolchain --no-audit --no-fund --ignore-scripts node-win-x64@22 npm@11`。两个入口都支持 `PILOTDECK_PYTHON` 指定 Python 可执行文件。首次准备依赖和编译前端需能访问依赖源或使用预置缓存。

## 阶段与依赖

把上面命令中的 `all` 替换成下表的阶段名即可单独执行。用 `--help` 查看可选项。正常构建顺序是 `prepare → test → build`，`all` 仅覆盖这三组，**不发布、不连接部署主机、不要求 SSH 凭据**。

| 组合命令 | 阶段名 | 输入与结果 |
| --- | --- | --- |
| `prepare` | `preflight` | 检查工具版本、SQLite JSON、Git 提交和 Jenkins 检出状态 |
| | `deps` | 准备 `.ci/venv`，安装运行依赖和 [CI 工具](requirements-ci.txt)，执行 `pip check` |
| `test` | `lint` | 使用 CI 环境运行 Ruff、Mypy、所有阶段脚本的 Bash 语法检查 |
| | `unit` | 自动运行 `scripts/test_*.py` 和 API 冒烟测试。隔离业务环境变量和数据库 |
| `build` | `frontend` | 在临时目录运行 `npm ci`、`vue-tsc` 和 Vite，生成 `.ci/frontend.tar.gz` 与 SHA-256 文件 |
| | `package` | 核对前端输入指纹和校验和，组装服务端、前端和 Skill，生成最终归档 |
| | `verify` | 使用 CI 环境解开实际归档，在临时库检查启动、匿名访问限制、任务页面与 Skill 下载 |
| 可选 | `ui` | 从实际归档加载前端静态文件，使用当前检出的后端和 Skill、临时数据库、Playwright 和 Edge 做端到端测试 |
| 发布前 | `publish-check` | 等价于 `bash scripts/publish.sh --check`。核对本次 Git 提交、发布脚本、制品结构和 SHA-256。只读，不发起 SSH |

只改后端时可按顺序运行 `test`、`package`、`verify`。若提交号、工作区干净状态或已跟踪的前端输入变化，先重跑 `frontend`。单跑 `lint`、`unit`、`verify` 需要已有的 `.ci/venv`。浏览器测试单独使用 `PILOTDECK_UI_PYTHON` 指定的解释器，默认优先用工程 `.venv`，否则用入口解释器。需在该环境安装运行依赖及 Playwright，并在系统安装 Edge。可单独运行 [smoke_tasks_ui.py](smoke_tasks_ui.py) 保存截图。

### 制品与发布边界

`.ci/artifacts/pilotdeck.tar.gz` 包含 Git 已跟踪的服务端 Python 源码、`requirements.txt`、`LICENSE`、SQLite 备份脚本、配套的 `pilotdeck-skill/` 文档和 Python 客户端、前端构建产物及 `REVISION`。`.ci/artifacts/pilotdeck.tar.gz.sha256` 用于传输校验。不要将敏感信息放入前端静态资源。运行数据库、`.env`、`.pilotdeck` 和依赖目录均不在打包清单中。新源文件须先纳入 Git 才能参与打包。本地未提交构建带 `-dirty` 标记，发布脚本会拒绝。Jenkins 遇到有改动的构建输入直接失败。

[release_archive.py](release_archive.py) 在本地、发送前和目标机使用相同的校验逻辑。制品与校验文件需成对保留。校验和用于检测损坏，制品来源仍须可信。归档解压只允许普通文件和空目标目录，拒绝越界路径、链接和重复条目。不要使用本地 `-dirty` 制品部署，也不要将其重命名成正式版本。

## Jenkins 接入

现有 [Jenkinsfile](../Jenkinsfile) 可继续调用 `prepare`、`test`、`build`。后续如需把每一步显示为独立 Stage，可依次调用上表的单阶段命令，保持同一工作区和提交。归档应在 `verify` 成功后执行。审批前可以运行 `python3 scripts/ci.py publish-check`。只有审批通过的发布阶段才绑定凭据，执行 `bash scripts/publish.sh`。

[发布脚本](publish.sh) 通过 SSH 发送同一份制品及配套脚本，远端在临时目录运行 [deploy.sh](deploy.sh)。它校验版本、加锁、准备独立环境、备份数据库并在副本试迁移，再切换版本、重启和运行 [health.sh](health.sh)。SSH 传输的两端需要 tar。不要直接在开发机执行部署脚本。

1. 使用 Git 的 Pipeline from SCM（`origin/main`）或 Multibranch Pipeline，脚本路径填 `Jenkinsfile`。Linux Agent 标签为 `linux`，按上述版本安装工具，另备 OpenSSH 客户端。启用 Declarative Pipeline、Git、Credentials Binding 和 Pipeline Input Step。
2. 先保留 `DEPLOY=false`。成功后在构建页核对压缩包、校验文件和提交指纹。默认保留 20 次构建，单个任务禁止并发构建，总超时 45 分钟。
3. 生产发布只在受信任的任务和隔离节点中开启。将 SSH Username with private key 凭据 ID 设为 `pilotdeck-deploy`，配置节点环境变量 `PILOTDECK_SSH_HOST`（主机名或 SSH config 别名）。SSH 用户名和密钥文件由 Jenkins 临时绑定。需支持非交互式密钥认证，提前核验并配置节点的 `known_hosts`。端口等参数放在该节点的 SSH config 中。
4. 将生产凭据限制到受信任的发布任务或文件夹，禁止外部 PR 作业访问。分支判断不能保护可被不受信任代码改写的 Jenkinsfile。通过 Jenkins 权限控制谁能启动发布和批准输入。
5. 仅 main 勾选 `DEPLOY` 且人工确认提交后会发送制品。PR、标签和其他分支跳过部署。审批超时为 10 分钟。不在目标机执行 `git pull` 或前端重建。

## Linux 发布主机

这是独立的 systemd 部署方式。已有 Git 工作区、Docker Compose 和网页运维菜单中的拉取更新流程继续使用原有脚本。切换部署方式之前，先备份并明确现有数据库位置，避免两条流程同时管理同一个服务。

- 主机需有 Bash、tar、flock、curl、Python 3.10+、venv、pip、SQLite JSON 支持、sudo 和 systemd。每个版本单独从 `requirements.txt` 安装依赖，目标机须能访问受信任的 Python 包源。
- 预先建立 `pilotdeck` 非 root 用户、组和归其所有的 `/opt/pilotdeck`。部署用户与服务用户保持一致。管理员安装 [pilotdeck.service](pilotdeck.service) 至 `/etc/systemd/system/pilotdeck.service`，执行 `systemctl daemon-reload` 和 `systemctl enable pilotdeck.service`，首次发布成功后再由脚本启动服务。只为部署用户配置 `sudo -n systemctl restart pilotdeck.service` 所需的免交互权限。
- 在主机单独配置 `/etc/pilotdeck/server.env`，限制读取权限。设置 `PM_SECRET_KEY`、`PM_AGENT_TOKEN`、`PM_TASK_WORKER_TOKEN`、`PM_ADMIN_TOKEN` 等实际需要的变量。不要在此覆盖示例 unit 的数据库位置、端口或调试设置。上线前完成[认证配置](../server/docs/AUTHENTICATION.md)，限制网络访问。
- 默认目录如下。若调整，需同时修改 unit 并在远端非交互式 SSH 环境中设置 `PILOTDECK_HOME` 和 `PILOTDECK_HEALTH_PORT`，默认分别为 `/opt/pilotdeck` 和 `8689`。

```text
/opt/pilotdeck/
  current -> releases/<commit>.<id>/
  releases/<commit>.<id>/    源码、静态资源、独立 .venv 和 REVISION
  data/pm.db                 所有版本共享
  backups/                   发布前的 SQLite 在线快照
```

## 失败与恢复

- 每台目标机使用 `flock` 互斥。已有实例若找不到共享数据库，部署中止。使用 SQLite 在线备份 API 保存快照，再由 [check_release.py](check_release.py) 在快照的临时副本上运行迁移及接口探测。首次空库部署使用临时空库验证。
- 预检失败不会切换 `current`。切换后通过 `current/REVISION`、systemd 状态、主进程工作目录和本机 `/api/health` 检查。部署用户需要能读服务主进程的 `/proc/<pid>/cwd`。如需单独复查，可在目标机运行同版本的 `bash scripts/health.sh <完整提交号>`。重启或健康检查失败时构建失败，保留当前目录、旧版本和快照。先查 `journalctl -u pilotdeck.service`、`readlink -f /opt/pilotdeck/current` 和构建日志中的旧路径。
- 确认旧版本支持当前数据库 schema 后，运维人员可将 `current` 原子切回旧目录并重启、复查健康状态。若 schema 不兼容，先停写并备份现状，评估快照之后的新增数据，再按[数据库恢复说明](../server/docs/DATABASE.md)处理。脚本不会自动覆盖数据库或删除旧版本和快照，需按容量安排保留周期。

# PilotDeck CI/CD

[Jenkinsfile](../Jenkinsfile) 管理检出、阶段顺序、归档、审批、超时和凭据范围。构建及部署命令与源码一起维护。修改测试、依赖、打包清单和发布操作时，优先修改下表中的脚本。

| 阶段 | 仓库命令 | 作用 |
| --- | --- | --- |
| Prepare | `python3 scripts/ci.py prepare` | 校验版本，准备 `.ci/venv`，安装运行依赖和 [CI 工具](requirements-ci.txt) |
| Verify | `python3 scripts/ci.py test` | Ruff、Mypy、Bash 语法检查、临时数据库测试和制品校验测试 |
| Build and package | `python3 scripts/ci.py build` | 隔离执行 `npm ci`、`vue-tsc`、Vite，启动 Flask 测试客户端检查发布目录，生成压缩包及校验文件 |
| Deploy | `bash scripts/publish.sh` | 校验本地版本和 SHA-256，经 SSH 将制品和脚本送到目标机的临时目录 |
| Activate | [deploy.sh](deploy.sh) | 在目标机校验、建独立环境、备份、试迁移、切换版本、重启和检查健康状态 |

## 本地验证

在 Git 仓库根目录运行。环境需要 Python 3.10+、venv、pip、带 JSON 函数的 SQLite 3.31+、Node.js 22.x、npm 11+、Git、Bash、GNU tar 和 sha256sum。Node 主版本由 [.nvmrc](../.nvmrc) 约束，单独检查 npm 的版本。Windows 可使用 Git Bash，或将 Git 的 `usr/bin` 放在 PATH 中的 WSL 启动器之前，再用 `python` 替代 `python3`。

```bash
python3 scripts/ci.py all
(cd .ci/artifacts && sha256sum -c pilotdeck.tar.gz.sha256)
tar -xOf .ci/artifacts/pilotdeck.tar.gz REVISION
```

`all` 顺序执行前三个阶段，绝不连接部署主机。单独执行 `test` 或 `build` 前先执行 `prepare`。前端安装和构建使用临时副本，不改开发目录的 `node_modules` 或 `dist`。浏览器验收沿用 [独立脚本](smoke_tasks_ui.py)，需先在开发目录构建前端并安装 Playwright 和 Edge。

`.ci/artifacts/pilotdeck.tar.gz` 包含 Git 已跟踪的服务端 Python 源码、`requirements.txt`、`LICENSE`、SQLite 备份脚本、配套的 `pilotdeck-skill/` 文档和 Python 客户端、前端构建产物及 `REVISION`。`.ci/artifacts/pilotdeck.tar.gz.sha256` 用于传输校验。不要将敏感信息放入前端静态资源。运行数据库、`.env`、`.pilotdeck` 和依赖目录均不在打包清单中。新源文件须先纳入 Git 才能参与打包。本地未提交构建带 `-dirty` 标记，发布脚本会拒绝。Jenkins 遇到有改动的构建输入直接失败。

## Jenkins 接入

1. 使用 Git 的 Pipeline from SCM（`origin/main`）或 Multibranch Pipeline，脚本路径填 `Jenkinsfile`。Linux Agent 标签为 `linux`，按上述版本安装工具，另备 OpenSSH 客户端。启用 Declarative Pipeline、Git、Credentials Binding 和 Pipeline Input Step。
2. 先保留 `DEPLOY=false`。成功后在构建页核对压缩包、校验文件和提交指纹。默认保留 20 次构建，单个任务禁止并发构建，总超时 45 分钟。
3. 生产发布只在受信任的任务和隔离节点中开启。将 SSH Username with private key 凭据 ID 设为 `pilotdeck-deploy`，配置节点环境变量 `PILOTDECK_SSH_HOST`（主机名或 SSH config 别名）。SSH 用户名和密钥文件由 Jenkins 临时绑定。需支持非交互式密钥认证，提前核验并配置节点的 `known_hosts`。端口等参数放在该节点的 SSH config 中。
4. 将生产凭据限制到受信任的发布任务或文件夹，禁止外部 PR 作业访问。分支判断不能保护可被不受信任代码改写的 Jenkinsfile。通过 Jenkins 权限控制谁能启动发布和批准输入。
5. 仅 main 勾选 `DEPLOY` 且人工确认提交后会发送制品。PR、标签和其他分支跳过部署。审批超时为 10 分钟。不在目标机执行 `git pull` 或前端重建。

## Linux 发布主机

这是独立的 systemd 部署方式。已有 Git 工作区、Docker Compose 和网页运维菜单中的拉取更新流程继续使用原有脚本。切换部署方式之前，先备份并明确现有数据库位置，避免两条流程同时管理同一个服务。

- 主机需有 Bash、GNU tar、sha256sum、flock、curl、Python 3.10+、venv、pip、SQLite JSON 支持、sudo 和 systemd。每个版本单独从 `requirements.txt` 安装依赖，目标机须能访问受信任的 Python 包源。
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
- 预检失败不会切换 `current`。切换后通过 systemd 状态和本机 `/api/health` 检查。重启或健康检查失败时构建失败，保留当前目录、旧版本和快照。先查 `journalctl -u pilotdeck.service`、`readlink -f /opt/pilotdeck/current` 和构建日志中的旧路径。
- 确认旧版本支持当前数据库 schema 后，运维人员可将 `current` 原子切回旧目录并重启、复查健康状态。若 schema 不兼容，先停写并备份现状，评估快照之后的新增数据，再按[数据库恢复说明](../server/docs/DATABASE.md)处理。脚本不会自动覆盖数据库或删除旧版本和快照，需按容量安排保留周期。

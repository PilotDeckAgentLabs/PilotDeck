# PilotDeck Cloud · 个人账号版

同一份前后端发布包，两种独立部署。默认 `self_hosted` 沿用原登录和 `PM_DB_FILE`。启用 `cloud` 后，注册即创建一个空的个人库。没有“首位注册者接管原项目”的流程。

## 账号与数据

1. 注册开放时可用邮箱注册，输入 6 位验证码，设置 12 至 128 个字符的密码。验证码有效期 10 分钟，最多试 5 次。启用 Google 后也可在「注册账号」中选择「使用 Google 注册」。
2. 在「项目管理」添加项目，在「任务中心」建立任务。在「Agent 接入」为主管和执行方分别签发 Token。仅在本人库内授权，角色和项目范围照常生效。
3. 「我的账号」可修改密码，其他浏览器会话随即失效。「忘记密码」通过邮箱重置已设置的密码并注销该账号的所有浏览器会话。Agent Token 独立管理，泄露时在「Agent 接入」吊销。

平台库 `accounts.db` 保存身份、会话、邮箱验证、限流和库归属。账号与库使用独立 ID，`accounts.library_id` 当前非空且唯一。每个 `libraries/<libraryId>.db` 保存本库的项目、任务、工作空间、审批、里程碑、报告、Agent、统计和审计。以后引入组织时，可在平台库增加成员关系，沿用已有库 ID 和业务表。

每个请求只使用服务端验证的库。客户端不能通过传入项目 ID 或库 ID 切换账号。库文件丢失或标识不符时停止访问。Cloud 不加载实例运维接口和旧版环境 Token。详见 [账号 API](API_REFERENCE.md#cloud-accounts) 和 [Skill 接入](../../pilotdeck-skill/references/authentication.md)。

## Google 登录与绑定

- **已有密码**　用邮箱密码登录，打开「我的账号 → 绑定 Google」，再次输入 PilotDeck 密码，选择同邮箱的 Google 账号。手机端「我的账号」在右上角「更多操作」里。
- **首次注册**　Google 直接注册支持 Gmail 和 Google Workspace。其他邮箱先用 PilotDeck 邮箱验证码注册，再绑定 Google。登录按钮只登录已绑定账号，同名邮箱不会自动合并。
- **补设密码**　Google 注册或登录后 5 分钟内，在「我的账号」设置密码。超时请退出并重新使用 Google 登录。忘记密码不能代替首次设密。
- **解除绑定**　已有密码后，进入「我的账号 → 解除绑定」，验证密码。解除绑定或首次设密会注销其他浏览器会话。项目、任务和 Agent Token 不变。

Google 身份按已验证的 `(issuer, sub)` 唯一关联 Cloud 账号。每个账号最多绑定一个 Google 身份。Google 邮箱变化不会修改 PilotDeck 邮箱或切换资料库。保留原邮箱的控制权，密码重置仍使用原邮箱。

## 本机试用

在仓库根目录、独立 Python 环境中执行。源码需先编译前端，已有发布包可跳过前两行。

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
python -m pip install -r requirements.txt
$env:PILOTDECK_MODE = 'cloud'
$env:PILOTDECK_CLOUD_LOCAL = '1'
python server/main.py
```

打开 <http://127.0.0.1:8689/login>。本机模式只允许回环访问，默认存放在 `data/cloud-local`。未设置任何 `PILOTDECK_SMTP_*` 时跳过邮箱验证并关闭找回密码。请使用测试邮箱和独立目录，本机平台库不能用于生产。

## 生产部署

首版使用单机本地磁盘、独立服务账号和同机 HTTPS 反向代理。现有 Docker Compose 和 `scripts/deploy.sh` 仍用于自托管。Cloud 使用独立服务目录、端口和持久化目录，勿直接替换私有实例。

从编译好的发布包执行 `python -m pip install -r requirements.txt -r server/requirements-cloud.txt`。由进程管理器注入以下配置并运行 `python server/main.py`。生产入口使用 [Waitress](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html#trusted-proxy) 监听回环端口。

| 变量 | 取值 |
| --- | --- |
| `PILOTDECK_MODE` | `cloud` |
| `PILOTDECK_CLOUD_REGISTRATION` | 默认 `open`。内测前设为 `closed`，同时关闭注册入口、注册 API 和注册发码，保留已有账号登录和改密 |
| `PILOTDECK_CLOUD_LOCAL`、`PM_DEBUG` | 均为 `0` |
| `PILOTDECK_CLOUD_DIR` | 持久化绝对路径，示例 `/var/lib/pilotdeck-cloud`。不得放在静态资源或临时发布目录中 |
| `PM_WEB_ORIGIN` | 对外 HTTPS 源，示例 `https://cloud.example.com`。与代理转发的主机和端口一致 |
| `PM_PORT` | 本机上游端口，默认 `8689`。与其他实例共机时换用空闲端口 |
| `PM_SECRET_KEY` | 独立、稳定的随机密钥，至少 32 字符，通过密钥管理器注入 |
| `PILOTDECK_SMTP_HOST`、`PILOTDECK_SMTP_FROM` | 邮件服务器和已授权发件地址，生产开放注册时必填 |
| `PILOTDECK_SMTP_SECURITY`、`PILOTDECK_SMTP_PORT` | 默认 `ssl` / `465`。也可用 `starttls` / `587` |
| `PILOTDECK_SMTP_USER`、`PILOTDECK_SMTP_PASSWORD` | SMTP 需认证时成对注入 |
| `PILOTDECK_GOOGLE_CLIENT_ID`、`PILOTDECK_GOOGLE_CLIENT_SECRET` | 可选。均不设置时隐藏 Google 登录。只设置一项会拒绝启动 |

### 启用 Google

1. 在 [Google Auth Platform](https://console.cloud.google.com/auth/branding) 选择项目。Branding 填写应用名、支持邮箱和联系邮箱。面向公众使用 External，测试期在 Audience 添加测试用户。Data Access 只需 `openid` 和 `email`。见 [授权同意配置](https://developers.google.com/workspace/guides/configure-oauth-consent)。
2. 在 [Clients](https://console.cloud.google.com/auth/clients) 创建 Web application。Authorized redirect URIs 填写 `PM_WEB_ORIGIN` 加 `/api/auth/google/callback`，例如 `https://cloud.example.com/api/auth/google/callback`，无末尾斜杠。服务端授权码流程无需 JavaScript 来源。开发与生产使用不同客户端。本机需同时设置 `PM_WEB_ORIGIN=http://127.0.0.1:8689` 并安装 Cloud 依赖。
3. 将客户端 ID 和密钥仅注入 Cloud 后端，重启并核对 `/api/auth/config` 的 `googleLogin=true`。注册开关独立生效，`closed` 时仅支持已有账号绑定和登录。空库需先配置 SMTP，再开放注册。
4. 浏览器应能访问 Google 授权页，服务端须能通过 HTTPS 请求 Google 令牌端点和验签证书。授权码、state、令牌和密钥不得写入日志。代理访问日志对回调使用不含查询串的 `$uri`，避免记录 `$request` 和 `$request_uri`。参考 [Google 服务端授权](https://developers.google.com/identity/protocols/oauth2/web-server) 和 [身份校验](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)。

登录按钮使用 [Google 官方图标](https://developers.google.com/static/identity/images/g-logo.png)，本地静态资源随前端发布。调整样式时参照 [Google 品牌规范](https://developers.google.com/identity/branding-guidelines)。

在已有 HTTPS 站点中配置以下 Nginx 片段。证书须覆盖实际访问主机，私钥只交给代理。入口只接受本站域名，覆盖客户端转发头，保留同源 Web 与 API。

```nginx
location / {
    client_max_body_size 8m;
    proxy_pass http://127.0.0.1:8689;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

## 单账号自托管迁入 Cloud

仅用于受信任的 v9 单用户库。由运维人员离线执行。先核实原账号归属和本人指定的 Gmail 或 Google Workspace 邮箱，确认 Google 登录可用，注册保持 `closed`。

1. 隔离演练通过后停止源库写入。用 SQLite 在线备份取得独立快照，保留原库。停止 Cloud，备份整个数据目录，在副本完成以下操作。
2. 生成随机 32 位小写十六进制库 ID。在源端执行 `python -m scripts.export_personal_library --source SNAPSHOT --output EXPORT --library-id LIBRARY_ID`。脚本逐表校验，排除本地用户口令。只将导出库经加密通道传至副本的 `libraries/LIBRARY_ID.db`，比对摘要，限制为服务账号读写。
3. 在发布根目录用 Cloud 虚拟环境运行 `python -m scripts.import_personal_library --cloud-dir COPY`。通过受保护的标准输入提供 JSON 对象，字段为 `owner_id`（原用户 ID）、`created_at`（原创建时间的 Unix 秒数）、`email`（本人指定邮箱）和 `library_id`。禁止将真实输入写入命令参数、日志或版本库。重复账号、库或凭据映射会使事务失败。
4. 校验账号与库归属、事件历史、凭据数量和外键。切换 Cloud 到新目录，始终只保留一个写入端。旧 Token 由摘要定位原库，再按原有角色、范围、到期和吊销状态验证。更新客户端地址或使用校验证书的 HTTPS 反向代理，避免重定向携带 Token 的请求。
5. 本人在导入后 24 小时内重新发起「使用 Google 登录」。只有指定邮箱、Google 确认归属且未关联其他账号的身份可以完成这一次绑定。成功后按 Google 身份标识登录。需要密码时，在 Google 登录后 5 分钟内进入「我的账号」设置。超时未绑定时保持锁定，重新核实身份后再安排受控迁移。

放行写入前可恢复原程序、数据目录和路由。Cloud 已有新写入时先停写并核对增量，切勿直接覆盖。验收时用原 Agent 调用 `whoami` 和项目列表，核对 Cloud 中的审计记录。

## 验收与维护

- 从账号库 v1 升级前，先停写并备份完整 Cloud 数据目录。首次启动自动将 `accounts.db` 升至 v2，保留账号、库 ID 和已有会话。升级不修改业务库，自托管无需迁移。回退 v1 须恢复同一时点的数据和程序。
- 用测试账号绑定 Google、退出并重新登录，核对前后 `/api/auth/me` 的 `id` 和 `libraryId`，验证原 Agent Token 仍能读取原项目。另用新 Google 账号注册、补设密码并验证邮箱登录。停用 Google 前在平台库核对 `SELECT count(*) FROM accounts WHERE password_hash='';`，存在仅用 Google 登录的账号时先让用户补设密码。
- 暂未配置发信时，设为 `closed` 且不设置任何 `PILOTDECK_SMTP_*`。核对 `/api/auth/config` 返回 `mode=cloud`、`registrationOpen=false`、`passwordReset=false`。注册与注册发码应返回 403。
- 开放前先配置 SMTP 并验证实际收信，再切换到 `open` 并重启。核对邮箱验证和找回密码均开启，完成一次注册与密码重置。匿名访问项目应为 401，运维接口应为 404。
- 使用两个测试账号分别创建同名项目和任务，验证网页和各自的 Skill `round` 只显示本库内容。验证审批、报告、注销和吊销 Token。仓库内 `scripts/ci.cmd test`、`build`、`ui` 可离线于生产环境复测，邮件使用模拟投递。
- 备份或恢复前停止写入，保留同一时点的整个 Cloud 目录及 SQLite 日志文件。先在隔离环境恢复验证，再切换。旧的单库备份脚本不覆盖 Cloud。恢复历史备份后复核凭据撤销记录，避免旧授权重新生效。
- 仅使用 `/api/health` 不能确认账号库、业务库和邮件可用。遇到 503 核对目录挂载、权限、库标识和备份，禁止创建空库替代缺失数据。

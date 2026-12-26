# PilotDeck Cloud · 个人账号版

同一份前后端发布包，两种独立部署。默认 `self_hosted` 沿用原登录和 `PM_DB_FILE`。启用 `cloud` 后，注册即创建一个空的个人库。没有“首位注册者接管原项目”的流程。

## 账号与数据

1. 邮箱注册，输入 6 位验证码，设置 12 至 128 个字符的密码。验证码有效期 10 分钟，最多试 5 次。登录后进入任务中心。
2. 在「项目管理」添加项目，在「任务中心」建立任务。在「Agent 接入」为主管和执行方分别签发 Token。仅在本人库内授权，角色和项目范围照常生效。
3. 「我的账号」可修改密码，其他浏览器会话随即失效。「忘记密码」通过邮箱重置密码并注销该账号的所有浏览器会话。Agent Token 独立管理，泄露时在「Agent 接入」吊销。

平台库 `accounts.db` 保存身份、会话、邮箱验证、限流和库归属。账号与库使用独立 ID，`accounts.library_id` 当前非空且唯一。每个 `libraries/<libraryId>.db` 保存本库的项目、任务、工作空间、审批、里程碑、报告、Agent、统计和审计。以后引入组织时，可在平台库增加成员关系，沿用已有库 ID 和业务表。

每个请求只使用服务端验证的库。客户端不能通过传入项目 ID 或库 ID 切换账号。库文件丢失或标识不符时停止访问。Cloud 不加载实例运维接口和旧版环境 Token。详见 [账号 API](API_REFERENCE.md#cloud-accounts) 和 [Skill 接入](../../pilotdeck-skill/references/authentication.md)。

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

## 验收与维护

- 暂未配置发信时，设为 `closed` 且不设置任何 `PILOTDECK_SMTP_*`。核对 `/api/auth/config` 返回 `mode=cloud`、`registrationOpen=false`、`passwordReset=false`。注册与注册发码应返回 403。
- 开放前先配置 SMTP 并验证实际收信，再切换到 `open` 并重启。核对邮箱验证和找回密码均开启，完成一次注册与密码重置。匿名访问项目应为 401，运维接口应为 404。
- 使用两个测试账号分别创建同名项目和任务，验证网页和各自的 Skill `round` 只显示本库内容。验证审批、报告、注销和吊销 Token。仓库内 `scripts/ci.cmd test`、`build`、`ui` 可离线于生产环境复测，邮件使用模拟投递。
- 备份或恢复前停止写入，保留同一时点的整个 Cloud 目录及 SQLite 日志文件。先在隔离环境恢复验证，再切换。旧的单库备份脚本不覆盖 Cloud。恢复历史备份后复核凭据撤销记录，避免旧授权重新生效。
- 仅使用 `/api/health` 不能确认账号库、业务库和邮件可用。遇到 503 核对目录挂载、权限、库标识和备份，禁止创建空库替代缺失数据。

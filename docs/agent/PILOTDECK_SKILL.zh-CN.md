# PilotDeck Skill 使用说明

一个可核验的目标对应一项任务。主管从清单获取候选并核对项目，项目会话执行和回报，人类 Owner 处理归属与审批。主管验收后发布可追溯的报告。

从工程根目录执行 `python pilotdeck-skill/scripts/pilotdeck.py install`。使用 Owner 创建的独立凭据，经环境注入 `PILOTDECK_TOKEN` 和授权的 `PILOTDECK_URL`。进入安装目录，运行 `python scripts/pilotdeck.py doctor` 和 `python scripts/pilotdeck.py whoami` 核对身份。

主管用 `round 清单.md` 核对待办和服务端记录。确认 `executionSupported: true` 后，只从过滤后的队列选择可委派任务。本人推进或需要核对原文的任务不自动派发。跟进时用 `get TASK_ID` 读取当前任务和历史，提交操作需带最新 `version`。

- [安装、升级与凭据](../../pilotdeck-skill/references/authentication.md)
- [工作空间、清单核查与主管巡检](../../pilotdeck-skill/references/supervision.md)
- [项目范围与更新](../../pilotdeck-skill/references/projects.md)
- [本地扫描、推荐、委派和执行](../../pilotdeck-skill/references/tasks.md)
- [审批队列与恢复](../../pilotdeck-skill/references/approvals.md)
- [交付、验收和历史报告](../../pilotdeck-skill/references/reports.md)

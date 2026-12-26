# 交付与报告

执行方使用 `act TASK_ID --worker --project PROJECT_ID --session THREAD` 提交 `deliver`，输入示例见 [任务协作](tasks.md)。区分开展了什么工作、最终结果、制品位置、核验方法、限制和后续价值。任务进入 `review`。将任务 ID、最新版本、制品位置、验证证据与限制另行回报给主管，区分已交付和验收通过。

主管用 `get TASK_ID` 核对交付、关键步骤、审批记录和验收条件。通过后将下列 JSON 作为 `act TASK_ID` 的标准输入。`version` 必须使用当前任务版本。

```json
{"action":"finalize","version":6,"summary":"三类问题中教程需求最多","checks":"已复核样本、分类总数与制品路径","followup":"评估是否值得整理新手教程"}
```

需要补充时提交 `return` 和 `detail`，暂停并重新委派。完成后的报告可通过 `revise` 更新，除上述字段外再填 `detail` 说明变更。结论、核验证据和建议要分开。后续价值不会自动授权对外触达。另建任务时沿用原项目并提供 `parentId`。

```sh
python scripts/pilotdeck.py reports --project PROJECT_ID
python scripts/pilotdeck.py report TASK_ID
python scripts/pilotdeck.py report TASK_ID --revision 1
python scripts/pilotdeck.py get TASK_ID
```

`reports` 列出当前权限下的完成报告摘要。`report` 默认返回最新报告，没有已发布报告时返回 `null`。指定 `--revision` 按历史报告版本查询，版本号独立于任务版本。`get` 包含历史事件和交付截图，向外展示前先核对隐私与授权。

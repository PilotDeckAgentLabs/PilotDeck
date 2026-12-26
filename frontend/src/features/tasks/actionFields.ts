import type { TaskAction, TaskField } from './model'

export const labels: Record<TaskField, string> = {
  workerTokenId: '绑定执行方 Token（推荐）',
  projectId:'选择项目', agent:'执行 Agent', sessionId:'执行会话 ID', workspace:'工程目录',
  codexProjectId:'Codex 项目 ID', next:'下一步', stage:'当前阶段', detail:'说明 / 理由',
  artifact:'制品路径或引用（每行一项）', kind:'请求类型', resume:'恢复条件和下一步',
  work:'关键步骤', result:'成果', verification:'执行方验证', limits:'遗留问题', value:'后续价值',
  summary:'报告结论', checks:'主管核验结果与证据', followup:'后续建议',
}

export const fields: Record<TaskAction, TaskField[]> = {
  route: ['projectId'], assign: ['agent','sessionId','workerTokenId','workspace','codexProjectId','next'],
  claim: ['next'], step: ['stage','detail','artifact','next'], milestone: ['stage','detail','artifact','next'],
  pause: ['detail'], recall: ['detail'], request: ['kind','detail','resume'], approve: ['detail'], deny: ['detail'],
  deliver: ['work','result','artifact','verification','limits','value'],
  finalize: ['summary','checks','followup'], return: ['detail'], revise: ['summary','checks','followup','detail'],
}

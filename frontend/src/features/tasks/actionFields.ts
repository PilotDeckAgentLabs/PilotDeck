import type { TaskAction, TaskField } from './model'

export const labels: Record<TaskField, string> = {
  observedSessionId: '核查过的会话 ID（仅作依据）',
  effect: '数据变化与实际效果', finding: '核查结论',
  workerTokenId: '绑定执行方 Token（推荐）',
  projectId:'选择项目', agent:'执行 Agent', sessionId:'执行会话 ID', workspace:'工程目录',
  codexProjectId:'Codex 项目 ID', next:'下一步', stage:'当前阶段', detail:'说明 / 理由',
  artifact:'制品路径或引用（每行一项）', kind:'请求类型', resume:'恢复条件和下一步',
  work:'关键步骤', result:'成果', verification:'执行方验证', limits:'遗留问题', value:'后续价值',
  summary:'报告结论', checks:'主管核验结果与证据', followup:'后续建议',
}

export const fields: Record<TaskAction, TaskField[]> = {
  changeExecution: ['detail'], ownerProgress: ['detail','next'],
  clarify: ['detail'], respond: ['detail'], complete: ['detail'],
  assess: ['finding','observedSessionId','detail','artifact','effect','next'], sent: ['detail'],
  recover: ['detail','agent','sessionId','workspace','codexProjectId','work','result','artifact','verification','limits','value'],
  route: ['projectId'], assign: ['agent','sessionId','workerTokenId','workspace','codexProjectId','next'],
  claim: ['next'], step: ['stage','detail','effect','artifact','next'], milestone: ['stage','detail','effect','artifact','next'],
  pause: ['detail'], recall: ['detail'], request: ['kind','detail','artifact','resume'], approve: ['detail'], deny: ['detail'],
  deliver: ['work','result','artifact','verification','limits','value'],
  finalize: ['summary','checks','followup'], return: ['detail'], revise: ['summary','checks','followup','detail'],
}

export const requiredFields: Partial<Record<TaskAction, TaskField[]>> = {
  changeExecution: ['detail'], ownerProgress: ['detail'],
  assign: ['agent','sessionId'], assess: ['detail'], sent: ['detail'], deny: ['detail'],
  step: ['detail'], milestone: ['detail'], request: ['kind','detail','resume'],
  recall: ['detail'], pause: ['detail'], return: ['detail'],
  deliver: ['work','result','artifact','verification'],
  recover: ['detail','work','result','artifact','verification'],
  finalize: ['summary','checks'], revise: ['summary','checks','detail'],
}

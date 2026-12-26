import type { ExecutionMode, TaskIdentity, TaskSummary, TaskDetail, TaskState, TaskEventKind } from './model'
export { priorityLabels as priorities } from '../../api/priority'

export type TaskStage = TaskState | 'personal'
export const states: Record<TaskStage, string> = {
  personal: '个人待办',
  unrouted: '待定项目', todo: '待委派', assigned: '待领取', running: '执行中',
  waiting: '待审批', paused: '已暂停', review: '待验收', done: '已完成',
}
export const actions: Record<TaskEventKind, string> = {
  changeExecution: '切换推进人', ownerProgress: '记录进度',
  clarify: '补充说明', respond: '主管回复', complete: 'Owner 确认完成',
  assess: '核查进度', recover: '补录已有成果', sent: '记录已通知',
  create: '登记任务', route: '确认项目', assign: '登记委派', claim: '会话领取', step: '更新进度',
  milestone: '里程碑', request: '请求协助', approve: '已批准', deny: '已驳回', pause: '报告阻塞',
  recall: '暂停委派', deliver: '提交交付', finalize: '验收并生成报告', return: '退回补充', revise: '修订报告',
}
// A missing mode on a historical record means Agent-led, even for tasks never assigned.
export const isPersonal = (task: { executionMode?: ExecutionMode }) => task.executionMode === 'owner'
export const executionLabel = (task: { executionMode?: ExecutionMode }) => isPersonal(task) ? '我来推进' : 'Agent 推进'
export const inMyQueue = (task: TaskIdentity) => isPersonal(task) && task.state !== 'done'
export const taskStage = (task: TaskIdentity): TaskStage => isPersonal(task) && task.state === 'todo' ? 'personal' : task.state

export function needsOwner(task: TaskIdentity) {
  if (inMyQueue(task)) return true
  if (task.lastAction === 'clarify') return false
  if (task.state === 'paused') return !['deny', 'recall', 'return'].includes(task.lastAction)
  return ['waiting', 'unrouted', 'review'].includes(task.state)
}

export function taskActionLabel(task: TaskSummary) {
  if (isPersonal(task) && (task.state === 'todo' || task.state === 'paused')) return '记录进度'
  if (task.lastAction === 'clarify') return '查看说明'
  switch (task.state) {
    case 'waiting': return task.approvalKind === '人工登录' ? '查看登录要求' : '查看申请'
    case 'unrouted': return '确认归属'
    case 'review': return '验收成果'
    case 'done': return '查看报告'
    case 'paused': return needsOwner(task) ? '处理阻塞' : '查看原因'
    case 'todo': return task.finding && task.finding !== 'open' ? '核对进度' : '安排执行'
    case 'assigned': return '查看委派'
    case 'running': return '查看进度'
  }
}

export function taskStatus(task: TaskSummary | TaskDetail) {
  if (isPersonal(task) && task.state === 'todo') return task.lastAction === 'ownerProgress' ? '已记进度' : '待完成'
  if (task.lastAction === 'clarify') return '主管核对中'
  const kind = 'pending' in task ? task.pending?.kind : task.approvalKind
  if (task.state === 'waiting' && kind === '人工登录') return '待登录'
  if (task.lastAction === 'respond') return '主管已回复'
  if (task.state === 'paused' && task.lastAction === 'deny') return '已驳回'
  if (task.state === 'paused' && task.lastAction === 'return') return '已退回'
  if (task.state === 'assigned' && !task.sentAt) return task.lastAction === 'approve' ? '待恢复' : '待核实通知'
  return states[taskStage(task)]
}

export function taskPreview(task: TaskSummary) {
  if (inMyQueue(task)) {
    if (task.next) return '下一步 · ' + task.next
    if (task.state === 'unrouted') return '确认所属项目'
    if (task.lastAction === 'ownerProgress') return '最近进度 · ' + task.lastDetail
    return task.goal
  }
  if (task.lastAction === 'changeExecution') {
    if (task.state === 'paused') return '请核实暂停原因，再决定是否恢复'
    return task.state === 'unrouted' ? '确认所属项目' : task.goal
  }
  if (task.lastAction === 'clarify' || task.lastAction === 'respond') return task.lastDetail
  if (task.approvalKind === '人工登录') return task.next || task.goal
  if (task.approvalKind) return [task.approvalKind, task.next].filter(Boolean).join(' · ')
  if (task.state === 'paused') return task.lastDetail || task.next || task.goal
  return task.reportSummary || task.next || task.lastDetail || task.stage || task.goal
}

export const time = (stamp: string) => new Date(stamp).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})

export const findings = { open: '可委派', uncertain: '证据不足', in_progress: '已有工作进行中' }
export function codexLink(id: string) {
  return /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) ? 'codex://threads/' + id : undefined
}

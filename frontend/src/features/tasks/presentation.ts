import type { TaskIdentity, TaskSummary, TaskState, TaskEventKind } from './model'
export { priorityLabels as priorities } from '../../api/priority'

export const states: Record<TaskState, string> = {
  unrouted: '待定项目', todo: '待委派', assigned: '待领取', running: '执行中',
  waiting: '待审批', paused: '已暂停', review: '待验收', done: '已完成',
}
export const actions: Record<TaskEventKind, string> = {
  clarify: '补充说明', respond: '主管回复', complete: 'Owner 确认完成',
  assess: '核查进度', recover: '补录已有成果', sent: '记录已通知',
  create: '登记任务', route: '确认项目', assign: '登记委派', claim: '会话领取', step: '更新进度',
  milestone: '里程碑', request: '请求协助', approve: '已批准', deny: '已驳回', pause: '报告阻塞',
  recall: '暂停委派', deliver: '提交交付', finalize: '验收并生成报告', return: '退回补充', revise: '修订报告',
}
export function needsOwner(task: TaskIdentity) {
  return task.lastAction !== 'clarify' && ['waiting', 'unrouted', 'paused', 'review'].includes(task.state)
}

export function taskStatus(task: TaskIdentity) {
  if (task.lastAction === 'clarify') return '主管核对中'
  if (task.lastAction === 'respond') return '主管已回复'
  if (task.state === 'assigned' && !task.sentAt) return task.lastAction === 'approve' ? '待恢复' : '待核实通知'
  return states[task.state]
}

export function taskPreview(task: TaskSummary) {
  if (task.lastAction === 'clarify' || task.lastAction === 'respond') return task.lastDetail
  if (task.approvalKind) return task.approvalKind + ' · ' + task.next
  return task.reportSummary || task.next || task.lastDetail || task.stage || task.goal
}

export const time = (stamp: string) => new Date(stamp).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})

export const findings = { open: '可委派', uncertain: '证据不足', in_progress: '已有工作进行中' }
export function codexLink(id: string) {
  return /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id) ? 'codex://threads/' + id : undefined
}

import type { TaskState, TaskEventKind } from './model'
export { priorityLabels as priorities } from '../../api/priority'

export const states: Record<TaskState, string> = {
  unrouted: '待定项目', todo: '待委派', assigned: '待领取', running: '执行中',
  waiting: '待审批', paused: '已暂停', review: '待验收', done: '已完成',
}
export const actions: Record<TaskEventKind, string> = {
  create: '登记任务', route: '确认项目', assign: '登记委派', claim: '会话领取', step: '更新进度',
  milestone: '里程碑', request: '请求协助', approve: '已批准', deny: '已驳回', pause: '报告阻塞',
  recall: '暂停委派', deliver: '提交交付', finalize: '验收并生成报告', return: '退回补充', revise: '修订报告',
}
export const time = (stamp: string) => new Date(stamp).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})

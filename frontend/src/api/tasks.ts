import { apiFetch } from './client'

export const states = {
  unrouted: '待定项目', todo: '待委派', assigned: '待领取', running: '执行中',
  waiting: '待审批', paused: '已暂停', review: '待验收', done: '已完成',
}
export const priorities = { urgent: '紧急', high: '高', medium: '中', low: '低' }
export const actions: Record<string, string> = {
  create: '登记任务', route: '确认项目', assign: '登记委派', claim: '会话领取', step: '更新进度',
  milestone: '里程碑', request: '请求协助', approve: '已批准', deny: '已驳回', pause: '报告阻塞',
  recall: '暂停委派', deliver: '提交交付', finalize: '验收并生成报告', return: '退回补充', revise: '修订报告',
}
export const time = (stamp: string) => new Date(stamp).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})
export interface Approval {
  id: string; kind: string; detail: string; resume: string; requestedAt: string
  reason?: string; decision?: string; decidedAt?: string
}
export interface Delivery {
  work: string; result: string; artifact: string; verification: string; value: string; limits: string
  chart?: { period: string; unit: string; source: string; points: { label: string; value: number }[] }
}
export interface Report extends Delivery {
  version: number; at: string; summary: string; checks: string; followup: string; change: string
}
export interface TaskEvent {
  version: number; at: string; action: string; actor: 'worker' | 'supervisor' | 'owner'
  detail?: string; artifact?: string; sessionId: string; agent: string; stage?: string; next?: string
  previewPng?: string; approval?: Approval; delivery?: Delivery; report?: Report; workspace?: string; codexProjectId?: string
}
export interface Task {
  id: string; version: number; projectId: string | null; state: keyof typeof states
  title: string; priority: keyof typeof priorities; goal: string; acceptance: string
  source: string; candidates: string; reason: string; sessionId: string; agent: string
  codexProjectId: string; workspace: string; next: string; stage: string; parentId: string
  createdAt: string; updatedAt: string; lastDetail: string; lastAction: string
  pending?: Approval; delivery?: Delivery; report?: Report
}
export interface Detail extends Task { events: TaskEvent[] }

export async function tasksApi<T>(path = '', body?: object): Promise<T> {
  const options = body ? { method: 'POST', body: JSON.stringify(body) } : {}
  return (await apiFetch<{ data: T }>('/tasks' + path, options)).data
}

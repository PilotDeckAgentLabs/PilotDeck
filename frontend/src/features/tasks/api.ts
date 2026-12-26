import { apiFetch } from '../../api/http'
import type { SupervisorRound, Workspace, ActionFields, NewTask, TaskAction, TaskBoard, TaskDetail, TaskSnapshot } from './model'

async function request<T>(path: string, body?: object): Promise<T> {
  const options = body ? { method: 'POST', body: JSON.stringify(body) } : {}
  const result = await apiFetch<{ data: T }>('/tasks' + path, options)
  return result.data
}

export const getBoard = (projectId: string) =>
  request<TaskBoard>('/board' + (projectId ? '?' + new URLSearchParams({ projectId }) : ''))

export const getTask = (id: string) => request<TaskDetail>('/' + encodeURIComponent(id))
export const createTask = (data: NewTask) => request<TaskSnapshot>('', data)

export function submitAction(task: TaskDetail, action: TaskAction, version: number, fields: ActionFields) {
  return request<TaskSnapshot>('/' + encodeURIComponent(task.id) + '/actions', {
    projectId: task.projectId, sessionId: task.sessionId, approvalId: task.pending?.id,
    ...fields, version, action,
  })
}

export const getRound = () => request<SupervisorRound>('/round')
export const getWorkspaces = (projectId: string) =>
  request<Workspace[]>('/workspaces?' + new URLSearchParams({ projectId }))
export const workspaceHistory = (projectId: string) =>
  request<Workspace[]>('/workspaces/' + encodeURIComponent(projectId) + '/history')
export async function saveWorkspace(mapping: Workspace) {
  const result = await apiFetch<{ data: Workspace }>('/tasks/workspaces/' + encodeURIComponent(mapping.projectId), {
    method: 'PUT', body: JSON.stringify(mapping),
  })
  return result.data
}

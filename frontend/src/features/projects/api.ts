import { apiFetch, ApiError } from '../../api/http'
import type { ApiResponse } from '../../api/types'
import type { Project, ProjectFormData, Stats, AgentRun, AgentEvent } from './model'

export async function getProjects(): Promise<Project[]> {
  const response = await apiFetch<ApiResponse<Project[]>>('/projects')
  return response.data || []
}

function projectPayload(data: Partial<ProjectFormData>) {
  const { costTotal, revenueTotal, ...fields } = data
  return {
    ...fields,
    ...(costTotal !== undefined && { cost: { total: costTotal } }),
    ...(revenueTotal !== undefined && { revenue: { total: revenueTotal } }),
  }
}

async function saveProject(path: string, method: 'POST' | 'PUT', data: Partial<ProjectFormData>) {
  const response = await apiFetch<ApiResponse<Project>>(path, {
    method,
    body: JSON.stringify(projectPayload(data)),
  })
  if (!response.data) throw new ApiError('Failed to save project')
  return response.data
}

export const createProject = (data: ProjectFormData) => saveProject('/projects', 'POST', data)
export const updateProject = (id: string, data: Partial<ProjectFormData>) =>
  saveProject('/projects/' + encodeURIComponent(id), 'PUT', data)

export async function deleteProject(id: string): Promise<void> {
  await apiFetch(`/projects/${id}`, {
    method: 'DELETE',
  })
}

export async function reorderProjects(projectIds: string[]): Promise<Project[]> {
  const response = await apiFetch<ApiResponse<Project[]>>('/projects/reorder', {
    method: 'POST',
    body: JSON.stringify({ ids: projectIds }),
  })

  return response.data || []
}

// ===== Stats API =====

export async function getStats(): Promise<Stats> {
  const response = await apiFetch<ApiResponse<Stats>>('/stats')
  return response.data || {
    total: 0,
    byStatus: {},
    byPriority: {},
    financial: { totalCost: 0, totalRevenue: 0, netProfit: 0 },
  }
}

// ===== Agent API =====

export async function getAgentRuns(projectId?: string): Promise<AgentRun[]> {
  const path = projectId ? `/agent/runs?projectId=${projectId}` : '/agent/runs'
  const response = await apiFetch<ApiResponse<AgentRun[]>>(path)
  return response.data || []
}

export async function getAgentEvents(
  projectId?: string,
  runId?: string
): Promise<AgentEvent[]> {
  const params = new URLSearchParams()
  if (projectId) params.append('projectId', projectId)
  if (runId) params.append('runId', runId)

  const query = params.toString()
  const path = query ? `/agent/events?${query}` : '/agent/events'

  const response = await apiFetch<ApiResponse<AgentEvent[]>>(path)
  return response.data || []
}

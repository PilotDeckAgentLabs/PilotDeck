import type { Priority } from '../../api/priority'

const taskViews = ['all', 'owner', 'mine', 'queue', 'active', 'done', 'unassigned'] as const
export function isTaskView(value: unknown): value is typeof taskViews[number] {
  return taskViews.some(view => view === value)
}

export type ExecutionMode = 'agent' | 'owner'
export type TaskState = 'unrouted' | 'todo' | 'assigned' | 'running' | 'waiting' | 'paused' | 'review' | 'done'
export type TaskAction = 'assess' | 'sent' | 'recover' | 'route' | 'assign' | 'claim' | 'step' | 'milestone' | 'request' | 'pause'
  | 'clarify' | 'respond' | 'complete' | 'approve' | 'deny' | 'recall' | 'deliver' | 'return' | 'finalize' | 'revise'
  | 'changeExecution' | 'ownerProgress'
export type TaskEventKind = 'create' | TaskAction
export type TaskRole = 'worker' | 'supervisor' | 'owner'

export interface ProjectOption { id: string; name: string }
export interface WorkspaceSession {
  sessionId: string; agent: string; responsibility: string
  status: 'confirmed' | 'candidate' | 'inactive'
}
export interface Workspace {
  projectId: string; name: string; version: number; area: string; workspace: string
  notesPath: string; codexProjectId: string; evidence: string; sessions: WorkspaceSession[]
  updatedAt?: string; updatedBy?: string
}
export interface SupervisorRound {
  asOf: string; tasks: TaskSummary[]; workspaces: Workspace[]; recommended: string | null
  queues: Record<string, string[]>
}
export interface NewTask {
  executionMode: ExecutionMode; executionReason: string
  area: string
  title: string; goal: string; acceptance: string; priority: Priority
  projectId: string; parentId: string
}
export interface TaskIdentity {
  executionMode?: ExecutionMode; executionReason?: string
  observedSessionId?: string | null
  area?: string | null; finding?: 'uncertain' | 'open' | 'in_progress' | null; sentAt?: string | null
  id: string; projectId: string | null; version: number
  state: TaskState; priority: Priority; title: string; goal: string
  createdAt: string; updatedAt: string; reason: string
  sessionId: string; agent: string; next: string; stage: string
  lastDetail: string; lastAction: TaskEventKind
}
export interface TaskSummary extends TaskIdentity {
  mappingChanged: number
  parentId: string | null
  approvalKind: string | null
  requestedAt: string | null
  reportSummary: string | null
}
export interface TaskBoard {
  projects: ProjectOption[]
  tasks: TaskSummary[]
}

export interface Approval {
  id: string; kind: string; detail: string; resume: string; requestedAt: string
  reason?: string; decision?: 'approve' | 'deny' | 'complete'; decidedAt?: string
}
export interface Delivery {
  work: string; result: string; artifact: string; verification: string; value: string; limits: string
  chart: null | { period: string; unit: string; source: string; points: { label: string; value: number }[] }
}
export interface Report extends Delivery {
  version: number; at: string; summary: string; checks: string; followup: string; change: string
}
export interface TaskEvent {
  executionMode?: ExecutionMode; executionReason?: string
  observedSessionId?: string; effect?: string; chart?: Delivery['chart']; workspaceVersion?: number; finding?: TaskIdentity['finding']
  tokenId?: string; tokenName?: string; workerTokenId?: string
  version: number; at: string; action: TaskEventKind; actor: TaskRole
  detail?: string; artifact?: string; sessionId: string; agent: string; stage?: string; next?: string
  previewPng?: string | null; approval?: Approval; delivery?: Delivery; report?: Report; workspace?: string; codexProjectId?: string
}
export interface TaskSnapshot extends TaskIdentity {
  ownerCompleted?: boolean; recovered?: boolean; workspaceVersion?: number
  workerTokenId?: string
  parentId: string; acceptance: string; source: string; sourceKey: string
  candidates: string; codexProjectId: string; workspace: string
  pending: Approval | null; delivery?: Delivery; report: Report | null; reportVersion: number
}
export interface TaskDetail extends TaskSnapshot {
  mappingChanged: boolean
  events: TaskEvent[]
  availableActions: TaskAction[]
}
export type TaskField = 'observedSessionId' | 'effect' | 'finding' | 'projectId' | 'agent' | 'sessionId' | 'workspace' | 'codexProjectId'
  | 'workerTokenId'
  | 'next' | 'stage' | 'detail' | 'artifact' | 'kind' | 'resume' | 'work' | 'result'
  | 'verification' | 'limits' | 'value' | 'summary' | 'checks' | 'followup'
export type ActionFields = Partial<Record<TaskField, string>> & { executionMode?: ExecutionMode; workspaceVersion?: number; previewPng?: string }

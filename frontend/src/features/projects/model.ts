import type { Priority } from '../../api/priority'

// ===== Project Types =====

export type ProjectStatus = 'planning' | 'in-progress' | 'paused' | 'completed' | 'cancelled'
export type { Priority as ProjectPriority } from '../../api/priority'

export interface CostRevenue {
  total: number
  [key: string]: unknown
}

export type OrderKind = 'income' | 'expense'

export interface OrderItem {
  id: string
  title: string
  kind: OrderKind
  amount: number
  createdAt: string
  note?: string
}

export interface Project {
  id: string
  name: string
  description: string
  notes: string
  status: ProjectStatus
  priority: Priority
  progress: number  // 0-100
  tags: string[]
  cost: CostRevenue
  revenue: CostRevenue
  budget: number
  actualCost: number
  createdAt: string  // ISO 8601
  updatedAt: string  // ISO 8601
  github?: string
  workspace?: string
  orders?: OrderItem[]
  category?: string
}

// ===== Agent Types =====

export type AgentRunStatus = 'running' | 'success' | 'completed' | 'failed' | 'cancelled'
export type AgentEventLevel = 'debug' | 'info' | 'warn' | 'error'
export type AgentEventType = 'note' | 'action' | 'result' | 'error' | 'milestone'

export interface AgentRun {
  id: string
  projectId: string | null
  agentId: string | null
  title: string | null
  summary: string | null
  status: AgentRunStatus
  createdAt: string
  updatedAt: string
  startedAt: string
  finishedAt: string | null
  links: string[]
  tags: string[]
  metrics: Record<string, unknown>
  meta: Record<string, unknown>
}

export interface AgentEvent {
  id: string | null
  ts: string | null  // timestamp
  type: AgentEventType
  level: AgentEventLevel
  projectId: string | null
  runId: string | null
  agentId: string | null
  title: string | null
  message: string | null
  data: unknown
}

// ===== Stats Types =====

export interface FinancialStats {
  totalCost: number
  totalRevenue: number
  netProfit: number
}

export interface Stats {
  total: number
  byStatus: Partial<Record<ProjectStatus, number>>
  byPriority: Partial<Record<Priority, number>>
  financial: FinancialStats
}

// ===== Filter & View Types =====

export interface ProjectFilters {
  status?: ProjectStatus | ''
  priority?: Priority | ''
  category?: string
  search?: string
}

export type ViewMode = 'card' | 'list'
export type SortMode = 'manual' | 'priority'

// ===== Form Types =====

export interface ProjectFormData {
  name: string
  description?: string
  notes?: string
  status: ProjectStatus
  priority: Priority
  category?: string
  progress: number
  costTotal: number
  revenueTotal: number
  github?: string
  workspace?: string
  tags?: string[]
  orders?: OrderItem[]
}


export const statusLabels: Record<ProjectStatus, string> = {
  planning: '计划中', 'in-progress': '进行中', paused: '暂停', completed: '已完成', cancelled: '已取消',
}
export type TimelineEntry = { timestamp: string; search: string } & (
  | (AgentRun & { kind: 'run' })
  | (AgentEvent & { kind: 'event'; id: string })
)

// ===== API Response Types =====

export interface ApiResponse<T = unknown> {
  success: boolean
  data?: T
  error?: string
  message?: string
}

// ===== Ops/Admin Types =====

export interface OpsLogResponse {
  success: boolean
  lines: string[]
}

export interface DeployStartResponse {
  success: boolean
  jobId: string
  method?: string
  unit?: string | null
  pid?: number | null
  logFile?: string
}

export interface DeployStatusData {
  state: 'running' | 'success' | 'failed' | 'unknown'
  method?: string
  unit?: string | null
  pid?: number | null
  exitCode?: number | null
  message?: string
  startedAt?: string
  updatedAt?: string
}

export interface DeployStatusResponse {
  success: boolean
  data: DeployStatusData
}

// ===== Auth Types =====

export interface User {
  id: string
  username: string
  role: string
  email?: string
  libraryId?: string
  hasPassword?: boolean
  googleLinked?: boolean
}

export interface LoginRequest {
  username: string
  password: string
}

export interface AuthResponse {
  success: boolean
  data?: {
    user: User
  }
  error?: string
}

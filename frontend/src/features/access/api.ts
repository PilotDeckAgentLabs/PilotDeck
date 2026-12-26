import { apiFetch } from '../../api/http'

export interface TokenPolicy {
  name: string
  role: 'supervisor' | 'worker'
  projectId: string | null
  expiresAt: string | null
}

export interface AgentToken extends TokenPolicy {
  id: string
  createdAt: string
  lastUsedAt: string | null
  revokedAt: string | null
}

export interface AuditEntry {
  at: string
  method: string
  path: string
  status: number
  action: string
}

async function request<T>(path: string, body?: object) {
  const response = await apiFetch<{ data: T }>('/access/tokens' + path, {
    cache: 'no-store',
    ...(body ? { method: 'POST', body: JSON.stringify(body) } : {}),
  })
  return response.data
}

export const listTokens = () => request<AgentToken[]>('')
export const issueToken = (policy: TokenPolicy) => request<AgentToken & { token: string }>('', policy)
export const revokeToken = (id: string) => request<AgentToken>(`/${encodeURIComponent(id)}/revoke`, {})
export const getAudit = (id: string) => request<AuditEntry[]>(`/${encodeURIComponent(id)}/audit`)

export function tokenState(token: AgentToken) {
  if (token.revokedAt) return 'revoked'
  if (token.expiresAt && Date.parse(token.expiresAt) <= Date.now()) return 'expired'
  return 'active'
}

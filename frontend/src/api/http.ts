export const API_BASE_URL = '/api'

// ===== Error Handling =====

export class ApiError extends Error {
  constructor(
    message: string,
    public statusCode?: number,
    public details?: unknown
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

// ===== Fetch Wrapper =====

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE_URL}${path}`

  try {
    const headers = new Headers(options.headers)
    if (typeof options.body === 'string') headers.set('Content-Type', 'application/json')
    const res = await fetch(url, {
      credentials: 'include',  // Include cookies for session
      ...options,
      headers,
    })

    const text = await res.text()
    let json: { error?: string; message?: string; output?: string; exitCode?: number } | null = null

    try {
      json = text ? JSON.parse(text) : null
    } catch (e) {
      json = null
    }

    if (!res.ok) {
      const errMsg = (json && (json.error || json.message)) || `HTTP ${res.status}`
      const output = (json && json.output) ? String(json.output || '') : ''
      const exitCode = (json && json.exitCode) ? ` (exit ${json.exitCode})` : ''

      // Show last 100 lines for debugging
      const out = output
        ? output.split('\n').slice(-100).join('\n').trim()
        : ''

      const fullMsg = out
        ? `${errMsg}${exitCode}\n\n=== 详细输出（最后100行） ===\n${out}`
        : `${errMsg}${exitCode}`

      throw new ApiError(fullMsg, res.status, json)
    }

    return json as T
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }
    throw new ApiError(error instanceof Error ? error.message : 'Network error')
  }
}

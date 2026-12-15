import { apiFetch, ApiError } from './http'
import type { User, LoginRequest, AuthResponse } from './types'

export async function login(credentials: LoginRequest): Promise<User> {
  const response = await apiFetch<AuthResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(credentials),
  })

  if (!response.success || !response.data?.user) {
    throw new ApiError(response.error || 'Login failed')
  }

  return response.data.user
}

export async function checkAuth(): Promise<User | null> {
  try {
    const response = await apiFetch<AuthResponse>('/auth/me')
    if (response.success && response.data?.user) {
      return response.data.user
    }
    return null
  } catch (error) {
    // Not authenticated
    return null
  }
}

export async function logout(): Promise<void> {
  await apiFetch('/auth/logout', {
    method: 'POST',
  })
}

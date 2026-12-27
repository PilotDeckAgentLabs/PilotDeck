import { apiFetch, ApiError } from './http'
import type { User, LoginRequest, AuthResponse } from './types'

export interface AuthConfig {
  mode: 'self_hosted' | 'cloud'
  registrationOpen?: boolean
  googleLogin?: boolean
  emailVerification: boolean
  passwordReset: boolean
}

export async function getAuthConfig(): Promise<AuthConfig> {
  const response = await apiFetch<{ data: AuthConfig }>('/auth/config')
  if (!['self_hosted', 'cloud'].includes(response?.data?.mode)) throw new ApiError('无法读取登录配置')
  return response.data
}

async function startSession(path: string, credentials: object): Promise<User> {
  const response = await apiFetch<AuthResponse>(path, {
    method: 'POST',
    body: JSON.stringify(credentials),
  })
  if (!response.success || !response.data?.user) {
    throw new ApiError(response.error || '登录失败')
  }
  return response.data.user
}

export function login(credentials: LoginRequest) {
  return startSession('/auth/login', credentials)
}

export function register(email: string, password: string, code?: string) {
  return startSession('/auth/register', { email, password, code })
}

export function changePassword(currentPassword: string, password: string) {
  return startSession('/auth/change-password', { currentPassword, password })
}

export function setPassword(password: string) {
  return startSession('/auth/set-password', { password })
}

export function unlinkGoogle(currentPassword: string) {
  return startSession('/auth/google/unlink', { currentPassword })
}

async function googleAuthorizationUrl(endpoint: 'start' | 'link', body: object): Promise<string> {
  const response = await apiFetch<{ data: { url: string } }>('/auth/google/' + endpoint, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const url = new URL(response.data.url)
  if (url.protocol !== 'https:' || url.host !== 'accounts.google.com' || url.username || url.password) {
    throw new ApiError('无法打开 Google 登录页面')
  }
  return url.href
}

export function startGoogle(purpose: 'login' | 'register') {
  return googleAuthorizationUrl('start', { purpose })
}

export function linkGoogle(currentPassword: string) {
  return googleAuthorizationUrl('link', { currentPassword })
}

export async function sendVerificationCode(email: string, purpose: 'register' | 'reset') {
  await apiFetch('/auth/code', { method: 'POST', body: JSON.stringify({ email, purpose }) })
}

export async function resetPassword(email: string, code: string, password: string) {
  await apiFetch('/auth/reset-password', { method: 'POST', body: JSON.stringify({ email, code, password }) })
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

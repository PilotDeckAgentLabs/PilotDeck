import { isTaskView } from '../features/tasks/model'

export const loginPages = { tasks: '任务中心', projects: '项目', workspaces: '工作空间', access: 'Agent 接入' }

// Password and Google sign-in accept the same named pages and resource IDs, never URLs.
export function loginDestination(source: Record<string, unknown>) {
  const name = source.page
  if (typeof name !== 'string' || !Object.prototype.hasOwnProperty.call(loginPages, name)) return
  const query: Record<string, string> = {}
  if (name === 'tasks' && isTaskView(source.view)) query.view = source.view
  for (const key of ['project', 'task']) {
    const value = source[key]
    if (typeof value === 'string' && value.length <= 200) query[key] = value
  }
  return { name: name as keyof typeof loginPages, query }
}

const pendingDestination = 'pilotdeck-google-destination'

export function rememberGoogleDestination(destination: ReturnType<typeof loginDestination>) {
  try {
    sessionStorage.removeItem(pendingDestination)
    if (destination) {
      const { name, query } = destination
      sessionStorage.setItem(pendingDestination, JSON.stringify({ page: name, ...query, savedAt: Date.now() }))
    }
  } catch {
    // Storage can be unavailable in private browsing. Sign-in still works.
  }
}

export function takeGoogleDestination() {
  try {
    const raw = sessionStorage.getItem(pendingDestination)
    sessionStorage.removeItem(pendingDestination)
    if (!raw) return
    const saved = JSON.parse(raw)
    const age = Date.now() - saved.savedAt
    if (age >= 0 && age < 5 * 60_000) return loginDestination(saved)
  } catch {
    // Ignore unavailable or malformed browser state and open the task center.
  }
}

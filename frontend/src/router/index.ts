// Vue Router Setup
import { createRouter, createWebHistory } from 'vue-router'
import { loginDestination, takeGoogleDestination } from './loginDestination'
import { useAuthStore } from '../stores/auth'
import { checkAuth } from '../api/auth'
import { useToast } from '../composables/useToast'
import LoginPage from '../pages/LoginPage.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.path !== from.path) return { top: 0 }
    return false
  },
  routes: [
    {
      path: '/login',
      name: 'login',
      component: LoginPage,
      meta: { requiresAuth: false }
    },
    { path: '/', redirect: '/tasks' },
    {
      path: '/projects',
      name: 'projects',
      component: () => import('../features/projects/ProjectsPage.vue'),
      meta: { requiresAuth: true }
    },
    {
      path: '/tasks',
      name: 'tasks',
      component: () => import('../features/tasks/TasksPage.vue'),
      meta: { requiresAuth: true, ownerOnly: true }
    },
    {
      path: '/workspaces',
      name: 'workspaces',
      component: () => import('../features/tasks/WorkspacesPage.vue'),
      meta: { requiresAuth: true, ownerOnly: true }
    },
    {
      path: '/access',
      name: 'access',
      component: () => import('../features/access/AccessPage.vue'),
      meta: { requiresAuth: true, ownerOnly: true }
    },
  ],
})

const googleMessages = new Map([
  ['canceled', '已取消 Google 授权。'],
  ['failed', 'Google 授权失败，请重试。'],
  ['expired', '授权已过期，请重新开始。'],
  ['closed', '暂未开放注册。已有账号请直接登录。'],
  ['not-linked', '此 Google 账号尚未绑定。已有账号请用邮箱登录，在「我的账号」中绑定 Google。'],
  ['password-required', '此邮箱已有账号。请先使用 PilotDeck 密码登录，再到「我的账号」绑定 Google。'],
  ['email-unverified', '此邮箱需要在 PilotDeck 验证。已有账号请用邮箱登录，再到「我的账号」绑定 Google。'],
  ['email-mismatch', '邮箱不一致。请在「我的账号」中重新绑定，选择相同邮箱的 Google 账号。'],
  ['conflict', '该 Google 账号已绑定其他账号，请检查后重试。'],
])

function finishGoogleAuthorization(result: unknown) {
  const destination = takeGoogleDestination()
  if (typeof result !== 'string') return
  const auth = useAuthStore()
  const toast = useToast()
  let message = googleMessages.get(result)
  if (result === 'signed-in' || result === 'linked') {
    // Only the authenticated session can confirm success, never the callback URL.
    if (auth.isCloud && auth.user?.googleLinked) {
      auth.notifySessionChange()
      toast.success(result === 'linked' ? '已绑定 Google，可以使用 Google 登录。' : '已使用 Google 登录。')
      return result === 'signed-in' && auth.isOwner ? destination : undefined
    }
    message = '未能确认 Google 授权，请重新操作。'
  }
  if (!message) return
  if (!auth.user) {
    auth.loginMessage = { text: message }
    if (result === 'not-linked') auth.loginMessage.registrationHint = '首次使用请点「注册账号」。'
    if (result === 'email-unverified') {
      auth.loginMessage.registrationHint = '首次使用请点「注册账号」，通过 PilotDeck 邮箱验证注册后再绑定 Google。'
    }
  } else if (auth.isCloud) {
    toast.showToast(message, result === 'canceled' ? 'info' : 'error', 7000)
  }
}

router.beforeEach(async to => {
  const auth = useAuthStore()
  if (!auth.user) auth.setUser(await checkAuth())
  if ((to.name === 'login' || to.name === 'tasks') && 'google' in to.query) {
    const destination = finishGoogleAuthorization(to.query.google)
    if (destination) return { ...destination, replace: true }
    return { name: auth.user ? 'tasks' : 'login', replace: true }
  }
  // Back/forward can reopen a URL from a previous account after a logout.
  const previousLibrary = window.history.state?.pilotDeckLibrary
  if (previousLibrary && previousLibrary !== auth.user?.libraryId && (to.query.project || to.query.task)) {
    return { name: auth.user ? 'tasks' : 'login', replace: true }
  }
  if (!auth.user && to.meta.requiresAuth !== false) {
    const destination = loginDestination({ ...to.query, page: to.name })
    if (!destination) return '/login'
    return { name: 'login', query: { page: destination.name, ...destination.query } }
  }
  if (auth.user && to.name === 'login') return '/'
  if (to.meta.ownerOnly && !auth.isOwner) return '/projects'
})

router.afterEach((_to, _from, failure) => {
  const libraryId = useAuthStore().user?.libraryId
  if (libraryId && !failure) {
    window.history.replaceState({ ...window.history.state, pilotDeckLibrary: libraryId }, '')
  }
})

export default router

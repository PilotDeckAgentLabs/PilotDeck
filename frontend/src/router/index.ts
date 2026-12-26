// Vue Router Setup
import { createRouter, createWebHistory } from 'vue-router'
import { isTaskView } from '../features/tasks/model'
import { useAuthStore } from '../stores/auth'
import { checkAuth } from '../api/auth'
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

router.beforeEach(async to => {
  const auth = useAuthStore()
  if (!auth.user) auth.setUser(await checkAuth())
  // Back/forward can reopen a URL from a previous account after a logout.
  const previousLibrary = window.history.state?.pilotDeckLibrary
  if (previousLibrary && previousLibrary !== auth.user?.libraryId && (to.query.project || to.query.task)) {
    return { name: auth.user ? 'tasks' : 'login', replace: true }
  }
  if (!auth.user && to.meta.requiresAuth !== false) {
    if (!to.name) return '/login'
    // Only carry the route name and resource IDs. URLs can contain private parameters.
    const query: Record<string, string> = { page: String(to.name) }
    const view = to.query.view
    if (to.name === 'tasks' && isTaskView(view)) query.view = view
    for (const key of ['project', 'task']) {
      const value = to.query[key]
      if (typeof value === 'string' && value.length <= 200) query[key] = value
    }
    return { name: 'login', query }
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

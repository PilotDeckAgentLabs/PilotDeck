// Vue Router Setup
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { checkAuth } from '../api/auth'
import LoginPage from '../pages/LoginPage.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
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
  if (!auth.user && to.meta.requiresAuth !== false) return '/login'
  if (auth.user && to.name === 'login') return '/'
  if (to.meta.ownerOnly && !auth.isOwner) return '/projects'
})

export default router

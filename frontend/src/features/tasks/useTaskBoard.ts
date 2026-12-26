import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../api/http'
import { useAuthStore } from '../../stores/auth'
import { getBoard, getTask } from './api'
import type { TaskBoard, TaskDetail, TaskIdentity } from './model'

export function useTaskBoard() {
  const route = useRoute()
  const router = useRouter()
  const auth = useAuthStore()
  const board = shallowRef<TaskBoard>({ projects: [], tasks: [] })
  const project = computed(() => String(route.query.project || ''))
  const view = computed(() => project.value ? 'project'
    : route.query.view === 'unassigned' ? 'unassigned'
    : route.query.view === 'owner' ? 'owner'
    : route.query.view === 'all' || route.query.task ? 'all' : 'projects')
  const selected = shallowRef<TaskDetail>()
  const clock = ref(Date.now())
  const error = ref('')
  const refreshing = ref(false)
  const loading = ref(true)
  const projects = computed(() => board.value.projects)
  const tasks = computed(() => view.value === 'unassigned'
    ? board.value.tasks.filter(task => !task.projectId) : board.value.tasks)
  const projectNamesById = computed(() => new Map(projects.value.map(project => [project.id, project.name])))
  const projectName = (id: string | null) => id ? projectNamesById.value.get(id) || '项目未加载' : '待确认项目'
  const needsFollowup = (task: TaskIdentity) =>
    ['running', 'assigned'].includes(task.state) && clock.value - Date.parse(task.updatedAt) >= 86_400_000

  function navigate(projectId?: string | null, id?: string, list = 'all') {
    return router.push({ name: 'tasks', query: {
      project: projectId || undefined, task: id, view: projectId ? undefined : list,
    } })
  }
  const openTask = (id?: string) => navigate(project.value, id, view.value)
  const filterProject = (id: string) => navigate(id)

  // A late response must not replace a newer board or detail after navigation.
  let generation = 0
  async function refresh() {
    const refreshId = ++generation
    refreshing.value = true
    const selectedTaskId = String(route.query.task || '')
    if (selected.value?.id !== selectedTaskId) selected.value = undefined
    try {
      const latest = await getBoard(project.value)
      if (refreshId !== generation) return
      board.value = latest
      clock.value = Date.now()
      if (!selectedTaskId) {
        error.value = ''
        return
      }
      const summary = latest.tasks.find(task => task.id === selectedTaskId)
      if (!summary) {
        selected.value = undefined
        error.value = '当前项目中没有此任务'
        return
      }
      // Keep the detail open when assigning the last unassigned task to a project.
      if (view.value === 'unassigned' && summary.projectId) {
        await router.replace({ name: 'tasks', query: { project: summary.projectId, task: selectedTaskId } })
        return
      }
      // Events include evidence images. Keep a loaded detail while its version is current.
      if (selected.value?.version !== summary.version || selected.value.mappingChanged !== Boolean(summary.mappingChanged)) {
        const detail = await getTask(selectedTaskId)
        if (refreshId !== generation) return
        selected.value = detail
      }
      error.value = ''
    } catch (e) {
      if (refreshId !== generation) return
      error.value = e instanceof ApiError && e.statusCode ? e.message : '无法同步任务，请检查网络后重试。'
      if (e instanceof ApiError && e.statusCode === 401) {
        selected.value = undefined
        board.value = { projects: [], tasks: [] }
        auth.setUser(null)
        router.push({ name: 'login', query: { page: 'tasks', task: selectedTaskId || undefined, project: project.value || undefined, view: route.query.view } })
      }
    } finally {
      if (refreshId === generation) loading.value = refreshing.value = false
    }
  }
  watch(project, () => {
    loading.value = true
    selected.value = undefined
    board.value = { ...board.value, tasks: [] }
  })
  watch(() => route.fullPath, refresh, { immediate: true })
  let timer: number
  onMounted(() => {
    timer = window.setInterval(() => { if (!document.hidden) refresh() }, 20_000)
  })
  onUnmounted(() => { generation++; window.clearInterval(timer) })
  return { loading, refreshing, view, project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject }
}

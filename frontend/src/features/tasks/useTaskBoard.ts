import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../api/http'
import { useAuthStore } from '../../stores/auth'
import { getBoard, getTask } from './api'
import type { TaskBoard, TaskDetail, TaskSummary } from './model'

export function useTaskBoard() {
  const route = useRoute()
  const router = useRouter()
  const auth = useAuthStore()
  const board = shallowRef<TaskBoard>({ projects: [], tasks: [] })
  const project = computed(() => String(route.query.project || ''))
  const selected = shallowRef<TaskDetail>()
  const clock = ref(Date.now())
  const error = ref('')
  const loading = ref(true)
  const projects = computed(() => board.value.projects)
  const tasks = computed(() => board.value.tasks)
  const projectNamesById = computed(() => new Map(projects.value.map(project => [project.id, project.name])))
  const projectName = (id: string | null) => id ? projectNamesById.value.get(id) || '项目未加载' : '待确认项目'
  const needsFollowup = (task: TaskSummary) =>
    ['running', 'assigned'].includes(task.state) && clock.value - Date.parse(task.updatedAt) >= 86_400_000

  function navigate(projectId?: string | null, id?: string) {
    return router.push({ name: 'tasks', query: { project: projectId || undefined, task: id } })
  }
  const openTask = (id?: string) => navigate(project.value, id)
  const filterProject = (id: string) => navigate(id)

  // A late response must not replace a newer board or detail after navigation.
  let generation = 0
  async function refresh() {
    const refreshId = ++generation
    const selectedTaskId = String(route.query.task || '')
    if (selected.value?.id !== selectedTaskId) selected.value = undefined
    try {
      const latest = await getBoard(project.value)
      if (refreshId !== generation) return
      board.value = latest
      clock.value = Date.now()
      error.value = ''
      if (!selectedTaskId) return
      const summary = latest.tasks.find(task => task.id === selectedTaskId)
      if (!summary) {
        selected.value = undefined
        error.value = '当前项目中没有此任务'
        return
      }
      // Events include evidence images. Keep a loaded detail while its version is current.
      if (selected.value?.version === summary.version && selected.value.mappingChanged === Boolean(summary.mappingChanged)) return
      const detail = await getTask(selectedTaskId)
      if (refreshId === generation) selected.value = detail
    } catch (e) {
      if (refreshId !== generation) return
      error.value = String(e)
      if (e instanceof ApiError && e.statusCode === 401) {
        selected.value = undefined
        board.value = { projects: [], tasks: [] }
        auth.setUser(null)
        router.push('/login')
      }
    } finally {
      if (refreshId === generation) loading.value = false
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
  return { loading, project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject }
}

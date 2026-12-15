<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getProjects } from '../api/client'
import type { Project } from '../api/types'
import { time, priorities, states, tasksApi, type Task, type Detail } from '../api/tasks'
import { useToast } from '../composables/useToast'
import { useTheme } from '../composables/useTheme'
import TaskDetail from '../components/TaskDetail.vue'
import '../styles/tasks.css'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const { currentTheme, toggleTheme } = useTheme()
const projects = ref<Project[]>([])
const tasks = ref<Task[]>([])
const selected = ref<Detail>()
const project = computed(() => String(route.query.project || ''))
const bucket = ref('all')
const state = ref('')
const search = ref('')
const sort = ref('smart')
const busy = ref(false)
const clock = ref(Date.now())
function needsFollowup(task: Task) {
  return ['running', 'assigned'].includes(task.state)
    && clock.value - Date.parse(task.updatedAt) >= 24 * 60 * 60 * 1000
}
const error = ref('')
const dialog = ref<HTMLDialogElement>()
const initial = () => ({ title: '', goal: '', acceptance: '', priority: 'medium', projectId: '', parentId: '' })
const draft = ref(initial())
const name = (id: string | null) => projects.value.find(p => p.id === id)?.name || (id ? '项目未加载' : '待确认项目')
const scoped = computed(() => tasks.value.filter(t => !project.value || t.projectId === project.value))
const tabs = computed(() => [
  { key: 'all', title: '全部任务', count: scoped.value.length },
  { key: 'owner', title: '待我处理', count: scoped.value.filter(owner).length },
  { key: 'queue', title: '审批队列', count: scoped.value.filter(t => t.pending).length },
  { key: 'done', title: '交付报告', count: scoped.value.filter(t => t.report).length },
])
function owner(t: Task) {
  return ['waiting', 'unrouted', 'paused', 'review'].includes(t.state)
}
const recommended = computed(() => scoped.value.find(t => t.state === 'todo'))
const rank = ['waiting', 'unrouted', 'review', 'paused', 'running', 'assigned', 'todo', 'done']
const visible = computed(() => scoped.value.filter(t => {
  if (bucket.value === 'owner' && !owner(t)) return false
  if (bucket.value === 'queue' && !t.pending) return false
  if (bucket.value === 'done' && !t.report) return false
  return (!state.value || t.state === state.value) &&
    [t.title, t.id, t.goal, name(t.projectId), t.agent, t.sessionId, t.report?.summary]
      .join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}).sort((a, b) => {
  if (sort.value === 'new') return b.createdAt.localeCompare(a.createdAt)
  if (sort.value === 'old') return a.createdAt.localeCompare(b.createdAt)
  if (sort.value === 'updated') return b.updatedAt.localeCompare(a.updatedAt)
  if (sort.value === 'smart') {
    if (a.pending && b.pending) return a.pending.requestedAt.localeCompare(b.pending.requestedAt)
    return rank.indexOf(a.state) - rank.indexOf(b.state)
  }
  return 0 // Stable server order: priority, then FIFO.
}))

function openTask(id?: string) {
  router.push({ path: '/tasks', query: { project: project.value || undefined, task: id } })
}
function filterProject(id: string) {
  router.push({ path: '/tasks', query: { project: id || undefined } })
}
function setTab(key: string) {
  bucket.value = key
  state.value = search.value = ''
  openTask()
}
function create(parent?: Task) {
  draft.value = { ...initial(), projectId: parent?.projectId || project.value, parentId: parent?.id || '' }
  dialog.value?.showModal()
}
async function save() {
  busy.value = true
  try {
    const task = await tasksApi<Task>('', draft.value)
    dialog.value?.close()
    bucket.value = 'all'
    state.value = search.value = ''
    await router.push({ path: '/tasks', query: { project: project.value && task.projectId || undefined, task: task.id } })
    await refresh()
  } catch (e) { toast.error(String(e)) }
  finally { busy.value = false }
}
let generation = 0
async function refresh() {
  const request = ++generation
  const id = String(route.query.task || '')
  if (selected.value?.id !== id) selected.value = undefined
  try {
    const [list, all, detail] = await Promise.all([
      getProjects(), tasksApi<Task[]>(), id ? tasksApi<Detail>('/' + encodeURIComponent(id)) : undefined,
    ])
    if (request !== generation) return
    clock.value = Date.now()
    projects.value = list
    tasks.value = all
    selected.value = detail
    error.value = ''
  } catch (e) {
    if (request !== generation) return
    error.value = String(e)
    if ((e as { statusCode?: number }).statusCode === 401) {
      selected.value = undefined
      tasks.value = []
      projects.value = []
      router.push('/login')
    }
  }
}
watch(() => route.fullPath, refresh, { immediate: true })
let timer: number
onMounted(() => {
  timer = window.setInterval(() => { if (!document.hidden && !busy.value) refresh() }, 20000)
})
onUnmounted(() => window.clearInterval(timer))
</script>

<template>
  <div class="deck-tasks" :class="{ viewing: selected }">
    <header class="task-bar">
      <div>
        <RouterLink to="/" class="brand">
          <img :src="currentTheme === 'dark' ? '/res/icon-white.png' : '/res/icon-black.png'" alt="">PilotDeck
        </RouterLink>
        <RouterLink to="/">项目</RouterLink>
        <strong>任务中心</strong>
        <span class="space"></span>
        <button @click="toggleTheme">{{ currentTheme === 'dark' ? '浅色' : '深色' }}</button>
        <button @click="refresh">刷新</button>
        <button class="primary" @click="create()">＋ 新建任务</button>
      </div>
    </header>
    <main>
      <section class="overview">
        <div class="row">
          <h1>{{ project ? name(project) : '任务中心' }}</h1>
          <select aria-label="项目筛选" :value="project" @change="filterProject(($event.target as HTMLSelectElement).value)">
            <option value="">全部项目</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <span class="space"></span>
          <small>{{ scoped.filter(t=>t.state==='running').length }} 项执行中 · 每 20 秒刷新</small>
        </div>
        <nav>
          <button v-for="tab in tabs" :key="tab.key" :class="{active: bucket === tab.key}" @click="setTab(tab.key)">
            {{ tab.title }} <b>{{ tab.count }}</b>
          </button>
        </nav>
      </section>
      <p v-if="error" role="alert" class="alert">{{ error }} · 请刷新后重试</p>
      <div class="board">
        <section class="task-list panel">
          <div class="filters">
            <input type="search" v-model="search" placeholder="搜索任务、项目或会话" aria-label="搜索">
            <select v-model="sort" aria-label="排序">
              <option value="smart">综合排序</option><option value="priority">优先级</option>
              <option value="new">创建时间 ↓</option><option value="old">创建时间 ↑</option>
              <option value="updated">最近更新</option>
            </select>
            <select v-model="state" aria-label="按阶段筛选">
              <option value="">全部阶段</option><option v-for="(label,key) in states" :key="key" :value="key">{{ label }}</option>
            </select>
          </div>
          <button v-for="t in visible" :key="t.id" class="task-row" :class="{chosen: selected?.id===t.id}" @click="openTask(t.id)">
            <div class="row"><span class="badge" :class="t.state">{{ states[t.state] }}</span>
              <small class="priority" :class="t.priority">{{ priorities[t.priority] }}优先</small>
              <small v-if="needsFollowup(t)" class="high" title="超过 24 小时未更新">待跟进</small>
              <span class="space"></span><small>{{ time(t.updatedAt).slice(5) }}</small>
            </div>
            <strong>{{ t.title }}</strong>
            <div class="clip" :title="t.sessionId">{{ name(t.projectId) }} · {{ t.agent || '未委派' }} {{ t.stage }}
              <span v-if="t.sessionId"> · {{ t.sessionId }}</span>
            </div>
            <div v-if="['step','milestone'].includes(t.lastAction)" class="clip">{{ t.lastDetail }}</div>
            <div class="clip" v-if="t.pending || t.next || t.report">{{ t.pending?.kind || '' }} {{ t.next || t.report?.summary }}</div>
          </button>
          <p v-if="!visible.length" class="empty">当前列表没有任务</p>
        </section>
        <TaskDetail v-if="selected" :key="selected.id" :task="selected" :projects="projects"
          :project-name="name(selected.projectId)" :tasks="tasks" @refresh="refresh" @open="openTask"
          @back="openTask()" @follow="create(selected)" />
        <section v-else class="panel desk">
          <div v-if="recommended && bucket==='all' && visible.includes(recommended)" class="spotlight">
            <small>下一项推荐 · {{ priorities[recommended.priority] }}优先</small>
            <h2>{{ recommended.title }}</h2><p>{{ recommended.goal }}</p>
            <p>{{ recommended.reason || '按优先级推荐，同级优先处理较早登记的任务。' }}</p>
            <button @click="openTask(recommended.id)">查看任务 →</button>
          </div>
          <h2>{{ visible.length ? '任务分布' : '从一个可验收的目标开始' }}</h2>
          <p v-if="!visible.length">新建任务时可以暂不指定项目。确认归属后，再委派给对应的项目会话。</p>
          <template v-for="(title,key) in states" :key="key">
            <div v-if="visible.some(t=>t.state===key)" class="meter">
              {{ title }}<progress :value="visible.filter(t=>t.state===key).length" :max="visible.length"></progress>
              {{ visible.filter(t=>t.state===key).length }}
            </div>
          </template>
          <p v-if="visible.length">选择列表中的任务，查看执行过程、审批与交付。</p>
        </section>
      </div>
    </main>
    <dialog ref="dialog">
      <form @submit.prevent="save">
        <h2>{{ draft.parentId ? '创建后续任务' : '新建任务' }}</h2>
        <label>标题<input required maxlength="160" v-model="draft.title"></label>
        <label>项目<select :disabled="!!draft.parentId" v-model="draft.projectId">
          <option value="">待确认项目</option><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select></label>
        <label>优先级<select v-model="draft.priority"><option v-for="(label,key) in priorities" :key="key" :value="key">{{ label }}</option></select></label>
        <label>目标<textarea required v-model="draft.goal"></textarea></label>
        <label>验收标准<textarea v-model="draft.acceptance"></textarea></label>
        <div class="row"><button type="button" @click="dialog?.close()">取消</button>
          <button class="primary" :disabled="busy">创建任务</button></div>
      </form>
    </dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import { useToast } from '../../composables/useToast'
import { getRound, saveWorkspace, workspaceHistory } from './api'
import type { SupervisorRound, Workspace } from './model'
import { codexLink, time, priorities, taskPreview } from './presentation'
import './tasks.css'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const snapshot = ref<SupervisorRound>()
const search = ref('')
const returnTask = computed(() => typeof route.query.task === 'string' ? route.query.task : undefined)
const projectId = computed(() => typeof route.query.project === 'string' ? route.query.project : undefined)
const directory = ref<HTMLElement>()
const detail = ref<HTMLElement>()
const editing = ref<Workspace>()
const history = ref<Workspace[]>([])
const busy = ref(false)
const error = ref('')
const filter = ref('')
const expanded = ref(false)
const queueLabels: Record<string, string> = {
  approval: '待审批', route: '待定项目', review: '待验收', ready: '可委派', stale: '超时待跟进',
  clarification: '待核对说明', paused: '已暂停', mappingChanged: '会话有变化', investigate: '待核实',
  notify: '通知待核实', resume: '审批后待恢复', awaitClaim: '已通知待领取', running: '执行中', done: '已完成',
}
const queues = computed(() => Object.entries(queueLabels).map(([key, label]) => ({
  key, label, count: snapshot.value?.queues[key]?.length || 0,
})))
const visibleQueues = computed(() => {
  const active = queues.value.filter(queue => queue.count)
  if (expanded.value) return [...active, ...queues.value.filter(queue => !queue.count)]
  const top = active.slice(0, 5)
  const current = queues.value.find(queue => queue.key === filter.value)
  if (current && !top.includes(current)) top.push(current)
  return top
})
const statusLabels = { confirmed: '已确认', candidate: '候选', inactive: '已停用' }
const mappings = computed(() => snapshot.value?.workspaces || [])
const confirmedCount = computed(() => mappings.value.filter(p => p.sessions.some(s => s.status === 'confirmed')).length)
const visible = computed(() => mappings.value.filter(p => {
  const terms = [p.name, p.projectId, p.workspace, p.notesPath, p.area, p.codexProjectId,
    ...p.sessions.flatMap(s => [s.sessionId, s.agent, s.responsibility])]
  return terms.join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}))
const selected = computed(() => {
  if (editing.value) return editing.value
  const match = visible.value.find(p => p.projectId === projectId.value)
  if (match || (projectId.value && !search.value.trim())) return match
  return visible.value[0]
})
watch(() => selected.value?.projectId, () => { history.value = [] })
watch(search, () => { if (directory.value) directory.value.scrollTop = 0 })
const filtered = computed(() => {
  const ids = new Set(snapshot.value?.queues[filter.value])
  return snapshot.value?.tasks.filter(t => ids.has(t.id)) || []
})
async function choose(id: string) {
  error.value = ''
  await router.replace({ path: '/workspaces', query: { project: id, task: returnTask.value } })
  await nextTick()
  if (window.matchMedia('(max-width: 860px)').matches) detail.value?.focus()
}
async function refresh() {
  busy.value = true
  error.value = ''
  try {
    snapshot.value = await getRound()
    history.value = []
  } catch (e) { error.value = String(e) }
  finally { busy.value = false }
}
async function toggleHistory() {
  if (!selected.value || busy.value) return
  if (history.value.length) {
    history.value = []
    return
  }
  const id = selected.value.projectId
  busy.value = true
  error.value = ''
  try {
    const versions = await workspaceHistory(id)
    if (id === selected.value?.projectId) history.value = versions
  } catch (e) { error.value = String(e) }
  finally { busy.value = false }
}
async function save() {
  if (!editing.value || busy.value) return
  busy.value = true
  try {
    const saved = await saveWorkspace(editing.value)
    editing.value = undefined
    toast.success('工作空间已保存 · V' + saved.version)
    await choose(saved.projectId)
    await refresh()
    if (!visible.value.some(p => p.projectId === saved.projectId)) search.value = ''
  } catch (e) { error.value = String(e) }
  finally { busy.value = false }
}
onMounted(refresh)
</script>

<template>
  <div class="deck-tasks directory">
    <ConsoleHeader><template #tools><button :disabled="busy || !!editing" @click="refresh">刷新巡检</button></template></ConsoleHeader>
    <main>
      <section class="overview">
        <RouterLink v-if="returnTask" class="return-task" :to="{ path: '/tasks', query: { task: returnTask } }">← 返回任务</RouterLink>
        <div class="row">
          <h1>工作空间</h1>
          <small v-if="snapshot">最近巡检 · {{ time(snapshot.asOf) }}</small>
        </div>
        <div v-if="snapshot" class="row queues" role="group" aria-label="巡检任务队列">
          <strong>任务队列</strong>
          <small v-if="!visibleQueues.length">暂无任务</small>
          <button v-for="queue in visibleQueues" :key="queue.key" :disabled="!!editing || busy"
            :aria-pressed="filter === queue.key" :class="{ chosen: filter === queue.key }"
            @click="filter = filter === queue.key ? '' : queue.key">
            {{ queue.label }} <b>{{ queue.count }}</b>
          </button>
          <button class="plain" :aria-expanded="expanded" @click="expanded = !expanded">
            {{ expanded ? '收起队列 ↑' : '全部队列 ↓' }}
          </button>
        </div>
      </section>
      <p v-if="error" role="alert" class="alert">{{ error }}</p>
      <p v-if="!snapshot && busy" role="status" class="empty">正在读取工作空间…</p>
      <button v-else-if="!snapshot" @click="refresh">重新加载</button>
      <section v-else-if="filter" class="panel desk queue">
        <div class="row">
          <h2>{{ queueLabels[filter] }} · {{ filtered.length }}</h2>
          <span class="space"></span><button @click="filter=''">返回项目目录</button>
        </div>
        <RouterLink v-for="t in filtered" :key="t.id" class="attention" :to="{ path:'/tasks', query:{ task:t.id } }">
          <span class="badge" :class="t.priority">{{ priorities[t.priority] }}</span>
          <span>
            <strong>{{ t.title }}</strong>
            <small>{{ mappings.find(p => p.projectId === t.projectId)?.name || (t.state === 'done' ? '未关联项目' : '待定项目') }}<template v-if="t.agent"> · {{ t.agent }}</template></small>
            <span class="preview">{{ taskPreview(t) }}</span>
          </span>
          <span aria-hidden="true">→</span>
        </RouterLink>
        <p v-if="!filtered.length" class="empty">此队列暂无任务 · <RouterLink to="/tasks?view=all">查看全部任务 →</RouterLink></p>
      </section>
      <section v-else-if="!mappings.length" class="panel desk empty">
        <h2>还没有项目</h2>
        <p>创建项目后，可在这里关联工程目录和执行会话。</p>
        <RouterLink class="shortcut" to="/projects">去创建项目 →</RouterLink>
      </section>
      <div v-else class="board">
        <section ref="directory" class="panel task-list" tabindex="-1" aria-label="项目目录">
          <div class="directory-search">
            <div class="row">
              <h2>项目目录</h2><span class="space"></span>
              <small role="status">{{ search.trim() ? '找到 ' + visible.length + ' 个项目' : confirmedCount + ' / ' + mappings.length + ' 个项目已确认会话' }}</small>
            </div>
            <input type="search" v-model="search" :disabled="!!editing || busy" aria-label="搜索工作空间" placeholder="搜索项目、路径、方向或 Agent">
          </div>
          <button v-for="p in visible" :key="p.projectId" class="task-row" :class="{chosen:selected?.projectId===p.projectId}"
            :aria-pressed="selected?.projectId===p.projectId" :disabled="!!editing || busy" @click="choose(p.projectId)">
            <span class="row"><strong>{{ p.name }}</strong><span class="space"></span>
              <span v-if="p.sessions.some(s => s.status==='confirmed')" class="badge done">已确认会话</span>
              <span v-else class="badge unrouted">{{ p.sessions.some(s => s.status === 'candidate') ? '待核对会话' : p.sessions.length ? '会话已停用' : '未关联会话' }}</span>
            </span>
            <span class="clip">{{ p.area || '未分类' }} · {{ p.sessions.length }} 个会话 · {{ p.workspace || '暂无目录' }}</span>
          </button>
          <div v-if="!visible.length" class="empty"><p>没找到匹配的工作空间</p><button @click="search=''">清除搜索</button></div>
        </section>
        <article v-if="selected" ref="detail" class="panel desk" tabindex="-1" :aria-label="selected.name">
          <button v-if="!editing" class="plain mobile-return" @click="directory?.focus()">↑ 返回项目目录</button>
          <div class="row project-title">
            <h2>{{ selected.name }}</h2>
            <RouterLink v-if="!editing" class="shortcut" :to="{ path:'/tasks',query:{project:selected.projectId} }">项目任务 →</RouterLink>
          </div>
          <form v-if="editing" @submit.prevent="save">
            <h3>配置执行会话</h3>
            <p>核对工程与 Agent 的分工，只有已确认的会话可供委派。</p>
            <label>事项方向<input maxlength="120" v-model="editing.area"></label>
            <label>本机工程目录<input v-model="editing.workspace"></label>
            <label>项目笔记路径<input v-model="editing.notesPath"></label>
            <label>Codex 工程标识<input v-model="editing.codexProjectId"></label>
            <label>核对依据<textarea required maxlength="1000" placeholder="核对范围、时间、缺口，勿粘贴对话或凭据" v-model="editing.evidence"></textarea></label>
            <fieldset v-for="(s,i) in editing.sessions" :key="i">
              <legend>会话 {{ i+1 }}</legend>
              <label>Agent 名称<input required v-model="s.agent"></label>
              <label>会话 ID<input required v-model="s.sessionId"></label>
              <label>负责事项<input required v-model="s.responsibility"></label>
              <label>归属状态<select v-model="s.status"><option v-for="(title,key) in statusLabels" :key="key" :value="key">{{ title }}</option></select></label>
              <button type="button" :disabled="busy" @click="editing.sessions.splice(i,1)">移出本版</button>
            </fieldset>
            <div class="row"><button type="button" :disabled="busy" @click="editing.sessions.push({ agent:'', sessionId:'', responsibility:'', status:'candidate' })">＋ 添加会话</button>
              <span class="space"></span><button type="button" :disabled="busy" @click="editing=undefined; error=''">取消</button>
              <button class="primary" :disabled="busy">保存工作空间</button>
            </div>
          </form>
          <template v-else>
            <div class="row">
              <button :class="{primary:!selected.sessions.length}" :disabled="busy" @click="editing=JSON.parse(JSON.stringify(selected))">配置执行会话</button>
              <button v-if="selected.version" :aria-expanded="!!history.length" :disabled="busy" @click="toggleHistory">
                {{ history.length ? '收起版本记录' : '版本记录 · V' + selected.version }}
              </button>
              <small v-if="selected.updatedAt">更新于 {{ time(selected.updatedAt) }}</small>
            </div>
            <details v-for="v in history" :key="v.version"><summary>V{{ v.version }} · {{ v.updatedAt && time(v.updatedAt) }} · {{ v.updatedBy }}</summary>
              <p>{{ v.area }} · {{ v.workspace }} · {{ v.notesPath }} · {{ v.codexProjectId }}</p><p>{{ v.evidence }}</p>
              <p v-for="s in v.sessions" :key="s.sessionId">{{ s.agent }} · {{ s.sessionId }} · {{ s.responsibility }} · {{ statusLabels[s.status] }}</p>
            </details>
            <h3>执行会话 · {{ selected.sessions.length }}</h3>
            <p v-if="!selected.sessions.length" class="session-entry">尚未关联执行方。请先在 Codex 核实负责这个项目的会话。</p>
            <section v-for="s in selected.sessions" :key="s.sessionId" class="session-entry">
              <div class="row">
                <b>{{ s.agent }}</b>
                <span class="badge" :class="{done:s.status==='confirmed',unrouted:s.status==='candidate'}">{{ statusLabels[s.status] }}</span>
                <span class="space"></span><a v-if="codexLink(s.sessionId)" :href="codexLink(s.sessionId)">在 Codex 打开 ↗</a>
              </div>
              <p>{{ s.responsibility }}</p><small>会话 ID · {{ s.sessionId }}</small>
            </section>
            <h3>工程信息</h3>
            <dl>
              <dt>事项方向</dt><dd>{{ selected.area || '待确认' }}</dd>
              <dt>本机工程目录</dt><dd>{{ selected.workspace || '待确认' }}</dd>
              <dt>项目笔记路径</dt><dd>{{ selected.notesPath || '待确认' }}</dd>
              <dt>Codex 工程</dt><dd>{{ selected.codexProjectId || '待确认' }}</dd>
              <dt>核对依据</dt><dd>{{ selected.evidence || '尚未登记' }}</dd>
              <dt>项目 ID</dt><dd>{{ selected.projectId }}</dd>
            </dl>
          </template>
        </article>
        <section v-else-if="visible.length" class="panel desk empty">
          <h2>未找到指定项目</h2>
          <p>请从项目目录重新选择。</p>
          <RouterLink to="/projects">查看项目 →</RouterLink>
        </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
.directory a, .directory .plain { color: var(--accent) }
.directory .panel { border-radius: 16px }
.directory h2, .directory form h3 { margin: 0 }
.return-task { display: inline-block; margin-bottom: 10px }
.directory .queues { margin-top: 16px; gap: 8px }
.queues button { font-size: 13px; padding: 8px 10px }
.queues button.chosen { border-color: var(--accent) }
.queues b { margin-left: 5px; color: var(--accent); font-variant-numeric: tabular-nums }
.queue .attention { border-top: 1px solid var(--border-color); padding: 14px 0; margin: 12px 0 0 }
.queue .attention strong { color: var(--text-primary); font-size: 16px }
.preview { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; color: var(--text-secondary); margin-top: 4px }
.directory .task-list { scroll-padding-top: 116px }
.directory-search { position: sticky; top: 0; background: var(--card-bg); padding: 16px }
.directory-search h2 { font-size: 17px }
.directory-search input { margin-top: 12px; width: 100% }
.directory .task-row strong { margin: 0; max-width: 100% }
.directory .task-row .clip { margin-top: 6px }
.directory .project-title { justify-content: space-between; margin-bottom: 16px }
.directory .shortcut { display: inline-block; background: var(--wash); padding: 9px 14px; border-radius: 10px; font-weight: 650 }
.mobile-return { display: none }
.session-entry, details { margin: 10px 0; padding: 12px 14px; border: 1px solid var(--border-color); border-radius: 12px }
.session-entry p { margin: 6px 0; color: var(--text-secondary) }
dl { display:grid; grid-template-columns: 96px minmax(0,1fr); gap: 12px; margin: 0 }
dt { color:var(--text-secondary) }
dd { margin:0; white-space:pre-wrap }
fieldset { margin: 12px 0; border: 1px solid var(--border-color); border-radius: 12px; min-width:0 }
.directory label input, .directory label textarea { width: 100%; box-sizing: border-box }
@media (max-width:860px) {
  .directory .task-list { max-height: max(250px, 36vh) }
  .directory .board { gap: 14px }
  .directory .mobile-return { display: block; padding-left: 0; margin-bottom: 10px }
  .directory main :is(button,input,select,.shortcut) { min-height: 44px }
  .directory :is(input,select,textarea) { font-size: 16px }
  .directory-search { padding: 12px }
  .queues strong { width: 100% }
  .return-task { padding-block: 10px }
  dl { grid-template-columns: minmax(0,1fr); gap: 3px }
  dd + dt { margin-top: 8px }
}
</style>

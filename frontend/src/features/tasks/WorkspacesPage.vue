<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import { useToast } from '../../composables/useToast'
import { getRound, saveWorkspace, workspaceHistory } from './api'
import type { SupervisorRound, Workspace } from './model'
import { codexLink, time, priorities } from './presentation'
import './tasks.css'

const route = useRoute()
const toast = useToast()
const snapshot = ref<SupervisorRound>()
const search = ref('')
const selection = ref(String(route.query.project || ''))
const editing = ref<Workspace>()
const history = ref<Workspace[]>([])
const busy = ref(false)
const error = ref('')
const filter = ref('')
const queueLabels: Record<string, string> = {
  mappingChanged: '映射已变化', route: '待定项目', investigate: '待核实', ready: '可委派', notify: '通知待核实',
  resume: '审批后待恢复', awaitClaim: '已通知待领取', running: '执行中', stale: '超时待跟进',
  clarification: '待核对说明', approval: '待审批', paused: '已暂停', review: '待验收', done: '已完成',
}
const statusLabels = { confirmed: '已确认', candidate: '候选', inactive: '已停用' }
const mappings = computed(() => snapshot.value?.workspaces || [])
const visible = computed(() => mappings.value.filter(p => {
  const terms = [p.name, p.projectId, p.workspace, p.notesPath, p.area, p.codexProjectId,
    ...p.sessions.flatMap(s => [s.sessionId, s.agent, s.responsibility])]
  return terms.join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
}))
const selected = computed(() => mappings.value.find(p => p.projectId === selection.value))
const filtered = computed(() => {
  const ids = new Set(snapshot.value?.queues[filter.value])
  return snapshot.value?.tasks.filter(t => ids.has(t.id)) || []
})
function choose(id: string) {
  selection.value = id
  history.value = []
  filter.value = ''
  error.value = ''
}
async function refresh() {
  busy.value = true
  error.value = ''
  try {
    snapshot.value = await getRound()
    if (!selected.value) selection.value = mappings.value[0]?.projectId || ''
    history.value = []
  } catch (e) { error.value = String(e) }
  finally { busy.value = false }
}
async function versions() {
  if (!selected.value) return
  busy.value = true
  try { history.value = await workspaceHistory(selected.value.projectId) }
  catch (e) { error.value = String(e) }
  finally { busy.value = false }
}
async function save() {
  if (!editing.value || busy.value) return
  busy.value = true
  try {
    const saved = await saveWorkspace(editing.value)
    editing.value = undefined
    toast.success('工作空间已保存 · V' + saved.version)
    await refresh()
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
        <div class="row">
          <h1>工作空间</h1><small>{{ mappings.length }} 个项目 · {{ mappings.filter(p => p.sessions.some(s => s.status==='confirmed')).length }} 个项目已确认会话</small>
          <span class="space"></span><small v-if="snapshot">巡检快照 · {{ time(snapshot.asOf) }}</small>
        </div>
        <div v-if="snapshot" class="row queues">
          <button v-for="(label, key) in queueLabels" :key="key" :disabled="!!editing"
            :aria-pressed="filter === key" :class="{ chosen: filter === key }" @click="filter = filter === key ? '' : key">
            {{ label }} <b>{{ snapshot.queues[key].length }}</b>
          </button>
        </div>
      </section>
      <p v-if="error" role="alert" class="alert">{{ error }}</p>
      <section v-if="filter" class="panel desk queue">
        <div class="row"><h3>{{ queueLabels[filter] }}</h3><span class="space"></span><button @click="filter=''">返回目录</button></div>
        <RouterLink v-for="t in filtered" :key="t.id" class="attention" :to="{ path:'/tasks', query:{ task:t.id } }">
          <b>{{ priorities[t.priority] }}</b><span>{{ t.title }}<small>{{ mappings.find(p => p.projectId===t.projectId)?.name || (t.state==='done' ? '未关联项目' : '待定项目') }} · {{ t.agent || '未委派' }}　{{ t.lastAction==='clarify' ? t.lastDetail : t.next || t.lastDetail }}</small></span>→
        </RouterLink>
        <p v-if="!filtered.length" class="empty">此队列暂无任务</p>
      </section>
      <div v-else class="board">
        <section class="panel task-list">
          <div class="filters"><input type="search" v-model="search" aria-label="搜索工作空间" placeholder="搜索项目、路径、方向或 Agent"></div>
          <button v-for="p in visible" :key="p.projectId" class="task-row" :class="{chosen:selection===p.projectId}"
            :disabled="!!editing || busy" @click="choose(p.projectId)">
            <div class="row"><strong>{{ p.name }}</strong><span class="space"></span>
              <span v-if="p.sessions.some(s => s.status==='confirmed')" class="badge done">已核对</span>
              <span v-else class="badge unrouted">待核对</span>
            </div>
            <div class="clip">{{ p.area || '未分类' }} · {{ p.sessions.length }} 个会话 · {{ p.workspace || '暂无目录' }}</div>
          </button>
          <p v-if="!visible.length" class="empty">未找到项目 · <RouterLink to="/projects">项目管理 →</RouterLink></p>
        </section>
        <article v-if="selected" class="panel desk">
          <div class="row"><small>PilotDeck · {{ selected.projectId }}</small><span class="space"></span>
            <RouterLink :to="{ path:'/tasks',query:{project:selected.projectId} }">项目任务 →</RouterLink>
          </div>
          <h2>{{ selected.name }}</h2>
          <form v-if="editing" @submit.prevent="save">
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
              <button type="button" @click="editing.sessions.splice(i,1)">移出本版</button>
            </fieldset>
            <div class="row"><button type="button" @click="editing.sessions.push({ agent:'', sessionId:'', responsibility:'', status:'candidate' })">＋ 添加会话</button>
              <span class="space"></span><button type="button" :disabled="busy" @click="editing=undefined; error=''">取消</button>
              <button class="primary" :disabled="busy">保存映射</button>
            </div>
          </form>
          <template v-else>
            <div class="row">
              <button class="primary" :disabled="busy" @click="editing=JSON.parse(JSON.stringify(selected))">编辑映射</button>
              <button v-if="selected.version" :disabled="busy" @click="versions">版本记录 · V{{ selected.version }}</button>
              <small v-if="selected.updatedAt">更新于 {{ time(selected.updatedAt) }}</small>
            </div>
            <dl>
              <dt>事项方向</dt><dd>{{ selected.area || '待确认' }}</dd>
              <dt>本机工程目录</dt><dd>{{ selected.workspace || '待确认' }}</dd>
              <dt>项目笔记路径</dt><dd>{{ selected.notesPath || '待确认' }}</dd>
              <dt>Codex 工程</dt><dd>{{ selected.codexProjectId || '待确认' }}</dd>
              <dt>核对依据</dt><dd>{{ selected.evidence || '尚未登记' }}</dd>
            </dl>
            <h3>项目会话 · {{ selected.sessions.length }}</h3>
            <p v-if="!selected.sessions.length">先在 Codex 核对工作目录和会话职责。候选会话不会进入委派选项。</p>
            <section v-for="s in selected.sessions" :key="s.sessionId" class="artifact">
              <div class="row"><b>{{ s.agent }}</b>
                <span class="badge" :class="{done:s.status==='confirmed'}">{{ statusLabels[s.status] }}</span>
                <span class="space"></span><a v-if="codexLink(s.sessionId)" :href="codexLink(s.sessionId)">在 Codex 打开 ↗</a>
              </div>
              <p>{{ s.responsibility }}</p><small>{{ s.sessionId }}</small>
            </section>
            <details v-for="v in history" :key="v.version"><summary>V{{ v.version }} · {{ v.updatedAt && time(v.updatedAt) }} · {{ v.updatedBy }}</summary>
              <p>{{ v.area }} · {{ v.workspace }} · {{ v.notesPath }} · {{ v.codexProjectId }}</p><p>{{ v.evidence }}</p>
              <p v-for="s in v.sessions" :key="s.sessionId">{{ s.agent }} · {{ s.sessionId }} · {{ s.responsibility }} · {{ statusLabels[s.status] }}</p>
            </details>
          </template>
        </article>
      </div>
    </main>
  </div>
</template>

<style scoped>
.queues { margin-top: 18px; gap: 6px }
.queues button { font-size: 13px; padding: 7px 7px }
.queues button.chosen { border-color: var(--accent) }
.queues b { margin-left: 5px; color: var(--accent) }
.queue .attention { border-top: 1px solid var(--border-color); padding: 12px 0 }
.directory a { color: var(--accent) }
dl { display:grid; grid-template-columns: 96px minmax(0,1fr); gap: 12px; margin-block: 22px }
dt { color:var(--text-secondary) }
dd { margin:0; white-space:pre-wrap }
fieldset { margin: 12px 0; border: 1px solid var(--border-color); border-radius: 12px; min-width:0 }
button:disabled { opacity:.65 }
.directory label input, .directory label textarea { width: 100%; box-sizing: border-box }
@media (max-width:860px) { .directory .task-list { max-height: 36vh } }
</style>

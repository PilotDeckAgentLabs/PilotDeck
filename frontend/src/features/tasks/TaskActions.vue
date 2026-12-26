<script setup lang="ts">
import { ref, watch } from 'vue'
import type { Workspace, ProjectOption, TaskDetail, TaskAction, ActionFields } from './model'
import { actions, findings } from './presentation'
import { getWorkspaces, submitAction } from './api'
import { listTokens, tokenState, type AgentToken } from '../access/api'
import { fields, labels } from './actionFields'
import { useToast } from '../../composables/useToast'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[] }>()
const emit = defineEmits<{ refresh: []; follow: [] }>()
const toast = useToast()
const busy = ref(false)
const draft = ref<ActionFields>({})
const mapping = ref<Workspace>()
const selectedSession = ref('')
const screenshot = ref<HTMLInputElement>()
async function loadMapping() {
  const id = props.task.projectId
  if (!id) return
  try {
    const [current] = await getWorkspaces(id)
    if (id === props.task.projectId && (mode.value === 'assign' || mode.value === 'recover')) mapping.value = current
  } catch (e) { toast.error(String(e)) }
}
function chooseSession() {
  const current = mapping.value
  const session = current?.sessions.find(s => s.sessionId === selectedSession.value)
  Object.assign(draft.value, {
    workspaceVersion: session ? current?.version : undefined, agent: session?.agent || '',
    sessionId: session?.sessionId || '', workspace: session ? current?.workspace : '',
    codexProjectId: session ? current?.codexProjectId : '', workerTokenId: '',
  })
}
function readScreenshot(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    if (file.size > 1050000 || file.type !== 'image/png') return reject(new Error('请选择不超过 1050000 字节的 PNG'))
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('无法读取截图'))
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.readAsDataURL(file)
  })
}
const workers = ref<AgentToken[]>([])
const loadingWorkers = ref(false)
const workersError = ref('')
async function loadWorkers() {
  if (loadingWorkers.value) return
  workers.value = []
  workersError.value = ''
  loadingWorkers.value = true
  try {
    workers.value = (await listTokens()).filter(token =>
      token.role === 'worker' && tokenState(token) === 'active' &&
      (!token.projectId || token.projectId === props.task.projectId))
  } catch (reason) { workersError.value = String(reason) }
  finally { loadingWorkers.value = false }
}
const mode = ref<TaskAction | ''>('')
const version = ref(0)
const recorded = ['claim', 'pause', 'step', 'milestone', 'request', 'deliver']
function title(a: TaskAction) {
  if (a === 'request' && props.task.state === 'todo') return '委派前申请审批'
  if (a === 'approve') return props.task.pending?.kind === '人工登录' ? '我已完成登录' : '通过'
  if (a === 'deny') return '驳回'
  return (recorded.includes(a) ? '代记 · ' : '') + actions[a]
}
function begin(action: TaskAction) {
  mode.value = action
  version.value = props.task.version
  const t = props.task
  selectedSession.value = ''
  mapping.value = undefined
  if (screenshot.value) screenshot.value.value = ''
  if (action === 'assign' || action === 'recover') loadMapping()
  if (action === 'assign') loadWorkers()
  draft.value = action === 'assign' ? { agent:t.agent, sessionId:t.sessionId, workerTokenId:t.workerTokenId || '', workspace:t.workspace, codexProjectId:t.codexProjectId }
    : action === 'revise' && t.report ? { summary:t.report.summary, checks:t.report.checks, followup:t.report.followup }
    : action === 'assess' ? { finding: 'uncertain', observedSessionId: t.observedSessionId || '' }
    : action === 'request' ? { kind:'人工登录' } : {}
}
watch(() => props.task.version, () => {
  if (mode.value && version.value !== props.task.version) {
    mode.value = ''
    toast.warning('任务已更新，请核对最新状态再操作')
  }
})
async function save() {
  if (!mode.value || busy.value) return
  busy.value = true
  try {
    const action = mode.value
    const snapshot = props.task
    const fields = { ...draft.value }
    const file = screenshot.value?.files?.[0]
    if (file) fields.previewPng = await readScreenshot(file)
    if (mode.value !== action || snapshot.version !== version.value) return
    await submitAction(snapshot, action, version.value, fields)
    mode.value = ''
    emit('refresh')
    toast.success('已记录')
  } catch(e) { toast.error(String(e)); emit('refresh') }
  finally { busy.value = false }
}
</script>

<template>
    <div class="row controls no-print">
      <button v-if="task.report" class="primary" @click="emit('follow')">＋ 后续任务</button>
      <button v-for="(action,i) in task.availableActions" :key="action" :disabled="busy" :class="{primary: !i && !task.report}" @click="begin(action)">
        {{ title(action) }}
      </button>
    </div>
    <form v-if="mode" class="no-print" @submit.prevent="save">
      <h3>{{ title(mode) }}</h3>
      <small v-if="mode==='sent'">仅在宿主确认送达后记录，填写消息回执或可复核的依据。</small>
      <small v-else-if="mode==='recover'">记录已有制品与核查依据，不会发送委派。补录后仍需验收。</small>
      <small v-else-if="mode==='request' && task.state==='todo'">只申请本次操作。批准后回到待委派。</small>
      <small v-else-if="recorded.includes(mode)">仅代记已收到的真实回报。此操作不会启动外部会话。</small>
      <small v-if="mode==='assign'">此处登记接收方。经授权发送委派单后，等待对方确认领取。</small>
      <small v-if="mode==='recall'">需另行确认外部执行已停止，避免重复派发。</small>
      <p v-if="mode==='approve' || mode==='deny'">{{ task.pending?.detail }} · {{ task.pending?.id }}</p>
      <label v-if="(mode==='assign' || mode==='recover') && mapping?.version">工作空间 · V{{ mapping.version }}
        <select :required="mode==='assign'" v-model="selectedSession" @change="chooseSession">
          <option value="">{{ mode==='assign' ? '请选择已确认的会话' : '手工核对历史会话' }}</option>
          <option v-for="s in mapping.sessions.filter(s => s.status==='confirmed')" :key="s.sessionId" :value="s.sessionId">{{ s.agent }} · {{ s.responsibility }} · {{ s.sessionId }}</option>
        </select>
      </label>
      <label v-for="key in fields[mode]" :key="key">{{ labels[key] }}
        <select v-if="key==='finding'" required v-model="draft.finding">
          <option v-for="(label,id) in findings" :key="id" :value="id">{{ label }}</option>
        </select>
        <select v-else-if="key==='projectId'" required v-model="draft[key]">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <template v-else-if="key==='workerTokenId'">
          <select v-model="draft.workerTokenId" :disabled="loadingWorkers || !!workersError">
            <option value="">不绑定 · 按项目与会话核对</option>
            <option v-for="worker in workers" :key="worker.id" :value="worker.id">
              {{ worker.name }} · {{ worker.id.slice(0,8) }}
            </option>
          </select>
          <small v-if="workersError" role="alert">{{ workersError }} · 请重新点击登记委派</small>
          <small v-else-if="loadingWorkers">正在加载有效身份…</small>
          <small v-else-if="draft.workerTokenId && !workers.some(w => w.id === draft.workerTokenId)">原绑定不可用，请重新选择。</small>
          <small v-else-if="draft.workerTokenId">只有绑定的执行方能直接领取与回报，主管和管理员仍可代记。</small>
          <small v-else>不绑定时，同范围的其他执行方凭会话 ID 也可领取。<RouterLink to="/access">管理 Token →</RouterLink></small>
        </template>
        <textarea v-else-if="['detail','summary','checks','result','work','artifact','verification'].includes(key)" v-model="draft[key]"></textarea>
        <input v-else v-model="draft[key]" :readonly="!!selectedSession && ['workspace','codexProjectId','sessionId','agent'].includes(key)">
      </label>
      <label v-if="['assess','step','milestone','request','deliver','recover'].includes(mode)">证据截图或示意图（脱敏 PNG，可选）
        <input type="file" accept="image/png" ref="screenshot">
      </label>
      <div class="row"><button type="button" :disabled="busy" @click="mode=''">取消</button>
        <button class="primary" :disabled="busy || (mode==='assign' && (loadingWorkers || !!workersError))">{{ mode==='approve' ? '确认通过本次申请' : mode==='deny' ? '确认驳回本次申请' : '确认' + actions[mode] }}</button></div>
    </form>
</template>

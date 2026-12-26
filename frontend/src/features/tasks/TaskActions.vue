<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import type { Workspace, ProjectOption, TaskDetail, TaskAction, ActionFields } from './model'
import { actions, findings } from './presentation'
import { getWorkspaces, submitAction } from './api'
import { listTokens, tokenState, type AgentToken } from '../access/api'
import { fields, labels, requiredFields } from './actionFields'
import { createProject } from '../projects/api'
import { useToast } from '../../composables/useToast'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[] }>()
const emit = defineEmits<{ refresh: []; follow: []; saved: [] }>()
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
const manual = computed(() => props.task.availableActions.filter(a =>
  (recorded.includes(a) && !(a === 'request' && props.task.state === 'todo')) ||
  (a === 'assess' && props.task.state === 'unrouted')))
const decisions = computed(() => props.task.availableActions.filter(a =>
  !manual.value.includes(a) && a !== 'complete' && a !== 'recall'))
const more = ref(false)
const confirmInstead = ref(false)
const awaitingReply = computed(() => props.task.lastAction === 'clarify' && !confirmInstead.value)
const projectName = ref('')
const addingProject = ref(false)
const form = ref<HTMLFormElement>()
const invalidField = ref('')
const mainAction = computed(() => {
  if (awaitingReply.value) return undefined
  return decisions.value.find(a => ['approve','route','finalize','assign','assess'].includes(a))
})

async function addProject() {
  const name = projectName.value.trim()
  if (!name || busy.value) return
  busy.value = true
  try {
    const project = await createProject({ name, status: 'planning', priority: 'medium', progress: 0, costTotal: 0, revenueTotal: 0 })
    draft.value.projectId = project.id
    addingProject.value = false
    projectName.value = ''
    emit('refresh')
    toast.success('项目已创建，请确认归属')
  } catch (e) { toast.error(e instanceof Error ? e.message : String(e)) }
  finally { busy.value = false }
}

function title(a: TaskAction) {
  if (a === 'request' && props.task.state === 'todo') return '委派前申请审批'
  if (a === 'approve') return props.task.pending?.kind === '人工登录' ? '我已完成登录' : '批准本次申请'
  if (a === 'deny') return '驳回'
  if (a === 'complete') return '标记为已完成'
  if (a === 'route' && !props.projects.length) return '新建项目'
  if (a === 'clarify' && props.task.lastAction === 'clarify') return '继续补充'
  return (recorded.includes(a) ? '代记 · ' : '') + actions[a]
}
function begin(action: TaskAction) {
  mode.value = action
  invalidField.value = ''
  addingProject.value = action === 'route' && !props.projects.length
  more.value = false
  confirmInstead.value = props.task.lastAction === 'clarify'
  nextTick(() => {
    const field = form.value?.querySelector<HTMLElement>('input, select, textarea')
    field?.focus({ preventScroll: true })
    form.value?.scrollIntoView({ block: 'nearest' })
    field?.scrollIntoView({ block: 'nearest' })
  })
  version.value = props.task.version
  const t = props.task
  selectedSession.value = ''
  mapping.value = undefined
  if (screenshot.value) screenshot.value.value = ''
  if (action === 'assign' || action === 'recover') loadMapping()
  if (action === 'assign') loadWorkers()
  draft.value = action === 'assign' ? { agent:t.agent, sessionId:t.sessionId, workerTokenId:t.workerTokenId || '', workspace:t.workspace, codexProjectId:t.codexProjectId }
    : action === 'route' ? { projectId: '' }
    : action === 'revise' && t.report ? { summary:t.report.summary, checks:t.report.checks, followup:t.report.followup }
    : action === 'assess' ? { finding: 'uncertain', observedSessionId: t.observedSessionId || '' }
    : action === 'request' ? { kind:'人工登录' }
    : action === 'complete' && t.lastAction==='clarify' ? { detail: t.lastDetail } : {}
}
watch(() => props.task.version, () => {
  more.value = confirmInstead.value = false
  if (mode.value && version.value !== props.task.version) {
    mode.value = ''
    toast.warning('任务已更新，请核对最新状态再操作')
  }
})
async function save(action: TaskAction | '' = mode.value) {
  const activeForm = mode.value
  if (!action || !activeForm || busy.value) return
  if (action === 'route' && addingProject.value) return addProject()
  const missing = requiredFields[action]?.find(key => !draft.value[key]?.trim())
  if (missing) {
    invalidField.value = missing
    form.value?.querySelector<HTMLElement>('[name="' + missing + '"]')?.focus()
    return
  }
  busy.value = true
  try {
    const snapshot = props.task
    const fields = { ...draft.value }
    const file = screenshot.value?.files?.[0]
    if (file) fields.previewPng = await readScreenshot(file)
    if (mode.value !== activeForm || snapshot.version !== version.value) return
    await submitAction(snapshot, action, version.value, fields)
    mode.value = ''
    emit('refresh')
    emit('saved')
    const feedback: Partial<Record<TaskAction,string>> = {
      complete: '已标记完成并生成报告', clarify: '已提交，等待主管核对',
      approve: '本次申请已通过', deny: '已驳回，任务已暂停', route: '已确认项目，等待委派',
      finalize: '已验收，报告已生成', assign: '委派已登记，等待通知',
    }
    toast.success(feedback[action] || '已记录')
  } catch(e) { toast.error(e instanceof Error ? e.message : String(e)); emit('refresh') }
  finally { busy.value = false }
}
</script>

<template>
    <div v-if="!mode" class="controls no-print">
      <div class="row">
        <button v-if="task.report && task.projectId" class="primary" @click="emit('follow')">＋ 后续任务</button>
        <template v-for="action in decisions" :key="action">
          <button v-if="!awaitingReply || action==='clarify'"
            :disabled="busy" :class="{primary: action===mainAction}" @click="begin(action)">
            {{ title(action) }}
          </button>
        </template>
        <button v-if="task.state==='unrouted' && task.availableActions.includes('complete') && !awaitingReply" @click="begin('complete')">标记为已完成</button>
        <button v-if="awaitingReply" @click="confirmInstead=true">改由我处理</button>
        <slot />
        <button v-if="manual.length && !awaitingReply" class="plain" :aria-expanded="more" @click="more=!more">{{ task.state==='unrouted' ? '更多操作' : '代 Agent 补录' }} {{ more ? '▴' : '▾' }}</button>
        <button v-if="task.availableActions.includes('recall')" class="plain pause-action" @click="begin('recall')">暂停委派</button>
      </div>
      <div v-if="more" class="row manual-actions">
        <button v-for="action in manual" :key="action" @click="begin(action)">{{ actions[action] }}</button>
      </div>
    </div>
    <form v-else-if="mode==='clarify' || mode==='complete'" ref="form" class="no-print" @submit.prevent="save()">
      <h3>{{ title(mode) }}</h3>
      <label>{{ mode==='complete' ? '完成说明' : '实际情况与处理要求' }}
        <textarea v-model="draft.detail" required maxlength="4000" rows="3"
          :placeholder="mode==='complete' ? '例如，已在其他会话完成发布，无需再次执行。' : '说明实际情况，或告诉主管需要重新核对什么。'"></textarea>
      </label>
      <small v-if="mode==='complete'">将直接结项并生成报告。不会批准原申请或改动源笔记。</small>
      <small v-else>交给主管核对会保留原请求。标记为已完成会直接结项，均不会批准原操作或修改源笔记。</small>
      <div class="row">
        <button type="button" :disabled="busy" @click="mode=''">取消</button>
        <button class="primary" :disabled="busy || !draft.detail?.trim()">{{ mode==='complete' ? '确认完成并生成报告' : '交给主管核对' }}</button>
        <button v-if="mode==='clarify' && task.availableActions.includes('complete')" type="button"
          :disabled="busy || !draft.detail?.trim()" @click="save('complete')">标记为已完成</button>
      </div>
    </form>
    <form v-else ref="form" class="no-print" @submit.prevent="save()">
      <h3>{{ mode==='route' ? '确认所属项目' : title(mode) }}</h3>
      <template v-if="mode==='route' && addingProject">
        <label>新项目名称<input v-model="projectName" required maxlength="120"></label>
        <div class="row">
          <button type="button" :disabled="busy" @click="projects.length ? (addingProject=false) : (mode='')">取消</button>
          <button class="primary" :disabled="busy || !projectName.trim()">创建并选中项目</button>
        </div>
      </template>
      <template v-else>
        <small v-if="mode==='sent'">仅在宿主确认送达后记录，填写消息回执或可复核的依据。</small>
        <small v-else-if="mode==='recover'">记录已有制品与核查依据，不会发送委派。补录后仍需验收。</small>
        <small v-else-if="mode==='request' && task.state==='todo'">只申请本次操作。批准后回到待委派。</small>
        <small v-else-if="recorded.includes(mode)">仅代记已收到的真实回报。此操作不会启动外部会话。</small>
        <small v-if="mode==='assign'">此处登记接收方。经授权发送委派单后，等待对方确认领取。</small>
        <small v-if="mode==='recall'">需另行确认外部执行已停止，避免重复派发。</small>
        <div v-if="mode==='approve' || mode==='deny'" class="confirm-scope">
          <b>{{ task.title }} · {{ task.pending?.kind }}</b>
          <details><summary>核对申请原文</summary><p>{{ task.pending?.detail }}</p></details>
          <small v-if="mode==='approve'">仅确认本次申请。</small>
        </div>
        <small v-if="mode==='deny'">驳回后任务将暂停。</small>
        <label v-if="(mode==='assign' || mode==='recover') && mapping?.version">工作空间 · V{{ mapping.version }}
          <select :required="mode==='assign'" v-model="selectedSession" @change="chooseSession">
            <option value="">{{ mode==='assign' ? '请选择已确认的会话' : '手工核对历史会话' }}</option>
            <option v-for="s in mapping.sessions.filter(s => s.status==='confirmed')" :key="s.sessionId" :value="s.sessionId">{{ s.agent }} · {{ s.responsibility }} · {{ s.sessionId }}</option>
          </select>
        </label>
        <label v-for="key in fields[mode]" :key="key">{{ key==='detail' && mode==='approve' ? '审批意见（可选）' : labels[key] }}
          <small v-if="invalidField===key && !draft[key]?.trim()" class="field-error" role="alert">请填写{{ labels[key] }}</small>
          <select v-if="key==='finding'" required v-model="draft.finding">
            <option v-for="(label,id) in findings" :key="id" :value="id">{{ label }}</option>
          </select>
          <select v-else-if="key==='projectId'" required v-model="draft[key]">
            <option disabled value="">请选择项目</option>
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
          <textarea v-else-if="['detail','summary','checks','result','work','artifact','verification'].includes(key)" :name="key" :aria-required="requiredFields[mode]?.includes(key)" v-model="draft[key]"></textarea>
          <input v-else :name="key" :aria-required="requiredFields[mode]?.includes(key)" v-model="draft[key]" :readonly="!!selectedSession && ['workspace','codexProjectId','sessionId','agent'].includes(key)">
        </label>
        <button v-if="mode==='route'" type="button" class="plain" @click="addingProject=true">＋ 新建项目</button>
        <label v-if="['assess','step','milestone','request','deliver','recover'].includes(mode)">证据截图或示意图（脱敏 PNG，可选）
          <input type="file" accept="image/png" ref="screenshot">
        </label>
        <div class="row"><button type="button" :disabled="busy" @click="mode=''">取消</button>
          <button class="primary" :disabled="busy || (mode==='assign' && (loadingWorkers || !!workersError))">{{ mode==='approve' ? '确认通过本次申请' : mode==='deny' ? '确认驳回本次申请' : mode==='route' ? '确认归属' : '确认' + actions[mode] }}</button></div>
      </template>
    </form>
</template>

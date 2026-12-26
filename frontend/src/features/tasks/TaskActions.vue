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
const emit = defineEmits<{ refresh: []; follow: []; saved: []; takeover: [] }>()
const toast = useToast()
const busy = ref(false)
const draft = ref<ActionFields>({})
const mapping = ref<Workspace>()
const selectedSession = ref('')
const screenshot = ref<HTMLInputElement>()
const loadingMapping = ref(false)
const mappingError = ref('')
const confirmedSessions = computed(() => mapping.value?.sessions.filter(s => s.status === 'confirmed') || [])
const missingSession = computed(() => mode.value === 'assign' && !!mapping.value?.version && !confirmedSessions.value.length)
const taskQuery = computed(() => ({ project: props.task.projectId, task: props.task.id }))
let lookup = 0
async function loadMapping() {
  const id = props.task.projectId
  if (!id) return
  const request = ++lookup
  loadingMapping.value = true
  mappingError.value = ''
  try {
    const [current] = await getWorkspaces(id)
    if (request === lookup) mapping.value = current
  } catch (e) {
    if (request === lookup) mappingError.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (request === lookup) loadingMapping.value = false
  }
}
function chooseSession() {
  const current = mapping.value
  const session = current?.sessions.find(s => s.sessionId === selectedSession.value)
  Object.assign(draft.value, {
    workspaceVersion: session ? current?.version : undefined, agent: session?.agent || '',
    sessionId: session?.sessionId || '', workspace: session ? current?.workspace : '',
    codexProjectId: session ? current?.codexProjectId : '',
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
// Changing recipients must never silently remove an existing worker restriction.
const boundSession = ref('')
const invalidWorker = computed(() => !!draft.value.workerTokenId &&
  !workers.value.some(worker => worker.id === draft.value.workerTokenId))
const changedRecipient = computed(() => !!draft.value.workerTokenId && !!boundSession.value &&
  draft.value.sessionId !== boundSession.value)
const assignmentBlocked = computed(() => loadingMapping.value || !!mappingError.value || missingSession.value ||
  (!!mapping.value?.version && !selectedSession.value) || loadingWorkers.value || !!workersError.value ||
  invalidWorker.value || changedRecipient.value)
function selectWorker(event: Event) {
  draft.value.workerTokenId = (event.target as HTMLSelectElement).value
  boundSession.value = draft.value.sessionId || ''
}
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
const fromClarification = ref(false)
const checkingFinding = computed(() => props.task.finding === 'uncertain' || props.task.finding === 'in_progress')
const recorded = ['claim', 'pause', 'step', 'milestone', 'request', 'deliver']
const manual = computed(() => props.task.availableActions.filter(a =>
  (recorded.includes(a) && !(a === 'request' && props.task.state === 'todo')) ||
  (a === 'assess' && props.task.state === 'unrouted')))
const secondary = computed(() => props.task.state === 'todo'
  ? props.task.availableActions.filter(a => a !== (checkingFinding.value ? 'assess' : 'assign'))
  : manual.value)
const decisions = computed(() => props.task.availableActions.filter(a =>
  !secondary.value.includes(a) && a !== 'complete' && a !== 'recall'))
const more = ref(false)
const confirmInstead = ref(false)
const awaitingReply = computed(() => props.task.lastAction === 'clarify' && !confirmInstead.value)
const projectName = ref('')
const addingProject = ref(false)
const form = ref<HTMLFormElement>()
const invalidField = ref('')
const mainAction = computed(() => {
  if (awaitingReply.value || props.task.state === 'paused') return undefined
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
  if (a === 'assign' && props.task.state === 'paused') return '重新委派'
  if (a === 'deny') return '驳回'
  if (a === 'complete') return '标记为已完成'
  if (a === 'route' && !props.projects.length) return '新建项目'
  if (a === 'clarify' && props.task.lastAction === 'clarify') return '继续补充'
  return (recorded.includes(a) ? '代记 · ' : '') + actions[a]
}
function begin(action: TaskAction) {
  mode.value = action
  fromClarification.value = false
  invalidField.value = ''
  addingProject.value = action === 'route' && !props.projects.length
  more.value = false
  if (action !== 'clarify' && props.task.lastAction === 'clarify') confirmInstead.value = true
  nextTick(() => {
    const field = form.value?.querySelector<HTMLElement>('input, select, textarea')
    field?.focus({ preventScroll: true })
    form.value?.scrollIntoView({ block: 'nearest' })
    field?.scrollIntoView({ block: 'nearest' })
  })
  version.value = props.task.version
  const t = props.task
  boundSession.value = t.sessionId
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
function reviewCompletion() {
  fromClarification.value = true
  mode.value = 'complete'
  nextTick(() => {
    form.value?.querySelector('textarea')?.focus({ preventScroll: true })
    form.value?.scrollIntoView({ block: 'nearest' })
  })
}
async function save() {
  const action = mode.value
  if (!action || busy.value) return
  if (action === 'assign' && assignmentBlocked.value) return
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
    if (mode.value !== action || snapshot.version !== version.value) return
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
        <button v-if="awaitingReply" @click="confirmInstead=true; emit('takeover')">改由我处理</button>
        <slot />
        <button v-if="secondary.length && !awaitingReply" class="plain" :aria-expanded="more" @click="more=!more">{{ task.state==='unrouted' || task.state==='todo' ? '更多操作' : '手动干预' }} {{ more ? '▴' : '▾' }}</button>
      </div>
      <div v-if="more" class="row manual-actions">
        <small v-if="task.state==='running' || task.state==='assigned'">需要时可暂停委派，或根据 Agent 已发来的回报补录记录。</small>
        <button v-if="task.availableActions.includes('recall')" class="pause-action" @click="begin('recall')">暂停委派</button>
        <button v-for="action in secondary" :key="action" @click="begin(action)">{{ task.state==='todo' ? title(action) : actions[action] }}</button>
      </div>
    </div>
    <form v-else-if="mode==='clarify' || mode==='complete'" ref="form" class="no-print" @submit.prevent="save()">
      <h3>{{ title(mode) }}</h3>
      <b v-if="mode==='complete'">{{ task.title }}</b>
      <label>{{ mode==='complete' ? '完成说明' : '实际情况与处理要求' }}
        <textarea v-model="draft.detail" required maxlength="4000" rows="3"
          :placeholder="mode==='complete' ? '例如，已在其他会话完成发布，无需再次执行。' : '说明实际情况，或告诉主管需要重新核对什么。'"></textarea>
      </label>
      <small v-if="mode==='complete'">确认后任务将结束并生成报告。不会批准原申请或改动源笔记。</small>
      <small v-else>主管核对期间保留原请求，不会批准操作。若任务已完成，可直接结项。</small>
      <div class="row">
        <button type="button" :disabled="busy" @click="mode=''">取消</button>
        <button v-if="mode==='complete' && fromClarification" type="button" :disabled="busy" @click="mode='clarify'">返回补充说明</button>
        <button class="primary" :disabled="busy || !draft.detail?.trim()">{{ mode==='complete' ? '确认完成并生成报告' : '交给主管核对' }}</button>
        <button v-if="mode==='clarify' && task.availableActions.includes('complete')" type="button"
          :disabled="busy || !draft.detail?.trim()" @click="reviewCompletion">标记为已完成</button>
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
        <small v-if="mode==='assign'">先登记执行方，再由主管通知对应会话。</small>
        <small v-if="mode==='recall'">需另行确认外部执行已停止，避免重复派发。</small>
        <div v-if="mode==='approve' || mode==='deny'" class="confirm-scope">
          <b>{{ task.title }} · {{ task.pending?.kind }}</b>
          <details><summary>核对申请原文</summary><p>{{ task.pending?.detail }}</p></details>
          <small v-if="mode==='approve'">仅确认本次申请。</small>
        </div>
        <small v-if="mode==='deny'">驳回后任务将暂停。</small>
        <template v-if="mode==='assign' || mode==='recover'">
          <p v-if="loadingMapping" role="status">正在查找执行会话…</p>
          <p v-else-if="mappingError" role="alert" class="field-error">
            工作空间加载失败　<button type="button" @click="loadMapping">重试</button>
          </p>
          <div v-else-if="missingSession" class="alert" role="status">
            <b>这个项目还没有已确认的会话</b>
            <p>请先在工作空间添加会话或确认归属，再回来登记委派。</p>
            <RouterLink :to="{path:'/workspaces',query:taskQuery}">去确认执行会话 →</RouterLink>
          </div>
          <label v-else-if="mapping?.version && confirmedSessions.length">工作空间 · V{{ mapping.version }}
            <select :required="mode==='assign'" v-model="selectedSession" @change="chooseSession">
              <option value="">{{ mode==='assign' ? '请选择已确认的会话' : '手工核对历史会话' }}</option>
              <option v-for="s in confirmedSessions" :key="s.sessionId" :value="s.sessionId">{{ s.agent }} · {{ s.responsibility }} · {{ s.sessionId }}</option>
            </select>
          </label>
          <p v-else-if="mode==='assign'">可手动填写执行方，或先<RouterLink :to="{path:'/workspaces',query:taskQuery}">配置工作空间 →</RouterLink></p>
        </template>
        <div v-if="mode==='assign' && (loadingMapping || mappingError || missingSession)" class="row">
          <button type="button" @click="mode=''">取消</button>
        </div>
        <template v-else>
          <label v-for="key in fields[mode]" :key="key">
            <span>{{ key==='detail' && mode==='approve' ? '审批意见（可选）' : labels[key] }}
              <small v-if="requiredFields[mode]?.includes(key)" class="required">必填</small>
            </span>
            <small v-if="invalidField===key && !draft[key]?.trim()" class="field-error" role="alert">请填写{{ labels[key] }}</small>
            <select v-if="key==='finding'" required v-model="draft.finding">
              <option v-for="(label,id) in findings" :key="id" :value="id">{{ label }}</option>
            </select>
            <select v-else-if="key==='projectId'" required v-model="draft[key]">
              <option disabled value="">请选择项目</option>
              <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
            <template v-else-if="key==='workerTokenId'">
              <select :value="changedRecipient || invalidWorker ? 'choose' : draft.workerTokenId"
                :disabled="loadingWorkers || !!workersError" @change="selectWorker">
                <option v-if="changedRecipient || invalidWorker" disabled value="choose">请重新选择执行方身份</option>
                <option value="">不绑定 · 按项目与会话核对</option>
                <option v-for="worker in workers" :key="worker.id" :value="worker.id">
                  {{ worker.name }} · {{ worker.id.slice(0,8) }}
                </option>
              </select>
              <small v-if="workersError" role="alert">{{ workersError }} <button type="button" @click="loadWorkers">重新加载身份</button></small>
              <small v-else-if="loadingWorkers">正在加载有效身份…</small>
              <small v-else-if="invalidWorker" class="field-error">原绑定不可用，请重新选择。</small>
              <small v-else-if="changedRecipient" class="field-error">会话已更换，请重新确认执行方身份。</small>
              <small v-else-if="draft.workerTokenId">只有绑定的执行方能直接领取与回报，主管和管理员仍可代记。</small>
              <small v-else>不绑定时，同范围的其他执行方凭会话 ID 也可领取。<RouterLink :to="{path:'/access',query:taskQuery}">管理 Token →</RouterLink></small>
            </template>
            <textarea v-else-if="['detail','summary','checks','result','work','artifact','verification'].includes(key)" :name="key" :aria-required="requiredFields[mode]?.includes(key)" v-model="draft[key]"></textarea>
            <input v-else :name="key" :aria-required="requiredFields[mode]?.includes(key)" v-model="draft[key]" :readonly="!!selectedSession && ['workspace','codexProjectId','sessionId','agent'].includes(key)">
          </label>
          <button v-if="mode==='route'" type="button" class="plain" @click="addingProject=true">＋ 新建项目</button>
          <label v-if="['assess','step','milestone','request','deliver','recover'].includes(mode)">证据截图或示意图（脱敏 PNG，可选）
            <input type="file" accept="image/png" ref="screenshot">
          </label>
          <div class="row"><button type="button" :disabled="busy" @click="mode=''">取消</button>
            <button class="primary" :disabled="busy || (mode==='assign' && assignmentBlocked)">{{ mode==='approve' ? '确认通过本次申请' : mode==='deny' ? '确认驳回本次申请' : mode==='route' ? '确认归属' : '确认' + actions[mode] }}</button></div>
        </template>
      </template>
    </form>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useToast } from '../../composables/useToast'
import { taskStatus, needsOwner, executionLabel, isPersonal, time, findings, codexLink } from './presentation'
import type { TaskDetail, TaskSummary, ProjectOption } from './model'
import { getTask } from './api'
import TaskReport from './TaskReport.vue'
import TaskTimeline from './TaskTimeline.vue'
import EvidenceChart from './EvidenceChart.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import TaskArtifacts from './TaskArtifacts.vue'
import TaskActions from './TaskActions.vue'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[]; tasks: TaskSummary[]; nextDecision?: TaskSummary; projectName: string; overdue: boolean; stale: boolean }>()
const emit = defineEmits<{ refresh: []; back: []; follow: []; open: [id: string] }>()
const toast = useToast()
const desk = ref<HTMLElement>()
const viewingHistory = ref(false)
const personal = computed(() => isPersonal(props.task))
const lastProgress = computed(() => {
  const events = props.task.events
  for (let i = events.length - 1; i >= 0; i--) {
    if (events[i].action === 'changeExecution') break
    if (events[i].action === 'ownerProgress') return events[i].detail
  }
  return ''
})
const pauseReason = computed(() => props.task.events
  .filter(event => ['pause', 'recall', 'return', 'deny'].includes(event.action)).pop()?.detail)
const takingOver = ref(false)
const checking = computed(() => props.task.lastAction === 'clarify' && !takingOver.value)
watch(() => props.task.version, () => { takingOver.value = false })
const actionArea = ref<HTMLElement>()
function jumpToActions() {
  actionArea.value?.scrollIntoView({ block: 'center' })
  actionArea.value?.querySelector('button')?.focus({ preventScroll: true })
}
const lastNote = computed(() => props.task.events.filter(event => event.action === 'clarify').pop())
onMounted(() => {
  const panel = desk.value
  if (!panel) return
  panel.focus({ preventScroll: true })
  if (window.matchMedia('(max-width: 860px)').matches) window.scrollTo({ top: 0 })
  else if (panel.getBoundingClientRect().top < 0) panel.scrollIntoView({ block: 'start' })
})
const reports = computed(() => props.task.events.flatMap(e => e.report ? [e.report] : []))
const preview = computed(() => props.task.delivery?.work ? props.task.events.filter(e => e.delivery).pop()?.previewPng : null)
const sessionLink = computed(() => {
  const id = props.task.sessionId
  return props.task.codexProjectId ? codexLink(id) : undefined
})
const route = useRoute()
let copyRequest = 0
onBeforeUnmount(() => { copyRequest++ })
async function copy() {
  const request = ++copyRequest
  const current = () => request === copyRequest && route.query.task === props.task.id && !props.stale
  let t: TaskDetail
  try { t = await getTask(props.task.id) }
  catch (e) { if (current()) toast.error(String(e)); return }
  if (!current() || t.id !== props.task.id) return
  if (t.mappingChanged || t.version !== props.task.version || t.state !== 'assigned' || t.sentAt) {
    toast.warning('任务或工作空间已变化，请核对后再通知')
    emit('refresh')
    return
  }
  const text = [
    '任务 ' + t.id + ' · v' + t.version + ' ' + t.title, '目标 ' + t.goal, '验收 ' + t.acceptance,
    '项目 ' + props.projectName + ' / ' + t.projectId, '执行会话 ' + t.sessionId, '下一步 ' + t.next,
    t.codexProjectId && 'Codex 工程 ' + t.codexProjectId, t.workspace && '工作目录 ' + t.workspace,
    t.workerTokenId && '执行方身份 ID ' + t.workerTokenId + '（用 whoami 核对，切勿传递凭据）',
    '按所属工程权限执行。重读任务并核对最新版本后领取，按任务 ID 回报里程碑、卡点和制品。需审批时先暂停，并等待 Owner 对本次请求作出决定。',
    '结项请向主管回报关键步骤、成果、制品引用、验证、限制和后续价值。'
  ].filter(Boolean).join('\n')
  try {
    await navigator.clipboard.writeText(text)
    if (current()) toast.success('已复制「' + t.title + '」委派单，尚未发送')
  } catch { if (current()) toast.error('浏览器未允许复制，请手动选取任务信息') }
}
</script>

<template>
  <article ref="desk" class="panel desk task-detail" tabindex="-1" aria-labelledby="task-heading">
    <div class="row detail-meta">
      <button class="plain no-print" @click="emit('back')">← 列表</button>
      <small>{{ task.state==='unrouted' ? task.area : [projectName, task.area].filter(Boolean).join(' / ') }}</small>
      <span class="space"></span>
      <span class="badge" :class="checking ? '' : task.state">{{ takingOver ? '由你处理' : taskStatus(task) }}</span>
    </div>
    <h2 id="task-heading">{{ task.title }}</h2>
    <div v-if="!task.report" class="row detail-owner">
      <small class="lead-label" :class="{ personal }"><DeckIcon :name="personal ? 'flag' : 'progress'" /> {{ executionLabel(task) }}<template v-if="!personal && task.agent"> · {{ task.agent }}</template></small>
      <small><DeckIcon name="clock" /> <time :datetime="task.updatedAt">{{ time(task.updatedAt) }}</time> 更新</small>
      <button v-if="task.pending && (task.pending.detail.length + task.pending.resume.length > 260 || task.pending.detail.split('\n').length > 6)"
        class="plain no-print" @click="jumpToActions">前往处理 ↓</button>
    </div>
    <div v-if="task.report" class="print-only">
      <p>{{ task.goal }}</p><p v-if="task.acceptance">验收标准　{{ task.acceptance }}</p>
    </div>
    <TaskReport v-if="task.report" :key="task.report.version" :execution-mode="task.executionMode" :execution-reason="task.executionReason"
      :latest="task.report" :reports="reports" :preview="preview" @history-change="viewingHistory=$event" />

    <section v-if="!viewingHistory" class="focus-panel" :class="{ 'needs-decision': !personal && needsOwner(task), 'report-actions': task.report }">
      <div v-if="!personal && (overdue || task.mappingChanged) && ['assigned','running'].includes(task.state)" class="alert">
        <b>{{ task.mappingChanged ? '工作空间已变化，请核对会话' : '超过 24 小时未更新，请跟进执行方' }}</b>
        <p v-if="task.mappingChanged">确认原执行已停止后再重新委派。</p>
        <a v-if="sessionLink" :href="sessionLink">前往执行会话 ↗</a>
        <RouterLink v-else-if="task.projectId" :to="{path:'/workspaces',query:{project:task.projectId,task:task.id}}">查看工作空间 →</RouterLink>
      </div>
      <div v-if="checking || task.lastAction==='respond'" class="reply">
        <h3>{{ checking ? '等待主管核对 · 暂无需操作' : '主管已回复' }}</h3>
        <p v-if="!checking && lastNote"><b>你的说明</b>　{{ lastNote.detail }}</p>
        <p><b v-if="checking">你的说明　</b>{{ task.lastDetail }}</p>
      </div>
      <details v-if="task.pending && checking" class="original-request">
        <summary>查看原申请 · {{ task.pending.kind }}</summary>
        <p>{{ task.pending.detail }}</p><p>通过后　{{ task.pending.resume }}</p>
      </details>
      <template v-else-if="task.pending">
        <h3 class="decision-heading"><DeckIcon name="decision" /> {{ task.pending.kind==='人工登录' ? '请在原应用完成登录' : '请你审批 · ' + task.pending.kind }}</h3>
        <p class="request-text">{{ task.pending.detail }}</p>
        <div class="consequence">
          <b>通过后</b>
          <p>{{ task.pending.resume }}</p>
        </div>
        <small class="sign-in-note" v-if="task.pending.kind==='人工登录'">登录成功后再确认。请勿在此填写密码或验证码。</small>
      </template>
      <template v-else-if="personal && !task.report">
        <h3 v-if="task.state==='unrouted'">这项任务属于哪个项目？</h3>
        <h3 v-else-if="task.state==='paused'">任务已暂停，由你接手</h3>
        <h3 v-else>{{ lastProgress ? '我的进度' : '记录进度或确认完成' }}</h3>
        <p v-if="task.state==='paused' && pauseReason"><b>暂停原因</b>　{{ pauseReason }}</p>
        <p v-if="lastProgress"><b>最近进度</b>　{{ lastProgress }}</p>
        <p v-else>{{ task.goal }}</p>
        <p v-if="task.state==='unrouted' && task.candidates">{{ task.candidates }}</p>
        <p v-if="task.next" class="next-step"><b>下一步</b>　{{ task.next }}</p>
        <small v-else-if="task.state==='unrouted'">可先记录进度，已完成的任务可直接结项。</small>
        <small v-if="task.state==='paused'">继续前请确认原执行已停止，避免重复操作。</small>
      </template>
      <template v-else-if="task.state==='unrouted'">
        <h3>{{ checking ? '项目尚未确认' : '这项任务属于哪个项目？' }}</h3>
        <p v-if="task.next"><b>主管建议</b>　{{ task.next }}</p>
        <p v-if="task.candidates">{{ task.candidates }}</p>
        <p v-else-if="!task.next">{{ task.goal }}</p>
      </template>
      <template v-else-if="task.state==='review' && task.delivery">
        <h3>{{ task.recovered ? '历史成果' : '交付成果' }} · {{ checking ? '暂缓验收' : '请你验收' }}</h3>
        <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
        <p>{{ task.delivery.result }}</p>
        <TaskArtifacts :artifact="task.delivery.artifact" />
        <p><b>验证</b>　{{ task.delivery.verification }}</p>
        <p v-if="task.delivery.limits"><b>遗留问题</b>　{{ task.delivery.limits }}</p>
        <EvidenceChart v-if="task.delivery.chart" :chart="task.delivery.chart" />
        <img v-if="preview" :src="'data:image/png;base64,' + preview" alt="待核验截图">
        <details><summary>执行过程与后续价值</summary>
          <p>{{ task.delivery.work }}</p><p v-if="task.delivery.value">{{ task.delivery.value }}</p>
        </details>
      </template>
      <template v-else-if="task.state==='running'">
        <h3>{{ overdue || task.mappingChanged ? '上次执行进展' : (task.agent || 'Agent') + ' 正在执行' }}</h3>
        <p v-if="task.stage"><b>当前阶段</b>　{{ task.stage }}</p>
        <p v-if="task.lastDetail">{{ task.lastDetail }}</p>
        <p v-if="task.next" class="next-step"><b>接下来</b>　{{ task.next }}</p>
        <small class="automatic-note" v-if="!overdue && !task.mappingChanged"><DeckIcon name="check" /> 由 Agent 回报进展，暂无需你操作</small>
      </template>
      <template v-else-if="task.state==='assigned'">
        <h3>{{ task.sentAt ? '等待 ' + task.agent + ' 领取' : task.lastAction==='approve' ? '已批准，等待主管恢复委派' : '等待主管通知 ' + task.agent }}</h3>
        <p v-if="task.next">{{ task.next }}</p>
        <small v-if="!task.sentAt && !task.mappingChanged">登记后还需通知执行方。复制委派单不会发送消息，确认送达后再记录。</small>
      </template>
      <template v-else-if="task.state==='paused'">
        <h3>{{ task.lastAction==='deny' ? '已驳回，任务暂停中' : task.lastAction==='return' ? '已退回，等待补充' : task.lastAction==='pause' ? '执行遇到阻塞' : '任务暂停中' }}</h3>
        <p v-if="task.lastAction==='changeExecution' && pauseReason"><b>暂停原因</b>　{{ pauseReason }}</p>
        <p v-else-if="!checking && task.lastAction!=='respond' && task.lastAction!=='changeExecution'">{{ task.lastDetail || task.next }}</p>
        <small v-if="!checking">如需恢复，请先核实阻塞已解除，再重新委派。</small>
      </template>
      <template v-else-if="task.state==='todo'">
        <h3>{{ task.finding && task.finding!=='open' ? '等待主管核实进度' : '待委派给 Agent' }}</h3>
        <p>{{ task.next || task.goal }}</p>
        <small v-if="task.finding && task.finding!=='open'">先核对已有进展，避免重复委派。</small>
        <small v-else>主管可安排执行。你也可以手动登记，指定接收任务的 Agent。</small>
      </template>
      <details v-if="!task.report && task.executionReason && task.executionReason.length > 160" class="execution-reason">
        <summary>查看推进理由</summary><p>{{ task.executionReason }}</p>
      </details>
      <p v-else-if="!task.report && task.executionReason" class="execution-reason"><b>推进理由</b>　{{ task.executionReason }}</p>
      <p v-if="stale" class="alert" role="alert">任务未同步，暂时无法操作。<button @click="emit('refresh')">重试</button></p>
      <fieldset ref="actionArea" aria-label="任务操作" :disabled="stale" :inert="stale" class="action-area">
        <TaskActions :task="task" :projects="projects" @refresh="emit('refresh')" @takeover="takingOver=true"
          @saved="desk?.scrollIntoView({ block: 'start' })" @follow="emit('follow')">
          <button v-if="task.state==='assigned' && !task.sentAt && !task.mappingChanged" @click="copy"><DeckIcon name="copy" /> 复制委派单</button>
        </TaskActions>
      </fieldset>
    </section>
    <button v-if="nextDecision && !needsOwner(task)" class="attention next-decision no-print" @click="emit('open',nextDecision.id)">
      <b>下一项待处理</b><span class="clip">{{ nextDecision.title }}</span><DeckIcon name="arrow" />
    </button>
    <details class="task-context">
      <summary>{{ personal ? '任务目标与来源' : '任务目标、来源与执行会话' }}</summary>
      <p><b>任务目标</b>　{{ task.goal }}</p>
      <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
      <p v-if="task.source">来源　{{ task.source }}</p>
      <p v-if="task.reason">登记原因　{{ task.reason }}</p>
      <p v-if="!personal && task.finding">最近核查 · {{ findings[task.finding] }}</p>
      <p v-if="task.observedSessionId">核查会话 · {{ task.observedSessionId }}（仅作依据）</p>
      <p v-if="task.recovered">历史成果补录 · 未发起委派</p>
      <p v-if="task.agent">执行方　{{ task.agent }} · {{ task.sessionId }}<br>{{ task.workspace }} {{ task.codexProjectId }}</p>
      <p v-if="task.workspaceVersion">关联工作空间 V{{ task.workspaceVersion }}</p>
      <p v-if="task.sentAt">已通知 · {{ time(task.sentAt) }}</p>
      <p v-if="task.workerTokenId">执行方 Token ID　<code>{{ task.workerTokenId }}</code></p>
      <p v-if="task.stage">最近阶段　{{ task.stage }}</p>
      <p v-if="task.pending">审批编号　{{ task.pending.id }} · {{ time(task.pending.requestedAt) }}</p>
      <p>任务编号　{{ task.id }} · v{{ task.version }}</p>
      <div class="row no-print">
        <a v-if="sessionLink" :href="sessionLink">在 Codex 中打开执行会话 ↗</a>
        <RouterLink v-if="task.projectId" :to="{path:'/workspaces',query:{project:task.projectId,task:task.id}}">工作空间 ↗</RouterLink>
      </div>
    </details>
    <div class="row no-print related-tasks">
      <button v-if="task.parentId" @click="emit('open', task.parentId)">查看原任务</button>
      <button v-for="child in tasks.filter(t=>t.parentId===task.id)" :key="child.id" @click="emit('open',child.id)">后续 · {{ child.title }}</button>
    </div>
    <TaskTimeline :events="task.events" :preview="preview" />
  </article>
</template>

<style scoped>
@media print {
  .task-detail {
    --text-primary: #111;
    --text-secondary: #333;
    --muted: #444;
    --accent: #19244f;
    --status-completed-text: #12563e;
    --priority-high-text: #643f00;
    --border-color: #ccc;
    --card-bg: white;
    --bg-color: white;
    --wash: transparent;
  }
}
</style>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useToast } from '../../composables/useToast'
import { taskStatus, needsOwner, time, findings, codexLink } from './presentation'
import type { TaskDetail, TaskSummary, ProjectOption } from './model'
import { getTask } from './api'
import TaskReport from './TaskReport.vue'
import TaskTimeline from './TaskTimeline.vue'
import EvidenceChart from './EvidenceChart.vue'
import TaskActions from './TaskActions.vue'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[]; tasks: TaskSummary[]; nextDecision?: TaskSummary; projectName: string }>()
const emit = defineEmits<{ refresh: []; back: []; follow: []; open: [id: string] }>()
const toast = useToast()
const desk = ref<HTMLElement>()
const checking = computed(() => props.task.lastAction === 'clarify')
const lastNote = computed(() => props.task.events.filter(event => event.action === 'clarify').pop())
onMounted(() => {
  const panel = desk.value
  if (!panel) return
  panel.focus({ preventScroll: true })
  if (panel.getBoundingClientRect().top < 0 || window.matchMedia('(max-width: 860px)').matches) {
    panel.scrollIntoView({ block: 'start' })
  }
})
const reports = computed(() => props.task.events.flatMap(e => e.report ? [e.report] : []))
const preview = computed(() => props.task.delivery?.work ? props.task.events.filter(e => e.delivery).pop()?.previewPng : null)
const sessionLink = computed(() => {
  const id = props.task.sessionId
  return props.task.codexProjectId ? codexLink(id) : undefined
})
async function copy() {
  let t: TaskDetail
  try { t = await getTask(props.task.id) }
  catch (e) { toast.error(String(e)); return }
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
  try { await navigator.clipboard.writeText(text); toast.success('委派单已复制，尚未发送') }
  catch { toast.error('浏览器未允许复制，请手动选取任务信息') }
}
</script>

<template>
  <article ref="desk" class="panel desk task-detail" tabindex="-1" aria-labelledby="task-heading">
    <div class="row detail-meta">
      <button class="plain no-print" @click="emit('back')">← 列表</button>
      <small>{{ task.state==='unrouted' ? task.area : [projectName, task.area].filter(Boolean).join(' / ') }}</small>
      <span class="space"></span>
      <span class="badge" :class="checking ? '' : task.state">{{ taskStatus(task) }}</span>
    </div>
    <h2 id="task-heading">{{ task.title }}</h2>
    <div v-if="task.report" class="print-only">
      <p>{{ task.goal }}</p><p v-if="task.acceptance">验收标准　{{ task.acceptance }}</p>
    </div>
    <TaskReport v-if="task.report" :key="task.report.version" :latest="task.report" :reports="reports" :preview="preview" />

    <section class="focus-panel" :class="{ 'needs-decision': needsOwner(task), 'report-actions': task.report }">
      <div v-if="checking || task.lastAction==='respond'" class="reply">
        <h3>{{ checking ? '等待主管核对 · 暂无需操作' : '主管已回复' }}</h3>
        <p v-if="!checking && lastNote"><b>你的说明</b>　{{ lastNote.detail }}</p>
        <p>{{ task.lastDetail }}</p>
      </div>
      <template v-if="task.pending">
        <h3>{{ checking ? '原申请' : '请你审批' }} · {{ task.pending.kind }}</h3>
        <p>{{ task.pending.detail }}</p>
        <p class="consequence"><b>通过后</b>　{{ task.pending.resume }}</p>
        <small v-if="task.pending.kind==='人工登录'">请在原应用登录，勿在此填写凭据。</small>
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
        <p><b>制品</b>　{{ task.delivery.artifact }}</p>
        <p><b>验证</b>　{{ task.delivery.verification }}</p>
        <p v-if="task.delivery.limits"><b>遗留问题</b>　{{ task.delivery.limits }}</p>
        <EvidenceChart v-if="task.delivery.chart" :chart="task.delivery.chart" />
        <img v-if="preview" :src="'data:image/png;base64,' + preview" alt="待核验截图">
        <details><summary>执行过程与后续价值</summary>
          <p>{{ task.delivery.work }}</p><p v-if="task.delivery.value">{{ task.delivery.value }}</p>
        </details>
      </template>
      <template v-else-if="task.state==='running'">
        <h3>{{ task.agent || 'Agent' }} 正在执行</h3>
        <p v-if="task.stage"><b>当前阶段</b>　{{ task.stage }}</p>
        <p v-if="task.lastDetail">{{ task.lastDetail }}</p>
        <p v-if="task.next"><b>接下来</b>　{{ task.next }}</p>
        <small>由 Agent 回报进展，暂无需你操作</small>
      </template>
      <template v-else-if="task.state==='assigned'">
        <h3>{{ task.mappingChanged ? '工作空间已变化' : task.sentAt ? '等待 ' + task.agent + ' 领取' : task.lastAction==='approve' ? '已批准，等待主管恢复委派' : '等待主管通知 ' + task.agent }}</h3>
        <p v-if="task.mappingChanged">请核对会话和执行情况。确认原执行停止后再重新委派。</p>
        <p v-else-if="task.next">{{ task.next }}</p>
      </template>
      <template v-else-if="task.state==='paused'">
        <h3>{{ task.lastAction==='deny' ? '已驳回，任务暂停中' : '任务暂停中' }}</h3><p>{{ task.next || task.lastDetail }}</p>
      </template>
      <template v-else-if="task.state==='todo'">
        <h3>{{ task.finding && task.finding!=='open' ? '等待主管核实进度' : '待委派给 Agent' }}</h3>
        <p>{{ task.next || task.goal }}</p>
        <small v-if="task.lastAction==='route'">项目已确认，等待主管安排执行会话。</small>
      </template>
      <TaskActions :task="task" :projects="projects" @refresh="emit('refresh')" @saved="desk?.scrollIntoView({ block: 'start' })" @follow="emit('follow')">
        <button v-if="task.state==='assigned' && !task.sentAt && !task.mappingChanged" @click="copy">复制委派单</button>
      </TaskActions>
    </section>
    <button v-if="nextDecision && !needsOwner(task)" class="attention next-decision no-print" @click="emit('open',nextDecision.id)">
      <b>下一项待处理</b><span class="clip">{{ nextDecision.title }}</span>→
    </button>
    <details class="task-context">
      <summary>任务目标、来源与执行会话</summary>
      <p><b>任务目标</b>　{{ task.goal }}</p>
      <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
      <p v-if="task.source">来源　{{ task.source }}</p>
      <p v-if="task.reason">登记原因　{{ task.reason }}</p>
      <p v-if="task.finding">最近核查 · {{ findings[task.finding] }}</p>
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
        <RouterLink v-if="task.projectId" :to="{path:'/workspaces',query:{project:task.projectId}}">工作空间 ↗</RouterLink>
      </div>
    </details>
    <div class="row no-print">
      <button v-if="task.parentId" @click="emit('open', task.parentId)">查看原任务</button>
      <button v-for="child in tasks.filter(t=>t.parentId===task.id)" :key="child.id" @click="emit('open',child.id)">后续 · {{ child.title }}</button>
    </div>
    <TaskTimeline :events="task.events" :preview="preview" />
  </article>
</template>

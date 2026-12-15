<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import type { Project } from '../api/types'
import { actions, states, time, tasksApi, type Task, type Detail, type Report } from '../api/tasks'
import { useToast } from '../composables/useToast'

const props = defineProps<{ task: Detail; projectName: string; projects: Project[]; tasks: Task[] }>()
const emit = defineEmits<{ refresh: []; back: []; follow: []; open: [id: string] }>()
const toast = useToast()
const busy = ref(false)
const draft = ref<Record<string, string>>({})
const mode = ref('')
const version = ref(0)
const revision = ref(0)
const reports = computed(() => props.task.events.flatMap(e => e.report ? [e.report] : []))
const report = computed(() => reports.value.find(r => r.version === revision.value) || props.task.report)
const preview = computed(() => props.task.events.filter(e => e.delivery).pop()?.previewPng)
const fields: Record<string, string[]> = {
  route: ['projectId'], assign: ['agent','sessionId','workspace','codexProjectId','next'],
  claim: ['next'], step: ['stage','detail','artifact','next'], milestone: ['stage','detail','artifact','next'],
  recall: ['detail'], request: ['kind','detail','resume'], approve: ['detail'], deny: ['detail'],
  deliver: ['work','result','artifact','verification','limits','value'],
  finalize: ['summary','checks','followup'], return: ['detail'], revise: ['summary','checks','followup','detail'],
}
const labels: Record<string, string> = {
  projectId:'选择项目', agent:'执行 Agent', sessionId:'执行会话 ID', workspace:'工程目录',
  codexProjectId:'Codex 项目 ID', next:'下一步', stage:'当前阶段', detail:'说明 / 理由',
  artifact:'制品路径或引用（每行一项）', kind:'请求类型', resume:'恢复条件和下一步',
  work:'关键步骤', result:'成果', verification:'执行方验证', limits:'遗留问题', value:'后续价值',
  summary:'报告结论', checks:'主管核验结果与证据', followup:'后续建议',
}
const choices = computed(() => ({
  unrouted: ['route'], todo: ['assign'], assigned: ['claim','recall'],
  running: ['step','milestone','request','deliver','recall'], waiting: ['approve','deny'],
  paused: ['assign'], review: ['finalize','return'], done: ['revise'],
})[props.task.state])
const recorded = ['claim', 'step', 'milestone', 'request', 'deliver']
function title(a: string) {
  if (a === 'approve') return props.task.pending?.kind === '人工登录' ? '我已完成登录' : '通过'
  if (a === 'deny') return '驳回'
  return (recorded.includes(a) ? '代记 · ' : '') + actions[a]
}
function begin(action: string) {
  mode.value = action
  version.value = props.task.version
  const t = props.task
  draft.value = action === 'assign' ? { agent:t.agent, sessionId:t.sessionId, workspace:t.workspace, codexProjectId:t.codexProjectId }
    : action === 'revise' && t.report ? { summary:t.report.summary, checks:t.report.checks, followup:t.report.followup }
    : action === 'request' ? { kind:'人工登录' } : {}
}
watch(() => props.task.version, () => {
  if (mode.value && version.value !== props.task.version) {
    mode.value = ''
    toast.warning('任务已更新，请核对最新状态再操作')
  }
})
async function save() {
  busy.value = true
  const t = props.task
  try {
    await tasksApi('/' + t.id + '/actions', {
      projectId:t.projectId, sessionId:t.sessionId, approvalId:t.pending?.id,
      ...draft.value, version:version.value, action:mode.value,
    })
    mode.value = ''
    revision.value = 0
    emit('refresh')
    toast.success('已记录')
  } catch(e) { toast.error(String(e)); emit('refresh') }
  finally { busy.value = false }
}
async function copy() {
  const t = props.task
  const text = [
    '任务 ' + t.id + ' · v' + t.version + ' ' + t.title, '目标 ' + t.goal, '验收 ' + t.acceptance,
    '项目 ' + props.projectName + ' / ' + t.projectId, '执行会话 ' + t.sessionId, '下一步 ' + t.next,
    '按所属工程权限执行。凭当前版本领取，按任务 ID 回报里程碑、卡点和制品。需审批时先暂停，并等待 Owner 对本次请求作出决定。',
    '结项请向主管回报关键步骤、成果、制品引用、验证、限制和后续价值。'
  ].join('\n')
  try { await navigator.clipboard.writeText(text); toast.success('委派单已复制，尚未发送') }
  catch { toast.error('浏览器未允许复制，请手动选取任务信息') }
}
function safeLink(line: string) {
  try {
    const u = new URL(line)
    return ['http:', 'https:'].includes(u.protocol) && !u.username && !u.password && !u.search
      ? u.href : undefined
  } catch { return undefined }
}
function maximum(r: Report) { return Math.max(1, ...r.chart!.points.map(p => p.value)) }
function printReport() { window.print() }
</script>

<template>
  <article class="panel desk">
    <div class="row">
      <button class="plain no-print" @click="emit('back')">← 列表</button>
      <small>{{ projectName }}</small><span class="space"></span>
      <span class="badge" :class="task.state">{{ states[task.state] }}</span>
    </div>
    <h2>{{ task.title }}</h2>
    <small>#{{ task.id }} · v{{ task.version }}</small>
    <p>{{ task.goal }}</p>
    <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
    <div v-if="task.state==='unrouted'" class="alert">
      <b>请确认所属项目</b><p>{{ task.candidates || '如需新项目，请先在项目页创建。确认前不会委派。' }}</p>
    </div>
    <div v-if="task.pending" class="alert">
      <b>{{ task.pending.kind }} · {{ time(task.pending.requestedAt) }}</b>
      <p>{{ task.pending.detail }}</p>恢复条件　{{ task.pending.resume }}
      <p>仅处理本次申请。在原应用完成登录，勿在此填写凭据。</p>
    </div>
    <p v-else-if="task.next" :class="{alert:task.state==='paused'}"><b>下一步</b>　{{ task.next }}</p>
    <details :open="!report">
      <summary>来源与执行会话</summary>
      <p v-if="task.source">{{ task.source }}</p>
      <p v-if="task.reason">{{ task.reason }}</p>
      <p v-if="task.agent">{{ task.agent }} · {{ task.sessionId }}<br>{{ task.workspace }} {{ task.codexProjectId }}</p>
      <p v-else>尚未委派</p>
      <p v-if="task.stage">最近阶段　{{ task.stage }}</p>
      <button v-if="task.sessionId" class="no-print" @click="copy">复制委派单</button>
    </details>
    <section v-if="task.state==='review' && task.delivery">
      <h3>项目会话回报 · 待核验</h3>
      <img v-if="preview" :src="'data:image/png;base64,' + preview" alt="待核验截图">
      <p v-for="key in (['work','result','artifact','verification','limits','value'] as const)" :key="key">
        <b>{{ labels[key] }}</b>　{{ task.delivery[key] || '未填写' }}
      </p>
    </section>
    <div v-if="report" class="report">
      <div class="row">
        <h3>交付报告 · V{{ report.version }}</h3><span class="space"></span>
        <select v-if="reports.length>1" class="no-print" v-model.number="revision" aria-label="报告版本">
          <option :value="0">最新版本</option>
          <option v-for="r in reports" :value="r.version" :key="r.version">V{{ r.version }} · {{ time(r.at) }}</option>
        </select>
        <button class="no-print" @click="printReport">打印 / PDF</button>
      </div>
      <div class="spotlight"><small>验收结论 · {{ time(report.at) }}</small>
        <h2>{{ report.summary }}</h2><p>{{ report.checks }}</p>
      </div>
      <p v-if="report.change">修订说明　{{ report.change }}</p>
      <h3>交付成果</h3><p>{{ report.result }}</p>
      <div v-for="(line,i) in report.artifact.split('\n')" :key="i" class="artifact">
        <a v-if="safeLink(line)" :href="safeLink(line)" target="_blank" rel="noopener noreferrer">{{ line }} ↗</a>
        <code v-else>{{ line }}</code>
      </div>
      <figure v-if="preview">
        <img :src="'data:image/png;base64,' + preview" alt="执行会话提交的制品截图">
        <figcaption>制品快照 · 由执行会话提供</figcaption>
      </figure>
      <figure v-if="report.chart">
        <figcaption>{{ report.chart.period }} · 单位 {{ report.chart.unit }}</figcaption>
        <div class="meter" v-for="(point,i) in report.chart.points" :key="i">
          <span>{{ point.label }}</span><progress :value="point.value" :max="maximum(report)"></progress>{{ point.value }}
        </div>
        <small>来源　{{ report.chart.source }}</small>
      </figure>
      <h3>执行与验证</h3><p>{{ report.work }}</p><p>{{ report.verification }}</p>
      <p v-if="report.limits">遗留问题　{{ report.limits }}</p>
      <h3 v-if="report.value || report.followup">后续价值</h3>
      <p>{{ report.value }}</p><p>{{ report.followup }}</p>
    </div>
    <div class="row controls no-print">
      <button v-if="report" class="primary" @click="emit('follow')">＋ 后续任务</button>
      <button v-for="(action,i) in choices" :key="action" :class="{primary: !i && !report}" @click="begin(action)">
        {{ title(action) }}
      </button>
    </div>
    <form v-if="mode" class="no-print" @submit.prevent="save">
      <h3>{{ title(mode) }}</h3>
      <small v-if="recorded.includes(mode)">仅代记已收到的真实回报。此操作不会启动外部会话。</small>
      <small v-if="mode==='assign'">此处登记接收方。经授权发送委派单后，等待对方确认领取。</small>
      <small v-if="mode==='recall'">需另行确认外部执行已停止，避免重复派发。</small>
      <p v-if="mode==='approve' || mode==='deny'">{{ task.pending?.detail }} · {{ task.pending?.id }}</p>
      <label v-for="key in fields[mode]" :key="key">{{ labels[key] }}
        <select v-if="key==='projectId'" required v-model="draft[key]">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <textarea v-else-if="['detail','summary','checks','result','work','artifact','verification'].includes(key)" v-model="draft[key]"></textarea>
        <input v-else v-model="draft[key]">
      </label>
      <div class="row"><button type="button" @click="mode=''">取消</button>
        <button class="primary" :disabled="busy">{{ mode==='approve' ? '确认通过本次申请' : mode==='deny' ? '确认驳回本次申请' : '确认' + actions[mode] }}</button></div>
    </form>
    <div class="row no-print">
      <button v-if="task.parentId" @click="emit('open', task.parentId)">查看原任务</button>
      <button v-for="child in tasks.filter(t=>t.parentId===task.id)" :key="child.id" @click="emit('open',child.id)">后续 · {{ child.title }}</button>
    </div>
    <h3>关键记录</h3>
    <ol class="timeline">
      <li v-for="e in task.events" :key="e.version" :class="{major:e.action==='milestone'}">
        <strong>{{ actions[e.action] }}</strong>
        <small> {{ time(e.at) }} · {{ {owner:'Owner', supervisor:'主管', worker:'执行方'}[e.actor] }} {{ e.agent }}</small>
        <p v-if="e.stage || e.detail">{{ e.stage }} {{ e.detail }}</p>
        <img v-if="e.previewPng && e.previewPng !== preview" :src="'data:image/png;base64,' + e.previewPng" alt="历史制品截图">
        <p v-if="e.artifact">{{ e.artifact }}</p><p v-if="e.next">{{ e.next }}</p>
        <p v-if="e.action==='assign'">{{ e.sessionId }} · {{ e.workspace }} {{ e.codexProjectId }}</p>
        <p v-if="e.approval">{{ e.approval.kind }} · {{ e.approval.id }}<br>{{ e.approval.detail }} → {{ e.approval.resume }}</p>
        <details v-if="e.delivery"><summary>{{ e.delivery.result }}</summary>
          <p>{{ e.delivery.work }}</p><p>{{ e.delivery.artifact }}</p><p>{{ e.delivery.verification }}</p>
          <p>{{ e.delivery.limits }}</p><p>{{ e.delivery.value }}</p>
        </details>
        <p v-if="e.report">V{{ e.report.version }} · {{ e.report.summary }}</p>
      </li>
    </ol>
  </article>
</template>

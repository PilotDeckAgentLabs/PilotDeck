<script setup lang="ts">
import { computed } from 'vue'
import { useToast } from '../../composables/useToast'
import { states, time, findings, codexLink } from './presentation'
import type { TaskDetail, TaskSummary, ProjectOption } from './model'
import { getTask } from './api'
import { labels } from './actionFields'
import TaskReport from './TaskReport.vue'
import TaskTimeline from './TaskTimeline.vue'
import EvidenceChart from './EvidenceChart.vue'
import TaskActions from './TaskActions.vue'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[]; tasks: TaskSummary[]; projectName: string }>()
const emit = defineEmits<{ refresh: []; back: []; follow: []; open: [id: string] }>()
const toast = useToast()
const reports = computed(() => props.task.events.flatMap(e => e.report ? [e.report] : []))
const preview = computed(() => props.task.events.filter(e => e.delivery).pop()?.previewPng)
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
  <article class="panel desk">
    <div class="row">
      <button class="plain no-print" @click="emit('back')">← 列表</button>
      <small>{{ projectName }} {{ task.area }}</small>
      <RouterLink v-if="task.projectId" class="no-print" :to="{path:'/workspaces',query:{project:task.projectId}}">工作空间 ↗</RouterLink><span class="space"></span>
      <span class="badge" :class="task.state">{{ states[task.state] }}</span>
    </div>
    <h2>{{ task.title }}</h2>
    <div :class="{ 'print-only': task.report }">
      <small>#{{ task.id }} · v{{ task.version }}</small>
      <p>{{ task.goal }}</p>
      <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
    </div>
    <div v-if="task.state==='unrouted'" class="alert">
      <b>请确认所属项目</b><p>{{ task.candidates || '如需新项目，请先在项目页创建。确认前不会委派。' }}</p>
    </div>
    <p v-if="task.mappingChanged" class="alert">工作空间已更新。请核对会话和执行情况，确认原执行停止后再重新委派。</p>
    <div v-if="task.pending" class="alert">
      <b>{{ task.pending.kind }} · {{ time(task.pending.requestedAt) }}</b>
      <p>{{ task.pending.detail }}</p>恢复条件　{{ task.pending.resume }}
      <p>仅处理本次申请。在原应用完成登录，勿在此填写凭据。</p>
    </div>
    <p v-else-if="task.next" :class="{alert:task.state==='paused'}"><b>下一步</b>　{{ task.next }}</p>
    <details :open="!task.report">
      <summary>{{ task.report ? '目标、来源与执行会话' : '来源与执行会话' }}</summary>
      <div v-if="task.report" class="no-print">
        <small>#{{ task.id }} · v{{ task.version }}</small>
        <p>{{ task.goal }}</p>
        <p v-if="task.acceptance"><b>验收标准</b>　{{ task.acceptance }}</p>
      </div>
      <p v-if="task.finding">最近核查 · {{ findings[task.finding] }}</p>
      <p v-if="task.observedSessionId">核查会话 · {{ task.observedSessionId }}（仅作依据）</p>
      <p v-if="task.recovered">历史成果补录 · 未发起委派</p>
      <p v-if="task.workspaceVersion">关联工作空间 V{{ task.workspaceVersion }}</p>
      <p v-if="task.sentAt">已通知 · {{ time(task.sentAt) }}</p>
      <p v-if="task.source">{{ task.source }}</p>
      <p v-if="task.reason">{{ task.reason }}</p>
      <p v-if="task.agent">{{ task.agent }} · {{ task.sessionId }}<br>{{ task.workspace }} {{ task.codexProjectId }}</p>
      <p v-else>尚未委派</p>
      <p v-if="sessionLink" class="no-print"><a :href="sessionLink">在 Codex 中打开执行会话 ↗</a></p>
      <p v-if="task.workerTokenId">执行方 Token ID　<code>{{ task.workerTokenId }}</code></p>
      <p v-if="task.stage">最近阶段　{{ task.stage }}</p>
      <button v-if="task.state==='assigned' && !task.sentAt && !task.mappingChanged" class="no-print" @click="copy">复制委派单</button>
    </details>
    <section v-if="task.state==='review' && task.delivery">
      <h3>{{ task.recovered ? '历史成果' : '项目会话回报' }} · 待核验</h3>
      <EvidenceChart v-if="task.delivery.chart" :chart="task.delivery.chart" />
      <img v-if="preview" :src="'data:image/png;base64,' + preview" alt="待核验截图">
      <p v-for="key in (['work','result','artifact','verification','limits','value'] as const)" :key="key">
        <b>{{ labels[key] }}</b>　{{ task.delivery[key] || '未填写' }}
      </p>
    </section>
    <TaskReport v-if="task.report" :key="task.report.version" :latest="task.report" :reports="reports" :preview="preview" />
    <TaskActions :task="task" :projects="projects" @follow="emit('follow')" @refresh="emit('refresh')" />
    <div class="row no-print">
      <button v-if="task.parentId" @click="emit('open', task.parentId)">查看原任务</button>
      <button v-for="child in tasks.filter(t=>t.parentId===task.id)" :key="child.id" @click="emit('open',child.id)">后续 · {{ child.title }}</button>
    </div>
    <TaskTimeline :events="task.events" :preview="preview" />
  </article>
</template>

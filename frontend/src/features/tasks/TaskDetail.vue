<script setup lang="ts">
import { computed } from 'vue'
import { useToast } from '../../composables/useToast'
import { states, time } from './presentation'
import type { TaskDetail, TaskSummary, ProjectOption } from './model'
import { labels } from './actionFields'
import TaskReport from './TaskReport.vue'
import TaskTimeline from './TaskTimeline.vue'
import TaskActions from './TaskActions.vue'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[]; tasks: TaskSummary[]; projectName: string }>()
const emit = defineEmits<{ refresh: []; back: []; follow: []; open: [id: string] }>()
const toast = useToast()
const reports = computed(() => props.task.events.flatMap(e => e.report ? [e.report] : []))
const preview = computed(() => props.task.events.filter(e => e.delivery).pop()?.previewPng)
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
    <details :open="!task.report">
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
    <TaskReport v-if="task.report" :key="task.report.version" :latest="task.report" :reports="reports" :preview="preview" />
    <TaskActions :task="task" :projects="projects" @follow="emit('follow')" @refresh="emit('refresh')" />
    <div class="row no-print">
      <button v-if="task.parentId" @click="emit('open', task.parentId)">查看原任务</button>
      <button v-for="child in tasks.filter(t=>t.parentId===task.id)" :key="child.id" @click="emit('open',child.id)">后续 · {{ child.title }}</button>
    </div>
    <TaskTimeline :events="task.events" :preview="preview" />
  </article>
</template>

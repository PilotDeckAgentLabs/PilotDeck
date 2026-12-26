<script setup lang="ts">
import { computed, ref } from 'vue'
import type { TaskEvent } from './model'
import TaskArtifacts from './TaskArtifacts.vue'
import EvidenceChart from './EvidenceChart.vue'
import { actions, time, findings, codexLink } from './presentation'

const props = defineProps<{ events: TaskEvent[]; preview?: string | null }>()
const newestFirst = ref(true)
const milestonesOnly = ref(false)
const milestoneCount = computed(() => props.events.filter(event => event.action === 'milestone').length)
const orderLabel = computed(() => newestFirst.value ? '最新在前' : '最早在前')
const ordered = computed(() => newestFirst.value ? [...props.events].reverse() : props.events)
const roles = { owner: '你', supervisor: '主管', worker: '执行方' }
const eventNames: Partial<Record<TaskEvent['action'], string>> = {
  request: '发起申请', clarify: '已补充说明', complete: '确认完成', sent: '已通知执行方',
  route: '已确认项目', assign: '已登记委派', claim: '已领取任务', step: '进度更新',
  deliver: '已提交交付', finalize: '已验收并生成报告', create: '任务已创建',
}
</script>

<template>
    <div class="row timeline-header">
      <h3>任务动态　<small>共 {{ events.length }} 条</small></h3>
      <span class="space"></span>
      <small class="print-order">{{ orderLabel }}</small>
      <div class="row no-print timeline-filters">
        <button v-if="milestoneCount" type="button" :class="{ chosen: milestonesOnly }" @click="milestonesOnly = !milestonesOnly">
          {{ milestonesOnly ? '恢复全部' : '只看里程碑' }}
        </button>
        <button type="button" :title="newestFirst ? '切换到最早在前' : '切换到最新在前'" @click="newestFirst = !newestFirst">
          {{ orderLabel }} <span aria-hidden="true">⇅</span>
        </button>
      </div>
    </div>
    <small v-if="milestonesOnly && milestoneCount" class="no-print" role="status">仅显示 {{ milestoneCount }} 条里程碑</small>
    <ol class="timeline" :class="{ 'milestones-only': milestonesOnly && milestoneCount > 0 }">
      <li v-for="e in ordered" :key="e.version" :class="{major:e.action==='milestone',latest:e.version===events[events.length-1]?.version}">
        <div class="row event-heading">
          <strong>{{ eventNames[e.action] || actions[e.action] }}</strong>
          <small v-if="e.version===events[events.length-1]?.version" class="badge done">最新</small>
          <small>{{ roles[e.actor] }}{{ e.tokenName && !e.tokenName.startsWith('PM_') ? ' · ' + e.tokenName : '' }}</small>
          <time :datetime="e.at">{{ time(e.at) }}</time>
        </div>
        <p v-if="e.stage"><b>{{ e.stage }}</b></p>
        <p v-if="e.detail && e.action!=='request'">{{ e.detail }}</p>
        <details v-if="e.action==='request' && e.approval">
          <summary>{{ e.approval.kind }} · 查看申请原文</summary>
          <p>{{ e.detail }}</p><p>恢复条件　{{ e.approval.resume }}</p>
        </details>
        <p v-if="e.finding">{{ findings[e.finding] }}</p>
        <p v-if="e.effect"><b>实际效果</b>　{{ e.effect }}</p>
        <EvidenceChart v-if="e.chart" :chart="e.chart" />
        <img v-if="e.previewPng && (!e.delivery || e.previewPng !== preview)" :src="'data:image/png;base64,' + e.previewPng" alt="历史制品截图">
        <TaskArtifacts v-if="e.artifact" :artifact="e.artifact" />
        <p v-if="e.next"><b>下一步</b>　{{ e.next }}</p>
        <details v-if="e.approval || e.observedSessionId || e.tokenId || e.workerTokenId || e.sessionId" class="event-meta">
          <summary>记录详情</summary>
          <p v-if="e.tokenName">记录人　{{ e.tokenName }}</p>
          <p v-if="e.tokenId">身份编号　{{ e.tokenId }}</p>
          <p v-if="e.observedSessionId">核查会话 · <a v-if="codexLink(e.observedSessionId)" :href="codexLink(e.observedSessionId)">{{ e.observedSessionId }} ↗</a><span v-else>{{ e.observedSessionId }}</span></p>
          <p v-if="e.sessionId">{{ e.agent }} · {{ e.sessionId }} · {{ e.workspace }} {{ e.codexProjectId }}</p>
          <p v-if="e.workerTokenId">执行方 Token ID　{{ e.workerTokenId }}</p>
          <p v-if="e.approval">{{ e.approval.kind }} · {{ e.approval.id }}</p>
          <p v-if="e.approval && e.action!=='request'">{{ e.approval.detail }} → {{ e.approval.resume }}</p>
        </details>
        <details v-if="e.delivery"><summary>{{ e.delivery.result }}</summary>
          <p>{{ e.delivery.work }}</p>
          <TaskArtifacts :artifact="e.delivery.artifact" />
          <p>{{ e.delivery.verification }}</p>
          <p>{{ e.delivery.limits }}</p><p>{{ e.delivery.value }}</p>
        </details>
        <p v-if="e.report && e.detail!==e.report.summary">V{{ e.report.version }} · {{ e.report.summary }}</p>
      </li>
    </ol>
</template>

<style scoped>
.timeline-filters button { font-size: 13px }
.timeline .event-heading { break-after: avoid }
@media screen {
  .print-order, .timeline.milestones-only > li:not(.major) { display: none }
  .timeline.milestones-only > .major:last-child,
  .timeline.milestones-only > .major:not(:has(~ .major)) { padding-bottom: 0 }
}
</style>

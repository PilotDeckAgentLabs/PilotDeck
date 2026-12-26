<script setup lang="ts">
import { computed, ref } from 'vue'
import DeckIcon from '../../components/DeckIcon.vue'
import type { TaskEvent } from './model'
import TaskArtifacts from './TaskArtifacts.vue'
import EvidenceChart from './EvidenceChart.vue'
import { actions, executionLabel, isPersonal, time, findings, codexLink } from './presentation'

const props = defineProps<{ events: TaskEvent[]; preview?: string | null }>()
const newestFirst = ref(true)
const milestonesOnly = ref(false)
const milestoneCount = computed(() => props.events.filter(event => event.action === 'milestone').length)
const orderLabel = computed(() => newestFirst.value ? '最新在前' : '最早在前')
const ordered = computed(() => newestFirst.value ? [...props.events].reverse() : props.events)
const roles = { owner: '你', supervisor: '主管', worker: '执行方' }
const eventNames: Partial<Record<TaskEvent['action'], string>> = {
  ownerProgress: '已记录个人进度', request: '发起申请', clarify: '已补充说明', complete: '确认完成', sent: '已通知执行方',
  route: '已确认项目', assign: '已登记委派', claim: '已领取任务', step: '进度更新',
  deliver: '已提交交付', finalize: '已验收并生成报告', create: '任务已创建',
}
</script>

<template>
    <div class="row timeline-header">
      <h3>任务动态 <small>共 {{ events.length }} 条</small></h3>
      <span class="space"></span>
      <small class="print-order">{{ orderLabel }}</small>
      <div class="row no-print timeline-filters">
        <button v-if="milestoneCount" type="button" :class="{ chosen: milestonesOnly }" @click="milestonesOnly = !milestonesOnly">
          <DeckIcon :name="milestonesOnly ? 'tasks' : 'flag'" /> {{ milestonesOnly ? '恢复全部' : '只看里程碑' }}
        </button>
        <button type="button" class="plain" :title="newestFirst ? '切换到最早在前' : '切换到最新在前'" @click="newestFirst = !newestFirst">
          {{ orderLabel }} <span aria-hidden="true">⇅</span>
        </button>
      </div>
    </div>
    <small v-if="milestonesOnly && milestoneCount" class="no-print" role="status">仅显示 {{ milestoneCount }} 条里程碑</small>
    <ol class="timeline" :class="{ 'milestones-only': milestonesOnly && milestoneCount > 0 }">
      <li v-for="e in ordered" :key="e.version" :class="{major:e.action==='milestone',latest:e.version===events[events.length-1]?.version}">
        <div class="row event-heading">
          <strong v-if="e.action==='changeExecution'">{{ isPersonal(e) ? '改由你推进' : '改由 Agent 推进' }}</strong>
          <strong v-else>{{ eventNames[e.action] || actions[e.action] }}</strong>
          <small v-if="e.version===events[events.length-1]?.version" class="badge newest">最新</small>
          <small class="event-byline">
            <span>{{ roles[e.actor] }}{{ e.tokenName && !e.tokenName.startsWith('PM_') ? ' · ' + e.tokenName : '' }}</span>
            <time :datetime="e.at">{{ time(e.at) }}</time>
          </small>
        </div>
        <p v-if="e.action==='create'"><b>{{ executionLabel(e) }}</b><template v-if="e.executionReason"> · {{ e.executionReason }}</template></p>
        <p v-if="e.stage"><b>{{ e.stage }}</b></p>
        <p v-if="e.detail && e.action!=='request'"><b v-if="e.action==='changeExecution'">切换理由　</b>{{ e.detail }}</p>
        <details v-if="e.action==='request' && e.approval">
          <summary>{{ e.approval.kind }} · 查看申请原文</summary>
          <p>{{ e.detail }}</p><p>恢复条件　{{ e.approval.resume }}</p>
        </details>
        <p v-if="e.finding">{{ findings[e.finding] }}</p>
        <p v-if="e.effect"><b>实际效果</b>　{{ e.effect }}</p>
        <EvidenceChart v-if="e.chart" :chart="e.chart" />
        <img v-if="e.previewPng && (!e.delivery || e.previewPng !== preview)" :src="'data:image/png;base64,' + e.previewPng" alt="历史制品截图">
        <TaskArtifacts v-if="e.artifact" :artifact="e.artifact" />
        <p v-if="e.next" class="event-next"><b>下一步</b>　{{ e.next }}</p>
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
          <p><b>关键步骤</b>　{{ e.delivery.work }}</p>
          <TaskArtifacts :artifact="e.delivery.artifact" />
          <p><b>验证</b>　{{ e.delivery.verification }}</p>
          <p v-if="e.delivery.limits"><b>遗留问题</b>　{{ e.delivery.limits }}</p>
          <p v-if="e.delivery.value"><b>后续价值</b>　{{ e.delivery.value }}</p>
        </details>
        <p v-if="e.report && e.detail!==e.report.summary">V{{ e.report.version }} · {{ e.report.summary }}</p>
      </li>
    </ol>
</template>

<style scoped>
.timeline-header.row { gap: 6px; margin-top: 20px }
.timeline-header h3 { margin: 0; font-size: 16px }
.timeline-header h3 small { margin-left: 6px; font-weight: 500 }
.timeline-filters.row { gap: 6px }
.timeline-filters button {
  display: inline-flex; align-items: center; gap: 5px; padding: 6px 9px;
  font-size: 13px; color: var(--text-secondary);
}
.timeline-filters svg { width: 15px; height: 15px }
.timeline {
  --indent: 22px;
  list-style: none; padding: 0; margin: 18px 0 0 6px;
}
.timeline li { position: relative; padding: 0 0 22px var(--indent) }
.timeline li:last-child { padding-bottom: 0 }
.timeline li:not(:last-child)::after {
  content: ''; position: absolute; left: 0; top: 15px; bottom: -7px;
  width: 1px; background: var(--border-color);
}
.timeline li::before {
  content: ''; position: absolute; left: -4px; top: 7px; border-radius: 50%; width: 9px; height: 9px;
  background: color-mix(in srgb, var(--muted, var(--text-secondary)) 48%, var(--card-bg));
}
.timeline li.latest::before, .timeline li.major::before {
  background: var(--accent); box-shadow: 0 0 0 4px var(--wash);
}
.timeline li.major::before { border-radius: 2px; transform: rotate(45deg) scale(.9) }
.major strong { color: var(--accent) }
.timeline .event-heading { gap: 3px 8px; break-after: avoid }
.timeline .newest { background: var(--wash); color: var(--accent); padding: 1px 7px }
.event-byline { display: flex; flex: 1 1 auto; align-items: baseline; gap: 8px; min-width: 0 }
.event-byline time { margin-left: auto; white-space: nowrap; font-variant-numeric: tabular-nums }
.timeline p { margin: 5px 0 0; color: var(--text-secondary) }
.timeline .event-next { font-size: 13px }
.timeline details { padding: 7px 0 0; font-size: 13px }
.timeline .event-meta { font-size: 12px; color: var(--muted, var(--text-secondary)) }
@media screen {
  .print-order, .timeline.milestones-only > li:not(.major) { display: none }
  .timeline.milestones-only > .major:not(:has(~ .major)) { padding-bottom: 0 }
  .timeline.milestones-only > .major:not(:has(~ .major))::after { display: none }
}
@media (max-width: 860px) {
  .timeline { --indent: 18px; margin-top: 14px }
  .timeline-filters button { min-height: 40px; padding-inline: 6px }
  .event-byline { flex-basis: 100% }
  .timeline details { padding-top: 10px }
}
@media (max-width: 420px) {
  .timeline-filters svg { display: none }
  .timeline-header h3 small { margin-left: 2px }
}
@media print {
  .timeline li::before { background: currentColor; box-shadow: none; print-color-adjust: exact }
  .timeline li::after { display: none }
  .timeline .newest, .timeline .major strong { color: inherit }
}
</style>

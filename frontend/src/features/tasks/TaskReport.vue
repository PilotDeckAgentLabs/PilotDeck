<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import DeckIcon from '../../components/DeckIcon.vue'
import EvidenceChart from './EvidenceChart.vue'
import TaskArtifacts from './TaskArtifacts.vue'
import type { ExecutionMode, Report } from './model'
import { time } from './presentation'

const props = defineProps<{
  latest: Report; reports: Report[]; preview?: string | null
  executionMode?: ExecutionMode; executionReason?: string
}>()
const emit = defineEmits<{ 'history-change': [historical: boolean] }>()
const revision = ref(0)
const previous = computed(() => props.reports
  .filter(entry => entry.version < props.latest.version)
  .sort((a, b) => b.version - a.version))
const report = computed(() => previous.value.find(entry => entry.version === revision.value) || props.latest)
const historical = computed(() => report.value.version !== props.latest.version)
watch(historical, value => emit('history-change', value), { immediate: true })
function printReport() { window.print() }
</script>

<template>
  <div class="report">
    <div class="row report-toolbar">
      <h3><DeckIcon name="report" /> 交付报告 · V{{ report.version }}</h3>
      <span class="space"></span>
      <select v-if="previous.length" class="no-print" v-model.number="revision" aria-label="报告版本">
        <option :value="0">最新版 · V{{ latest.version }}</option>
        <option v-for="entry in previous" :key="entry.version" :value="entry.version">V{{ entry.version }} · {{ time(entry.at) }}</option>
      </select>
      <button type="button" class="no-print" @click="printReport">打印 / PDF</button>
    </div>
    <div v-if="historical" class="row history-notice" role="status">
      <strong>历史版本 · 只读</strong>
      <span class="space"></span>
      <button type="button" class="no-print" @click="revision = 0">返回最新版 V{{ latest.version }}</button>
    </div>
    <div class="spotlight report-result">
      <small>
        <span><DeckIcon name="check" /> {{ executionMode==='owner' ? '我来推进 · 完成说明' : 'Agent 推进 · 验收结论' }}</span>
        <time :datetime="report.at">{{ time(report.at) }}</time>
      </small>
      <h2>{{ report.summary }}</h2>
      <p v-if="report.checks">{{ report.checks }}</p>
    </div>
    <p v-if="executionReason" class="revision-note"><b>推进理由</b>　{{ executionReason }}</p>
    <p v-if="report.change" class="revision-note"><b>修订说明</b>　{{ report.change }}</p>
    <template v-if="report.work">
      <h3>交付成果</h3>
      <p>{{ report.result }}</p>
      <TaskArtifacts :artifact="report.artifact" />
    </template>
    <p v-else-if="executionMode!=='owner'">本次结项依据为你的补充说明，未附执行方交付记录。</p>
    <EvidenceChart v-if="report.chart" :chart="report.chart" />
    <figure v-if="report.work && preview" class="report-preview">
      <img :src="'data:image/png;base64,' + preview" alt="执行会话提交的制品截图">
      <figcaption>制品快照 · 由执行会话提供</figcaption>
    </figure>
    <section v-if="report.work" class="report-section">
      <h3>执行与验证</h3>
      <p><b>关键步骤</b>　{{ report.work }}</p>
      <p><b>执行方验证</b>　{{ report.verification }}</p>
      <p v-if="report.limits" class="limits"><b>遗留问题</b>　{{ report.limits }}</p>
    </section>
    <section v-if="report.value || report.followup" class="report-section">
      <h3>后续价值</h3>
      <p v-if="report.value">{{ report.value }}</p>
      <p v-if="report.followup"><b>后续建议</b>　{{ report.followup }}</p>
    </section>
  </div>
</template>

<style scoped>
.report-toolbar.row { gap: 8px; margin-bottom: 12px }
.report-toolbar h3 { display: inline-flex; align-items: center; gap: 7px }
.report-toolbar svg { color: var(--accent) }
.report-toolbar select, .report-toolbar button { font-size: 13px; padding-block: 7px }
.history-notice {
  background: var(--priority-high-bg);
  color: var(--priority-high-text);
  padding: 10px 14px;
  border-radius: 10px;
  margin-bottom: 12px;
}
.report .report-result {
  background: linear-gradient(112deg, var(--wash), color-mix(in srgb, var(--wash) 56%, var(--card-bg)));
  color: var(--text-primary);
  padding: clamp(16px, 2vw, 23px);
  border-radius: 12px;
  break-inside: avoid;
}
.report .report-result small {
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px 12px;
  color: var(--text-secondary); font-variant-numeric: tabular-nums;
}
.report-result small span { display: inline-flex; align-items: center; gap: 6px; font-weight: 600; color: var(--accent) }
.report-result time { margin-left: auto }
.report .report-result h2 { white-space: pre-wrap; text-wrap: pretty; margin: 14px 0 6px; line-height: 1.45 }
.report .report-result p { color: var(--text-secondary); margin: 6px 0 0 }
.revision-note { color: var(--muted, var(--text-secondary)); font-size: 13px }
.report-section { border-top: 1px solid var(--border-color); padding-top: 6px; margin-top: 20px }
.report-section p { margin: 8px 0 }
.report-section .limits b { color: var(--priority-high-text) }
.report-preview figcaption { color: var(--muted, var(--text-secondary)); margin-top: 9px; font-size: 12px; text-align: center }
@media (max-width: 520px) {
  .report-toolbar:has(select) h3 { width: 100%; margin-bottom: 0 }
  .report-toolbar:has(select) .space { display: none }
  .report-toolbar select { flex: 1 }
  .report-toolbar :is(button,select) { min-height: 40px }
}
@media print {
  .history-notice, .report .report-result { color: inherit; padding: 0; background: transparent }
  .report .report-result :is(small,span,p), .revision-note { color: inherit }
  .report h3 { break-after: avoid }
}
</style>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import EvidenceChart from './EvidenceChart.vue'
import TaskArtifacts from './TaskArtifacts.vue'
import type { Report } from './model'
import { time } from './presentation'

const props = defineProps<{ latest: Report; reports: Report[]; preview?: string | null }>()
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
      <h3>交付报告 · V{{ report.version }}</h3>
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
    <div class="spotlight">
      <small>验收结论 · <time :datetime="report.at">{{ time(report.at) }}</time></small>
      <h2>{{ report.summary }}</h2>
      <p v-if="report.checks">{{ report.checks }}</p>
    </div>
    <p v-if="report.change" class="revision-note"><b>修订说明</b>　{{ report.change }}</p>
    <template v-if="report.work">
      <h3>交付成果</h3>
      <p>{{ report.result }}</p>
      <TaskArtifacts :artifact="report.artifact" />
    </template>
    <p v-else>本次结项依据为 Owner 的补充说明，未附执行方交付记录。</p>
    <EvidenceChart v-if="report.chart" :chart="report.chart" />
    <figure v-if="report.work && preview">
      <img :src="'data:image/png;base64,' + preview" alt="执行会话提交的制品截图">
      <figcaption>制品快照 · 由执行会话提供</figcaption>
    </figure>
    <section v-if="report.work" class="report-section">
      <h3>执行与验证</h3>
      <p><b>关键步骤</b>　{{ report.work }}</p>
      <p><b>执行方验证</b>　{{ report.verification }}</p>
      <p v-if="report.limits"><b>遗留问题</b>　{{ report.limits }}</p>
    </section>
    <section v-if="report.value || report.followup" class="report-section">
      <h3>后续价值</h3>
      <p v-if="report.value">{{ report.value }}</p>
      <p v-if="report.followup"><b>后续建议</b>　{{ report.followup }}</p>
    </section>
  </div>
</template>

<style scoped>
.report-toolbar { margin-bottom: 10px }
.report-toolbar select, .report-toolbar button { font-size: 13px }
.history-notice {
  background: var(--priority-high-bg);
  color: var(--priority-high-text);
  padding: 10px 14px;
  border-radius: 10px;
  margin-bottom: 12px;
}
.report .spotlight h2 { white-space: pre-wrap; text-wrap: pretty }
.revision-note { color: var(--text-secondary); font-size: 13px }
.report-section { border-top: 1px solid var(--border-color); padding-top: 4px; margin-top: 18px }
.report-section p { margin: 8px 0 }
@media print {
  .history-notice { color: inherit; padding: 0; background: transparent }
  .report h3 { break-after: avoid }
}
</style>

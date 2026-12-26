<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Report } from './model'
import { time } from './presentation'

const props = defineProps<{ latest: Report; reports: Report[]; preview?: string | null }>()
const revision = ref(0)
const report = computed(() => props.reports.find(r => r.version === revision.value) || props.latest)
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
    <div class="report">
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
      <figure v-if="report.chart">
        <figcaption>{{ report.chart.period }} · 单位 {{ report.chart.unit }}</figcaption>
        <div class="meter" v-for="(point,i) in report.chart.points" :key="i">
          <span>{{ point.label }}</span><progress :aria-label="point.label" :value="point.value" :max="maximum(report)"></progress>{{ point.value }}
        </div>
        <small>来源　{{ report.chart.source }}</small>
      </figure>
      <h3>交付成果</h3><p>{{ report.result }}</p>
      <div v-for="(line,i) in report.artifact.split('\n')" :key="i" class="artifact">
        <a v-if="safeLink(line)" :href="safeLink(line)" target="_blank" rel="noopener noreferrer">{{ line }} ↗</a>
        <code v-else>{{ line }}</code>
      </div>
      <figure v-if="preview">
        <img :src="'data:image/png;base64,' + preview" alt="执行会话提交的制品截图">
        <figcaption>制品快照 · 由执行会话提供</figcaption>
      </figure>
      <h3>执行与验证</h3><p><b>关键步骤</b>　{{ report.work }}</p><p><b>执行方验证</b>　{{ report.verification }}</p>
      <p v-if="report.limits">遗留问题　{{ report.limits }}</p>
      <h3 v-if="report.value || report.followup">后续价值</h3>
      <p v-if="report.value">{{ report.value }}</p><p v-if="report.followup"><b>后续建议</b>　{{ report.followup }}</p>
    </div>
</template>

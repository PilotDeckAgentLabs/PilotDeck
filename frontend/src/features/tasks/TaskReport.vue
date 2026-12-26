<script setup lang="ts">
import { computed, ref } from 'vue'
import { useToast } from '../../composables/useToast'
import EvidenceChart from './EvidenceChart.vue'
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
const toast = useToast()
async function copyArtifact(path: string) {
  try { await navigator.clipboard.writeText(path); toast.success('已复制制品位置') }
  catch { toast.error('请选中制品位置手动复制') }
}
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
      <EvidenceChart v-if="report.chart" :chart="report.chart" />
      <template v-if="report.work">
        <h3>交付成果</h3><p>{{ report.result }}</p>
        <div v-for="(line,i) in report.artifact.split('\n')" :key="i" class="artifact">
          <a v-if="safeLink(line)" :href="safeLink(line)" target="_blank" rel="noopener noreferrer">{{ line }} ↗</a>
          <code v-else>{{ line }}</code>
          <button v-if="line" class="no-print" @click="copyArtifact(line)">复制{{ safeLink(line) ? '链接' : '路径' }}</button>
        </div>
        <figure v-if="preview">
          <img :src="'data:image/png;base64,' + preview" alt="执行会话提交的制品截图">
          <figcaption>制品快照 · 由执行会话提供</figcaption>
        </figure>
        <h3>执行与验证</h3><p><b>关键步骤</b>　{{ report.work }}</p><p><b>执行方验证</b>　{{ report.verification }}</p>
        <p v-if="report.limits">遗留问题　{{ report.limits }}</p>
      </template>
      <p v-else>本次结项依据为 Owner 的补充说明，未附执行方交付记录。</p>
      <h3 v-if="report.value || report.followup">后续价值</h3>
      <p v-if="report.value">{{ report.value }}</p><p v-if="report.followup"><b>后续建议</b>　{{ report.followup }}</p>
    </div>
</template>

<template>
  <div v-if="show" class="modal-overlay project-dialog" @click.self="$emit('close')">
    <div role="dialog" aria-labelledby="project-stats-title" class="modal-content">
      <div class="modal-header">
        <h2 id="project-stats-title">统计信息</h2>
        <button class="close-btn" aria-label="关闭统计信息" @click="$emit('close')">&times;</button>
      </div>

      <div class="stats-body">
        <div v-if="loading" class="loading" role="status">
          <div class="spinner"></div>
          <p>加载中...</p>
        </div>

        <div v-else-if="error" class="error-state" role="alert">
          <p class="error-text">{{ error }}</p>
          <button class="btn btn-secondary" @click="loadStats">重试</button>
        </div>

        <div v-else-if="stats" class="stats-grid">
          <div class="stat-card">
            <div class="stat-label">项目总数</div>
            <div class="stat-value">{{ stats.total }}</div>
          </div>

          <div class="stat-section">
            <h3>按状态统计</h3>
            <div class="stat-list">
              <div v-for="(count, status) in stats.byStatus" :key="status" class="stat-item">
                <span class="badge" :class="`status-${status}`">
                  {{ statusLabels[status] || status }}
                </span>
                <span class="stat-count">{{ count }}</span>
              </div>
            </div>
          </div>

          <div class="stat-section">
            <h3>按优先级统计</h3>
            <div class="stat-list">
              <div v-for="(count, priority) in stats.byPriority" :key="priority" class="stat-item">
                <span class="badge" :class="`priority-${priority}`">
                  {{ priorityLabels[priority] || priority }}
                </span>
                <span class="stat-count">{{ count }}</span>
              </div>
            </div>
          </div>

          <div class="stat-section financial">
            <h3>财务汇总</h3>
            <div class="financial-grid">
              <div class="financial-item">
                <span class="label">总成本</span>
                <span class="value cost">¥{{ formatMoney(stats.financial.totalCost) }}</span>
              </div>
              <div class="financial-item">
                <span class="label">总收入</span>
                <span class="value revenue">¥{{ formatMoney(stats.financial.totalRevenue) }}</span>
              </div>
              <div class="financial-item">
                <span class="label">净利润</span>
                <span class="value" :class="stats.financial.netProfit >= 0 ? 'profit' : 'loss'">
                  ¥{{ formatMoney(stats.financial.netProfit) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import type { Stats } from './model'
import * as api from './api'

const props = defineProps<{
  show: boolean
}>()

defineEmits<{
  close: []
}>()

const loading = ref(false)
const stats = ref<Stats | null>(null)
const error = ref<string | null>(null)

import { priorityLabels } from '../../api/priority'
import { statusLabels } from './model'

async function loadStats() {
  loading.value = true
  error.value = null
  try {
    stats.value = await api.getStats()
  } catch (e: unknown) {
    const message = e instanceof Error ? e.message : '加载统计信息失败'
    error.value = message
    console.error('Failed to load stats:', e)
  } finally {
    loading.value = false
  }
}

watch(
  () => props.show,
  (show) => {
    if (show) {
      loadStats()
    }
  },
  { immediate: true }
)

function formatMoney(value: number): string {
  return value.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}
</script>

<style scoped>
.modal-content { --dialog-width: 710px }
.stats-body { padding: 22px; min-height: 220px }
.loading, .error-state { padding: 40px 14px; text-align: center; color: var(--text-secondary) }
.spinner { width: 32px; height: 32px; margin: auto; border: 3px solid var(--wash); border-top-color: var(--accent); border-radius: 50%; animation: spin .8s linear infinite }
@keyframes spin { to { transform: rotate(360deg) } }
.stats-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 20px; font-variant-numeric: tabular-nums }
.stat-card, .financial { grid-column: 1 / -1 }
.stat-card, .stat-item, .financial-item { display: flex; justify-content: space-between; align-items: center; gap: 8px }
.stat-card { color: var(--accent); background: var(--wash); border-radius: 12px; padding: 12px 16px; font-weight: 600 }
.stat-value { font-size: 25px; font-weight: 700 }
.stat-section h3 { font-size: 15px; margin: 0 0 10px }
.stat-list { padding-inline: 12px; border-radius: 12px; border: 1px solid var(--border-color) }
.stat-item { padding-block: 9px }
.stat-item + .stat-item { border-top: 1px solid var(--border-color) }
.stat-count { font-weight: 650 }
.financial-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px }
.financial-item { padding: 14px; color: var(--text-secondary); background: var(--bg-color); border-radius: 12px; flex-direction: column; align-items: flex-start }
.financial-item .value { font-size: 18px; font-weight: 700 }
@media (max-width: 580px) {
  .stats-body { padding: 14px }
  .stats-grid { gap: 14px }
  .financial-grid { grid-template-columns: 1fr }
  .financial-item { flex-direction: row; align-items: center }
}
@media (max-width: 390px) { .stats-grid { grid-template-columns: minmax(0,1fr) } }
</style>

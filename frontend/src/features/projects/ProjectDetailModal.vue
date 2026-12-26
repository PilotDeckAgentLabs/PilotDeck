<template>
  <div class="modal-overlay project-dialog" @click.self="$emit('close')">
    <div role="dialog" aria-labelledby="project-detail-title" class="modal-content detail-modal">
      <div class="modal-header">
        <div class="header-content">
          <h2 id="project-detail-title">{{ project.name }}</h2>
          <div class="project-id-row">
            <span class="project-id-label">ID:</span>
            <code class="project-id">{{ project.id }}</code>
            <button
              @click.stop="copyProjectId"
              class="copy-id-btn"
              :class="{ copied: idCopied }"
              :title="idCopied ? '已复制!' : '复制项目ID'"
            >
              <DeckIcon :name="idCopied ? 'check' : 'copy'" />
            </button>
          </div>
        </div>
        <button @click="$emit('close')" class="btn-close close-btn" aria-label="关闭项目详情">×</button>
      </div>

      <div class="modal-tabs" role="group" aria-label="项目信息">
        <button v-if="auth.isOwner" class="tab-btn" @click="$router.push({ path: '/tasks', query: { project: project.id } })">
          项目任务
        </button>
        <button
          :aria-pressed="activeTab === 'details'"
          :class="['tab-btn', { active: activeTab === 'details' }]"
          @click="activeTab = 'details'"
        >
          项目详情
        </button>
        <button
          :aria-pressed="activeTab === 'timeline'"
          :class="['tab-btn', { active: activeTab === 'timeline' }]"
          @click="activeTab = 'timeline'; loadTimeline()"
        >
          Agent 时间线
        </button>
        <button
          :aria-pressed="activeTab === 'orders'"
          :class="['tab-btn', { active: activeTab === 'orders' }]"
          @click="activeTab = 'orders'"
        >
          财务记录
        </button>
      </div>

      <!-- Details Tab -->
      <div v-if="activeTab === 'details'" class="modal-body">
        <div class="detail-section">
          <label>描述</label>
          <p>{{ project.description || '无描述' }}</p>
        </div>

        <div class="detail-row">
          <div class="detail-section">
            <label>状态</label>
            <span class="badge" :class="`status-${project.status}`">
              {{ statusLabels[project.status] }}
            </span>
          </div>
          <div class="detail-section">
            <label>优先级</label>
            <span class="badge" :class="`priority-${project.priority}`">
              {{ priorityLabels[project.priority] }}
            </span>
          </div>
        </div>

        <div class="detail-row">
          <div class="detail-section">
            <label>分类</label>
            <p>{{ project.category || '-' }}</p>
          </div>
          <div class="detail-section">
            <label>进度 <span class="progress-text">{{ project.progress }}%</span></label>
            <div class="progress-bar-wrapper">
              <div class="progress-bar" :style="{ width: `${project.progress}%` }"></div>
            </div>
          </div>
        </div>

        <div class="detail-section">
          <label>标签</label>
          <div class="tags">
            <span v-for="tag in project.tags" :key="tag" class="tag">{{ tag }}</span>
            <span v-if="!project.tags || project.tags.length === 0" class="text-muted">-</span>
          </div>
        </div>

        <div class="detail-row">
          <div class="detail-section">
            <label>创建时间</label>
            <p>{{ formatDate(project.createdAt) }}</p>
          </div>
          <div class="detail-section">
            <label>更新时间</label>
            <p>{{ formatDate(project.updatedAt) }}</p>
          </div>
        </div>

        <div class="detail-row">
          <div class="detail-section">
            <label>预算 (元)</label>
            <p>{{ formatMoney(projectBudget(project.budget)) }}</p>
          </div>
          <div class="detail-section">
            <label>已花费 (元)</label>
            <p>{{ formatMoney(currentCostTotal) }}</p>
          </div>
        </div>

        <div class="detail-row">
          <div class="detail-section">
            <label>总收入 (元)</label>
            <p>{{ formatMoney(currentRevenueTotal) }}</p>
          </div>
          <div class="detail-section">
            <label>净现金流 (元)</label>
            <p :class="currentRevenueTotal - currentCostTotal >= 0 ? 'profit' : 'loss'">
              {{ formatMoney(currentRevenueTotal - currentCostTotal) }}
            </p>
          </div>
        </div>
      </div>

      <!-- Timeline Tab -->
      <div v-else-if="activeTab === 'timeline'" class="modal-body timeline-body">
        <div v-if="timelineError" class="error-timeline">
          <p>{{ timelineError }}</p>
          <button @click="loadTimeline" class="btn btn-secondary">重试</button>
        </div>

        <AgentTimeline
          v-else
          :runs="runs"
          :events="events"
          :loading="loadingTimeline"
        />
      </div>

      <!-- Orders Tab -->
      <div v-else class="modal-body orders-body">
        <div class="orders-toolbar">
          <div class="orders-summary">
            <div class="summary-item">
              <span class="summary-label">记录数</span>
              <span class="summary-value">{{ orders.length }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">收入合计</span>
              <span class="summary-value revenue">¥{{ formatMoney(orderStats.totalIncome) }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">支出合计</span>
              <span class="summary-value cost">¥{{ formatMoney(orderStats.totalExpense) }}</span>
            </div>
            <div class="summary-item">
              <span class="summary-label">净现金流</span>
              <span class="summary-value" :class="orderStats.net >= 0 ? 'profit' : 'loss'">
                ¥{{ formatMoney(orderStats.net) }}
              </span>
            </div>
          </div>
          <button class="btn btn-primary" @click="showOrderModal = true">新增记录</button>
        </div>

        <div v-if="orders.length === 0" class="orders-empty">
          <DeckIcon name="report" class="empty-icon" />
          <h3>暂无财务记录</h3>
          <p>可记录研发经费、服务器采购、服务收入等条目。</p>
        </div>

        <div v-else class="orders-table-wrap">
          <table class="orders-table">
            <thead>
              <tr>
                <th>事项</th>
                <th>类型</th>
                <th>金额</th>
                <th>记账时间</th>
                <th>备注</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id">
                <td class="order-name"><div class="order-title">{{ order.title }}</div></td>
                <td>
                  <span class="badge" :class="order.kind === 'income' ? 'entry-income' : 'entry-expense'">
                    {{ order.kind === 'income' ? '收入' : '支出' }}
                  </span>
                </td>
                <td :class="order.kind === 'income' ? 'profit' : 'loss'">
                  {{ order.kind === 'income' ? '+' : '-' }}¥{{ formatMoney(order.amount) }}
                </td>
                <td class="order-date">{{ formatDate(order.createdAt) }}</td>
                <td class="order-note" data-label="备注">{{ order.note || '-' }}</td>
                <td class="order-actions">
                  <button class="btn btn-danger btn-xs" :aria-label="'删除记录 · ' + order.title" @click="removeOrder(order.id)">删除</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="modal-footer">
        <button @click="$emit('edit', project)" class="btn btn-primary">编辑</button>
        <button @click="handleDelete" class="btn btn-danger">删除</button>
      </div>
    </div>

    <OrderFormModal
      :show="showOrderModal"
      @close="showOrderModal = false"
      @save="handleSaveOrder"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { getAgentRuns, getAgentEvents } from './api'
import { priorityLabels } from '../../api/priority'
import { statusLabels, type AgentRun, type AgentEvent, type Project, type OrderItem } from './model'
import { normalizeOrders, summarizeOrders, projectBudget, projectActualCost, projectRevenue } from './finances'
import { useAuthStore } from '../../stores/auth'
import { useProjectsStore } from './store'
import { useToast } from '../../composables/useToast'
import AgentTimeline from './timeline/AgentTimeline.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import OrderFormModal from './OrderFormModal.vue'

interface Props {
  project: Project
}

const props = defineProps<Props>()
const emit = defineEmits<{
  close: []
  edit: [project: Project]
  delete: [id: string]
}>()

const runs = ref<AgentRun[]>([])
const events = ref<AgentEvent[]>([])
const auth = useAuthStore()
const projectsStore = useProjectsStore()
const { showToast } = useToast()
const activeTab = ref<'details' | 'timeline' | 'orders'>('details')
const loadingTimeline = ref(false)
const timelineError = ref<string | null>(null)
const idCopied = ref(false)
const showOrderModal = ref(false)
const orders = ref<OrderItem[]>([])

const orderStats = computed(() => summarizeOrders(orders.value))

const currentCostTotal = computed(() => {
  if (orders.value.length > 0) {
    return orderStats.value.totalExpense
  }
  return projectActualCost(props.project)
})

const currentRevenueTotal = computed(() => {
  if (orders.value.length > 0) {
    return orderStats.value.totalIncome
  }
  return projectRevenue(props.project)
})

watch(
  () => props.project,
  (project) => {
    orders.value = normalizeOrders(project.orders)
  },
  { immediate: true, deep: true }
)

async function persistOrders(nextOrders: OrderItem[], successMessage: string) {
  try {
    const { totalIncome, totalExpense } = summarizeOrders(nextOrders)
    const updatedProject = await projectsStore.updateProject(props.project.id, {
      orders: nextOrders,
      revenueTotal: totalIncome,
      costTotal: totalExpense,
    })
    orders.value = updatedProject.orders || []
    showToast(successMessage, 'success')
  } catch (err) {
    console.error('Failed to save orders:', err)
    showToast('保存订单失败，请稍后重试', 'error')
  }
}

async function handleSaveOrder(order: OrderItem) {
  const nextOrders = [order, ...orders.value]
  orders.value = nextOrders
  showOrderModal.value = false
  await persistOrders(nextOrders, '记录已新增')
}

async function removeOrder(orderId: string) {
  const nextOrders = orders.value.filter((order) => order.id !== orderId)
  orders.value = nextOrders
  await persistOrders(nextOrders, '记录已删除')
}

async function loadTimeline() {
  loadingTimeline.value = true
  timelineError.value = null

  try {
    const id = props.project.id
    const [activity, records] = await Promise.all([getAgentRuns(id), getAgentEvents(id)])
    if (props.project.id === id) {
      runs.value = activity
      events.value = records
    }
  } catch (err) {
    console.error('Failed to load timeline:', err)
    timelineError.value = '加载时间线失败'
  } finally {
    loadingTimeline.value = false
  }
}

function formatDate(date?: string | null): string {
  if (!date) {
    return '-'
  }
  const parsed = new Date(date)
  if (Number.isNaN(parsed.getTime())) {
    return '-'
  }
  return parsed.toLocaleString('zh-CN')
}

function formatMoney(value: number): string {
  const safeValue = Number.isFinite(value) ? value : 0
  return safeValue.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function handleDelete() {
  if (confirm(`确定要删除项目"${props.project.name}"吗？`)) {
    emit('delete', props.project.id)
  }
}

async function copyProjectId() {
  try {
    await navigator.clipboard.writeText(props.project.id)
    idCopied.value = true
    setTimeout(() => {
      idCopied.value = false
    }, 2000)
  } catch (err) {
    console.error('Failed to copy project ID:', err)
  }
}
</script>

<style scoped>
.detail-modal { --dialog-width: 820px; display: flex; flex-direction: column }
.header-content { min-width: 0; flex: 1 }
.modal-header h2 { max-height: 16vh; overflow-y: auto }
.project-id-row, .modal-tabs, .orders-toolbar, .tags { display: flex; align-items: center; gap: 8px }
.project-id-row { font-size: 12px; color: var(--text-muted); margin-top: 4px; gap: 5px }
.copy-id-btn { flex: none; border: 0; padding: 5px; background: transparent; border-radius: 7px; color: inherit }
.copy-id-btn svg { width: 15px; height: 15px }
.copy-id-btn:hover, .copy-id-btn.copied { color: var(--accent); background: var(--wash) }
.modal-tabs { border-bottom: 1px solid var(--border-color); flex: none; gap: 0 }
.tab-btn {
  flex: 1;
  padding: 12px 8px;
  border: 0;
  border-bottom: 2px solid transparent;
  background: none;
  color: var(--text-secondary);
  font-size: 14px;
  font-weight: 550;
}
.tab-btn:hover { background: var(--bg-color); color: var(--accent) }
.tab-btn.active { color: var(--accent); border-bottom-color: var(--accent); font-weight: 650 }
.modal-body { padding: 22px; overflow-y: auto; overscroll-behavior: contain; flex: 1 }
.detail-row, .orders-summary { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 16px }
.modal-body > :is(.detail-section,.detail-row) + :is(.detail-section,.detail-row) { margin-top: 20px }
.detail-section label, .summary-label { display: block; color: var(--text-secondary); font-size: 13px; margin-bottom: 6px }
.detail-section p { margin: 0; white-space: pre-wrap }
.tags { flex-wrap: wrap }
.tag { font-size: 13px; background: var(--bg-secondary); padding: 2px 8px; border-radius: 7px }
.text-muted { color: var(--text-muted) }
.progress-text { float: right; color: var(--text-primary); font-weight: 650; font-variant-numeric: tabular-nums }
.progress-bar-wrapper { border-radius: 6px; height: 8px; overflow: hidden; background: var(--bg-secondary); margin-top: 10px }
.progress-bar { height: 100%; background: var(--accent) }
.modal-footer .btn-danger { margin-left: auto }
.timeline-body { padding: 0 }
.error-timeline { text-align: center; padding: 28px; color: var(--text-secondary) }

.orders-toolbar { margin-bottom: 18px; gap: 14px }
.orders-summary { flex: 1; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 10px }
.summary-item { background: var(--bg-color); border-radius: 12px; padding: 12px }
.summary-value { font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums }
.orders-empty { text-align: center; padding: 32px 12px; color: var(--text-secondary); border: 1px dashed var(--border-color); border-radius: 12px }
.orders-empty .empty-icon { width: 30px; height: 30px; color: var(--accent) }
.orders-empty h3 { font-size: 17px; margin: 12px 0 6px; color: var(--text-primary) }
.orders-empty p { margin: 0 }
.orders-table-wrap { border: 1px solid var(--border-color); border-radius: 12px; overflow: auto }
.orders-table { width: 100%; border-collapse: collapse }
.orders-table :is(th,td) { padding: 10px; text-align: left; font-size: 13px; border-bottom: 1px solid var(--border-color) }
.orders-table th { background: var(--bg-color); color: var(--text-secondary); font-weight: 550; white-space: nowrap }
.orders-table tr:last-child td { border-bottom: 0 }
.order-title { font-weight: 650 }
.order-note, .order-date { color: var(--text-secondary) }
.orders-table .btn-xs { padding-inline: 8px; font-size: 13px }
@media (max-width: 760px) {
  .modal-body:not(.timeline-body) { padding: 14px }
  .tab-btn { padding: 10px 4px; font-size: 13px; min-height: 44px }
  .orders-toolbar { flex-direction: column; align-items: stretch }
  .orders-summary { grid-template-columns: repeat(2, minmax(0,1fr)) }
  .orders-table, .orders-table tbody { display: block }
  .orders-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%) }
  .orders-table tr { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; gap: 8px; padding: 12px; align-items: center }
  .orders-table tr + tr { border-top: 1px solid var(--border-color) }
  .orders-table td { padding: 0; border: 0 }
  .order-name { grid-column: 1 / -1 }
  .order-date { grid-area: 2 / 1 }
  .order-note { grid-column: 1 / 3 }
  .order-note::before { content: attr(data-label) ' · ' }
  .order-actions { justify-self: end }
}
</style>

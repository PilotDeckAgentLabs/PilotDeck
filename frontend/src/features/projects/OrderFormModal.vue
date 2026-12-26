<template>
  <div v-if="show" class="modal-overlay project-dialog" @click.self="$emit('close')">
    <div role="dialog" aria-labelledby="order-form-title" class="modal-content">
      <div class="modal-header">
        <h2 id="order-form-title">新增财务记录</h2>
        <button class="close-btn" aria-label="关闭表单" @click="$emit('close')">&times;</button>
      </div>

      <form @submit.prevent="handleSubmit" class="order-form project-form">
        <div class="form-group">
          <label for="orderTitle">记录名称 <span class="required">*</span></label>
          <input id="orderTitle" v-model.trim="form.title" type="text" required placeholder="如：研发经费 / 购买云服务器 / 服务收入" />
        </div>

        <div class="form-row">
          <div class="form-group">
            <label for="orderType">类型 <span class="required">*</span></label>
            <select id="orderType" v-model="form.kind">
              <option value="income">收入</option>
              <option value="expense">支出</option>
            </select>
          </div>
          <div class="form-group">
            <label for="orderAmount">金额（元）<span class="required">*</span></label>
            <input id="orderAmount" v-model.number="form.amount" type="number" min="0" step="0.01" required />
          </div>
        </div>

        <div class="form-group">
          <label for="orderDate">记账日期</label>
          <input id="orderDate" v-model="form.date" type="date" />
        </div>

        <div class="form-group">
          <label for="orderNote">备注</label>
          <textarea id="orderNote" v-model.trim="form.note" rows="3" placeholder="可填写来源、用途、审批编号等"></textarea>
        </div>

        <div class="preview">
          <span class="preview-label">本次影响</span>
          <span class="preview-value" :class="previewAmount >= 0 ? 'profit' : 'loss'">
            {{ previewAmount >= 0 ? '+' : '-' }}¥{{ formatMoney(Math.abs(previewAmount)) }}
          </span>
        </div>

        <div class="modal-actions">
          <button type="button" class="btn btn-secondary" @click="$emit('close')">取消</button>
          <button type="submit" class="btn btn-primary">保存记录</button>
        </div>
      </form>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { OrderItem, OrderKind } from './model'

defineProps<{
  show: boolean
}>()

const emit = defineEmits<{
  close: []
  save: [order: OrderItem]
}>()

const form = ref<{
  title: string
  kind: OrderKind
  amount: number
  date: string
  note: string
}>({
  title: '',
  kind: 'expense',
  amount: 0,
  date: new Date().toISOString().slice(0, 10),
  note: '',
})

const previewAmount = computed(() => {
  const amount = Number(form.value.amount || 0)
  return form.value.kind === 'income' ? amount : -amount
})

function formatMoney(value: number): string {
  return Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

function resetForm() {
  form.value = {
    title: '',
    kind: 'expense',
    amount: 0,
    date: new Date().toISOString().slice(0, 10),
    note: '',
  }
}

function createOrderId(): string {
  return `ord-${Math.random().toString(36).slice(2, 10)}`
}

function handleSubmit() {
  const title = form.value.title.trim()
  const amount = Number(form.value.amount || 0)

  if (!title || amount < 0) {
    return
  }

  const parsedDate = form.value.date ? new Date(`${form.value.date}T00:00:00`) : new Date()
  const createdAt = Number.isNaN(parsedDate.getTime()) ? new Date().toISOString() : parsedDate.toISOString()

  emit('save', {
    id: createOrderId(),
    title,
    kind: form.value.kind,
    amount,
    createdAt,
    note: form.value.note.trim() || undefined,
  })

  resetForm()
}
</script>

<style scoped>
.preview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: var(--text-secondary);
  padding: 12px 14px;
  background: var(--bg-color);
  border-radius: 10px;
}
.preview-value { font-size: 18px; font-weight: 700; font-variant-numeric: tabular-nums }
</style>

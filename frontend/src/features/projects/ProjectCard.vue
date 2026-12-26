<template>
  <div class="project-card" @click="$emit('click', project)" :data-project-id="project.id">
    <div class="card-header">
      <ProjectFolder :name="project.name" />
      <h3 :title="project.name">{{ project.name }}</h3>
      <span v-if="showDragHandle" class="card-drag-handle" title="拖动调整项目顺序" aria-hidden="true">⠿</span>
    </div>
    <div class="badges">
      <span class="badge status-badge" :class="'status-' + project.status">
        {{ statusLabels[project.status] || project.status }}
      </span>
      <span class="badge priority-badge" :class="'priority-' + project.priority">
        {{ project.priority === 'urgent' ? '紧急' : priorityLabels[project.priority] + '优先级' }}
      </span>
      <span v-if="project.category" class="category-tag" :title="project.category">{{ project.category }}</span>
    </div>
    <p class="project-desc" :class="{ 'no-desc': !project.description }">{{ project.description || '暂无项目描述' }}</p>
    <div class="card-progress">
      项目进度
      <progress max="100" :value="project.progress" :aria-label="project.name + ' 项目进度'" />
      <strong>{{ project.progress }}%</strong>
    </div>
    <div class="finance-summary">
      <span>成本 <b>¥{{ formatMoney(project.cost.total) }}</b></span>
      <span>收入 <b class="revenue">¥{{ formatMoney(project.revenue.total) }}</b></span>
      <button type="button" class="project-id-mini" @click.stop="copyId"
        :class="{ copied }" :title="'复制项目 ID · ' + project.id" :aria-label="'复制项目 ID · ' + project.name">
        <DeckIcon :name="copied ? 'check' : 'copy'" />{{ copied ? '已复制' : '#' + project.id.slice(0, 8) }}
      </button>
    </div>
    <div class="card-footer">
      <button type="button" class="view-detail" :aria-label="'查看项目详情 · ' + project.name">
        项目详情 <DeckIcon name="right" />
      </button>
      <RouterLink v-if="auth.isOwner" class="project-tasks-link" draggable="false"
        :to="{ path: '/tasks', query: { project: project.id } }"
        :aria-label="'查看任务 · ' + project.name" @click.stop>查看任务 <DeckIcon name="arrow" /></RouterLink>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import ProjectFolder from '../../components/ProjectFolder.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import { useAuthStore } from '../../stores/auth'
import { priorityLabels } from '../../api/priority'
import { statusLabels } from './model'
import type { Project } from './model'

const props = defineProps<{
  project: Project
  showDragHandle?: boolean
}>()

defineEmits<{
  click: [project: Project]
}>()

const auth = useAuthStore()
const copied = ref(false)

function formatMoney(value: number): string {
  return value.toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

async function copyId(event: Event) {
  event.stopPropagation()
  try {
    await navigator.clipboard.writeText(props.project.id)
    copied.value = true
    setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch (err) {
    console.error('Failed to copy project ID:', err)
  }
}
</script>

<style scoped>
.project-card {
  display: flex;
  flex-direction: column;
  gap: 13px;
  height: 100%;
  min-width: 0;
  padding: 20px 21px 16px;
  color: var(--text-primary);
  font-size: 14px;
  overflow-wrap: anywhere;
  cursor: pointer;
  transition: border-color .16s, box-shadow .16s;
}
.project-card:hover, .project-card:focus-within { border-color: var(--accent); box-shadow: var(--shadow-md) }
.card-header, .badges, .finance-summary, .card-footer, .card-progress, .project-id-mini {
  display: flex;
  align-items: center;
  gap: 10px;
}
.project-folder { font-size: 36px }
.card-header h3, .project-desc {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  margin: 0;
}
.card-header h3 { min-width: 0; flex: 1; font-size: 18px; line-height: 1.45 }
.card-drag-handle { color: var(--text-muted); font-size: 19px; cursor: grab; user-select: none }
.badges { gap: 7px }
.status-badge::before { content: ''; width: 6px; height: 6px; background: currentColor; border-radius: 50% }
.category-tag { font-size: 12px; color: var(--text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis }
.project-desc { margin-bottom: auto; line-height: 1.65; color: var(--text-secondary) }
.no-desc { color: var(--text-muted) }
.card-progress, .finance-summary { font-size: 13px; color: var(--text-secondary); font-variant-numeric: tabular-nums }
.card-progress strong { color: var(--text-primary) }
progress { flex: 1; min-width: 0; appearance: none; height: 7px; background: var(--bg-secondary); border: 0; border-radius: 6px; overflow: hidden }
progress::-webkit-progress-bar { background: transparent }
progress::-webkit-progress-value { background: var(--accent); border-radius: 6px }
progress::-moz-progress-bar { background: var(--accent) }
.finance-summary { gap: 4px 16px; flex-wrap: wrap; margin-block: -4px }
.finance-summary b { font-weight: 600 }
.finance-summary b:not(.revenue) { color: var(--text-primary) }
.project-id-mini {
  margin-left: auto;
  padding: 5px 0;
  border: 0;
  color: var(--text-muted);
  background: transparent;
  font-size: 12px;
  gap: 5px;
}
.project-id-mini svg { width: 14px; height: 14px }
.project-id-mini:hover, .project-id-mini.copied { color: var(--accent) }
.card-footer { justify-content: space-between; border-top: 1px solid var(--border-color); padding-top: 12px }
.view-detail { margin-left: -8px; padding-inline: 8px }
@media (max-width: 680px) {
  .project-card { padding: 16px; gap: 12px }
  .project-id-mini { min-height: 40px }
}
</style>

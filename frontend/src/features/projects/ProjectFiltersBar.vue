<template>
  <div class="filters" role="group" aria-label="项目筛选与排序">
    <div class="filter-group">
      <label for="status-filter">状态</label>
      <select
        id="status-filter"
        :value="filters.status"
        @change="onFilterChange('status', ($event.target as HTMLSelectElement).value)"
      >
        <option value="">全部状态</option>
        <option value="planning">计划中</option>
        <option value="in-progress">进行中</option>
        <option value="paused">暂停</option>
        <option value="completed">已完成</option>
        <option value="cancelled">已取消</option>
      </select>
    </div>

    <div class="filter-group">
      <label for="priority-filter">优先级</label>
      <select
        id="priority-filter"
        :value="filters.priority"
        @change="onFilterChange('priority', ($event.target as HTMLSelectElement).value)"
      >
        <option value="">全部优先级</option>
        <option value="low">低优先级</option>
        <option value="medium">中优先级</option>
        <option value="high">高优先级</option>
        <option value="urgent">紧急</option>
      </select>
    </div>

    <div class="filter-group">
      <label for="sort-mode">排序</label>
      <select
        id="sort-mode"
        :value="sortMode"
        @change="onSortModeChange(($event.target as HTMLSelectElement).value as SortMode)"
      >
        <option value="manual">手动拖拽</option>
        <option value="priority">按优先级</option>
      </select>
    </div>

    <div class="view-toggle" role="group" aria-label="项目视图">
      <button
        class="btn-view"
        :class="{ active: viewMode === 'card' }"
        :aria-pressed="viewMode === 'card'"
        @click="onViewModeChange('card')"
        title="卡片视图" aria-label="卡片视图"
      >
        <svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="3" y="3" width="7" height="7"></rect>
          <rect x="14" y="3" width="7" height="7"></rect>
          <rect x="14" y="14" width="7" height="7"></rect>
          <rect x="3" y="14" width="7" height="7"></rect>
        </svg>
        <span>卡片</span>
      </button>
      <button
        class="btn-view"
        :class="{ active: viewMode === 'list' }"
        :aria-pressed="viewMode === 'list'"
        @click="onViewModeChange('list')"
        title="列表视图" aria-label="列表视图"
      >
        <svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <line x1="8" y1="6" x2="21" y2="6"></line>
          <line x1="8" y1="12" x2="21" y2="12"></line>
          <line x1="8" y1="18" x2="21" y2="18"></line>
          <line x1="3" y1="6" x2="3.01" y2="6"></line>
          <line x1="3" y1="12" x2="3.01" y2="12"></line>
          <line x1="3" y1="18" x2="3.01" y2="18"></line>
        </svg>
        <span>列表</span>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { useProjectsStore } from './store'
import type { ViewMode, SortMode, ProjectFilters } from './model'

const projectsStore = useProjectsStore()
const { filters, viewMode, sortMode } = storeToRefs(projectsStore)

function onFilterChange(key: keyof ProjectFilters, value: string) {
  projectsStore.setFilters({ [key]: value })
}

function onSortModeChange(mode: SortMode) {
  projectsStore.setSortMode(mode)
}

function onViewModeChange(mode: ViewMode) {
  projectsStore.setViewMode(mode)
}
</script>

<style scoped>
.filters, .filter-group, .view-toggle, .btn-view { display: flex; align-items: center }
.filters { gap: 20px; padding: 13px 16px; margin-bottom: 20px; font-size: 14px; color: var(--text-secondary) }
.filter-group { gap: 8px; min-width: 0 }
.filter-group label { white-space: nowrap }
.filter-group select {
  min-width: 0;
  min-height: 38px;
  padding: 6px 10px;
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  color: var(--text-primary);
  border-radius: 9px;
  font: inherit;
  cursor: pointer;
}
.filter-group select:hover { border-color: var(--accent) }
.view-toggle { margin-left: auto; background: var(--bg-color); border-radius: 10px; padding: 3px; gap: 2px }
.btn-view {
  min-height: 34px;
  padding: 4px 12px;
  border: 0;
  border-radius: 8px;
  justify-content: center;
  gap: 6px;
  color: inherit;
  background: transparent;
  font: inherit;
  white-space: nowrap;
}
.btn-view:hover { color: var(--accent) }
.btn-view.active { background: var(--card-bg); color: var(--accent); font-weight: 650; box-shadow: var(--shadow-sm) }
.icon { width: 16px; height: 16px }
@media (max-width: 900px) {
  .filters { gap: 12px }
  .filter-group { flex: 1 }
  .filter-group label { position: absolute; width: 1px; height: 1px; clip-path: inset(50%) }
  .filter-group select { width: 100% }
}
@media (max-width: 680px) {
  .filters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; padding: 12px; margin-bottom: 14px }
  .view-toggle { margin-left: 0 }
  .filter-group select { min-height: 44px; padding: 4px; font-size: 16px }
  .btn-view { flex: 1; padding: 0 4px; min-height: 40px; gap: 4px; font-size: 13px }
}
@media (max-width: 390px) { .btn-view .icon { display: none } }
</style>

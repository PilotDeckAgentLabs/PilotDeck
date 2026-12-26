<template>
  <div class="projects-page">
    <!-- Header with actions -->
    <ProjectHeader
      @add-project="openAddModal"
      @show-stats="showStatsModal = true"
      @show-ops="showOpsModal = true"
    />

    <main class="container">
      <div class="projects-title">
        <h1>项目管理</h1>
        <span v-if="!loading && !error" role="status">
          <template v-if="filteredProjects.length !== projects.length">筛选出 {{ filteredProjects.length }} 个 · </template>
          共 {{ projects.length }} 个项目
        </span>
      </div>
      <ProjectFiltersBar v-if="projects.length" />

      <!-- Loading state -->
      <div v-if="loading" class="loading" role="status">
        <div class="spinner"></div>
        <p>正在加载项目…</p>
      </div>

      <!-- Error state -->
      <div v-else-if="error" class="error-state" role="alert">
        <DeckIcon class="error-icon" name="plug" />
        <h3>连接失败</h3>
        <p>{{ error }}</p>
        <button @click="loadProjects" class="btn btn-secondary">重试连接</button>
      </div>

      <!-- Empty state -->
      <div v-else-if="filteredProjects.length === 0" class="empty-state">
        <DeckIcon class="empty-icon" name="folder" />
        <h3>{{ projects.length === 0 ? '暂无项目' : '未找到匹配项目' }}</h3>
        <p v-if="projects.length === 0">创建项目后，可在这里查看项目详情、进度和记录。</p>
        <button v-if="projects.length === 0" @click="openAddModal" class="btn btn-primary">
          创建新项目
        </button>
        <button v-else class="btn btn-secondary" @click="projectsStore.setFilters({ status: '', priority: '', category: '', search: '' })">
          清除筛选
        </button>
      </div>

      <!-- Card view -->
      <div v-else-if="viewMode === 'card'" class="projects-grid">
        <div
          v-for="project in filteredProjects"
          :key="project.id"
          class="draggable-card-wrapper"
          :class="{
            'drag-enabled': sortMode === 'manual',
            'dragging': draggingProjectId === project.id,
            'drag-over': dragOverProjectId === project.id && draggingProjectId !== project.id,
          }"
          :draggable="sortMode === 'manual'"
          @dragstart="onDragStart(project.id)"
          @dragover.prevent="onDragOver(project.id)"
          @drop.prevent="onDrop(project.id)"
          @dragend="onDragEnd"
        >
          <ProjectCard
            :project="project"
            :show-drag-handle="sortMode === 'manual'"
            @click="openDetailModal(project)"
          />
        </div>
      </div>

      <!-- List view (table) -->
      <div v-else class="projects-table-wrapper">
        <table class="projects-table" aria-label="项目列表">
          <thead>
            <tr>
              <th v-if="sortMode === 'manual'" class="drag-column" aria-label="拖动排序"></th>
              <th>项目名称</th>
              <th>项目 ID</th>
              <th>状态</th>
              <th>优先级</th>
              <th>分类</th>
              <th>进度</th>
              <th>标签</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="project in filteredProjects"
              :key="project.id"
              :draggable="sortMode === 'manual'"
              :class="{
                'drag-enabled': sortMode === 'manual',
                'dragging': draggingProjectId === project.id,
                'drag-over': dragOverProjectId === project.id && draggingProjectId !== project.id,
              }"
              @dragstart="onDragStart(project.id)"
              @dragover.prevent="onDragOver(project.id)"
              @drop.prevent="onDrop(project.id)"
              @dragend="onDragEnd"
              @click="openDetailModal(project)"
              class="clickable-row"
            >
              <td v-if="sortMode === 'manual'" class="drag-handle-cell" @click.stop>
                <span title="拖动调整项目顺序" class="drag-handle-icon">⠿</span>
              </td>
              <td class="project-name-cell">
                <input
                  class="inline-input project-name-input"
                  :value="getDraft(project).name"
                  @click.stop
                  @input="setDraftValue(project.id, 'name', ($event.target as HTMLInputElement).value)"
                  @blur="saveInlineField(project, 'name')"
                  @keydown.enter.prevent="saveInlineField(project, 'name')"
                  :aria-label="'项目名称 · ' + project.name"
                />
                <div class="row-links">
                  <button type="button" class="view-detail" :aria-label="'查看项目详情 · ' + project.name">
                    详情 <DeckIcon name="right" />
                  </button>
                  <RouterLink v-if="auth.isOwner" class="project-tasks-link" draggable="false"
                    :to="{ path: '/tasks', query: { project: project.id } }"
                    :aria-label="'查看任务 · ' + project.name" @click.stop>查看任务 <DeckIcon name="arrow" /></RouterLink>
                </div>
              </td>
              <td class="project-id-cell">
                <code class="table-project-id" :title="project.id">#{{ project.id.slice(0, 8) }}</code>
                <button
                  @click.stop="copyProjectId(project.id)"
                  class="copy-table-btn"
                  :class="{ copied: copiedId === project.id }"
                  :title="copiedId === project.id ? '已复制!' : '复制完整ID'"
                >
                  <DeckIcon :name="copiedId === project.id ? 'check' : 'copy'" />
                </button>
              </td>
              <td data-label="状态" @click.stop>
                <select
                  class="inline-select"
                  :class="'status-' + getDraft(project).status"
                  :aria-label="'状态 · ' + project.name"
                  :value="getDraft(project).status"
                  @change="updateSelectField(project, 'status', ($event.target as HTMLSelectElement).value)"
                >
                  <option value="planning">计划中</option>
                  <option value="in-progress">进行中</option>
                  <option value="paused">暂停</option>
                  <option value="completed">已完成</option>
                  <option value="cancelled">已取消</option>
                </select>
              </td>
              <td data-label="优先级" @click.stop>
                <select
                  class="inline-select"
                  :class="'priority-' + getDraft(project).priority"
                  :aria-label="'优先级 · ' + project.name"
                  :value="getDraft(project).priority"
                  @change="updateSelectField(project, 'priority', ($event.target as HTMLSelectElement).value)"
                >
                  <option value="low">低</option>
                  <option value="medium">中</option>
                  <option value="high">高</option>
                  <option value="urgent">紧急</option>
                </select>
              </td>
              <td data-label="分类" @click.stop>
                <input
                  class="inline-input"
                  :aria-label="'分类 · ' + project.name"
                  placeholder="未分类"
                  :value="getDraft(project).category"
                  @input="setDraftValue(project.id, 'category', ($event.target as HTMLInputElement).value)"
                  @blur="saveInlineField(project, 'category')"
                  @keydown.enter.prevent="saveInlineField(project, 'category')"
                />
              </td>
              <td class="progress-cell" data-label="进度" @click.stop>
                <div class="progress-cell-inner">
                  <div class="progress-bar-wrapper">
                    <div class="progress-bar" :style="{ width: `${getDraft(project).progress}%` }"></div>
                  </div>
                  <input
                    class="inline-progress-input"
                    :aria-label="'进度百分比 · ' + project.name"
                    type="number"
                    min="0"
                    max="100"
                    :value="getDraft(project).progress"
                    @input="setDraftValue(project.id, 'progress', ($event.target as HTMLInputElement).valueAsNumber)"
                    @blur="saveInlineField(project, 'progress')"
                    @keydown.enter.prevent="saveInlineField(project, 'progress')"
                  />
                  <span>%</span>
                </div>
              </td>
              <td class="tags-cell" data-label="标签" @click.stop>
                <input
                  class="inline-input tags-input"
                  :aria-label="'标签 · ' + project.name"
                  :value="getDraft(project).tagsText"
                  placeholder="逗号分隔标签"
                  @input="setDraftValue(project.id, 'tagsText', ($event.target as HTMLInputElement).value)"
                  @blur="saveInlineField(project, 'tagsText')"
                  @keydown.enter.prevent="saveInlineField(project, 'tagsText')"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </main>

    <!-- Modals -->
    <ProjectFormModal
      v-if="showFormModal"
      :show="showFormModal"
      :project="editingProject"
      @close="closeFormModal"
      @save="handleSaveProject"
    />

    <StatsModal
      v-if="showStatsModal"
      :show="showStatsModal"
      @close="showStatsModal = false"
    />

    <ProjectDetailModal
      v-if="showDetailModal && selectedProject"
      :project="selectedProject"
      @close="closeDetailModal"
      @edit="openEditModal"
      @delete="handleDeleteProject"
    />

    <OpsModal
      v-if="showOpsModal && !auth.isCloud"
      @close="showOpsModal = false"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'
import { useProjectsStore } from './store'
import { useAuthStore } from '../../stores/auth'
import { useToast } from '../../composables/useToast'
import { storeToRefs } from 'pinia'
import type { Project, ProjectFormData, ProjectStatus, ProjectPriority } from './model'
import './projects.css'
import ProjectHeader from './ProjectHeader.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import ProjectFiltersBar from './ProjectFiltersBar.vue'
import ProjectCard from './ProjectCard.vue'
import ProjectFormModal from './ProjectFormModal.vue'
import StatsModal from './StatsModal.vue'
import ProjectDetailModal from './ProjectDetailModal.vue'
import OpsModal from '../../components/OpsModal.vue'

const auth = useAuthStore()
const projectsStore = useProjectsStore()
const { projects, filteredProjects, loading, error, viewMode, sortMode } = storeToRefs(projectsStore)
const { showToast } = useToast()

// Modal states
const showFormModal = ref(false)
const showStatsModal = ref(false)
const showOpsModal = ref(false)
const showDetailModal = ref(false)
const selectedProject = ref<Project | null>(null)
const editingProject = ref<Project | null>(null)
const copiedId = ref<string | null>(null)
const draggingProjectId = ref<string | null>(null)
const dragOverProjectId = ref<string | null>(null)

interface InlineDraft {
  name: string
  status: ProjectStatus
  priority: ProjectPriority
  category: string
  progress: number
  tagsText: string
}

const inlineDrafts = reactive<Record<string, InlineDraft>>({})

// Load projects
async function loadProjects() {
  try {
    await projectsStore.fetchProjects()
  } catch (err) {
    console.error('Failed to load projects:', err)
    showToast('加载项目失败', 'error')
  }
}

// Modal handlers
function openAddModal() {
  editingProject.value = null
  showFormModal.value = true
}

function openEditModal(project: Project) {
  editingProject.value = project
  showDetailModal.value = false
  showFormModal.value = true
}

function openDetailModal(project: Project) {
  selectedProject.value = project
  showDetailModal.value = true
}

function closeFormModal() {
  showFormModal.value = false
  editingProject.value = null
}

function closeDetailModal() {
  showDetailModal.value = false
  selectedProject.value = null
}

// Copy project ID
async function copyProjectId(id: string) {
  try {
    await navigator.clipboard.writeText(id)
    copiedId.value = id
    setTimeout(() => {
      copiedId.value = null
    }, 2000)
  } catch (err) {
    console.error('Failed to copy project ID:', err)
  }
}

function getDraft(project: Project): InlineDraft {
  if (!inlineDrafts[project.id]) {
    inlineDrafts[project.id] = {
      name: project.name,
      status: project.status,
      priority: project.priority,
      category: project.category || '',
      progress: project.progress,
      tagsText: project.tags?.join(', ') || '',
    }
  }
  return inlineDrafts[project.id]
}

function setDraftValue(
  projectId: string,
  field: keyof InlineDraft,
  value: string | number
) {
  const draft = inlineDrafts[projectId]
  if (!draft) return
  if (field === 'progress') {
    const normalized = Number.isFinite(value as number) ? Number(value) : 0
    draft.progress = Math.min(100, Math.max(0, normalized))
    return
  }
  draft[field] = String(value) as never
}

async function saveInlineField(project: Project, field: keyof InlineDraft) {
  const draft = getDraft(project)
  const payload: Partial<ProjectFormData> = {}

  if (field === 'name') {
    const next = draft.name.trim()
    if (!next || next === project.name) return
    payload.name = next
  }

  if (field === 'category') {
    const next = draft.category.trim()
    if ((project.category || '') === next) return
    payload.category = next
  }

  if (field === 'progress') {
    const next = Math.min(100, Math.max(0, Math.round(draft.progress)))
    if (next === project.progress) return
    payload.progress = next
    draft.progress = next
  }

  if (field === 'tagsText') {
    const nextTags = draft.tagsText
      .split(',')
      .map((tag) => tag.trim())
      .filter(Boolean)
    const current = project.tags || []
    if (JSON.stringify(nextTags) === JSON.stringify(current)) return
    payload.tags = nextTags
    draft.tagsText = nextTags.join(', ')
  }

  if (Object.keys(payload).length === 0) return

  try {
    const updated = await projectsStore.updateProject(project.id, payload)
    inlineDrafts[project.id] = {
      name: updated.name,
      status: updated.status,
      priority: updated.priority,
      category: updated.category || '',
      progress: updated.progress,
      tagsText: updated.tags?.join(', ') || '',
    }
  } catch (err) {
    console.error('Failed to save inline field:', err)
    showToast('保存失败，请重试', 'error')
  }
}

async function updateSelectField(
  project: Project,
  field: 'status' | 'priority',
  value: string
) {
  const draft = getDraft(project)
  if (field === 'status') {
    const status = value as ProjectStatus
    if (status === project.status) return
    draft.status = status
    try {
      await projectsStore.updateProject(project.id, { status })
    } catch (err) {
      draft.status = project.status
      console.error('Failed to update status:', err)
      showToast('更新状态失败', 'error')
    }
    return
  }

  const priority = value as ProjectPriority
  if (priority === project.priority) return
  draft.priority = priority
  try {
    await projectsStore.updateProject(project.id, { priority })
  } catch (err) {
    draft.priority = project.priority
    console.error('Failed to update priority:', err)
    showToast('更新优先级失败', 'error')
  }
}

function reorderVisibleProjects(sourceId: string, targetId: string): string[] {
  const visibleIds = filteredProjects.value.map((project) => project.id)
  const sourceIndex = visibleIds.indexOf(sourceId)
  const targetIndex = visibleIds.indexOf(targetId)
  if (sourceIndex < 0 || targetIndex < 0 || sourceIndex === targetIndex) {
    return []
  }

  const moved = [...visibleIds]
  const [item] = moved.splice(sourceIndex, 1)
  moved.splice(targetIndex, 0, item)

  const visibleSet = new Set(visibleIds)
  const queue = [...moved]
  return projects.value.map((project) => {
    if (!visibleSet.has(project.id)) return project.id
    return queue.shift() || project.id
  })
}

function onDragStart(projectId: string) {
  if (sortMode.value !== 'manual') return
  draggingProjectId.value = projectId
}

function onDragOver(projectId: string) {
  if (!draggingProjectId.value || sortMode.value !== 'manual') return
  dragOverProjectId.value = projectId
}

async function onDrop(projectId: string) {
  if (!draggingProjectId.value || sortMode.value !== 'manual') return
  const sourceId = draggingProjectId.value
  const reordered = reorderVisibleProjects(sourceId, projectId)
  if (reordered.length > 0) {
    try {
      await projectsStore.reorderProjects(reordered)
      showToast('项目顺序已更新', 'success')
    } catch (err) {
      console.error('Failed to reorder projects:', err)
      showToast('拖动排序失败', 'error')
    }
  }
  onDragEnd()
}

function onDragEnd() {
  draggingProjectId.value = null
  dragOverProjectId.value = null
}

// CRUD handlers
async function handleSaveProject(data: ProjectFormData) {
  try {
    if (editingProject.value) {
      await projectsStore.updateProject(editingProject.value.id, data)
      showToast('项目已更新', 'success')
    } else {
      await projectsStore.createProject(data)
      showToast('项目已创建', 'success')
    }
    closeFormModal()
  } catch (err) {
    console.error('Failed to save project:', err)
    showToast(editingProject.value ? '更新项目失败' : '创建项目失败', 'error')
  }
}

async function handleDeleteProject(id: string) {
  try {
    await projectsStore.deleteProject(id)
    showToast('项目已删除', 'success')
    closeDetailModal()
  } catch (err) {
    console.error('Failed to delete project:', err)
    showToast('删除项目失败', 'error')
  }
}

onMounted(() => {
  loadProjects()
})
</script>

<style scoped>
.projects-page { min-height: 100vh; color: var(--text-primary); background: var(--bg-gradient) }
.container { max-width: 1440px; margin: auto; padding: 26px 4vw 52px }
.projects-title { display: flex; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; font-size: 14px; color: var(--text-secondary) }
.projects-title h1 { margin: 0; font-size: 28px; letter-spacing: -.025em; line-height: 1.35; color: var(--text-primary) }
.loading, .error-state, .empty-state { text-align: center; padding: 64px 20px; color: var(--text-secondary); overflow-wrap: anywhere }
.spinner { width: 32px; height: 32px; border: 3px solid var(--wash); border-top-color: var(--accent); border-radius: 50%; animation: spin .8s linear infinite; margin: 0 auto }
@keyframes spin { to { transform: rotate(360deg) } }
.empty-icon, .error-icon { width: 38px; height: 38px; color: var(--accent) }
.empty-state h3, .error-state h3 { margin: 12px 0; color: var(--text-primary); font-size: 18px }
.projects-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(336px, 100%), 1fr)); gap: 18px }
.draggable-card-wrapper { min-width: 0 }
.dragging { opacity: .45 }
.draggable-card-wrapper.drag-over { outline: 2px solid var(--accent); outline-offset: 3px; border-radius: 16px }

.projects-table-wrapper { overflow: auto }
.projects-table { width: 100%; border-collapse: collapse; font-size: 14px }
.projects-table th, .projects-table td { padding: 12px; text-align: left; border-bottom: 1px solid var(--border-color) }
.projects-table th { background: var(--bg-color); color: var(--text-secondary); font-size: 13px; white-space: nowrap }
.projects-table tbody tr { cursor: pointer }
.projects-table tbody tr:last-child td { border-bottom: none }
.projects-table tr.drag-over td { box-shadow: inset 0 2px var(--accent) }
.projects-table tbody tr:hover, .projects-table tbody tr:focus-within { background: var(--bg-color) }
.projects-table :is(.drag-column, .drag-handle-cell) { width: 28px; padding-right: 0; text-align: center }
.drag-handle-icon { color: var(--text-muted); font-size: 18px; user-select: none; cursor: grab }
.project-name-cell { min-width: 198px }
.project-id-cell { color: var(--text-muted); font-size: 12px; white-space: nowrap }
.copy-table-btn { color: inherit; border: 0; padding: 6px; background: none; border-radius: 7px }
.copy-table-btn svg { width: 15px; height: 15px }
.copy-table-btn:hover, .copy-table-btn.copied { color: var(--accent); background: var(--wash) }
.row-links { display: flex; gap: 6px; margin-top: 4px }
.row-links :is(.view-detail,.project-tasks-link) { min-height: 30px; padding: 4px 8px; gap: 2px; font-size: 13px }
.projects-table :is(input,select) {
  width: 100%;
  min-width: 0;
  min-height: 36px;
  padding: 6px 8px;
  font: inherit;
  border: 1px solid transparent;
  border-radius: 8px;
}
.projects-table input { color: var(--text-primary); background: transparent }
.projects-table :is(input,select):hover { border-color: var(--border-color) }
.projects-table input:focus { background: var(--card-bg) }
.projects-table .project-name-input { font-weight: 650 }
.projects-table .inline-select { cursor: pointer; min-width: 86px; font-size: 13px; font-weight: 600 }
.inline-select option { background: var(--card-bg); color: var(--text-primary) }
.progress-cell { min-width: 142px }
.progress-cell-inner { display: flex; align-items: center; gap: 3px; color: var(--text-secondary) }
.progress-bar-wrapper { flex: 1; height: 6px; border-radius: 5px; overflow: hidden; background: var(--bg-secondary) }
.progress-bar { height: 100%; background: var(--accent) }
.projects-table .inline-progress-input { width: 62px; padding: 4px; text-align: right; font-variant-numeric: tabular-nums }

@media (max-width: 940px) {
  .projects-table-wrapper { background: none; border: 0; box-shadow: none; overflow: visible }
  .projects-table, .projects-table tbody { display: block }
  .projects-table thead { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden }
  .projects-table tbody tr {
    display: grid;
    grid-template-columns: repeat(2, minmax(0,1fr));
    gap: 12px;
    padding: 16px;
    background: var(--card-bg);
    border: 1px solid var(--card-border);
    box-shadow: var(--shadow-sm);
    border-radius: 15px;
    margin-bottom: 14px;
  }
  .projects-table tbody tr:hover, .projects-table tbody tr:focus-within { background: var(--card-bg); border-color: var(--accent) }
  .projects-table tr.drag-over { outline: 2px solid var(--accent) }
  .projects-table tr.drag-over td { box-shadow: none }
  .projects-table td { min-width: 0; padding: 0; border: 0 }
  .project-name-cell, .tags-cell { grid-column: 1 / -1 }
  .projects-table .drag-handle-cell { grid-area: 1 / 2; justify-self: end; align-self: center }
  .project-id-cell { grid-area: 1 / 1; align-self: center }
  .projects-table td[data-label]::before { content: attr(data-label); display: block; color: var(--text-secondary); font-size: 13px; margin-bottom: 4px }
  .projects-table input { border-color: var(--border-color) }
  .projects-table :is(input,select), .projects-table .inline-select { font-size: 16px; min-height: 44px }
  .row-links { margin-top: 8px; justify-content: space-between }
  .row-links :is(.view-detail,.project-tasks-link), .copy-table-btn { min-height: 40px }
}

@media (max-width: 860px) {
  .container { padding: 18px 16px 36px }
  .projects-title { margin-bottom: 15px }
  .projects-title h1 { font-size: 23px }
  .projects-grid { gap: 14px }
}
</style>

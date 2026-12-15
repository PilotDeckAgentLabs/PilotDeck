// Projects Store - Pinia store for project state management
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type {
  Project,
  ProjectFilters,
  ProjectFormData,
  ViewMode,
  SortMode,
} from './model'
import { priorityOrder } from '../../api/priority'
import * as api from './api'

export const useProjectsStore = defineStore('projects', () => {
  // ===== State =====
  const projects = ref<Project[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  // Filters
  const filters = ref<ProjectFilters>({
    status: '',
    priority: '',
    category: '',
    search: '',
  })

  // View & Sort modes (persisted to localStorage)
  const viewMode = ref<ViewMode>(
    (localStorage.getItem('viewMode') as ViewMode) || 'card'
  )
  const sortMode = ref<SortMode>(
    (localStorage.getItem('sortMode') as SortMode) || 'manual'
  )

  // ===== Getters =====
  const filteredProjects = computed(() => {
    let result = [...projects.value]

    // Apply filters
    if (filters.value.status) {
      result = result.filter((p) => p.status === filters.value.status)
    }
    if (filters.value.priority) {
      result = result.filter((p) => p.priority === filters.value.priority)
    }
    if (filters.value.category) {
      result = result.filter((p) =>
        p.tags?.includes(filters.value.category || '')
      )
    }
    if (filters.value.search) {
      const search = filters.value.search.toLowerCase()
      result = result.filter(
        (p) =>
          p.name.toLowerCase().includes(search) ||
          p.description?.toLowerCase().includes(search) ||
          p.notes?.toLowerCase().includes(search)
      )
    }

    // Apply sorting
    if (sortMode.value === 'priority') {
      result.sort((a, b) => priorityOrder.indexOf(a.priority) - priorityOrder.indexOf(b.priority))
    }
    // Manual sort keeps the order from API (which reflects user's manual ordering)

    return result
  })

  // ===== Actions =====
  async function fetchProjects() {
    loading.value = true
    error.value = null

    try {
      projects.value = await api.getProjects()
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载项目失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  // Mutation errors are shown by the calling form. Keep the current list visible.
  async function createProject(data: ProjectFormData) {
    const project = await api.createProject(data)
    await fetchProjects()
    return project
  }

  async function updateProject(id: string, data: Partial<ProjectFormData>) {
    const project = await api.updateProject(id, data)
    const index = projects.value.findIndex(p => p.id === id)
    if (index !== -1) projects.value[index] = project
    return project
  }

  async function deleteProject(id: string) {
    await api.deleteProject(id)
    projects.value = projects.value.filter(p => p.id !== id)
  }

  async function reorderProjects(projectIds: string[]) {
    const previous = projects.value
    const byId = new Map(previous.map(p => [p.id, p]))
    projects.value = projectIds.map(id => byId.get(id)).filter((p): p is Project => !!p)
    try {
      await api.reorderProjects(projectIds)
    } catch (err) {
      projects.value = previous
      throw err
    }
  }

  function setFilters(newFilters: Partial<ProjectFilters>) {
    filters.value = {
      ...filters.value,
      ...newFilters,
    }
  }

  function setSortMode(mode: SortMode) {
    sortMode.value = mode
    localStorage.setItem('sortMode', mode)
  }

  function setViewMode(mode: ViewMode) {
    viewMode.value = mode
    localStorage.setItem('viewMode', mode)
  }

  // ===== Return =====
  return {
    // State
    projects,
    loading,
    error,
    filters,
    viewMode,
    sortMode,

    // Getters
    filteredProjects,

    // Actions
    fetchProjects,
    createProject,
    updateProject,
    deleteProject,
    reorderProjects,
    setFilters,
    setSortMode,
    setViewMode,
  }
})

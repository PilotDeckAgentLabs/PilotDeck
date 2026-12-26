<script setup lang="ts">
import { computed } from 'vue'
import DeckIcon from '../../components/DeckIcon.vue'
import type { ProjectOption, TaskSummary } from './model'
import { needsOwner, taskStatus } from './presentation'

const props = defineProps<{ projects: ProjectOption[]; tasks: TaskSummary[] }>()
const search = defineModel<string>('search', { required: true })

function summarize(project: ProjectOption, tasks: TaskSummary[]) {
  const waiting = tasks.filter(needsOwner)
  const running = tasks.filter(task => task.state === 'running')
  const open = tasks.filter(task => task.state !== 'done')
  const focus = waiting[0] || running[0] || open[0]
  return {
    ...project, total: tasks.length, done: tasks.length - open.length,
    decisions: waiting.length, running: running.length, focus,
  }
}

const groups = computed(() => {
  const byProject = new Map(props.projects.map(project => [project.id, [] as TaskSummary[]]))
  const unassigned: TaskSummary[] = []
  for (const task of props.tasks) {
    const group = task.projectId && byProject.get(task.projectId)
    if (group) group.push(task)
    else if (!task.projectId) unassigned.push(task)
  }
  const cards = props.projects.map(project => summarize(project, byProject.get(project.id)!))
  return {
    cards,
    decisions: props.tasks.filter(needsOwner).length,
    unrouted: unassigned.filter(task => task.state === 'unrouted').length,
    completed: unassigned.filter(task => task.state === 'done').length,
  }
})
const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  return groups.value.cards.filter(project => project.name.toLowerCase().includes(query))
})
</script>

<template>
  <section class="project-shelf" aria-label="按项目查看任务">
    <div class="group-tools">
      <h2>全部项目 <small>{{ visible.length }}</small></h2>
      <div class="search-box">
        <DeckIcon name="search" />
        <input type="search" aria-label="搜索项目" placeholder="搜索项目" v-model="search">
      </div>
      <RouterLink v-if="groups.decisions" class="pending-link" aria-current-value="false"
        :aria-label="'待我处理 · 全部项目 ' + groups.decisions + ' 项'" to="/tasks?view=owner">
        <DeckIcon name="inbox" /> 待我处理 <b>{{ groups.decisions }}</b> <DeckIcon name="arrow" />
      </RouterLink>
    </div>
    <div v-if="visible.length" class="project-grid">
      <RouterLink v-for="project in visible" :key="project.id" class="project-group panel" aria-current-value="false"
        :to="{ path:'/tasks', query:{ project:project.id } }">
        <div class="group-heading">
          <span class="folder"><DeckIcon name="folder" /></span>
          <h3>{{ project.name }}</h3>
          <DeckIcon name="right" />
        </div>
        <div class="group-counts">
          <span v-if="project.decisions" class="badge waiting">{{ project.decisions }} 待我处理</span>
          <span v-if="project.running" class="badge running">{{ project.running }} 执行中</span>
          <span v-if="!project.decisions && !project.running" class="badge" :class="{done: project.total && !project.focus}">
            {{ !project.total ? '暂无任务' : !project.focus ? '全部完成' : (project.total - project.done) + ' 未完成' }}
          </span>
          <small>{{ project.total }} 项任务</small>
        </div>
        <p v-if="project.focus" class="preview"><b>{{ taskStatus(project.focus) }}</b>{{ project.focus.title }}</p>
        <p v-else class="preview">{{ project.total ? '查看已完成任务的成果和报告' : '进入项目，创建第一项任务' }}</p>
        <div class="group-footer">
          <small v-if="project.total">已完成 {{ project.done }} / {{ project.total }}</small>
          <progress v-if="project.total" :aria-label="project.name + ' 已完成任务'" :max="project.total" :value="project.done" />
          <span>{{ project.total ? '查看任务' : '进入项目' }} <DeckIcon name="arrow" /></span>
        </div>
      </RouterLink>
    </div>
    <div v-else-if="search" class="empty panel" role="status">没有匹配的项目　<button @click="search=''">清除搜索</button></div>
    <div v-else class="empty panel">尚未创建项目　<RouterLink to="/projects">去项目管理新建项目 →</RouterLink></div>
    <RouterLink v-if="groups.unrouted || groups.completed" class="no-project panel" aria-current-value="false" to="/tasks?view=unassigned">
      <DeckIcon name="inbox" />
      <div><strong>未归属任务</strong>
        <small v-if="groups.unrouted">{{ groups.unrouted }} 项待确认项目</small>
        <small v-if="groups.completed">{{ groups.completed }} 项已完成，无需补选</small>
      </div>
      <span>查看清单 <DeckIcon name="arrow" /></span>
    </RouterLink>
  </section>
</template>

<style scoped>
.project-shelf { padding-bottom: 48px }
.group-tools, .pending-link, .group-heading, .group-counts, .group-footer, .no-project { display: flex; align-items: center; gap: 10px }
.group-tools { margin: 8px 0 16px; gap: 16px }
.group-tools h2 { margin: 0; font-size: 18px }
.group-tools h2 small { font-size: 15px; margin-left: 4px; font-weight: 500 }
.group-tools .search-box { max-width: 300px }
.pending-link { margin-left: auto; padding: 9px 14px; border-radius: 10px; background: var(--wash); font-weight: 650; color: var(--accent) }
.pending-link b { padding: 0 6px; border-radius: 6px; background: var(--accent); color: var(--card-bg); font-size: 13px }
.project-grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fill,minmax(min(100%,345px),1fr)) }
a.project-group, a.no-project { padding: 22px; transition: box-shadow .15s, border-color .15s }
a.project-group:hover, a.no-project:hover { color: inherit; text-decoration: none; border-color: var(--accent); box-shadow: var(--shadow-md) }
.project-group { display: flex; flex-direction: column; min-width: 0; gap: 14px }
.group-heading h3 { margin: 0; font-size: 18px; flex: 1 }
.group-heading > svg { color: var(--text-muted) }
.folder { display: grid; place-items: center; background: var(--wash); color: var(--accent); width: 36px; height: 36px; border-radius: 10px }
.folder svg { width: 21px; height: 21px }
.group-counts { gap: 6px; flex-wrap: wrap }
.group-counts small, .group-footer span, .no-project span { margin-left: auto }
.preview { margin: 0; line-height: 1.6; color: var(--text-secondary); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
.preview b { font-weight: 600; margin-right: 10px; color: var(--text-primary) }
.group-footer { border-top: 1px solid var(--border-color); padding-top: 14px; margin-top: auto }
.group-footer span, .no-project span { color: var(--accent); font-weight: 600; font-size: 13px; white-space: nowrap }
.group-footer svg, .no-project span svg { width: 16px; margin-left: 4px }
.group-footer progress { flex: 1; max-width: 96px; height: 6px; margin-right: 8px }
.no-project { margin-top: 18px; gap: 12px }
.no-project small { margin-left: 16px; font-size: 13px }
.no-project > svg { color: var(--text-secondary) }
@media (max-width: 720px) {
  .group-tools { flex-wrap: wrap; gap: 12px; margin-top: 0 }
  .group-tools .search-box { flex: 0 0 100%; max-width: none; order: 3 }
  .search-box input { font-size: 16px }
  .pending-link { padding: 9px 10px; gap: 6px }
  .project-grid { gap: 12px; grid-template-columns: 1fr }
  .project-group { gap: 11px }
  a.project-group, a.no-project { padding: 16px }
  .group-heading h3 { font-size: 17px }
  .no-project small { display: block; margin: 2px 0 0 }
}
</style>

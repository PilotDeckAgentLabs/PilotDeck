<script setup lang="ts">
import { computed } from 'vue'
import FlightScene from '../../components/FlightScene.vue'
import ProjectFolder from '../../components/ProjectFolder.vue'
import { compareTasks, type useTaskFilters } from './useTaskFilters'
import DeckIcon from '../../components/DeckIcon.vue'
import type { ProjectOption, TaskSummary } from './model'
import { executionLabel, inMyQueue, needsOwner, taskActionLabel, isPersonal, taskPreview, taskStatus } from './presentation'

const props = defineProps<{
  projects: ProjectOption[]; tasks: TaskSummary[]
  tabs: ReturnType<typeof useTaskFilters>['tabs']['value']; offline: boolean
}>()
const metrics = computed(() => props.tabs.filter(tab => tab.key !== 'queue'))
const search = defineModel<string>('search', { required: true })

function summarize(project: ProjectOption, tasks: TaskSummary[]) {
  const waiting = tasks.filter(needsOwner)
  const personal = tasks.filter(inMyQueue)
  const running = tasks.filter(task => task.state === 'running')
  const open = tasks.filter(task => task.state !== 'done')
  const focus = waiting[0] || running[0] || open[0]
  return {
    ...project, total: tasks.length, done: tasks.length - open.length,
    personal: personal.length, decisions: waiting.length, running: running.length, focus,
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
    names: new Map(props.projects.map(project => [project.id, project.name])),
    waiting: props.tasks.filter(needsOwner).sort((a, b) => compareTasks(a, b, 'smart')),
    personal: props.tasks.filter(inMyQueue).length,
    unrouted: unassigned.filter(task => task.state === 'unrouted').length,
    completed: unassigned.filter(task => task.state === 'done').length,
  }
})
const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  if (!query) return groups.value.cards
  const matches = new Map<string, TaskSummary>()
  for (const task of props.tasks) {
    if (!task.projectId || matches.has(task.projectId)) continue
    const terms = [task.title, executionLabel(task), task.executionReason, task.next, task.agent, task.lastDetail]
    if (terms.join(' ').toLowerCase().includes(query)) matches.set(task.projectId, task)
  }
  return groups.value.cards.flatMap(project => {
    if (project.name.toLowerCase().includes(query)) return [project]
    const match = matches.get(project.id)
    return match ? [{ ...project, focus: match }] : []
  })
})
</script>

<template>
  <section class="project-shelf" aria-label="按项目查看任务">
    <div class="banner">
      <FlightScene />
      <div class="banner-heading">
        <h1>项目概览</h1>
        <small v-if="!offline" class="live">每 20 秒刷新</small>
      </div>
      <div class="totals">
        <RouterLink v-for="tab in metrics" :key="tab.key" :to="{path:'/tasks',query:{view:tab.key}}"
          :class="'total-' + tab.key" aria-current-value="false">
          <span><DeckIcon :name="tab.key==='done' ? 'completed' : tab.icon" />{{ tab.key==='done' ? '已完成' : tab.title }}</span>
          <strong>{{ tab.count }}</strong>
        </RouterLink>
      </div>
    </div>
    <div class="overview-grid">
      <div class="project-column">
        <div class="group-tools">
          <h2>全部项目 <span>{{ visible.length }}</span></h2>
          <RouterLink v-if="groups.personal" class="compact-mine" to="/tasks?view=mine" aria-current-value="false">
            我来推进 {{ groups.personal }}
          </RouterLink>
          <div class="search-box">
            <DeckIcon name="search" />
            <input type="search" aria-label="搜索项目" placeholder="搜索项目、任务或推进人" v-model="search">
          </div>
          <RouterLink class="all-link" to="/tasks?view=all"><DeckIcon name="tasks" />跨项目任务</RouterLink>
        </div>
        <div v-if="visible.length" class="project-grid">
          <RouterLink v-for="project in visible" :key="project.id" class="project-group panel" aria-current-value="false"
            :to="{ path:'/tasks', query:{ project:project.id } }">
            <div class="group-heading">
              <ProjectFolder :name="project.name" />
              <div><h3>{{ project.name }}</h3><small>{{ project.total }} 项任务</small></div>
              <DeckIcon name="launch" />
            </div>
            <div class="group-progress" v-if="project.total">
              <div><span>已完成 {{ project.done }} / {{ project.total }}</span><b>{{ Math.round(project.done*100/project.total) }}%</b></div>
              <progress :aria-label="project.name + ' 已完成任务'" :max="project.total" :value="project.done" />
            </div>
            <div v-if="project.focus" class="project-focus">
              <div class="group-counts">
                <span v-if="project.decisions" class="badge waiting">{{ project.decisions }} 待我处理<template v-if="project.personal"> · 其中 {{ project.personal }} 项我来推进</template></span>
                <span v-if="project.running" class="badge running">{{ project.running }} 执行中</span>
                <span v-if="!project.decisions && !project.running" class="badge">{{ taskStatus(project.focus) }}</span>
              </div>
              <p class="clip">{{ project.focus.title }}</p>
              <small class="clip" :title="taskPreview(project.focus)">{{ executionLabel(project.focus) }} · {{ taskPreview(project.focus) }}</small>
              <small v-if="project.focus.executionReason && project.focus.executionReason!==taskPreview(project.focus)"
                class="clip">原因 · {{ project.focus.executionReason }}</small>
            </div>
            <div v-else class="quiet">
              <DeckIcon :name="project.total ? 'completed' : 'plus'" />
              {{ project.total ? '全部完成，查看交付报告' : '进入项目，创建第一项任务' }}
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
      </div>
      <aside class="personal-column">
        <div class="group-tools">
          <h2>待我处理 <span>{{ groups.waiting.length }}</span></h2>
          <RouterLink aria-current-value="false" :aria-label="'待我处理 · 全部项目 ' + groups.waiting.length + ' 项'"
            to="/tasks?view=owner">查看全部 <DeckIcon name="right" /></RouterLink>
        </div>
        <div class="panel inbox">
          <RouterLink v-if="groups.personal" class="mine-link" aria-current-value="false" to="/tasks?view=mine">
            <DeckIcon name="person" /> 其中 {{ groups.personal }} 项我来推进 <DeckIcon name="arrow" />
          </RouterLink>
          <RouterLink v-for="task in groups.waiting.slice(0, 5)" :key="task.id" class="quick-task"
            :to="{path:'/tasks',query:{view:'owner', task:task.id}}">
            <span class="quick-icon" :class="isPersonal(task) ? 'personal' : task.state">
              <DeckIcon :name="isPersonal(task) ? 'person' : task.state==='unrouted' ? 'folder' : task.state==='review' ? 'report' : 'decision'" />
            </span>
            <span class="quick-text">
              <strong>{{ task.title }}</strong>
              <small><b>{{ taskActionLabel(task) }}</b><span class="clip">{{ task.projectId ? groups.names.get(task.projectId) : '待确认项目' }}</span></small>
            </span>
            <DeckIcon name="right" />
          </RouterLink>
          <div v-if="!groups.waiting.length" class="quiet"><DeckIcon name="completed" /> 暂无需要你处理的任务</div>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.project-shelf { padding-block: 28px 60px }
.banner {
  position: relative; isolation: isolate; overflow: hidden;
  padding: 28px clamp(24px, 2.6vw, 40px) 24px;
  background: linear-gradient(106deg, #f0f3ff, #e5ebff 48%, #cbd5ff);
  border-radius: 19px; box-shadow: var(--shadow-sm);
}
[data-theme="dark"] .banner { background: linear-gradient(108deg,#1d243c,#222851 56%,#303477) }
.banner-heading, .totals, .totals span, .group-tools, .group-tools h2, .group-tools a, .group-heading,
.group-counts, .no-project, .no-project span, .mine-link, .quick-task, .quick-text small, .quiet { display: flex; align-items: center }
.banner-heading, .totals { position: relative; width: fit-content }
.banner-heading { gap: 12px }
.banner h1 { font-size: 28px; margin: 0; letter-spacing: -.04em }
.banner .live { display: inline-flex; align-items: center; font-size: 12px; margin-top: 4px }
.banner .live::before { width: 6px; height: 6px; background: #1bae81; box-shadow: 0 0 0 3px #1bae8118 }
.totals { margin-top: 23px; margin-left: -12px; font-variant-numeric: tabular-nums }
.totals a { position: relative; padding: 5px 12px; min-width: clamp(100px,10vw,153px); border-radius: 10px }
.totals a + a { margin-left: 12px }
.totals a + a::before { content: ''; position: absolute; top: 16%; bottom: 16%; left: -13px; width: 1px; background: color-mix(in srgb,var(--text-primary) 11%,transparent) }
.totals a:focus-visible { outline-offset: 0 }
.totals a:hover { background: color-mix(in srgb, var(--card-bg) 52%, transparent) }
.totals span { gap: 7px; line-height: 20px; font-size: 13px; font-weight: 550; color: var(--text-secondary) }
.totals svg { color: var(--accent) }
.total-owner svg { color: var(--priority-high-text) }
.total-active svg { color: var(--priority-medium-text) }
.total-done svg { color: var(--status-completed-text) }
.totals strong { display: block; line-height: 1.18; margin-top: 7px; font-size: 30px; letter-spacing: -.03em; font-weight: 650 }
.project-shelf a, .project-shelf a:hover { text-decoration: none }
.overview-grid { display: grid; grid-template-columns: minmax(0, 2.08fr) minmax(308px,1fr); gap: clamp(18px,2.2vw,36px); margin-top: 27px }
.overview-grid > * { min-width: 0 }
.group-tools { min-height: 40px; gap: 12px; margin-bottom: 16px }
.group-tools h2 { gap: 9px; font-size: 19px; white-space: nowrap; margin: 0 auto 0 0 }
.group-tools h2 span { min-width: 25px; text-align: center; font-size: 13px; color: var(--text-secondary); background: var(--bg-secondary); padding: 3px 7px; border-radius: 8px; font-weight: 600 }
.group-tools .search-box { max-width: 260px; font-size: 13px }
.group-tools input { height: 39px; border-color: var(--card-border); box-shadow: var(--shadow-sm) }
.group-tools a { gap: 4px; font-size: 13px; color: var(--text-secondary); padding-block: 7px; font-weight: 550 }
.group-tools a.compact-mine { display: none; color: var(--accent) }
.group-tools a.all-link { border-radius: 9px; padding: 8px 12px; gap: 7px; background: var(--card-bg); border: 1px solid var(--card-border); box-shadow: var(--shadow-sm) }
.group-tools a:hover { color: var(--accent); border-color: var(--accent) }
.project-grid { display: grid; gap: 18px; grid-template-columns: repeat(2,minmax(0,1fr)) }
.project-shelf .project-group {
  display: flex; flex-direction: column; min-width: 0; color: var(--text-primary);
  padding: clamp(18px,1.55vw,24px); gap: 20px; border-radius: 16px;
}
.group-heading { gap: 13px }
.group-heading h3 { font-size: 17px; margin: 0 0 2px; line-height: 1.48; letter-spacing: -.01em }
.group-heading small { color: var(--text-muted); font-size: 13px }
.group-heading > svg { color: var(--text-muted); margin-left: auto; align-self: flex-start; transition: transform .2s }
.quick-icon { width: 44px; height: 44px; flex: none; border-radius: 13px; display: grid; place-items: center }
.group-heading .project-folder { font-size: 44px }
.group-progress > div { display: flex; justify-content: space-between; margin-bottom: 8px; color: var(--text-secondary); font-size: 12px; font-variant-numeric: tabular-nums }
.group-progress b { color: var(--text-primary); font-weight: 600 }
.group-progress progress { --accent: #7884fb; height: 6px; display: block; background: var(--bg-secondary) }
.project-focus { padding-top: 16px; border-top: 1px solid var(--border-color) }
.project-focus .clip { display: block; line-height: 1.7 }
.project-focus p.clip { margin: 10px 0 2px; font-size: 14px; color: var(--text-primary); font-weight: 600 }
.group-counts { flex-wrap: wrap; gap: 6px }
.group-counts .badge { font-weight: 550 }
.no-project { margin-top: 16px; gap: 12px; padding: 17px 21px }
.no-project div { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: baseline }
.no-project > svg { color: var(--text-secondary) }
.no-project span { margin-left: auto; flex: none; font-size: 13px; gap: 6px; font-weight: 600; color: var(--accent) }
.personal-column .inbox { padding: 4px 20px }
.mine-link { margin: 12px -4px 0; padding: 10px 13px; gap: 8px; font-weight: 600; font-size: 13px; background: var(--wash); color: var(--accent); border-radius: 10px }
.mine-link svg:last-child { margin-left: auto }
.mine-link:hover { background: color-mix(in srgb,var(--accent) 14%, var(--card-bg)) }
.quick-task { padding: 18px 0; gap: 12px; position: relative }
.quick-task + .quick-task { border-top: 1px solid var(--border-color) }
.quick-task > svg { margin-left: auto; color: var(--text-muted); width: 15px }
.quick-icon { width: 36px; height: 36px; border-radius: 11px; background: var(--bg-secondary); color: var(--text-secondary) }
.quick-icon.waiting, .quick-icon.paused { color: var(--priority-high-text); background: var(--priority-high-bg) }
.quick-icon.personal { color: var(--accent); background: var(--wash) }
.quick-icon.review { color: var(--status-completed-text); background: var(--status-completed-bg) }
.quick-text { min-width: 0 }
.quick-text strong { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; font-size: 14px; font-weight: 600 }
.quick-text small { margin-top: 4px; line-height: 1.55 }
.quick-text b { font-weight: 500; color: var(--accent); flex: none }
.quick-text small .clip::before { content: '·'; margin-inline: 7px }
.quiet { flex: 1; justify-content: center; background: var(--bg-color); color: var(--text-secondary); border-radius: 10px; padding: 20px 12px; gap: 8px; font-size: 13px }
.inbox .quiet { background: none; min-height: 145px; flex-direction: column }
.inbox .quiet svg { color: var(--status-completed-text); width: 28px; height: 28px }
@media (hover:hover) {
  .project-group:hover, .no-project:hover { transform: translateY(-2px); border-color: color-mix(in srgb, var(--accent) 36%, var(--border-color)); box-shadow: var(--shadow-md) }
  .project-group:hover .group-heading > svg { transform: translate(2px,-2px); color: var(--accent) }
  .quick-task:hover > svg { color: var(--accent); transform: translateX(2px) }
}
@media (max-width: 1050px) {
  .overview-grid { grid-template-columns: minmax(0,1fr) minmax(264px,31%); gap: 18px }
  .project-grid { gap: 12px }
  .personal-column .inbox { padding-inline: 14px }
  .quick-task { gap: 9px }
  .project-shelf .project-group { padding: 16px }
}
@media (max-width: 910px) {
  .overview-grid { grid-template-columns: minmax(0,1fr) }
  .banner { padding: 19px 21px 15px }
  .totals { width: 100%; margin: 24px 0 0 }
  .totals a { min-width: 0; flex: 1; text-align: center }
  .totals span { justify-content: center }
  .totals strong { font-size: 24px }
  .group-tools a.compact-mine { display: flex }
  .project-grid { gap: 16px }
  .personal-column .inbox { padding-inline: 18px }
}
@media (max-width: 760px) {
  .project-shelf { padding-block: 16px 40px }
  .banner { padding: 21px 16px 15px; border-radius: 16px }
  .banner h1 { font-size: 21px }
  .banner-heading { display: block; margin: 0 3px }
  .banner .live { font-size: 11px; margin-top: 6px }
  .totals { width: calc(100% + 16px); margin: 17px -8px 0 }
  .totals a { text-align: center; flex: 1; min-width: 0; padding-inline: 0 }
  .totals a + a { margin: 0 }
  .totals a + a::before { left: 0 }
  .totals strong { font-size: 23px; margin-top: 4px }
  .totals span { justify-content: center; font-size: 12px; gap: 4px }
  .totals svg { width: 15px }
  .overview-grid { margin-top: 18px }
  .group-tools { flex-wrap: wrap; gap: 10px; margin-bottom: 12px }
  .group-tools h2 { font-size: 17px }
  .group-tools a { min-height: 42px }
  .group-tools .search-box { order: 3; flex-basis: 100%; max-width: none }
  .no-project { padding: 16px; gap: 8px }
}
@media (max-width: 590px) {
  .project-grid { grid-template-columns: minmax(0,1fr); gap: 12px }
  .project-shelf .project-group { gap: 14px }
  .group-heading .project-folder { font-size: 40px }
  .group-heading h3 { font-size: 16px }
  .project-focus { padding-top: 12px }
  .no-project span { font-size: 12px }
  .no-project span svg { width: 15px }
}
@media (max-width: 375px) {
  .totals svg, .group-tools .all-link svg { display: none }
  .group-tools { gap: 6px }
  .group-tools a.all-link { padding: 8px }
}
</style>

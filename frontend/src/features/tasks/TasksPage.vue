<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import DeckIcon from '../../components/DeckIcon.vue'
import { createTask } from './api'
import { isTaskView } from './model'
import type { TaskSnapshot, TaskIdentity, NewTask } from './model'
import { time, priorities, states, taskStatus, taskPreview, taskActionLabel, needsOwner, inMyQueue, isPersonal, executionLabel } from './presentation'
import { useTaskBoard } from './useTaskBoard'
import { useTaskFilters } from './useTaskFilters'
import FlightScene from '../../components/FlightScene.vue'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import TaskDetail from './TaskDetail.vue'
import ProjectTaskOverview from './ProjectTaskOverview.vue'
import './tasks.css'

const route = useRoute()
const createError = ref('')
const { loading, refreshing, view, project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject } = useTaskBoard()
const { bucket, state, search, sort, tabs, matching, visible, recommended, distribution } = useTaskFilters(tasks, projectName)
const busy = ref(false)
const filtersOpen = ref(false)
const projectSearch = ref('')
const mineCount = computed(() => tasks.value.filter(inMyQueue).length)
const entryBucket = computed(() => isTaskView(view.value) && view.value !== 'unassigned' ? view.value : 'all')
const availableStages = computed(() => Object.entries(states).filter(([key]) =>
  key === state.value || distribution.value.has(key as keyof typeof states)))
const projectHome = computed(() => view.value === 'projects')
const hasProjectsOrTasks = computed(() => projects.value.length || tasks.value.length)
let projectScroll = 0
watch([view, project], ([current], [previous]) => {
  if (previous === 'projects') projectScroll = window.scrollY
  bucket.value = entryBucket.value
  resetFilters()
  if (current !== 'projects') window.scrollTo({ top: 0 })
})
bucket.value = entryBucket.value
watch(() => projectHome.value && !loading.value, async ready => {
  if (!ready) return
  await nextTick()
  window.scrollTo({ top: projectScroll })
})
const taskList = ref<HTMLElement>()
function returnToList() {
  const selectedRow = taskList.value?.querySelector<HTMLElement>('[aria-current="true"]')
  openTask().then(() => {
    const target = selectedRow?.isConnected ? selectedRow : taskList.value?.querySelector<HTMLElement>('input')
    target?.focus({ preventScroll: true })
    target?.scrollIntoView({ block: 'nearest' })
  })
}
const dialog = ref<HTMLDialogElement>()
const emptyTaskDraft = (): NewTask => ({
  executionMode: 'owner', executionReason: '',
  area: '', title: '', goal: '', acceptance: '', priority: 'medium', projectId: '', parentId: '',
})
const draft = ref(emptyTaskDraft())
function taskProject(task: TaskIdentity) {
  return !task.projectId && task.state === 'done' ? '未关联项目' : projectName(task.projectId)
}
const attention = computed(() => visible.value.filter(needsOwner))
const firstDecision = computed(() => attention.value[0])
const nextDecision = computed(() => attention.value.find(t => t.id !== selected.value?.id))
const needsCheck = computed(() => visible.value.filter(t => !isPersonal(t) && (t.mappingChanged || needsFollowup(t))))
const suggestion = computed(() => firstDecision.value || (bucket.value === 'all' && recommended.value) || needsCheck.value[0] || visible.value[0])
const nextStep = computed(() => {
  if (bucket.value === 'mine') return '我来推进 · ' + visible.value.length + ' 项'
  if (firstDecision.value) return '待我处理 · ' + attention.value.length + ' 项'
  if (suggestion.value === recommended.value) return '建议优先安排'
  if (suggestion.value?.mappingChanged) return '请核对执行会话'
  if (suggestion.value && needsFollowup(suggestion.value)) return '超过 24 小时未更新'
  return '当前任务'
})

// Only deliberate filtering dismisses a detail. A saved decision may leave the queue.
watch([search, state], () => {
  taskList.value?.scrollTo({ top: 0 })
  const id = route.query.task
  if (id && (state.value || search.value) && !visible.value.some(task => task.id === id)) openTask()
})
function openRelatedTask(id: string) {
  if (!visible.value.some(task => task.id === id)) {
    bucket.value = 'all'
    resetFilters()
    if (entryBucket.value !== 'all') return navigate(null, id)
  }
  openTask(id)
}
function resetFilters() {
  search.value = state.value = ''
}
function setTab(key: string) {
  taskList.value?.scrollTo({ top: 0 })
  const destination = isTaskView(key) ? key : 'all'
  if (!project.value && view.value !== 'unassigned' && destination !== entryBucket.value) {
    navigate(null, undefined, destination).then(() => {
      bucket.value = key
      resetFilters()
    })
    return
  }
  bucket.value = key
  resetFilters()
  openTask()
}
function openTaskForm(parent?: TaskSnapshot) {
  draft.value = { ...emptyTaskDraft(), projectId: parent?.projectId || project.value, parentId: parent?.id || '' }
  createError.value = ''
  dialog.value?.querySelector('details')?.removeAttribute('open')
  dialog.value?.showModal()
}
async function saveTask() {
  if (busy.value) return
  createError.value = ''
  busy.value = true
  try {
    const task = await createTask(draft.value)
    dialog.value?.close()
    bucket.value = 'all'
    resetFilters()
    const keepProject = project.value || projectHome.value || view.value === 'unassigned'
    await navigate(keepProject ? task.projectId : undefined, task.id,
      !task.projectId && keepProject ? 'unassigned' : 'all')
  } catch (e) { createError.value = e instanceof Error ? e.message : String(e) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="deck-tasks" :class="{ viewing: selected }">
    <ConsoleHeader>
      <template #tools>
        <button :disabled="refreshing" @click="refresh" :aria-busy="refreshing"><DeckIcon name="reload" />刷新</button>
      </template>
      <button v-if="tasks.length || (projectHome && projects.length)" class="primary" @click="openTaskForm()"><DeckIcon name="plus" />新建任务</button>
    </ConsoleHeader>
    <main>
      <section v-if="!projectHome || (!loading && !hasProjectsOrTasks)" class="overview">
        <div class="row task-heading">
          <template v-if="project || view==='unassigned'">
            <RouterLink class="back-projects" aria-current-value="false" to="/tasks">← 全部项目</RouterLink>
            <h1 v-if="view==='unassigned'">未归属任务</h1>
          </template>
          <template v-else>
            <h1>任务中心</h1>
            <div v-if="hasProjectsOrTasks" class="view-toggle" role="group" aria-label="任务中心视图">
              <RouterLink to="/tasks" :class="{current:projectHome}" :aria-current-value="projectHome ? 'page' : 'false'"><DeckIcon name="folder" />按项目</RouterLink>
              <RouterLink to="/tasks?view=all" :class="{current:!projectHome}" :aria-current-value="projectHome ? 'false' : 'page'"><DeckIcon name="tasks" />跨项目任务</RouterLink>
            </div>
          </template>
          <select v-if="!projectHome && view!=='unassigned'" aria-label="项目筛选" :value="project" @change="filterProject(($event.target as HTMLSelectElement).value)">
            <option value="">全部项目</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <button v-if="!projectHome && tasks.length" class="mine-filter" :class="{ chosen:bucket==='mine' }"
            :aria-pressed="bucket==='mine'" @click="setTab(bucket==='mine' ? 'all' : 'mine')">
            <span><DeckIcon :name="bucket==='mine' ? 'check' : 'flag'" /> 我来推进 <b>{{ mineCount }}</b></span>
            <small v-if="mineCount">已计入待我处理</small>
          </button>
          <span class="space"></span>
          <RouterLink v-if="project || view==='unassigned'" class="cross-link" aria-current-value="false" to="/tasks?view=all">跨项目任务 →</RouterLink>
          <small v-else-if="tasks.length && !error" class="live">{{ tasks.filter(t=>t.state==='running').length }} 项执行中 · 每 20 秒刷新</small>
        </div>
        <nav v-if="!projectHome && tasks.length" aria-label="任务视图">
          <button v-for="tab in tabs" :key="tab.key" :aria-pressed="bucket === tab.key" :class="{active: bucket === tab.key}" @click="setTab(tab.key)">
            <DeckIcon :name="tab.icon" />
            <span class="tab-title">{{ tab.title }}</span><span class="short-title">{{ tab.short }}</span>
            <b>{{ tab.count }}</b>
          </button>
        </nav>
      </section>
      <div v-if="error" role="alert" class="alert row">
        <span>{{ error }}</span>
        <button v-if="route.query.task && !selected" @click="openTask()">返回任务列表</button>
        <button :disabled="refreshing" @click="refresh">重新加载</button>
      </div>
      <ProjectTaskOverview v-if="projectHome && !loading && hasProjectsOrTasks" v-model:search="projectSearch"
        :projects="projects" :tasks="tasks" :tabs="tabs" :offline="!!error" />
      <div v-else-if="!tasks.length && !error && !loading && view==='unassigned'" class="panel empty">
        <h2>没有未归属任务</h2><RouterLink to="/tasks">返回全部项目 →</RouterLink>
      </div>
      <div v-else-if="!tasks.length && !error && !loading" class="welcome">
        <div class="welcome-start">
          <FlightScene />
          <h2>{{ project ? '这个项目还没有任务' : '从第一件事开始' }}</h2>
          <p>新建一条任务，选定由你推进还是交给 Agent。</p>
          <div class="row">
            <button class="primary" @click="openTaskForm()"><DeckIcon name="plus" /> 新建任务</button>
            <RouterLink :to="{path:'/access',query:{project:project || undefined}}">接入 Agent <DeckIcon name="arrow" /></RouterLink>
          </div>
        </div>
        <div class="welcome-flow">
          <section class="panel"><DeckIcon name="tasks" /><h3>安排任务</h3><p>自己推进时随手记录进度。交给 Agent 时，先选好项目和执行会话。</p></section>
          <section class="panel"><DeckIcon name="inbox" /><h3>待我处理</h3><p>在这里查看个人待办，确认项目归属，处理登录和审批请求。</p></section>
          <section class="panel"><DeckIcon name="report" /><h3>交付报告</h3><p>完成后查看成果、执行记录和验证结果，也可以创建后续任务。</p></section>
        </div>
      </div>
      <div v-else-if="loading" class="loading-board" role="status" aria-label="正在加载任务">
        <div v-for="n in 4" :key="n" aria-hidden="true"></div>
      </div>
      <div v-else-if="tasks.length" class="board">
        <section ref="taskList" class="task-list panel">
          <div class="filters" :class="{expanded:filtersOpen}">
            <div class="search-box">
              <DeckIcon name="search" /><input type="search" v-model="search" placeholder="搜索任务、推进人或理由" aria-label="搜索">
            </div>
            <button class="filter-toggle" :aria-expanded="filtersOpen" @click="filtersOpen=!filtersOpen">
              <DeckIcon name="filter" /> {{ filtersOpen ? '收起' : '筛选' }}{{ state || sort!=='smart' ? ' •' : '' }}
            </button>
            <select v-model="sort" aria-label="排序">
              <option value="smart">综合排序</option><option value="priority">优先级</option>
              <option value="new">创建时间 ↓</option><option value="old">创建时间 ↑</option>
              <option value="updated">最近更新</option>
            </select>
            <select v-model="state" aria-label="按阶段筛选">
              <option value="">全部阶段</option>
              <option v-for="[key,label] in availableStages" :key="key" :value="key">{{ label }}</option>
            </select>
          </div>
          <div class="filter-result row" v-if="state || search">
            <small role="status">{{ state ? states[state] + ' · ' : '' }}找到 {{ visible.length }} 项</small>
            <span class="space"></span><button class="plain" @click="resetFilters">清除筛选</button>
          </div>
          <button v-for="t in visible" :key="t.id" class="task-row" :class="{chosen: selected?.id===t.id}"
            :aria-current="selected?.id===t.id ? 'true' : undefined" @click="openTask(t.id)">
            <span class="row">
              <span class="badge" :class="t.lastAction==='clarify' ? '' : t.state">{{ taskStatus(t) }}</span>
              <small class="lead-label" :class="{personal:isPersonal(t)}">{{ executionLabel(t) }}</small>
              <small v-if="!isPersonal(t) && t.mappingChanged" class="high">会话有变化</small>
              <small v-else-if="needsFollowup(t)" class="high">24 小时未更新</small>
              <small v-else-if="t.priority==='urgent' || t.priority==='high'" :class="t.priority">{{ t.priority==='urgent' ? '紧急' : '高优先级' }}</small>
              <span class="space"></span><small>{{ time(t.updatedAt).slice(5) }}</small>
            </span>
            <strong>{{ t.title }}</strong>
            <span class="clip task-preview">{{ taskPreview(t) }}</span>
            <small v-if="t.executionReason && t.executionReason!==taskPreview(t)" class="clip lead-reason">原因 · {{ t.executionReason }}</small>
            <span class="task-foot">
              <span class="clip task-origin">{{ [t.projectId && taskProject(t), (!isPersonal(t) && t.agent) || t.area].filter(Boolean).join(' · ') || taskProject(t) }}</span>
              <span class="row-action">{{ taskActionLabel(t) }}<DeckIcon name="right" /></span>
            </span>
          </button>
          <div v-if="!visible.length && !error" class="empty">
            <DeckIcon name="inbox" />
            <p>{{ search || state ? '没有符合条件的任务' : bucket==='mine' ? '没有需要你亲自推进的任务' : bucket==='owner' ? '暂无需要你处理的任务' : bucket==='done' ? '验收完成后，报告会出现在这里' : bucket==='queue' ? '暂无审批申请' : '暂无进行中的任务' }}</p>
            <button v-if="bucket!=='all'" @click="setTab('all')">查看全部任务</button>
          </div>
        </section>
        <TaskDetail v-if="selected" :key="selected.id" :task="selected" :overdue="needsFollowup(selected)" :stale="!!error" :projects="projects"
          :project-name="taskProject(selected)" :next-decision="nextDecision" :tasks="tasks" @refresh="refresh" @open="openRelatedTask"
          @back="returnToList" @follow="openTaskForm(selected)" />
        <section v-else-if="!error && matching.length" class="panel desk summary mobile-hidden">
          <div v-if="bucket !== 'done' && suggestion" class="spotlight" :class="{ 'decision-start': firstDecision }">
            <div class="row"><small><DeckIcon :name="firstDecision ? 'inbox' : 'flag'" /> {{ nextStep }}</small>
              <span class="space"></span><small>{{ taskProject(suggestion) }}</small>
            </div>
            <h2>{{ suggestion.title }}</h2>
            <small class="lead-note">{{ executionLabel(suggestion) }}<template v-if="suggestion.executionReason && suggestion.executionReason !== taskPreview(suggestion)"> · {{ suggestion.executionReason }}</template></small>
            <p>{{ taskPreview(suggestion) }}</p>
            <div class="row">
              <button @click="openTask(suggestion.id)">{{ taskActionLabel(suggestion) }} <DeckIcon name="arrow" /></button>
              <small v-if="!firstDecision && suggestion===recommended">{{ suggestion.reason || '同等优先级下，先安排较早创建的任务' }}</small>
            </div>
          </div>
          <template v-if="bucket==='done'">
            <h3>验收结论</h3>
            <button v-for="task in visible" :key="task.id" class="attention" @click="openTask(task.id)">
              <span class="badge done">报告</span>
              <span>{{ task.reportSummary }}<small>{{ task.title }} · {{ executionLabel(task) }} · {{ taskProject(task) }}</small></span>
              <DeckIcon name="right" />
            </button>
          </template>
          <template v-else>
            <div class="row distribution-title">
              <h3>按阶段查看</h3><span class="space"></span>
              <button v-if="state" class="plain" @click="state=''">显示全部阶段</button>
              <small v-else>共 {{ matching.length }} 项</small>
            </div>
            <template v-for="(title,key) in states" :key="key">
              <button v-if="distribution.has(key)" class="meter" :data-phase="key" :aria-pressed="state===key" @click="state=state===key ? '' : key">
                {{ title }}<progress :aria-label="title" :value="distribution.get(key)" :max="matching.length"></progress>
                {{ distribution.get(key) }}<DeckIcon :name="state===key ? 'check' : 'right'" />
              </button>
            </template>
            <template v-if="needsCheck.length">
              <h3>需要跟进</h3>
              <button v-for="task in needsCheck" :key="task.id" class="attention" @click="openTask(task.id)">
                <DeckIcon name="clock" />
                <span>{{ task.title }}<small>{{ task.agent || taskProject(task) }} · {{ task.mappingChanged ? '会话有变化' : '24 小时未更新' }}</small></span>
                <DeckIcon name="right" />
              </button>
            </template>
          </template>
        </section>
      </div>
    </main>
    <dialog ref="dialog" aria-labelledby="new-task-heading" @cancel="busy && $event.preventDefault()">
      <form @submit.prevent="saveTask">
        <div class="row">
          <h2 id="new-task-heading">{{ draft.parentId ? '创建后续任务' : '新建任务' }}</h2>
          <span class="space"></span>
          <button type="button" aria-label="关闭" class="plain" :disabled="busy" @click="dialog?.close()"><DeckIcon name="close" /></button>
        </div>
        <label>任务标题<input required autofocus maxlength="160" v-model="draft.title" placeholder="例如，整理本周读者反馈"></label>
        <label>目标<textarea required rows="2" v-model="draft.goal" placeholder="希望完成什么？"></textarea></label>
        <fieldset class="execution-choice">
          <legend>谁来推进？</legend>
          <div>
            <label :class="{ selected: draft.executionMode==='owner' }">
              <input type="radio" name="executionMode" value="owner" v-model="draft.executionMode">我来推进
            </label>
            <label :class="{ selected: draft.executionMode==='agent' }">
              <input type="radio" name="executionMode" value="agent" v-model="draft.executionMode">Agent 推进
            </label>
          </div>
          <small v-if="draft.executionMode==='owner'">由你记录进度、确认完成，之后可以交给 Agent。</small>
          <small v-else>由主管安排 Agent 执行。创建任务不会自动发送委派。</small>
        </fieldset>
        <label>推进理由（可选）<input name="executionReason" v-model="draft.executionReason" maxlength="4000"
          :placeholder="draft.executionMode==='owner' ? '例如，需要我本人到场确认' : '例如，可按现有资料整理初稿'"></label>
        <div class="new-task-options">
          <label>所属项目<select :disabled="!!draft.parentId" v-model="draft.projectId">
            <option value="">稍后确认项目</option><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select></label>
          <label>优先级<select v-model="draft.priority"><option v-for="(label,key) in priorities" :key="key" :value="key">{{ label }}</option></select></label>
        </div>
        <details><summary>验收标准与事项方向（可选）</summary>
          <label>验收标准<textarea v-model="draft.acceptance" placeholder="如何判断任务已完成？"></textarea></label>
          <label>事项方向<textarea rows="1" maxlength="120" v-model="draft.area" placeholder="例如，内容创作、用户研究"></textarea></label>
        </details>
        <small v-if="!draft.projectId">创建后可选择或新建项目。</small>
        <p v-if="createError" class="field-error" role="alert">{{ createError }}</p>
        <div class="row"><span class="space"></span>
          <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
          <button class="primary" :disabled="busy || !draft.title.trim() || !draft.goal.trim()">{{ busy ? '创建中…' : '创建任务' }}</button>
        </div>
      </form>
    </dialog>
  </div>
</template>

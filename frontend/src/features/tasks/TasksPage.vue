<script setup lang="ts">
import { computed, ref } from 'vue'
import { useToast } from '../../composables/useToast'
import { createTask } from './api'
import type { TaskSnapshot, TaskIdentity, NewTask } from './model'
import { time, priorities, states, taskStatus, taskPreview, needsOwner } from './presentation'
import { useTaskBoard } from './useTaskBoard'
import { useTaskFilters } from './useTaskFilters'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import TaskDetail from './TaskDetail.vue'
import './tasks.css'

const toast = useToast()
const { loading, project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject } = useTaskBoard()
const { bucket, state, search, sort, tabs, visible, recommended, distribution } = useTaskFilters(tasks, projectName)
const busy = ref(false)
const filtersOpen = ref(false)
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
const emptyTaskDraft = (): NewTask => ({ area: '', title: '', goal: '', acceptance: '', priority: 'medium', projectId: '', parentId: '' })
const draft = ref(emptyTaskDraft())
function taskProject(task: TaskIdentity) {
  return !task.projectId && task.state === 'done' ? '未关联项目' : projectName(task.projectId)
}
const attention = computed(() => visible.value.filter(needsOwner))
const firstDecision = computed(() => attention.value[0])
const nextDecision = computed(() => attention.value.find(t => t.id !== selected.value?.id))
const decisionLabels: Partial<Record<TaskIdentity['state'], string>> = {
  waiting: '查看申请', unrouted: '核对归属', review: '验收成果', paused: '查看阻塞',
}

function setTab(key: string) {
  bucket.value = key
  state.value = search.value = ''
  openTask()
}
function openTaskForm(parent?: TaskSnapshot) {
  draft.value = { ...emptyTaskDraft(), projectId: parent?.projectId || project.value, parentId: parent?.id || '' }
  dialog.value?.showModal()
}
async function saveTask() {
  busy.value = true
  try {
    const task = await createTask(draft.value)
    dialog.value?.close()
    bucket.value = 'all'
    state.value = search.value = ''
    await navigate(project.value && task.projectId, task.id)
  } catch (e) { toast.error(String(e)) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="deck-tasks" :class="{ viewing: selected }">
    <ConsoleHeader>
      <template #tools><button @click="refresh">刷新</button></template>
      <button class="primary" @click="openTaskForm()">＋ 新建任务</button>
    </ConsoleHeader>
    <main>
      <section class="overview">
        <div class="row">
          <h1>{{ project ? projectName(project) : '任务中心' }}</h1>
          <select aria-label="项目筛选" :value="project" @change="filterProject(($event.target as HTMLSelectElement).value)">
            <option value="">全部项目</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <span class="space"></span>
          <small v-if="tasks.length" class="live">{{ tasks.filter(t=>t.state==='running').length }} 项执行中 · 每 20 秒刷新</small>
        </div>
        <nav v-if="tasks.length" aria-label="任务视图">
          <button v-for="tab in tabs" :key="tab.key" :aria-pressed="bucket === tab.key" :class="{active: bucket === tab.key}" @click="setTab(tab.key)">
            {{ tab.title }} <b>{{ tab.count }}</b>
          </button>
        </nav>
      </section>
      <p v-if="error" role="alert" class="alert">{{ error }} · 请刷新后重试</p>
      <div v-if="!tasks.length && !error && !loading" class="panel welcome">
        <h2>{{ project ? '这个项目还没有任务' : '把第一件事交给 Agent' }}</h2>
        <div class="welcome-flow">
          <section><small>01　安排任务</small><h3>你定目标，Agent 执行</h3>
            <button class="primary" @click="openTaskForm()">新建任务</button>
            <RouterLink to="/access">接入 Agent →</RouterLink>
          </section>
          <section><small>02　待我处理</small><h3>需要你决定时再介入</h3><p>确认项目、审批申请或补充说明。</p></section>
          <section><small>03　交付报告</small><h3>查看成果和验收结果</h3><p>回看执行记录，打开交付的文件和网页。</p></section>
        </div>
      </div>
      <div v-else-if="loading" class="empty" role="status">正在加载任务…</div>
      <div v-else class="board">
        <section ref="taskList" class="task-list panel">
          <div class="filters" :class="{expanded:filtersOpen}">
            <input type="search" v-model="search" placeholder="搜索任务、项目或会话" aria-label="搜索">
            <button class="filter-toggle" :aria-expanded="filtersOpen" @click="filtersOpen=!filtersOpen">{{ filtersOpen ? '收起' : '筛选' }}{{ state || sort!=='smart' ? ' •' : '' }}</button>
            <select v-model="sort" aria-label="排序">
              <option value="smart">综合排序</option><option value="priority">优先级</option>
              <option value="new">创建时间 ↓</option><option value="old">创建时间 ↑</option>
              <option value="updated">最近更新</option>
            </select>
            <select v-model="state" aria-label="按阶段筛选">
              <option value="">全部阶段</option><option v-for="(label,key) in states" :key="key" :value="key">{{ label }}</option>
            </select>
          </div>
          <button v-for="t in visible" :key="t.id" class="task-row" :class="{chosen: selected?.id===t.id}"
            :aria-current="selected?.id===t.id ? 'true' : undefined" @click="openTask(t.id)">
            <span class="row">
              <span class="badge" :class="t.lastAction==='clarify' ? '' : t.state">{{ taskStatus(t) }}</span>
              <small v-if="t.mappingChanged" class="high">映射已变化</small>
              <small v-else-if="needsFollowup(t)" class="high">待跟进</small>
              <small v-else-if="t.priority==='urgent' || t.priority==='high'" :class="t.priority">{{ priorities[t.priority] }}优先</small>
              <span class="space"></span><small>{{ time(t.updatedAt).slice(5) }}</small>
            </span>
            <strong>{{ t.title }} <span aria-hidden="true">›</span></strong>
            <span class="clip task-preview">{{ taskPreview(t) }}</span>
            <span v-if="t.projectId || t.area || t.agent" class="clip task-origin">{{ [t.projectId && taskProject(t), t.area, t.agent].filter(Boolean).join(' · ') }}</span>
          </button>
          <p v-if="!visible.length" class="empty">{{ bucket==='owner' && !attention.length && !search && !state ? '暂无需要你处理的任务' : '没有符合条件的任务' }}
            <button v-if="search || state" class="plain" @click="search=state=''">清除筛选</button>
          </p>
        </section>
        <TaskDetail v-if="selected" :key="selected.id" :task="selected" :projects="projects"
          :project-name="taskProject(selected)" :next-decision="nextDecision" :tasks="tasks" @refresh="refresh" @open="openTask"
          @back="returnToList" @follow="openTaskForm(selected)" />
        <section v-else class="panel desk summary" :class="{ 'mobile-hidden': visible.length || search || state }">
          <div v-if="firstDecision" class="spotlight decision-start">
            <div class="row"><small>待我处理 · {{ attention.length }} 项</small>
              <span class="space"></span><small>{{ taskProject(firstDecision) }}</small>
            </div>
            <h2>{{ firstDecision.title }}</h2>
            <p>{{ taskPreview(firstDecision) }}</p>
            <button @click="openTask(firstDecision.id)">{{ decisionLabels[firstDecision.state] }} →</button>
          </div>
          <div v-else-if="recommended && bucket==='all'" class="spotlight">
            <div class="row"><small>下一项推荐 · {{ priorities[recommended.priority] }}优先</small>
              <span class="space"></span><small>{{ projectName(recommended.projectId) }}</small>
            </div>
            <h2>{{ recommended.title }}</h2><p>{{ recommended.goal }}</p>
            <div class="row"><small>{{ recommended.reason || '优先级相同时，先处理较早登记的任务。' }}</small>
              <span class="space"></span><button @click="openTask(recommended.id)">查看任务 →</button>
            </div>
          </div>
          <div v-if="attention.length > 1">
            <h3>其他待处理</h3>
            <button v-for="task in attention.slice(1,4)" :key="task.id" class="attention" @click="openTask(task.id)">
              <span class="badge" :class="task.state">{{ taskStatus(task) }}</span>
              <span>{{ task.title }}<small>{{ taskProject(task) }}</small></span>
              <span>{{ decisionLabels[task.state] }} →</span>
            </button>
            <button v-if="attention.length>4 && bucket==='all'" class="plain" @click="setTab('owner')">查看全部待处理 →</button>
          </div>
          <div v-if="bucket === 'done' && visible.length">
            <h3>验收结论</h3>
            <button v-for="task in visible" :key="task.id" class="attention" @click="openTask(task.id)">
              <span class="badge done">报告</span>
              <span>{{ task.reportSummary }}<small>{{ task.title }} · {{ taskProject(task) }}</small></span>
              <span aria-hidden="true">→</span>
            </button>
          </div>
          <template v-else-if="visible.length">
            <h3>任务分布</h3>
            <template v-for="(title,key) in states" :key="key">
              <div v-if="distribution.has(key)" class="meter">
                {{ title }}<progress :aria-label="title" :value="distribution.get(key)" :max="visible.length"></progress>
                {{ distribution.get(key) }}
              </div>
            </template>
          </template>
          <template v-else-if="bucket==='owner' && !search && !state">
            <h2>待处理已清空</h2>
            <button @click="setTab('active')">查看执行进度 →</button>
          </template>
          <p v-else>当前没有符合条件的任务。请切换列表或调整筛选条件。</p>
        </section>
      </div>
    </main>
    <dialog ref="dialog">
      <form @submit.prevent="saveTask">
        <h2>{{ draft.parentId ? '创建后续任务' : '新建任务' }}</h2>
        <label>标题<input required maxlength="160" v-model="draft.title"></label>
        <label>项目<select :disabled="!!draft.parentId" v-model="draft.projectId">
          <option value="">待确认项目</option><option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select></label>
        <label>优先级<select v-model="draft.priority"><option v-for="(label,key) in priorities" :key="key" :value="key">{{ label }}</option></select></label>
        <label>目标<textarea required v-model="draft.goal"></textarea></label>
        <label>事项方向<textarea rows="1" maxlength="120" v-model="draft.area" placeholder="例如 内容创作、用户研究"></textarea></label>
        <label>验收标准<textarea v-model="draft.acceptance"></textarea></label>
        <div class="row"><button type="button" @click="dialog?.close()">取消</button>
          <button class="primary" :disabled="busy">创建任务</button></div>
      </form>
    </dialog>
  </div>
</template>

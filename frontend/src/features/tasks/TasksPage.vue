<script setup lang="ts">
import { ref } from 'vue'
import { useToast } from '../../composables/useToast'
import { useTheme } from '../../composables/useTheme'
import { createTask } from './api'
import type { TaskSnapshot, NewTask } from './model'
import { time, priorities, states } from './presentation'
import { useTaskBoard } from './useTaskBoard'
import { useTaskFilters } from './useTaskFilters'
import LogoutButton from '../../components/LogoutButton.vue'
import TaskDetail from './TaskDetail.vue'
import './tasks.css'

const toast = useToast()
const { currentTheme, toggleTheme } = useTheme()
const { project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject } = useTaskBoard()
const { bucket, state, search, sort, tabs, visible, recommended, distribution } = useTaskFilters(tasks, projectName)
const busy = ref(false)
const dialog = ref<HTMLDialogElement>()
const emptyTaskDraft = (): NewTask => ({ title: '', goal: '', acceptance: '', priority: 'medium', projectId: '', parentId: '' })
const draft = ref(emptyTaskDraft())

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
    <header class="task-bar">
      <div>
        <RouterLink to="/" class="brand">
          <img :src="currentTheme === 'dark' ? '/res/icon-white.png' : '/res/icon-black.png'" alt="">PilotDeck
        </RouterLink>
        <RouterLink to="/projects">项目</RouterLink>
        <strong>任务中心</strong>
        <span class="space"></span>
        <button @click="toggleTheme">{{ currentTheme === 'dark' ? '浅色' : '深色' }}</button>
        <button @click="refresh">刷新</button>
        <LogoutButton />
        <button class="primary" @click="openTaskForm()">＋ 新建任务</button>
      </div>
    </header>
    <main>
      <section class="overview">
        <div class="row">
          <h1>{{ project ? projectName(project) : '任务中心' }}</h1>
          <select aria-label="项目筛选" :value="project" @change="filterProject(($event.target as HTMLSelectElement).value)">
            <option value="">全部项目</option>
            <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
          <span class="space"></span>
          <small>{{ tasks.filter(t=>t.state==='running').length }} 项执行中 · 每 20 秒刷新</small>
        </div>
        <nav>
          <button v-for="tab in tabs" :key="tab.key" :class="{active: bucket === tab.key}" @click="setTab(tab.key)">
            {{ tab.title }} <b>{{ tab.count }}</b>
          </button>
        </nav>
      </section>
      <p v-if="error" role="alert" class="alert">{{ error }} · 请刷新后重试</p>
      <div class="board">
        <section class="task-list panel">
          <div class="filters">
            <input type="search" v-model="search" placeholder="搜索任务、项目或会话" aria-label="搜索">
            <select v-model="sort" aria-label="排序">
              <option value="smart">综合排序</option><option value="priority">优先级</option>
              <option value="new">创建时间 ↓</option><option value="old">创建时间 ↑</option>
              <option value="updated">最近更新</option>
            </select>
            <select v-model="state" aria-label="按阶段筛选">
              <option value="">全部阶段</option><option v-for="(label,key) in states" :key="key" :value="key">{{ label }}</option>
            </select>
          </div>
          <button v-for="t in visible" :key="t.id" class="task-row" :class="{chosen: selected?.id===t.id}" @click="openTask(t.id)">
            <div class="row"><span class="badge" :class="t.state">{{ states[t.state] }}</span>
              <small class="priority" :class="t.priority">{{ priorities[t.priority] }}优先</small>
              <small v-if="needsFollowup(t)" class="high" title="超过 24 小时未更新">待跟进</small>
              <span class="space"></span><small>{{ time(t.updatedAt).slice(5) }}</small>
            </div>
            <strong>{{ t.title }}</strong>
            <div class="clip" :title="t.sessionId">{{ projectName(t.projectId) }} · {{ t.agent || '未委派' }} {{ t.stage }}
              <span v-if="t.sessionId"> · {{ t.sessionId }}</span>
            </div>
            <div v-if="['step','milestone'].includes(t.lastAction)" class="clip">{{ t.lastDetail }}</div>
            <div class="clip" v-if="t.approvalKind || t.next || t.reportSummary">{{ t.approvalKind || '' }} {{ t.next || t.reportSummary }}</div>
          </button>
          <p v-if="!visible.length" class="empty">当前列表没有任务</p>
        </section>
        <TaskDetail v-if="selected" :key="selected.id" :task="selected" :projects="projects"
          :project-name="projectName(selected.projectId)" :tasks="tasks" @refresh="refresh" @open="openTask"
          @back="openTask()" @follow="openTaskForm(selected)" />
        <section v-else class="panel desk">
          <div v-if="recommended && bucket==='all'" class="spotlight">
            <small>下一项推荐 · {{ priorities[recommended.priority] }}优先</small>
            <h2>{{ recommended.title }}</h2><p>{{ recommended.goal }}</p>
            <p>{{ recommended.reason || '按优先级推荐，同级优先处理较早登记的任务。' }}</p>
            <button @click="openTask(recommended.id)">查看任务 →</button>
          </div>
          <h2>{{ visible.length ? '任务分布' : '从一个可验收的目标开始' }}</h2>
          <p v-if="!visible.length">新建任务时可以暂不指定项目。确认归属后，再委派给对应的项目会话。</p>
          <template v-for="(title,key) in states" :key="key">
            <div v-if="distribution.has(key)" class="meter">
              {{ title }}<progress :value="distribution.get(key)" :max="visible.length"></progress>
              {{ distribution.get(key) }}
            </div>
          </template>
          <p v-if="visible.length">选择列表中的任务，查看执行过程、审批与交付。</p>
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
        <label>验收标准<textarea v-model="draft.acceptance"></textarea></label>
        <div class="row"><button type="button" @click="dialog?.close()">取消</button>
          <button class="primary" :disabled="busy">创建任务</button></div>
      </form>
    </dialog>
  </div>
</template>

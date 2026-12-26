<script setup lang="ts">
import { computed, ref } from 'vue'
import { useToast } from '../../composables/useToast'
import { createTask } from './api'
import type { TaskSnapshot, NewTask } from './model'
import { time, priorities, states, findings } from './presentation'
import { useTaskBoard } from './useTaskBoard'
import { useTaskFilters } from './useTaskFilters'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import TaskDetail from './TaskDetail.vue'
import './tasks.css'

const toast = useToast()
const { project, projects, tasks, selected, name: projectName, needsFollowup, error, refresh, navigate, openTask, filterProject } = useTaskBoard()
const { bucket, state, search, sort, tabs, visible, recommended, distribution } = useTaskFilters(tasks, projectName)
const busy = ref(false)
const dialog = ref<HTMLDialogElement>()
const emptyTaskDraft = (): NewTask => ({ area: '', title: '', goal: '', acceptance: '', priority: 'medium', projectId: '', parentId: '' })
const draft = ref(emptyTaskDraft())
const attention = computed(() => visible.value.filter(t => ['waiting','unrouted','paused','review'].includes(t.state) || needsFollowup(t)))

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
          <small class="live">{{ tasks.filter(t=>t.state==='running').length }} 项执行中 · 每 20 秒刷新</small>
        </div>
        <nav>
          <button v-for="tab in tabs" :key="tab.key" :aria-pressed="bucket === tab.key" :class="{active: bucket === tab.key}" @click="setTab(tab.key)">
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
              <small v-if="t.finding">{{ findings[t.finding] }}</small>
              <small v-if="t.mappingChanged" class="high">映射已变化</small>
              <small v-else-if="t.state==='assigned'">{{ t.sentAt ? '已通知' : t.lastAction==='approve' ? '待恢复' : '通知待核实' }}</small>
              <small class="priority" :class="t.priority">{{ priorities[t.priority] }}优先</small>
              <small v-if="needsFollowup(t)" class="high" title="超过 24 小时未更新">待跟进</small>
              <span class="space"></span><small>{{ time(t.updatedAt).slice(5) }}</small>
            </div>
            <strong>{{ t.title }}</strong>
            <div class="clip" :title="t.sessionId">{{ projectName(t.projectId) }} {{ t.area }} · {{ t.agent || '未委派' }} {{ t.stage }}
              <span v-if="t.sessionId"> · {{ t.sessionId }}</span>
            </div>
            <div v-if="['step','milestone'].includes(t.lastAction)" class="clip">{{ t.lastDetail }}</div>
            <div class="clip" v-if="t.approvalKind || t.next || t.reportSummary">{{ t.approvalKind ? t.approvalKind + ' · ' : '' }}{{ t.reportSummary || t.next }}</div>
          </button>
          <p v-if="!visible.length" class="empty">当前列表没有任务</p>
        </section>
        <TaskDetail v-if="selected" :key="selected.id" :task="selected" :projects="projects"
          :project-name="projectName(selected.projectId)" :tasks="tasks" @refresh="refresh" @open="openTask"
          @back="openTask()" @follow="openTaskForm(selected)" />
        <section v-else class="panel desk summary">
          <div v-if="recommended && bucket==='all'" class="spotlight">
            <div class="row"><small>下一项推荐 · {{ priorities[recommended.priority] }}优先</small>
              <span class="space"></span><small>{{ projectName(recommended.projectId) }}</small>
            </div>
            <h2>{{ recommended.title }}</h2><p>{{ recommended.goal }}</p>
            <div class="row"><small>{{ recommended.reason || '优先级相同时，先处理较早登记的任务。' }}</small>
              <span class="space"></span><button @click="openTask(recommended.id)">查看任务 →</button>
            </div>
          </div>
          <div v-if="attention.length">
            <h3>{{ bucket === 'queue' ? '等待审批' : '需要关注' }} · {{ attention.length }}</h3>
            <button v-for="task in attention.slice(0,3)" :key="task.id" class="attention" @click="openTask(task.id)">
              <span class="badge" :class="task.state">{{ needsFollowup(task) ? '待跟进' : states[task.state] }}</span>
              <span>{{ task.title }}<small>{{ task.approvalKind || projectName(task.projectId) }}{{ task.next ? ' · ' + task.next : '' }}</small></span>
              <span aria-hidden="true">→</span>
            </button>
          </div>
          <div v-if="bucket === 'done' && visible.length">
            <h3>验收结论</h3>
            <button v-for="task in visible" :key="task.id" class="attention" @click="openTask(task.id)">
              <span class="badge done">报告</span>
              <span>{{ task.reportSummary }}<small>{{ task.title }} · {{ projectName(task.projectId) }}</small></span>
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
          <template v-else-if="!tasks.length && !error">
            <h2>从一个可验收的目标开始</h2>
            <p>手动新建任务，或让主管 Agent 从 Markdown 清单读取待办。尚未确定项目的任务会留在「待我处理」。</p>
            <p>项目会话按里程碑回报，遇到需要登录或授权的步骤时暂停。你可以在审批队列处理请求，在交付报告查看成果与证据。</p>
            <RouterLink to="/access">接入 Agent 并安装 Skill →</RouterLink>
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

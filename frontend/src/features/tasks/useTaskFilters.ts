import { computed, ref, type Ref } from 'vue'
import { executionLabel, inMyQueue, isPersonal, needsOwner, taskStage, type TaskStage } from './presentation'
import type { TaskState, TaskSummary } from './model'

type TaskSort = 'smart' | 'priority' | 'new' | 'old' | 'updated'

const smartStateOrder: TaskState[] = [
  'waiting', 'unrouted', 'review', 'paused', 'running', 'assigned', 'todo', 'done',
]

function matchesTab(task: TaskSummary, tab: string): boolean {
  switch (tab) {
    case 'owner': return needsOwner(task)
    case 'mine': return inMyQueue(task)
    case 'queue': return Boolean(task.approvalKind)
    case 'active': return ['assigned', 'running', 'paused'].includes(task.state)
    case 'done': return task.state === 'done'
    default: return true
  }
}

export function compareTasks(left: TaskSummary, right: TaskSummary, sort: TaskSort): number {
  switch (sort) {
    case 'new': return right.createdAt.localeCompare(left.createdAt)
    case 'old': return left.createdAt.localeCompare(right.createdAt)
    case 'updated': return right.updatedAt.localeCompare(left.updatedAt)
    case 'smart':
      if (needsOwner(left) !== needsOwner(right)) return needsOwner(left) ? -1 : 1
      if (left.requestedAt && right.requestedAt) return left.requestedAt.localeCompare(right.requestedAt)
      return smartStateOrder.indexOf(left.state) - smartStateOrder.indexOf(right.state)
    default: return 0 // Preserve server priority and FIFO order for ties.
  }
}

export function useTaskFilters(tasks: Ref<TaskSummary[]>, projectName: (id: string | null) => string) {
  const bucket = ref('all')
  const state = ref<TaskStage | ''>('')
  const search = ref('')
  const sort = ref<TaskSort>('smart')
  const tabs = computed(() => [
    { key: 'all', title: '全部任务', short: '全部', icon: 'tasks', count: tasks.value.length },
    { key: 'owner', title: '待我处理', short: '待我处理', icon: 'inbox', count: tasks.value.filter(task => matchesTab(task, 'owner')).length },
    { key: 'queue', title: '审批队列', short: '审批', icon: 'decision', count: tasks.value.filter(task => matchesTab(task, 'queue')).length },
    { key: 'active', title: '执行跟踪', short: '跟进', icon: 'progress', count: tasks.value.filter(task => matchesTab(task, 'active')).length },
    { key: 'done', title: '交付报告', short: '报告', icon: 'report', count: tasks.value.filter(task => matchesTab(task, 'done')).length },
  ] as const)

  // Keep the other stages available when one bar is selected.
  const matching = computed(() => {
    const query = search.value.trim().toLowerCase()
    return tasks.value.filter(task => {
      if (!matchesTab(task, bucket.value)) return false
      if (!query) return true
      const fields = [
        task.title, task.id, task.area, task.goal, projectName(task.projectId),
        task.stage, task.next, task.approvalKind, executionLabel(task), task.executionReason,
        task.agent, task.sessionId, task.observedSessionId, task.reportSummary, task.lastDetail,
      ]
      return fields.join(' ').toLowerCase().includes(query)
    })
  })
  const visible = computed(() => matching.value
    .filter(task => !state.value || taskStage(task) === state.value)
    .sort((left, right) => compareTasks(left, right, sort.value)))

  // Display sorting never changes which eligible task is recommended first.
  const recommended = computed(() => {
    const visibleIds = new Set(visible.value.map(task => task.id))
    return tasks.value.find(task => !isPersonal(task) && task.state === 'todo' && (!task.finding || task.finding === 'open') && visibleIds.has(task.id))
  })
  const distribution = computed(() => {
    const counts = new Map<TaskStage, number>()
    for (const task of matching.value) {
      const stage = taskStage(task)
      counts.set(stage, (counts.get(stage) || 0) + 1)
    }
    return counts
  })
  return { bucket, state, search, sort, tabs, matching, visible, recommended, distribution }
}

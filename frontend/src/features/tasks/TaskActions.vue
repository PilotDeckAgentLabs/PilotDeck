<script setup lang="ts">
import { ref, watch } from 'vue'
import type { ProjectOption, TaskDetail, TaskAction, ActionFields } from './model'
import { actions } from './presentation'
import { submitAction } from './api'
import { listTokens, tokenState, type AgentToken } from '../access/api'
import { fields, labels } from './actionFields'
import { useToast } from '../../composables/useToast'

const props = defineProps<{ task: TaskDetail; projects: ProjectOption[] }>()
const emit = defineEmits<{ refresh: []; follow: [] }>()
const toast = useToast()
const busy = ref(false)
const draft = ref<ActionFields>({})
const workers = ref<AgentToken[]>([])
const loadingWorkers = ref(false)
const workersError = ref('')
async function loadWorkers() {
  if (loadingWorkers.value) return
  workers.value = []
  workersError.value = ''
  loadingWorkers.value = true
  try {
    workers.value = (await listTokens()).filter(token =>
      token.role === 'worker' && tokenState(token) === 'active' &&
      (!token.projectId || token.projectId === props.task.projectId))
  } catch (reason) { workersError.value = String(reason) }
  finally { loadingWorkers.value = false }
}
const mode = ref<TaskAction | ''>('')
const version = ref(0)
const recorded = ['claim', 'pause', 'step', 'milestone', 'request', 'deliver']
function title(a: TaskAction) {
  if (a === 'approve') return props.task.pending?.kind === '人工登录' ? '我已完成登录' : '通过'
  if (a === 'deny') return '驳回'
  return (recorded.includes(a) ? '代记 · ' : '') + actions[a]
}
function begin(action: TaskAction) {
  mode.value = action
  version.value = props.task.version
  const t = props.task
  if (action === 'assign') loadWorkers()
  draft.value = action === 'assign' ? { agent:t.agent, sessionId:t.sessionId, workerTokenId:t.workerTokenId || '', workspace:t.workspace, codexProjectId:t.codexProjectId }
    : action === 'revise' && t.report ? { summary:t.report.summary, checks:t.report.checks, followup:t.report.followup }
    : action === 'request' ? { kind:'人工登录' } : {}
}
watch(() => props.task.version, () => {
  if (mode.value && version.value !== props.task.version) {
    mode.value = ''
    toast.warning('任务已更新，请核对最新状态再操作')
  }
})
async function save() {
  if (!mode.value || busy.value) return
  busy.value = true
  try {
    await submitAction(props.task, mode.value, version.value, draft.value)
    mode.value = ''
    emit('refresh')
    toast.success('已记录')
  } catch(e) { toast.error(String(e)); emit('refresh') }
  finally { busy.value = false }
}
</script>

<template>
    <div class="row controls no-print">
      <button v-if="task.report" class="primary" @click="emit('follow')">＋ 后续任务</button>
      <button v-for="(action,i) in task.availableActions" :key="action" :class="{primary: !i && !task.report}" @click="begin(action)">
        {{ title(action) }}
      </button>
    </div>
    <form v-if="mode" class="no-print" @submit.prevent="save">
      <h3>{{ title(mode) }}</h3>
      <small v-if="recorded.includes(mode)">仅代记已收到的真实回报。此操作不会启动外部会话。</small>
      <small v-if="mode==='assign'">此处登记接收方。经授权发送委派单后，等待对方确认领取。</small>
      <small v-if="mode==='recall'">需另行确认外部执行已停止，避免重复派发。</small>
      <p v-if="mode==='approve' || mode==='deny'">{{ task.pending?.detail }} · {{ task.pending?.id }}</p>
      <label v-for="key in fields[mode]" :key="key">{{ labels[key] }}
        <select v-if="key==='projectId'" required v-model="draft[key]">
          <option v-for="p in projects" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
        <template v-else-if="key==='workerTokenId'">
          <select v-model="draft.workerTokenId" :disabled="loadingWorkers || !!workersError">
            <option value="">不绑定 · 按项目与会话核对</option>
            <option v-for="worker in workers" :key="worker.id" :value="worker.id">
              {{ worker.name }} · {{ worker.id.slice(0,8) }}
            </option>
          </select>
          <small v-if="workersError" role="alert">{{ workersError }} · 请重新点击登记委派</small>
          <small v-else-if="loadingWorkers">正在加载有效身份…</small>
          <small v-else-if="draft.workerTokenId && !workers.some(w => w.id === draft.workerTokenId)">原绑定不可用，请重新选择。</small>
          <small v-else-if="draft.workerTokenId">只有绑定的执行方能直接领取与回报，主管和管理员仍可代记。</small>
          <small v-else>不绑定时，同范围的其他执行方凭会话 ID 也可领取。<RouterLink to="/access">管理 Token →</RouterLink></small>
        </template>
        <textarea v-else-if="['detail','summary','checks','result','work','artifact','verification'].includes(key)" v-model="draft[key]"></textarea>
        <input v-else v-model="draft[key]">
      </label>
      <div class="row"><button type="button" @click="mode=''">取消</button>
        <button class="primary" :disabled="busy || (mode==='assign' && (loadingWorkers || !!workersError))">{{ mode==='approve' ? '确认通过本次申请' : mode==='deny' ? '确认驳回本次申请' : '确认' + actions[mode] }}</button></div>
    </form>
</template>

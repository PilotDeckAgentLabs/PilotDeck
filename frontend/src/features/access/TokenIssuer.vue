<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useAuthStore } from '../../stores/auth'
import type { ProjectOption } from '../tasks/model'
import { issueToken, type AgentToken, type TokenPolicy } from './api'

const auth = useAuthStore()
const props = defineProps<{ projects: ProjectOption[]; projectId?: string }>()
const emit = defineEmits<{ issued: [metadata: AgentToken]; saved: [] }>()
const dialog = ref<HTMLDialogElement>()
const copyButton = ref<HTMLButtonElement>()
const deadlineField = ref<HTMLInputElement>()
const name = ref('')
const role = ref<TokenPolicy['role']>('worker')
const scope = ref('')
const validity = ref('30')
const deadline = ref('')
const secret = ref('')
const message = ref('')
const busy = ref(false)
function clearSecret() {
  secret.value = ''
  dialog.value?.close()
}
onMounted(() => window.addEventListener('pagehide', clearSecret))
onUnmounted(() => window.removeEventListener('pagehide', clearSecret))

function open() {
  name.value = message.value = deadline.value = ''
  scope.value = props.projectId || ''
  role.value = 'worker'
  validity.value = '30'
  dialog.value?.showModal()
}

async function submit() {
  if (busy.value || secret.value) return
  if (!name.value || !scope.value) {
    message.value = !name.value ? '请输入 Agent 名称。' : '请选择授权的项目范围。'
    return
  }
  const expires = validity.value === 'custom' ? Date.parse(deadline.value)
    : Date.now() + Number(validity.value) * 86_400_000
  if (validity.value !== 'never' && !(expires > Date.now())) {
    message.value = '请设置未来的到期时间。'
    deadlineField.value?.focus()
    return
  }
  message.value = ''
  busy.value = true
  try {
    const { token, ...metadata } = await issueToken({
      name: name.value, role: role.value,
      projectId: scope.value === '*' ? null : scope.value,
      expiresAt: validity.value === 'never' ? null : new Date(expires).toISOString(),
    })
    // The credential lives only in this dialog. Never include it in the list or toast.
    if (dialog.value?.open) secret.value = token
    emit('issued', metadata)
    await nextTick()
    copyButton.value?.focus()
  } catch (error) {
    message.value = (error instanceof Error ? error.message : '创建失败') + '。若响应中断，请先刷新列表核实创建结果。'
  } finally {
    busy.value = false
  }
}

async function copySecret() {
  try {
    await navigator.clipboard.writeText(secret.value)
    message.value = '已复制，请在配置后清理剪贴板。'
  } catch { message.value = '请手动选择并复制令牌。' }
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" aria-labelledby="issuer-heading" @close="secret = ''" @cancel="busy && $event.preventDefault()">
    <template v-if="secret">
      <h2 id="issuer-heading">请保存 Token</h2>
      <p>{{ name }} 的令牌只显示一次。请保存到凭据管理器，勿粘贴到聊天或笔记。遗失后请吊销并重新创建。</p>
      <code class="secret">{{ secret }}</code>
      <p role="status">{{ message || '保存后，继续安装 Skill 并验证身份。' }}</p>
      <div class="buttons">
        <button ref="copyButton" type="button" @click="copySecret">复制 Token</button>
        <button type="button" class="primary" @click="clearSecret(); emit('saved')">已保存，关闭</button>
      </div>
    </template>
    <form v-else @submit.prevent="submit" @input="message=''">
      <h2 id="issuer-heading">创建 API Token</h2>
      <label>名称<input v-model.trim="name" required maxlength="80" placeholder="例如，社区运营执行方" autofocus></label>
      <label>角色
        <select v-model="role">
          <option value="worker">执行方</option>
          <option value="supervisor">主管</option>
        </select>
      </label>
      <small v-if="role === 'worker'">领取任务并回报进度。委派时可绑定此 Token。</small>
      <small v-else>可建任务、委派、代记与验收。审批仍由{{ auth.isCloud ? '你' : '管理员' }}决定。</small>
      <label>项目范围
        <select v-model="scope" required>
          <option value="" disabled>选择授权范围</option>
          <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
          <option value="*">{{ auth.isCloud ? '此账号的全部项目' : '全部项目' }}（含未来项目）</option>
        </select>
      </label>
      <small v-if="!projects.length">暂无项目。只授权单个项目时，请先<RouterLink to="/projects">前往创建项目</RouterLink>。</small>
      <small v-if="scope === '*'" class="warning">
        此授权覆盖{{ auth.isCloud ? '此账号' : '' }}现有和未来的全部项目。<template v-if="role === 'supervisor'">{{ auth.isCloud ? '主管' : '全局主管' }}还能管理项目并调用旧版 Agent 接口。</template>
      </small>
      <label>有效期
        <select v-model="validity">
          <option value="7">7 天</option>
          <option value="30">30 天</option>
          <option value="90">90 天</option>
          <option value="custom">指定到期时间</option>
          <option value="never">长期有效</option>
        </select>
      </label>
      <label v-if="validity === 'custom'">到期时间（本地）<input ref="deadlineField" type="datetime-local" v-model="deadline" required></label>
      <small v-if="validity==='never'" class="warning">此授权不会自动过期，停用 Agent 时请手动吊销。</small>
      <p v-if="message" role="alert">{{ message }}</p>
      <div class="buttons">
        <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="busy">{{ busy ? '创建中…' : '确认创建' }}</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
label { display: grid; gap: 6px; margin-top: 16px; font-weight: 600 }
label :is(input,select) { font-weight: 400; width: 100% }
small { display: block; margin-top: 6px; color: var(--muted); font-size: 13px; text-wrap: pretty }
.warning { color: var(--priority-high-text); background: var(--priority-high-bg); padding: 7px 10px; border-radius: 8px }
.secret { display: block; padding: 14px; background: var(--bg-secondary); border-radius: 10px; user-select: all }
@media print { dialog { display: none !important } }
</style>

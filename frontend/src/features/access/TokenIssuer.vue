<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import type { ProjectOption } from '../tasks/model'
import { issueToken, type AgentToken, type TokenPolicy } from './api'

defineProps<{ projects: ProjectOption[] }>()
const emit = defineEmits<{ issued: [metadata: AgentToken] }>()
const dialog = ref<HTMLDialogElement>()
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
  name.value = message.value = deadline.value = scope.value = ''
  role.value = 'worker'
  validity.value = '30'
  dialog.value?.showModal()
}

async function submit() {
  if (busy.value || secret.value) return
  const expires = validity.value === 'custom' ? Date.parse(deadline.value)
    : Date.now() + Number(validity.value) * 86_400_000
  if (validity.value !== 'never' && !(expires > Date.now())) {
    message.value = '请设置未来的到期时间。'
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
  } catch (error) {
    message.value = String(error) + '。若响应中断，请先刷新列表核实创建结果。'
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
      <p>{{ name }} 的令牌仅显示一次。关闭后无法再次查看，如遗失请吊销并重新创建。</p>
      <code class="secret">{{ secret }}</code>
      <p role="status">{{ message }}</p>
      <div class="buttons">
        <button type="button" @click="copySecret">复制 Token</button>
        <button type="button" class="primary" @click="dialog?.close()">已保存，关闭</button>
      </div>
    </template>
    <form v-else @submit.prevent="submit">
      <h2 id="issuer-heading">创建 API Token</h2>
      <label>名称<input v-model.trim="name" required maxlength="80" placeholder="例如，社区运营执行方" autofocus></label>
      <label>角色
        <select v-model="role">
          <option value="worker">执行方</option>
          <option value="supervisor">主管</option>
        </select>
      </label>
      <small>{{ role === 'worker' ? '领取与回报指定项目和会话的任务。建议在委派时绑定此 Token。' : '可创建任务、委派、代记与验收。人工审批仍由管理员决定。' }}</small>
      <label>项目范围
        <select v-model="scope" required>
          <option value="" disabled>选择授权范围</option>
          <option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option>
          <option value="*">全部项目（含未来项目）</option>
        </select>
      </label>
      <small v-if="role === 'supervisor' && scope === '*'" class="warning">全局主管还能管理项目和调用旧版 Agent 接口。请确认需要跨项目权限。</small>
      <label>有效期
        <select v-model="validity">
          <option value="7">7 天</option>
          <option value="30">30 天</option>
          <option value="90">90 天</option>
          <option value="custom">指定到期时间</option>
          <option value="never">长期有效</option>
        </select>
      </label>
      <label v-if="validity === 'custom'">到期时间（本地）<input type="datetime-local" v-model="deadline" required></label>
      <p v-if="message" role="alert">{{ message }}</p>
      <div class="buttons">
        <button type="button" :disabled="busy" @click="dialog?.close()">取消</button>
        <button class="primary" :disabled="busy || !name || !scope">{{ busy ? '创建中…' : '确认创建' }}</button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
label { display: grid; gap: 5px; margin-top: 16px }
small { display: block; margin-top: 5px; color: var(--text-secondary) }
.warning { color: var(--priority-high-text) }
.secret { display: block; padding: 14px; background: var(--bg-secondary); border-radius: 10px; user-select: all }
@media print { dialog { display: none !important } }
</style>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { changePassword, linkGoogle, setPassword, unlinkGoogle } from '../api/auth'
import { ApiError } from '../api/http'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import PasswordFields from './PasswordFields.vue'

defineEmits<{ close: [] }>()
const auth = useAuthStore()
const toast = useToast()
const dialog = ref<HTMLDialogElement>()
type Mode = 'password' | 'link' | 'unlink'
const mode = ref<Mode>('password')
const hasPassword = computed(() => auth.user?.hasPassword !== false)
const googleLinked = computed(() => auth.user?.googleLinked)
const action = computed(() => {
  if (mode.value === 'link') return '继续前往 Google'
  if (mode.value === 'unlink') return '确认解除绑定'
  return hasPassword.value ? '修改密码' : '设置密码'
})
const currentPassword = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

onMounted(() => dialog.value?.showModal())

function switchMode(next: Mode) {
  currentPassword.value = password.value = error.value = ''
  mode.value = next
  nextTick(() => dialog.value?.querySelector<HTMLInputElement>('#current-password')?.focus())
}

async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (mode.value === 'link') {
      const url = await linkGoogle(currentPassword.value)
      currentPassword.value = ''
      window.location.assign(url)
      return
    }
    const user = mode.value === 'unlink'
      ? await unlinkGoogle(currentPassword.value)
      : hasPassword.value
        ? await changePassword(currentPassword.value, password.value)
        : await setPassword(password.value)
    if (user.libraryId !== auth.user?.libraryId || user.id !== auth.user?.id) return auth.restartSession()
    const message = mode.value === 'unlink' ? '已解除 Google 绑定' : hasPassword.value ? '密码已修改' : '密码已设置'
    auth.setUser(user)
    auth.notifySessionChange()
    dialog.value?.close()
    toast.success(message)
  } catch (reason) {
    error.value = reason instanceof ApiError && reason.statusCode ? reason.message : '暂时无法完成操作，请稍后重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" aria-labelledby="account-heading" @close="$emit('close')" @cancel="busy && $event.preventDefault()">
      <h2 id="account-heading">{{ mode === 'link' ? '绑定 Google' : mode === 'unlink' ? '解除 Google 绑定' : '我的账号' }}</h2>
      <p>{{ auth.user?.email }}</p>
      <section v-if="mode === 'password' && googleLinked !== undefined" class="provider">
        <div>
          <strong>Google 登录</strong>
          <span :class="{ linked: googleLinked }">{{ googleLinked ? '已绑定' : '未绑定' }}</span>
        </div>
        <button v-if="hasPassword" :disabled="busy" @click="switchMode(googleLinked ? 'unlink' : 'link')">
          {{ googleLinked ? '解除绑定' : '绑定 Google' }}
        </button>
      </section>
      <p v-if="mode === 'link'">请先验证 PilotDeck 密码，再选择与上方邮箱一致的 Google 账号。</p>
      <p v-else-if="mode === 'unlink'">解除后请用邮箱和 PilotDeck 密码登录。已有项目和任务会保留。</p>
      <p v-else-if="!hasPassword">请在使用 Google 登录后 5 分钟内设置密码。设置后可以用邮箱登录，也可以解除 Google 绑定。</p>
      <form :key="mode" class="auth-form" @submit.prevent="save" @input="error = ''">
        <input type="hidden" :value="auth.user?.email" autocomplete="username" />
        <PasswordFields v-if="hasPassword" id="current-password" v-model="currentPassword"
          :label="mode === 'password' ? '当前密码' : 'PilotDeck 密码'" :disabled="busy" />
        <PasswordFields v-if="mode === 'password'" id="new-password" v-model="password"
          confirm-id="confirm-new-password" label="新密码" :disabled="busy" />
        <div v-if="error" class="error-message" role="alert">{{ error }}</div>
        <div class="actions">
          <button type="button" class="cancel" :disabled="busy"
            @click="mode === 'password' ? dialog?.close() : switchMode('password')">取消</button>
          <button type="submit" class="auth-submit" :disabled="busy">{{ busy ? '请稍候…' : action }}</button>
        </div>
      </form>
    </dialog>
  </Teleport>
</template>

<style scoped>
dialog {
  color: var(--text-primary);
  background: var(--card-bg);
  width: min(436px, 94vw);
  padding: clamp(20px, 5vw, 32px);
  border: 1px solid var(--card-border);
  border-radius: var(--border-radius);
  box-shadow: var(--shadow-lg);
}
dialog::backdrop { background: rgb(16 22 44 / 40%); backdrop-filter: blur(3px) }
h2 { margin: 0; font-size: 22px }
p { margin: 2px 0 20px; color: var(--text-secondary); font-size: 14px; overflow-wrap: anywhere }
.provider {
  display: flex; align-items: center; justify-content: space-between; gap: 4px 12px; flex-wrap: wrap;
  padding-block: 10px; margin-bottom: 18px; border-block: 1px solid var(--border-color); font-size: 14px;
}
.provider span { margin-left: 8px; font-size: 13px; color: var(--text-secondary) }
.provider .linked { color: var(--status-completed-text) }
.provider button {
  padding: 8px; border: none; border-radius: 8px; color: var(--accent);
  background: none; font: inherit; font-weight: 600;
}
.provider button:hover { background: var(--wash) }
.actions { display: flex; gap: 12px; margin-top: 4px }
.actions .auth-submit { margin: 0; padding-inline: 8px }
.cancel {
  flex: 0 0 32%; font-size: 15px; background: var(--bg-color); color: var(--text-secondary);
  border-radius: 9px; border: 1px solid var(--border-color);
}
.cancel:hover { background: var(--bg-secondary) }
@media print { dialog { display: none !important } }
</style>

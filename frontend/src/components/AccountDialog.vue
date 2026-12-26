<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { changePassword } from '../api/auth'
import { ApiError } from '../api/http'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import PasswordFields from './PasswordFields.vue'

defineEmits<{ close: [] }>()
const auth = useAuthStore()
const toast = useToast()
const dialog = ref<HTMLDialogElement>()
const currentPassword = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')

onMounted(() => dialog.value?.showModal())

async function save() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const user = await changePassword(currentPassword.value, password.value)
    if (user.libraryId !== auth.user?.libraryId || user.id !== auth.user?.id) return auth.restartSession()
    auth.setUser(user)
    auth.notifySessionChange()
    dialog.value?.close()
    toast.success('密码已修改')
  } catch (reason) {
    error.value = reason instanceof ApiError && reason.statusCode ? reason.message : '暂时无法修改密码，请稍后重试。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <dialog ref="dialog" aria-labelledby="account-heading" @close="$emit('close')" @cancel="busy && $event.preventDefault()">
      <h2 id="account-heading">我的账号</h2>
      <p>{{ auth.user?.email }}</p>
      <form class="auth-form" @submit.prevent="save" @input="error = ''">
        <input type="hidden" :value="auth.user?.email" autocomplete="username" />
        <PasswordFields id="current-password" v-model="currentPassword" label="当前密码" :disabled="busy" />
        <PasswordFields id="new-password" v-model="password" confirm-id="confirm-new-password" label="新密码" :disabled="busy" />
        <div v-if="error" class="error-message" role="alert">{{ error }}</div>
        <div class="actions">
          <button type="button" class="cancel" :disabled="busy" @click="dialog?.close()">取消</button>
          <button type="submit" class="auth-submit" :disabled="busy">{{ busy ? '正在修改…' : '修改密码' }}</button>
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
.actions { display: flex; gap: 12px; margin-top: 4px }
.actions .auth-submit { margin: 0 }
.cancel {
  flex: 0 0 32%; font-size: 15px; background: var(--bg-color); color: var(--text-secondary);
  border-radius: 9px; border: 1px solid var(--border-color);
}
.cancel:hover { background: var(--bg-secondary) }
@media print { dialog { display: none !important } }
</style>

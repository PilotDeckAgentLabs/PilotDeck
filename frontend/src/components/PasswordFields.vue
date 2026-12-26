<script setup lang="ts">
import { ref, watch, watchEffect } from 'vue'

const props = defineProps<{
  id: string
  label: string
  confirmId?: string
  disabled: boolean
}>()
const password = defineModel<string>({ required: true })
const confirmation = ref('')
const revealed = ref(false)
const passwordInput = ref<HTMLInputElement>()
const confirmInput = ref<HTMLInputElement>()

watch(() => props.disabled, () => { revealed.value = false })
watchEffect(() => {
  const length = Array.from(password.value).length
  const invalid = props.confirmId && length && (length < 12 || length > 128 || !password.value.trim())
  passwordInput.value?.setCustomValidity(invalid ? '请使用 12 至 128 个字符，不能全为空格。' : '')
  confirmInput.value?.setCustomValidity(confirmation.value && password.value !== confirmation.value
    ? '两次输入的密码不一致，请重新输入。' : '')
})
</script>

<template>
  <div class="form-group">
    <div class="password-label">
      <label :for="id" class="form-label">{{ label }}</label>
      <slot />
    </div>
    <div class="password-field">
      <input :id="id" ref="passwordInput" v-model="password" :type="revealed ? 'text' : 'password'"
        class="form-input" :placeholder="confirmId ? '12 至 128 个字符' : '请输入' + label"
        :autocomplete="confirmId ? 'new-password' : 'current-password'" required :disabled="disabled" />
      <button type="button" :aria-pressed="revealed" :aria-label="'显示' + label"
        :disabled="disabled" @click="revealed = !revealed">
        {{ revealed ? '隐藏' : '显示' }}
      </button>
    </div>
  </div>
  <div v-if="confirmId" class="form-group">
    <label :for="confirmId" class="form-label">确认{{ label }}</label>
    <input :id="confirmId" ref="confirmInput" v-model="confirmation" type="password" class="form-input"
      :placeholder="'请再次输入' + label" autocomplete="new-password" required :disabled="disabled" />
  </div>
</template>

<style scoped>
.password-label { display: flex; align-items: center; justify-content: space-between }
.password-field { position: relative }
.password-field input { padding-right: 68px }
.password-field button {
  font-family: inherit;
  font-size: 14px;
  border-radius: 7px;
  position: absolute;
  inset: 2px 2px 2px auto;
  padding: 0 13px;
  background: none;
  border: none;
  color: var(--accent);
  font-weight: 600;
  cursor: pointer;
}
.password-field button:hover { background: var(--wash) }
</style>

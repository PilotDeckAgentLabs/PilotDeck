<template>
  <main class="login-page">
    <div class="login-container">
      <header class="login-header">
        <div class="brand"><FlightScene /><img src="/res/icon-black.png" alt=""><span>PilotDeck</span></div>
        <h1 class="login-title">登录工作台</h1>
        <p class="login-subtitle">跟进 Agent 任务、处理审批、验收成果。</p>
        <p v-if="destination" class="destination">登录后继续查看{{ destination }}</p>
      </header>

      <form class="login-form" @submit.prevent="handleLogin" @input="errorMessage=''">
        <div class="form-group">
          <label for="username" class="form-label">用户名</label>
          <input
            id="username"
            v-model="username"
            type="text"
            class="form-input"
            placeholder="请输入用户名"
            required
            autocomplete="username"
            :disabled="isLoading"
          />
        </div>

        <div class="form-group">
          <label for="password" class="form-label">密码</label>
          <div class="password-field">
            <input
              id="password"
              v-model="password"
              :type="showPassword ? 'text' : 'password'"
              class="form-input"
              placeholder="请输入密码"
              required
              autocomplete="current-password"
              :disabled="isLoading"
            />
            <button type="button" :aria-pressed="showPassword" aria-label="显示密码" :disabled="isLoading" @click="showPassword = !showPassword">
              {{ showPassword ? '隐藏' : '显示' }}
            </button>
          </div>
        </div>

        <div v-if="errorMessage" class="error-message" role="alert">
          {{ errorMessage }}
        </div>

        <button
          type="submit"
          class="login-button"
          :disabled="isLoading"
        >
          <span v-if="!isLoading">登录 <DeckIcon name="arrow" /></span>
          <span v-else>登录中...</span>
        </button>
      </form>

      <div class="login-footer">
        <p class="hint">使用管理员分配的账号。Agent 通过独立 Token 接入。</p>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { isTaskView } from '../features/tasks/model'
import { useAuthStore } from '../stores/auth'
import { login } from '../api/auth'
import FlightScene from '../components/FlightScene.vue'
import DeckIcon from '../components/DeckIcon.vue'
import { ApiError } from '../api/http'

const router = useRouter()
const authStore = useAuthStore()
const route = useRoute()
const pages = { tasks: '任务中心', projects: '项目', workspaces: '工作空间', access: 'Agent 接入' }
const page = computed(() => {
  const name = route.query.page
  return typeof name === 'string' && Object.prototype.hasOwnProperty.call(pages, name)
    ? name as keyof typeof pages : undefined
})
const destination = computed(() => {
  if (!page.value) return ''
  if (page.value === 'tasks') return route.query.task ? '这项任务' : ''
  return pages[page.value]
})
const showPassword = ref(false)

const username = ref('')
const password = ref('')
const errorMessage = ref('')
const isLoading = ref(false)

async function handleLogin() {
  if (isLoading.value) return
  if (!username.value.trim() || !password.value.trim()) {
    errorMessage.value = '请输入用户名和密码'
    return
  }

  errorMessage.value = ''
  isLoading.value = true

  try {
    const user = await login({
      username: username.value,
      password: password.value,
    })

    authStore.setUser(user)
    password.value = ''
    const query: Record<string, string> = {}
    const view = route.query.view
    if (page.value === 'tasks' && isTaskView(view)) query.view = view
    for (const key of ['project', 'task']) {
      const value = route.query[key]
      if (typeof value === 'string' && value.length <= 200) query[key] = value
    }
    await router.replace(authStore.isOwner && page.value ? { name: page.value, query } : '/')
  } catch (error) {
    showPassword.value = false
    errorMessage.value = error instanceof ApiError && error.statusCode === 401
      ? '用户名或密码不正确，请核对后重试。'
      : '暂时无法登录，请检查网络和服务状态后重试。'
  } finally {
    isLoading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  min-height: 100svh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: clamp(14px, 3vw, 28px);
  color: var(--text-primary);
  background: radial-gradient(ellipse at 50% 0%, var(--wash), transparent 66%), var(--bg-gradient);
}

.login-container {
  width: 100%;
  max-width: 436px;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--border-radius);
  --inset: clamp(22px, 5vw, 38px);
  overflow: hidden;
  padding-bottom: var(--inset);
  box-shadow: var(--shadow-sm), 0 20px 60px -32px color-mix(in srgb, var(--accent) 28%, transparent);
}

.login-header {
  text-align: center;
  margin-bottom: 24px;
}

.brand {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  min-height: 94px;
  padding-inline: calc(var(--inset) - 4px);
  background: var(--wash);
  gap: 8px;
  letter-spacing: -.035em;
  font-size: 21px;
  font-weight: 800;
  margin-bottom: 24px;
}
.brand .overview-sky {
  z-index: -1; width: 69%; height: 100%;
  mask-image: linear-gradient(90deg,transparent 2%,black 43%);
}
@media (max-width: 415px) {
  .brand { padding-left: 16px; font-size: 19px; min-height: 80px }
  .brand .overview-sky { width: 61%; mask-image: linear-gradient(90deg,transparent,black 46%) }
}
.brand img { width: 38px; height: 38px; object-fit: contain; mix-blend-mode: multiply }
.login-form, .login-footer { margin-inline: var(--inset) }
.login-title, .login-subtitle { padding-inline: 14px }
.destination {
  display: inline-block;
  color: var(--accent);
  background: var(--wash);
  font-weight: 550;
  font-size: 13px;
  padding: 4px 12px;
  border-radius: 20px;
  margin: 12px 0 0;
}
[data-theme="dark"] .brand img { filter: invert(1); mix-blend-mode: screen }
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
.login-page button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }

.login-title {
  margin: 0;
  font-size: 26px;
  font-weight: 800;
  color: var(--text-primary);
  letter-spacing: -0.02em;
}

.login-subtitle {
  text-wrap: balance;
  margin: 0.5rem 0 0;
  font-size: 0.875rem;
  color: var(--text-secondary);
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.form-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-primary);
}

.form-input {
  width: 100%;
  padding: 0.75rem 1rem;
  font-size: 1rem;
  color: var(--text-primary);
  background: var(--card-bg);
  border: 1px solid var(--border-color);
  border-radius: 9px;
  transition: border-color .15s, box-shadow .15s;
  font-family: inherit;
}

.form-input:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--wash);
}

.form-input:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.form-input::placeholder {
  color: var(--text-muted);
}

.error-message {
  padding: 0.75rem 1rem;
  font-size: 0.875rem;
  color: var(--priority-urgent-text);
  background: var(--priority-urgent-bg);
  border: 1px solid rgba(239, 68, 68, 0.2);
  border-radius: var(--border-radius-sm);
}

.login-button span { display: inline-flex; align-items: center; gap: 7px }
.login-button {
  margin-top: 4px;
  width: 100%;
  padding: 0.875rem 1.5rem;
  font-size: 1rem;
  font-weight: 600;
  color: var(--accent-on);
  background: var(--accent);
  border: none;
  border-radius: 9px;
  cursor: pointer;
  transition: filter .15s, box-shadow .15s;
  font-family: inherit;
}

.login-button:hover:not(:disabled) {
  filter: brightness(.92);
  box-shadow: var(--shadow-sm);
}

.login-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.login-footer {
  margin-top: 22px;
  padding-top: 18px;
  border-top: 1px solid var(--border-color);
  text-align: center;
}

.hint {
  text-wrap: balance;
  margin: 0;
  font-size: 0.8125rem;
  color: var(--muted);
}

@media (max-height: 680px) {
  .brand, .login-header { margin-bottom: 16px }
  .brand { min-height: 68px }
  .login-form { gap: 12px }
  .login-footer { margin-top: 16px; padding-top: 12px }
}
</style>

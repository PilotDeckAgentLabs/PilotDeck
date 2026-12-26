<template>
  <div class="login-page">
    <div class="login-container">
      <header class="login-header">
        <div class="brand"><img src="/res/icon-black.png" alt="">PilotDeck</div>
        <h1 class="login-title">登录工作台</h1>
        <p class="login-subtitle">跟进 Agent 任务，处理审批，查看交付成果。</p>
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
          <span v-if="!isLoading">登录</span>
          <span v-else>登录中...</span>
        </button>
      </form>

      <div class="login-footer">
        <p class="hint">请使用管理员分配的账号。Agent 使用独立 Token 接入。</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { login } from '../api/auth'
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
    if (page.value === 'tasks' && (view === 'all' || view === 'owner' || view === 'unassigned')) query.view = view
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
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: var(--bg-gradient);
}

.login-container {
  width: 100%;
  max-width: 420px;
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: var(--border-radius);
  padding: clamp(24px, 5vw, 38px);
  box-shadow: var(--shadow-md);
}

.login-header {
  text-align: center;
  margin-bottom: 24px;
}

.brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  font-size: 20px;
  font-weight: 800;
  margin-bottom: 24px;
}
.brand img { width: 34px }
.destination { font-size: 13px; margin: 8px 0 0; color: var(--accent) }
[data-theme="dark"] .brand img { filter: invert(1) }
.password-field { position: relative }
.password-field input { padding-right: 68px }
.password-field button {
  position: absolute;
  inset: 2px 2px 2px auto;
  padding: 0 13px;
  background: none;
  border: none;
  color: var(--accent);
  font-weight: 600;
  cursor: pointer;
}
.login-page button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }

.login-title {
  margin: 0;
  font-size: 26px;
  font-weight: 800;
  color: var(--text-primary);
  letter-spacing: -0.02em;
}

.login-subtitle {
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
  color: var(--text-secondary);
}

.form-input {
  width: 100%;
  padding: 0.75rem 1rem;
  font-size: 1rem;
  color: var(--text-primary);
  background: var(--bg-color);
  border: 1px solid var(--border-color);
  border-radius: var(--border-radius-sm);
  transition: all 0.2s;
  font-family: inherit;
}

.form-input:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--primary-glow);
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

.login-button {
  width: 100%;
  padding: 0.875rem 1.5rem;
  font-size: 1rem;
  font-weight: 600;
  color: var(--card-bg);
  background: var(--accent);
  border: none;
  border-radius: var(--border-radius-sm);
  cursor: pointer;
  transition: all 0.2s;
  font-family: inherit;
}

.login-button:hover:not(:disabled) {
  filter: brightness(.92);
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.login-button:active:not(:disabled) {
  transform: translateY(0);
}

.login-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

.login-footer {
  margin-top: 24px;
  text-align: center;
}

.hint {
  text-wrap: balance;
  margin: 0;
  font-size: 0.8125rem;
  color: var(--text-secondary);
}
</style>

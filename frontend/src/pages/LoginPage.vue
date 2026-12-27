<template>
  <main class="login-page">
    <div class="login-container">
      <header class="login-header">
        <div class="brand">
          <FlightScene /><img src="/res/icon-black.png" alt=""><span>PilotDeck</span>
          <small v-if="cloud">Cloud</small>
        </div>
        <h1 class="login-title">{{ heading }}</h1>
        <p class="login-subtitle">{{ subtitle }}</p>
        <p v-if="mode === 'login' && destination" class="destination">登录后继续查看{{ destination }}</p>
      </header>

      <div v-if="!config" class="config-status" role="status">
        <template v-if="errorMessage">
          {{ errorMessage }} <button class="text-action" @click="loadConfig">重试</button>
        </template>
        <template v-else>正在加载…</template>
      </div>
      <form v-else class="auth-form login-form" @submit.prevent="submit" @input="errorMessage = googleMessage = ''">
        <div v-if="googleMessage" class="error-message" role="alert">{{ googleMessage }}</div>
        <template v-if="cloud && config.googleLogin && mode !== 'reset'">
          <button type="button" class="google-button" :disabled="busy" @click="continueWithGoogle">
            <img src="/res/google-g.png" width="20" height="20" alt="">
            {{ openingGoogle ? '正在前往 Google…' : mode === 'login' ? '使用 Google 登录' : '使用 Google 注册' }}
          </button>
          <div class="separator">或使用邮箱{{ mode === 'login' ? '登录' : '注册' }}</div>
        </template>
        <div class="form-group">
          <label for="username" class="form-label">{{ cloud ? '邮箱' : '用户名' }}</label>
          <input id="username" ref="identity" v-model="username" :type="cloud ? 'email' : 'text'"
            class="form-input" :placeholder="cloud ? '请输入邮箱地址' : '请输入用户名'"
            required autocomplete="username" :disabled="busy" />
        </div>

        <div v-if="needsCode" class="form-group">
          <label for="code" class="form-label">邮箱验证码</label>
          <div class="code-field">
            <input id="code" ref="verification" v-model="code" inputmode="numeric" autocomplete="one-time-code"
              class="form-input" pattern="[0-9]{6}" maxlength="6" placeholder="6 位数字" required :disabled="busy" />
            <button type="button" :disabled="busy || cooldown > 0" @click="sendCode">
              {{ sending ? '发送中…' : cooldown ? cooldown + ' 秒后重发' : '发送验证码' }}
            </button>
          </div>
        </div>
        <p v-if="notice" class="notice" role="status">{{ notice }}</p>

        <PasswordFields :key="mode" id="password" v-model="password" :label="mode === 'reset' ? '新密码' : '密码'"
          :confirm-id="mode === 'login' ? undefined : 'confirm-password'" :disabled="busy">
          <button v-if="mode === 'login' && cloud && config.passwordReset" type="button"
            class="text-action" :disabled="busy" @click="switchMode('reset')">忘记密码</button>
        </PasswordFields>

        <div v-if="errorMessage" class="error-message" role="alert">{{ errorMessage }}</div>
        <button type="submit" class="auth-submit login-button" :disabled="busy">
          <span>{{ submitting ? '正在' + action + '…' : action }} <DeckIcon name="arrow" /></span>
        </button>
      </form>

      <div v-if="config" class="login-footer">
        <p v-if="!cloud" class="hint">使用管理员分配的账号。Agent 通过独立 Token 接入。</p>
        <p v-else-if="mode === 'login' && config.registrationOpen === false" class="hint">
          暂未开放注册，已有账号可直接登录。
        </p>
        <p v-else-if="mode === 'login'" class="hint">
          还没有账号？<button class="text-action" :disabled="busy" @click="switchMode('register')">注册账号</button>
        </p>
        <button v-else class="text-action" :disabled="busy" @click="switchMode('login')">返回登录</button>
      </div>
    </div>
  </main>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { loginDestination, loginPages, rememberGoogleDestination } from '../router/loginDestination'
import { useAuthStore } from '../stores/auth'
import { getAuthConfig, login, register, resetPassword, sendVerificationCode, startGoogle, type AuthConfig } from '../api/auth'
import FlightScene from '../components/FlightScene.vue'
import PasswordFields from '../components/PasswordFields.vue'
import DeckIcon from '../components/DeckIcon.vue'
import { ApiError } from '../api/http'

const router = useRouter()
const authStore = useAuthStore()
const route = useRoute()
const target = computed(() => loginDestination(route.query))
const destination = computed(() => {
  if (!target.value) return ''
  if (target.value.name === 'tasks') return target.value.query.task ? '这项任务' : ''
  return loginPages[target.value.name]
})

type Mode = 'login' | 'register' | 'reset'
const config = ref<AuthConfig>()
const mode = ref<Mode>('login')
const cloud = computed(() => config.value?.mode === 'cloud')
const needsCode = computed(() => mode.value === 'reset' || (mode.value === 'register' && config.value?.emailVerification))
const heading = computed(() => ({ login: '登录工作台', register: '注册账号', reset: '重置密码' })[mode.value])
const action = computed(() => ({ login: '登录', register: '创建账号', reset: '重置密码' })[mode.value])
const subtitle = computed(() => ({
  login: '跟进 Agent 任务、处理审批、验收成果。',
  register: '每个账号都有独立的项目和任务。',
  reset: '使用注册邮箱接收验证码，设置新密码。',
})[mode.value])

const identity = ref<HTMLInputElement>()
const verification = ref<HTMLInputElement>()
const username = ref('')
const password = ref('')
const code = ref('')
const errorMessage = ref('')
const googleMessage = ref('')
const notice = ref('')
const submitting = ref(false)
const sending = ref(false)
const openingGoogle = ref(false)
const busy = computed(() => submitting.value || sending.value || openingGoogle.value)

async function loadConfig() {
  errorMessage.value = ''
  try {
    config.value = await getAuthConfig()
    const feedback = authStore.loginMessage
    if (cloud.value && feedback) {
      const hint = config.value.registrationOpen === false ? '' : feedback.registrationHint
      googleMessage.value = feedback.text + (hint || '')
    }
    authStore.loginMessage = undefined
  } catch {
    errorMessage.value = '无法加载登录设置，请检查网络。'
  }
}
onMounted(loadConfig)

async function continueWithGoogle() {
  if (busy.value || mode.value === 'reset' || !cloud.value || !config.value?.googleLogin) return
  openingGoogle.value = true
  googleMessage.value = errorMessage.value = notice.value = ''
  try {
    const url = await startGoogle(mode.value)
    rememberGoogleDestination(mode.value === 'login' ? target.value : undefined)
    password.value = ''
    code.value = ''
    window.location.assign(url)
  } catch (reason) {
    googleMessage.value = reason instanceof ApiError && reason.statusCode
      ? reason.message : '暂时无法打开 Google 登录页面，请稍后重试。'
  } finally {
    openingGoogle.value = false
  }
}

function switchMode(next: Mode) {
  mode.value = next
  password.value = ''
  googleMessage.value = ''
  errorMessage.value = ''
  nextTick(() => identity.value?.focus())
}

const cooldown = ref(0)
let timer: number
onUnmounted(() => window.clearInterval(timer))
watch([username, mode], () => {
  code.value = ''
  cooldown.value = 0
  window.clearInterval(timer)
  notice.value = ''
}, { flush: 'sync' })

async function sendCode() {
  if (busy.value || cooldown.value || mode.value === 'login' || !identity.value?.reportValidity()) return
  errorMessage.value = ''
  notice.value = ''
  sending.value = true
  try {
    await sendVerificationCode(username.value.trim(), mode.value)
    notice.value = mode.value === 'reset' ? '若邮箱已注册，请查收验证码，10 分钟内有效。' : '请查收验证码，10 分钟内有效。'
    cooldown.value = 60
    timer = window.setInterval(() => {
      if (--cooldown.value <= 0) window.clearInterval(timer)
    }, 1000)
  } catch (error) {
    errorMessage.value = error instanceof ApiError && error.statusCode ? error.message : '验证码发送失败，请稍后重试。'
  } finally {
    sending.value = false
    nextTick(() => verification.value?.focus())
  }
}

async function submit() {
  if (busy.value) return
  if (!username.value.trim() || !password.value.trim()) {
    errorMessage.value = cloud.value ? '请输入邮箱和密码' : '请输入用户名和密码'
    return
  }

  errorMessage.value = ''
  notice.value = ''
  submitting.value = true
  try {
    const email = username.value.trim()
    if (mode.value === 'reset') {
      await resetPassword(email, code.value, password.value)
      authStore.notifySessionChange()
      switchMode('login')
      notice.value = '密码已重置，请使用新密码登录。'
      return
    }
    const user = mode.value === 'register'
      ? await register(email, password.value, needsCode.value ? code.value : undefined)
      : await login({ username: cloud.value ? email : username.value, password: password.value })

    authStore.setUser(user)
    password.value = ''
    if (cloud.value) authStore.notifySessionChange()
    if (mode.value === 'register') {
      await router.replace('/')
      return
    }
    await router.replace(authStore.isOwner && target.value ? target.value : '/')
  } catch (error) {
    if (error instanceof ApiError && error.statusCode === 401 && mode.value === 'login') {
      errorMessage.value = cloud.value ? '邮箱或密码不正确，请核对后重试。' : '用户名或密码不正确，请核对后重试。'
    } else {
      errorMessage.value = cloud.value && error instanceof ApiError && error.statusCode
        ? error.message : '暂时无法' + action.value + '，请检查网络和服务状态后重试。'
    }
  } finally {
    submitting.value = false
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

.brand small {
  font-size: 12px; font-weight: 650; letter-spacing: 0; color: var(--accent);
  border: 1px solid color-mix(in srgb, var(--accent) 22%, transparent);
  padding: 1px 7px; background: var(--card-bg); border-radius: 10px;
}
.text-action {
  color: var(--accent); background: none; border: none; padding: 0;
  font-size: 14px; font-weight: 600;
}
.text-action:hover { text-decoration: underline }
.login-footer .text-action { padding-inline: 5px; min-height: 32px }
.code-field { display: flex; gap: 8px }
.code-field input { min-width: 0; letter-spacing: .16em }
.code-field button {
  flex-shrink: 0; font-size: 14px; font-weight: 600; color: var(--accent);
  padding-inline: 12px; background: var(--wash); border: 1px solid transparent; border-radius: 9px;
}
.code-field button:hover:not(:disabled) { border-color: currentColor }
.code-field button:disabled, .text-action:disabled { opacity: .6 }
.notice { margin: 0; font-size: 14px; color: var(--status-completed-text) }
.login-page .config-status { margin: 20px var(--inset); text-align: center; color: var(--text-secondary) }
.google-button {
  display: flex; align-items: center; justify-content: center; gap: 10px;
  min-height: 48px; padding-inline: 12px; border: 1px solid #747775; border-radius: 9px;
  background: #fff; color: #1f1f1f; font: 500 14px/20px "Google Sans", system-ui, sans-serif;
}
.google-button img { object-fit: contain }
[data-theme="dark"] .google-button { background: #131314; color: #e3e3e3; border-color: #8e918f }
.google-button:hover:not(:disabled) { box-shadow: var(--shadow-sm) }
.google-button:disabled { opacity: .6 }
.separator { display: flex; align-items: center; gap: 12px; color: var(--text-muted); font-size: 13px }
.separator::before, .separator::after { content: ''; flex: 1; border-top: 1px solid var(--border-color) }

@media (max-height: 680px) {
  .brand, .login-header { margin-bottom: 16px }
  .brand { min-height: 68px }
  .login-form { gap: 12px }
  .login-footer { margin-top: 16px; padding-top: 12px }
}
</style>

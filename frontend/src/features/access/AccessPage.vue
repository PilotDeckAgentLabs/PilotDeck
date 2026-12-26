<script setup lang="ts">
import { computed, onMounted, ref, shallowRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import { ApiError } from '../../api/http'
import { useAuthStore } from '../../stores/auth'
import { useToast } from '../../composables/useToast'
import { getBoard } from '../tasks/api'
import type { ProjectOption } from '../tasks/model'
import { time } from '../tasks/presentation'
import { getAudit, listTokens, revokeToken, tokenState, type AgentToken, type AuditEntry } from './api'
import TokenIssuer from './TokenIssuer.vue'
import SetupGuide from './SetupGuide.vue'
import './access.css'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const toast = useToast()
const tokens = ref<AgentToken[]>([])
const projects = shallowRef<ProjectOption[]>([])
const credentials = ref<HTMLElement>()
const issuer = ref<InstanceType<typeof TokenIssuer>>()
const guide = ref<InstanceType<typeof SetupGuide>>()
const projectId = computed(() => projects.value.find(project => project.id === route.query.project)?.id)
const taskId = computed(() => typeof route.query.task === 'string' ? route.query.task : undefined)
const dialog = ref<HTMLDialogElement>()
const mode = ref<'audit' | 'revoke'>('audit')
const selected = ref<AgentToken>()
const entries = shallowRef<AuditEntry[]>([])
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const dialogError = ref('')
const states = { active: '有效', expired: '已过期', revoked: '已吊销' }

function scope(id: string | null) {
  if (!id) return auth.isCloud ? '此账号的全部项目' : '全部项目'
  return projects.value.find(project => project.id === id)?.name || id
}

function checkSession(reason: unknown) {
  if (reason instanceof ApiError && reason.statusCode === 401) {
    auth.setUser(null)
    router.replace({ name: 'login', query: { page: 'access', project: projectId.value, task: taskId.value } })
  }
  return reason instanceof Error ? reason.message : '暂时无法读取授权，请稍后重试。'
}

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    const [metadata, board] = await Promise.all([listTokens(), getBoard('')])
    tokens.value = metadata
    projects.value = board.projects
  } catch (reason) {
    error.value = checkSession(reason)
  } finally {
    loading.value = false
  }
}
onMounted(refresh)

async function showLatestUsage() {
  await refresh()
  credentials.value?.focus({ preventScroll: true })
  credentials.value?.scrollIntoView({ block: 'start' })
}

async function open(token: AgentToken, action: 'audit' | 'revoke') {
  selected.value = token
  mode.value = action
  entries.value = []
  dialogError.value = ''
  dialog.value?.showModal()
  if (action !== 'audit') return
  busy.value = true
  try {
    const history = await getAudit(token.id)
    if (selected.value?.id === token.id && mode.value === 'audit') entries.value = history
  } catch (reason) { dialogError.value = checkSession(reason) }
  finally { busy.value = false }
}

async function revoke() {
  if (!selected.value || busy.value) return
  busy.value = true
  try {
    const updated = await revokeToken(selected.value.id)
    tokens.value = tokens.value.map(token => token.id === updated.id ? updated : token)
    dialog.value?.close()
    toast.success('Token 已吊销')
  } catch (reason) { dialogError.value = checkSession(reason) }
  finally { busy.value = false }
}
</script>

<template>
  <div class="agent-access">
    <ConsoleHeader>
      <template #tools><button :disabled="loading" @click="refresh"><DeckIcon name="reload" /> 刷新</button></template>
      <button class="primary" :disabled="loading || !!error" @click="issuer?.open()">＋ 创建 Token</button>
    </ConsoleHeader>
    <main>
      <div class="line">
        <h1>Agent 接入</h1>
        <RouterLink v-if="taskId" :to="{name: 'tasks', query: {project: projectId, task: taskId}}">← 返回当前任务</RouterLink>
      </div>
      <p class="subtitle">为每个 Agent 单独授权，限定可访问的项目。</p>
      <div class="columns">
        <section ref="credentials" aria-label="API Token" tabindex="-1" class="surface credentials">
          <div class="line">
            <h2><DeckIcon name="plug" /> API Token <small v-if="tokens.length && !loading && !error">{{ tokens.length }} 条记录</small></h2>
            <button class="guide-link" @click="guide?.showSetup(false)">查看接入指引 ↓</button>
          </div>
          <div v-if="error" role="alert" class="line">
            {{ error }} <button @click="refresh">重新加载</button>
          </div>
          <p v-else-if="loading" role="status">正在加载…</p>
          <div v-else-if="!tokens.length" class="first">
            <svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" aria-hidden="true">
              <path d="M13 11a5.5 5.5 0 1 1 3 3l-2 2h-3v3H8v2H3v-4z" />
              <circle cx="18" cy="6" r="1" />
            </svg>
            <h3>接入第一个 Agent</h3>
            <p>主管负责委派和验收，执行方负责领取和回报。</p>
            <p v-if="!projects.length">只想授权一个项目？<RouterLink to="/projects">先创建项目 →</RouterLink></p>
            <button class="primary" @click="issuer?.open()"><DeckIcon name="plus" /> 创建第一个 Token</button>
          </div>
          <template v-else>
            <article v-for="token in tokens" :key="token.id">
              <div class="line">
                <h3>{{ token.name }}</h3>
                <span class="state" :class="tokenState(token)">{{ states[tokenState(token)] }}</span>
              </div>
              <div class="policy">
                <span>{{ token.role === 'worker' ? '执行方' : '主管' }}</span>
                <span><DeckIcon name="folder" /> {{ scope(token.projectId) }}</span>
              </div>
              <dl>
                <div><dt>创建时间</dt><dd>{{ time(token.createdAt) }}</dd></div>
                <div><dt>最后使用</dt><dd>{{ token.lastUsedAt ? time(token.lastUsedAt) : '尚未使用' }}</dd></div>
                <div v-if="token.revokedAt"><dt>吊销时间</dt><dd>{{ time(token.revokedAt) }}</dd></div>
                <div v-else><dt>到期时间</dt><dd>{{ token.expiresAt ? time(token.expiresAt) : '长期有效' }}</dd></div>
              </dl>
              <div class="buttons">
                <details><summary>查看 Token ID</summary><code>{{ token.id }}</code></details>
                <button v-if="!token.lastUsedAt && tokenState(token) === 'active'" class="setup-link"
                  @click="guide?.showSetup()">配置并验证 →</button>
                <button :disabled="busy" @click="open(token,'audit')"><DeckIcon name="clock" /> 使用记录</button>
                <button v-if="!token.revokedAt" class="danger" :disabled="busy" @click="open(token,'revoke')">吊销</button>
              </div>
            </article>
          </template>
          <footer>仅列出控制台签发的 Token。旧环境凭据请在服务端维护。</footer>
        </section>
        <SetupGuide ref="guide" :project-id="projectId" :task-id="taskId" @refresh="showLatestUsage" :loading="loading" />
      </div>
    </main>
    <TokenIssuer ref="issuer" :projects="projects" :project-id="projectId"
      @issued="tokens.unshift($event)" @saved="guide?.showSetup()" />
    <dialog ref="dialog" :class="mode" aria-labelledby="dialog-heading" @cancel="busy && $event.preventDefault()">
      <h2 id="dialog-heading">{{ mode === 'audit' ? '使用记录' : '吊销 Token' }} · {{ selected?.name }}</h2>
      <small>ID　{{ selected?.id }}</small>
      <p v-if="dialogError" role="alert">{{ dialogError }}</p>
      <template v-if="mode === 'audit'">
        <p v-if="busy" role="status">正在加载…</p>
        <template v-else-if="!dialogError">
          <p v-if="!entries.length">暂无使用记录。请在 Agent 环境验证身份后刷新。</p>
          <template v-else>
            <p>最近 {{ entries.length }} 条记录，最多显示 100 条。</p>
            <ol>
              <li v-for="(entry,index) in entries" :key="index">
                <div class="line">
                  <small>{{ time(entry.at) }} · {{ entry.action }}</small>
                  <b :class="{danger:entry.status >= 400}">{{ entry.status }}</b>
                </div>
                <code>{{ entry.method }} {{ entry.path }}</code>
              </li>
            </ol>
          </template>
        </template>
      </template>
      <p v-else>吊销后，该 Agent 将无法再用此 Token 调用服务。已启动的外部会话不会自动停止。此操作不可撤销。</p>
      <div class="buttons">
        <button :disabled="busy && mode==='revoke'" @click="dialog?.close()">{{ mode === 'audit' ? '关闭' : '取消' }}</button>
        <button v-if="mode==='revoke'" class="danger" :disabled="busy" @click="revoke">确认吊销</button>
      </div>
    </dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useToast } from '../../composables/useToast'
import DeckIcon from '../../components/DeckIcon.vue'

defineProps<{ projectId?: string; taskId?: string; loading: boolean }>()
defineEmits<{ refresh: [] }>()
const panel = ref<HTMLElement>()
const installStep = ref<HTMLElement>()

function showSetup(startAtInstall = true) {
  const step = startAtInstall ? installStep.value : panel.value
  step?.focus({ preventScroll: true })
  step?.scrollIntoView({ block: 'start' })
}
defineExpose({ showSetup })

const toast = useToast()
const windows = ref(navigator.platform.startsWith('Win'))
const origin = window.location.origin
const remoteHttp = location.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
const address = computed(() => (windows.value ? '$env:PILOTDECK_URL = ' : 'export PILOTDECK_URL=')
  + "'" + (remoteHttp ? 'https://pilotdeck.example.org' : origin) + "'")
const install = 'python pilotdeck-skill/scripts/pilotdeck.py install'
const cli = 'python "$HOME/.codex/skills/pilotdeck-skill/scripts/pilotdeck.py"'
const verify = cli + ' doctor\n' + cli + ' whoami'

async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value)
    toast.success('已复制')
  } catch {
    toast.error('请手动选择并复制命令')
  }
}
</script>

<template>
  <aside ref="panel" tabindex="-1" class="guide surface" aria-labelledby="guide-title">
    <h2 id="guide-title"><DeckIcon name="report" />接入指引</h2>
    <ol>
      <li>
        <strong>创建 Token</strong>
        <p>项目会话选「执行方」，分配和验收任务选「主管」。审批由你处理。</p>
      </li>
      <li ref="installStep" tabindex="-1">
        <strong>安装 PilotDeck Skill</strong>
        <p><a class="download" href="/api/access/skill.zip" download="pilotdeck-skill.zip">↓ 下载 PilotDeck Skill · ZIP</a></p>
        <p>用 Python 3.10+ 在解压目录或源码根目录执行。</p>
        <div class="snippet"><code>{{ install }}</code><button aria-label="复制安装命令" title="复制安装命令" @click="copy(install)"><DeckIcon name="copy" />复制</button></div>
      </li>
      <li>
        <strong>配置 Agent 环境</strong>
        <p v-if="remoteHttp" class="warning">当前连接使用 HTTP，请替换为实际 HTTPS 地址。</p>
        <p v-else>远程使用 HTTPS，本机地址仅适合同机服务或本地隧道。</p>
        <label>终端
          <select v-model="windows"><option :value="true">PowerShell</option><option :value="false">Bash / Zsh</option></select>
        </label>
        <div class="snippet"><code>{{ address }}</code><button aria-label="复制地址命令" title="复制地址命令" @click="copy(address)"><DeckIcon name="copy" />复制</button></div>
        <p>用密钥管理器注入 <code>PILOTDECK_TOKEN</code>，再让 Codex 重载 Skill。勿写入命令历史、仓库或聊天。</p>
      </li>
      <li>
        <strong>验证连接与身份</strong>
        <p>在同一环境执行。自定义了 <code>CODEX_HOME</code> 时请替换目录。</p>
        <div class="snippet"><code>{{ verify }}</code><button aria-label="复制验证命令" title="复制验证命令" @click="copy(verify)"><DeckIcon name="copy" />复制</button></div>
        <p>确认服务健康，并核对角色和项目范围。</p>
        <button :disabled="loading" @click="$emit('refresh')">查看最新使用时间 ↑</button>
      </li>
      <li>
        <strong>{{ taskId ? '继续委派当前任务' : '分配第一项任务' }}</strong>
        <p>先在 <RouterLink :to="{name: 'workspaces', query: {project: projectId, task: taskId}}">工作空间</RouterLink> 核对项目与会话。登记委派后，仍需由宿主发送，等待执行方领取。</p>
        <RouterLink :to="{name: 'tasks', query: {project: projectId, task: taskId}}">{{ taskId ? '回到任务查看委派' : '前往任务中心' }} →</RouterLink>
        <details>
          <summary>主管与执行方如何跟进</summary>
          <p>主管用 <code>round checklist.md</code> 核查待办。宿主负责定时调用与发送，确认发送后用 <code>sent</code> 登记。执行方用 <code>inbox</code> 查看任务。</p>
        </details>
      </li>
    </ol>
  </aside>
</template>

<style scoped>
.guide { padding: 20px 24px 24px; counter-reset: step }
.guide, li { scroll-margin-top: 88px }
.guide:focus-visible, li:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px }
details { margin-top: 10px }
ol { margin: 18px 0 0; padding: 0; list-style: none }
li { counter-increment: step; position: relative; padding: 0 0 18px 25px; margin-left: 13px }
li > strong { display: block; font-size: 15px; line-height: 26px }
li:last-child { padding-bottom: 0 }
li:not(:last-child) { border-left: 1px solid var(--border-color) }
li::before {
  content: counter(step); position: absolute; left: -14px; width: 27px; font-size: 13px; border-radius: 50%;
  background: var(--wash); color: var(--accent); font-weight: 700; text-align: center; line-height: 27px; box-shadow: 0 0 0 4px var(--card-bg);
}
.guide p { font-size: 13px; color: var(--muted); margin: 5px 0 8px; text-wrap: pretty }
.snippet {
  display: grid; grid-template-columns: minmax(0,1fr) auto; align-items: center; gap: 8px;
  padding: 8px 8px 8px 12px; margin-top: 8px;
  background: var(--bg-color); border: 1px solid var(--border-color); border-radius: 10px;
}
code { white-space: pre-wrap; user-select: all; font-size: 12px; font-family: ui-monospace, Consolas, monospace }
.guide .snippet button { display: inline-flex; align-items: center; gap: 4px; font-weight: 550; color: var(--accent) }
.snippet .deck-icon { width: 15px; height: 15px }
.guide .snippet button, .guide label select { font-size: 13px; padding: 6px 10px; justify-self: start }
label { font-size: 13px; color: var(--muted) }
label select { margin-left: 8px; color: var(--text-primary) }
a { font-weight: 600; color: var(--accent) }
summary { cursor: pointer; color: var(--accent); margin-bottom: 6px }
.download { display: inline-block; background: var(--wash); padding: 7px 12px; border-radius: 8px; margin: 5px 0 }
.guide p.warning { color: var(--priority-high-text) }
@media (max-width: 480px) {
  .snippet { grid-template-columns: minmax(0,1fr); padding: 10px }
  .guide .snippet button { justify-self: end }
}
</style>

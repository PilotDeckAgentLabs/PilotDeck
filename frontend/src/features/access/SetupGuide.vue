<script setup lang="ts">
import { computed, ref } from 'vue'
import { useToast } from '../../composables/useToast'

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
    <h2 id="guide-title">接入指引</h2>
    <ol>
      <li>
        <strong>创建 Token，选择授权范围</strong>
        <p>每个 Agent 使用独立的 Token。项目会话选「执行方」，负责分配和验收的 Agent 选「主管」。审批由你处理。</p>
      </li>
      <li ref="installStep" tabindex="-1">
        <strong>安装 PilotDeck Skill</strong>
        <p><a class="download" href="/api/access/skill.zip" download="pilotdeck-skill.zip">↓ 下载 PilotDeck Skill · ZIP</a></p>
        <p>在 Agent 所在机器解压，进入解压目录或源码根目录执行以下命令。需要 Python 3.10+。</p>
        <div class="snippet"><code>{{ install }}</code><button @click="copy(install)">复制安装命令</button></div>
      </li>
      <li>
        <strong>在 Agent 环境设置地址与凭据</strong>
        <p v-if="remoteHttp" class="warning">当前连接使用 HTTP。请将下方示例替换成实际的 HTTPS 地址。</p>
        <p v-else>本机地址仅适合同机服务或本地隧道。远程连接请使用 HTTPS。</p>
        <label>终端
          <select v-model="windows"><option :value="true">PowerShell</option><option :value="false">Bash / Zsh</option></select>
        </label>
        <div class="snippet"><code>{{ address }}</code><button @click="copy(address)">复制地址命令</button></div>
        <p>通过密钥管理器将已保存的 Token 注入环境变量 <code>PILOTDECK_TOKEN</code>。不要写入命令历史、仓库或聊天。让 Codex 在同一环境重新加载 Skill。</p>
      </li>
      <li>
        <strong>验证连接与身份</strong>
        <p>在同一环境运行下方命令。若设置过 <code>CODEX_HOME</code>，请替换默认目录。</p>
        <div class="snippet"><code>{{ verify }}</code><button @click="copy(verify)">复制验证命令</button></div>
        <p>确认服务健康，返回的角色和项目范围与授权一致。再查看对应 Token 的最后使用时间。</p>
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
.guide { padding: 22px 24px; counter-reset: step }
.guide, li { scroll-margin-top: 88px }
.guide:focus-visible, li:focus-visible { outline: 2px solid var(--accent); outline-offset: 4px }
details { margin-top: 10px }
ol { margin: 22px 0 0; padding: 0; list-style: none }
li { counter-increment: step; position: relative; padding: 0 0 20px 23px; margin-left: 12px }
li:last-child { padding-bottom: 0 }
li:not(:last-child) { border-left: 1px solid var(--border-color) }
li::before {
  content: counter(step); position: absolute; left: -13px; width: 25px; border-radius: 50%;
  background: var(--wash); color: var(--accent); font-weight: 700; text-align: center; line-height: 25px;
}
.guide p { font-size: 13px; color: var(--text-secondary); margin: 5px 0 9px }
.snippet { background: var(--bg-secondary); display: grid; gap: 8px; padding: 12px; margin-top: 8px; border-radius: 9px }
code { white-space: pre-wrap; user-select: all; font-size: 12px }
.guide .snippet button, .guide label select { font-size: 13px; padding: 6px 10px; justify-self: start }
label select { margin-left: 8px }
a { font-weight: 600; color: var(--accent) }
summary { cursor: pointer; color: var(--accent); margin-bottom: 6px }
.download { display: inline-block; background: var(--wash); padding: 7px 12px; border-radius: 8px; margin: 5px 0 }
.guide p.warning { color: var(--priority-high-text) }
</style>

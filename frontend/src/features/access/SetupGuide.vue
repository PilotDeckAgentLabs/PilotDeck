<script setup lang="ts">
import { ref } from 'vue'
import { useToast } from '../../composables/useToast'

const toast = useToast()
const windows = ref(navigator.platform.startsWith('Win'))
const origin = window.location.origin
const remoteHttp = location.protocol !== 'https:' && !['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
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
  <aside class="guide surface" aria-labelledby="guide-title">
    <h2 id="guide-title">接入指引</h2>
    <ol>
      <li>
        <strong>为每个 Agent 创建独立 Token</strong>
        <p>主管负责建任务、委派与验收。项目会话使用执行方身份领取任务、提请审批和提交成果。只有管理员能审批。</p>
      </li>
      <li>
        <strong>安装 PilotDeck Skill</strong>
        <p><a class="download" href="/api/access/skill.zip" download="pilotdeck-skill.zip">↓ 下载 PilotDeck Skill · ZIP</a></p>
        <p>在 Agent 所在机器的 ZIP 解压根目录或 PilotDeck 源码根目录执行。需要 Python 3.10+。安装后让 Codex 重新加载 Skill。</p>
        <div class="snippet"><code>{{ install }}</code><button @click="copy(install)">复制安装命令</button></div>
      </li>
      <li>
        <strong>配置运行环境</strong>
        <p>将 <code>PILOTDECK_TOKEN</code> 作为密钥注入 Agent 进程，勿写入仓库、命令历史或聊天。设置服务地址后确保 CLI 与 Agent 使用同一环境。</p>
        <details>
          <summary>设置 PILOTDECK_URL</summary>
          <label>终端
            <select v-model="windows"><option :value="true">PowerShell</option><option :value="false">Bash / Zsh</option></select>
          </label>
          <div class="snippet"><code>{{ windows ? '$env:PILOTDECK_URL = ' : 'export PILOTDECK_URL=' }}'{{ remoteHttp ? 'https://pilotdeck.example.org' : origin }}'</code></div>
        </details>
        <p v-if="remoteHttp" class="warning">当前是远程 HTTP，请替换示例地址并使用 HTTPS 后再接入。</p>
        <p v-else>远程连接需要 HTTPS。本机地址仅适用于同机服务或已建立的本地隧道。</p>
      </li>
      <li>
        <strong>测试连接与身份</strong>
        <p>在 Agent 环境中运行，核对返回的角色和项目范围。若自定义了 CODEX_HOME，请替换下方默认目录。</p>
        <div class="snippet"><code>{{ verify }}</code><button @click="copy(verify)">复制验证命令</button></div>
      </li>
      <li>
        <strong>从一项待办开始</strong>
        <p>先在 <RouterLink to="/workspaces">工作空间</RouterLink> 核对项目与会话。主管使用 <code>round checklist.md</code> 逐轮核查，执行方使用 <code>inbox</code>。宿主负责定时调用与发送，经确认后用 <code>sent</code> 记回执。</p>
        <RouterLink to="/tasks">前往任务中心 →</RouterLink>
      </li>
    </ol>
  </aside>
</template>

<style scoped>
.guide { padding: 22px 24px; counter-reset: step }
ol { margin: 22px 0 0; padding: 0; list-style: none }
li { counter-increment: step; position: relative; padding: 0 0 20px 23px; margin-left: 12px }
li:last-child { padding-bottom: 0 }
li:not(:last-child) { border-left: 1px solid var(--border-color) }
li::before {
  content: counter(step); position: absolute; left: -13px; width: 25px; border-radius: 50%;
  background: var(--wash); color: var(--accent); font-weight: 700; text-align: center; line-height: 25px;
}
p { font-size: 13px; color: var(--text-secondary); margin: 5px 0 9px }
.snippet { background: var(--bg-secondary); display: grid; gap: 8px; padding: 12px; margin-top: 8px; border-radius: 9px }
code { white-space: pre-wrap; user-select: all; font-size: 12px }
.snippet button, label select { font-size: 12px; padding: 4px 8px; justify-self: start }
label select { margin-left: 8px }
a { font-weight: 600; color: var(--accent) }
summary { cursor: pointer; color: var(--accent); margin-bottom: 6px }
.download { display: inline-block; background: var(--wash); padding: 7px 12px; border-radius: 8px; margin: 5px 0 }
.warning { color: var(--priority-high-text) }
</style>

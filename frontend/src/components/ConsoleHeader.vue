<script setup lang="ts">
import { useAuthStore } from '../stores/auth'
import { useTheme } from '../composables/useTheme'
import LogoutButton from './LogoutButton.vue'

const auth = useAuthStore()
const { currentTheme, toggleTheme } = useTheme()
</script>

<template>
  <header class="console-header">
    <div class="header-inner">
      <RouterLink to="/" class="brand">
        <img :src="currentTheme === 'dark' ? '/res/icon-white.png' : '/res/icon-black.png'" alt="">PilotDeck
      </RouterLink>
      <div class="links" role="navigation" aria-label="主导航">
        <RouterLink v-if="auth.isOwner" to="/tasks">任务中心</RouterLink>
        <RouterLink v-if="auth.isOwner" to="/workspaces">工作空间</RouterLink>
        <RouterLink to="/projects">项目</RouterLink>
        <RouterLink v-if="auth.isOwner" to="/access">Agent 接入</RouterLink>
      </div>
      <div class="tools">
        <slot name="tools" />
        <button @click="toggleTheme">{{ currentTheme === 'dark' ? '浅色' : '深色' }}</button>
        <LogoutButton />
        <slot />
      </div>
    </div>
  </header>
</template>

<style scoped>
.console-header {
  background: var(--header-bg);
  border-bottom: 1px solid var(--border-color);
  font-size: 14px;
}
.header-inner, .links, .tools, .brand {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
}
.header-inner { max-width: 1380px; margin: auto; padding: 13px 4vw; gap: 12px 32px }
.brand { gap: 6px; font-size: 21px; font-weight: 800; letter-spacing: -.04em }
.brand img { height: 34px; width: 34px; object-fit: contain }
.links { gap: 6px }
.links a { padding: 7px 12px; color: var(--text-secondary); border-radius: 8px }
.links a.router-link-active, .links a:hover { color: var(--accent); background: var(--wash) }
.links a.router-link-active { font-weight: 700 }
.tools { margin-left: auto; gap: 6px }
.tools :deep(button) {
  cursor: pointer; color: var(--text-secondary); font: inherit; padding: 7px 10px;
  background: transparent; border-radius: 8px; border: 1px solid transparent;
}
.tools :deep(button:hover) { background: var(--bg-secondary); color: var(--text-primary) }
.tools :deep(button.primary) { background: var(--text-primary); color: var(--bg-color); padding-inline: 15px }
.tools :deep(button:disabled) { cursor: default; opacity: .5 }
@media (max-width: 940px) {
  .header-inner { gap: 8px; justify-content: space-between }
  .links { gap: 0 }
  .links a { padding-inline: 7px }
  .tools { width: 100%; gap: 2px }
  .tools :deep(button.primary) { margin-left: auto }
}
@media (max-width: 430px) {
  .console-header { font-size: 13px }
  .brand { font-size: 17px; gap: 3px }
  .brand img { width: 27px; height: 27px }
  .links a, .tools :deep(button) { padding-inline: 5px }
}
@media print { .console-header { display: none } }
</style>

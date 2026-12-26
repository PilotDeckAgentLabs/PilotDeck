<script setup lang="ts">
import { ref } from 'vue'
import { useAuthStore } from '../stores/auth'
import { useTheme } from '../composables/useTheme'
import DeckIcon from './DeckIcon.vue'
import AccountDialog from './AccountDialog.vue'
import LogoutButton from './LogoutButton.vue'

const auth = useAuthStore()
const { currentTheme, toggleTheme } = useTheme()
const menuOpen = ref(false)
const accountOpen = ref(false)
const menuButton = ref<HTMLButtonElement>()
function closeMenu() {
  menuOpen.value = false
  menuButton.value?.focus()
}
function onFocusOut(event: FocusEvent) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null)) menuOpen.value = false
}
</script>

<template>
  <header class="console-header">
    <div class="header-inner">
      <RouterLink to="/" class="brand">
        <img :src="currentTheme === 'dark' ? '/res/icon-white.png' : '/res/icon-black.png'" alt="">PilotDeck
      </RouterLink>
      <div class="links" role="navigation" aria-label="主导航">
        <RouterLink v-if="auth.isOwner" to="/tasks"><DeckIcon name="tasks" />任务中心</RouterLink>
        <RouterLink v-if="auth.isOwner" to="/workspaces"><DeckIcon name="spaces" />工作空间</RouterLink>
        <RouterLink to="/projects"><DeckIcon name="folder" />项目管理</RouterLink>
        <RouterLink v-if="auth.isOwner" to="/access"><DeckIcon name="plug" />Agent 接入</RouterLink>
      </div>
      <div class="tools" @focusout="onFocusOut" @keydown.esc="closeMenu">
        <button class="menu-trigger" ref="menuButton" aria-label="更多操作" aria-controls="console-options"
          :aria-expanded="menuOpen" @click="menuOpen=!menuOpen"><DeckIcon name="more" /></button>
        <div id="console-options" class="options" :class="{open: menuOpen}" @click="menuOpen=false">
          <slot name="tools" />
          <button v-if="auth.isCloud" :title="auth.user?.email" aria-haspopup="dialog"
            @click="closeMenu(); accountOpen = true">
            <DeckIcon name="person" /><span>我的账号</span>
          </button>
          <button @click="toggleTheme" :title="currentTheme==='dark' ? '切换浅色' : '切换深色'">
            <DeckIcon :name="currentTheme==='dark' ? 'sun' : 'moon'" />
            <span>{{ currentTheme==='dark' ? '浅色' : '深色' }}</span>
          </button>
          <LogoutButton />
        </div>
        <slot />
      </div>
    </div>
    <AccountDialog v-if="accountOpen && auth.isCloud" @close="accountOpen = false" />
  </header>
</template>

<style scoped>
.console-header { background: var(--header-bg); border-bottom: 1px solid var(--border-color); font-size: 14px }
.header-inner, .links, .tools, .brand, .options, .links a { display: flex; align-items: center }
.header-inner { max-width: 1440px; margin: auto; padding: 0 4vw; gap: clamp(24px, 3vw, 52px); min-height: 70px }
.brand { gap: 8px; font-size: 22px; font-weight: 750; letter-spacing: -.045em }
.brand img { height: 34px; width: 34px; object-fit: contain; mix-blend-mode: multiply }
[data-theme="dark"] .brand img { mix-blend-mode: screen }
.links { gap: 4px }
.links a {
  position: relative; gap: 8px; padding: 9px 15px; border-radius: 10px; color: var(--text-secondary);
  white-space: nowrap; font-weight: 500;
}
.links a.router-link-active, .links a:hover { color: var(--accent) }
.links a:hover { background: var(--bg-color) }
.links a.router-link-active { font-weight: 650; background: var(--wash) }
header.console-header a { text-decoration: none }
.tools { margin-left: auto; gap: 10px; position: relative }
.options { gap: 2px }
@media (min-width: 1101px) {
  .options:not(:last-child) { border-right: 1px solid var(--border-color); padding-right: 12px; margin-right: 8px }
  .options :deep(button) { font-size: 13px; gap: 5px; padding-inline: 9px }
  .options :deep(button[title="退出登录"] span) { display: none }
}
.tools :deep(button) {
  display: inline-flex; gap: 6px; align-items: center; justify-content: center; white-space: nowrap;
  color: var(--text-secondary); font: inherit; padding: 8px 10px; min-height: 38px;
  background: transparent; border-radius: 9px; border: 1px solid transparent;
}
.tools :deep(button:hover) { background: var(--bg-secondary); color: var(--text-primary) }
.tools :deep(button.primary) { background: var(--accent); color: var(--accent-on); padding-inline: 16px; font-weight: 600; box-shadow: 0 2px 4px color-mix(in srgb,var(--accent) 18%,transparent) }
.tools :deep(button.primary:hover) { filter: brightness(.94) }
.tools :deep(button:disabled) { cursor: default; opacity: .5 }
.tools .menu-trigger { display: none }
@media (max-width: 1210px) {
  .header-inner { gap: 14px }
  .links a { padding-inline: 8px }
  .tools { gap: 4px }
  .tools :deep(button) { padding-inline: 7px }
}
@media (max-width: 1100px) {
  .tools .menu-trigger { display: flex; min-width: 38px }
  .options { display: none }
  .options.open {
    display: grid; position: absolute; top: calc(100% + 6px); right: 0; z-index: 80;
    min-width: 155px; padding: 6px; border: 1px solid var(--border-color);
    background: var(--card-bg); box-shadow: var(--shadow-md); border-radius: 12px;
  }
  .options :deep(button) { min-height: 42px; justify-content: flex-start; padding-inline: 12px }
}
@media (max-width: 860px) {
  .header-inner { flex-wrap: wrap; justify-content: space-between; gap: 5px; padding: 10px 16px 0 }
  .links { order: 3; width: 100%; justify-content: space-between }
  .links a { min-height: 42px; padding: 6px 3px; gap: 4px; font-size: 13px }
  .links a.router-link-active { background: none; box-shadow: inset 0 -2px var(--accent); border-radius: 0 }
  .brand { font-size: 18px; gap: 4px }
  .brand img { width: 28px; height: 28px }
  .tools :deep(button.primary) { font-size: 13px; padding-inline: 10px }
}
@media (max-width: 435px) { .links .deck-icon { display: none } }
@media print { .console-header { display: none } }
</style>

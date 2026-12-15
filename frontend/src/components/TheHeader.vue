<template>
  <header class="app-header">
    <div class="container">
      <div class="logo-wrapper">
        <div class="logo-icon-wrap">
          <img
            class="logo-icon"
            :src="currentTheme === 'dark' ? '/res/icon-white.png' : '/res/icon-black.png'"
            alt="PilotDeck logo"
          />
        </div>
        <h1 class="logo">PilotDeck</h1>
      </div>
      
      <div class="header-actions">
        <button 
          class="btn-icon theme-toggle" 
          @click="toggleTheme" 
          :title="`切换${currentTheme === 'dark' ? '浅色' : '深色'}主题`"
        >
          <svg v-if="currentTheme === 'light'" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="5"></circle>
            <line x1="12" y1="1" x2="12" y2="3"></line>
            <line x1="12" y1="21" x2="12" y2="23"></line>
            <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
            <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
            <line x1="1" y1="12" x2="3" y2="12"></line>
            <line x1="21" y1="12" x2="23" y2="12"></line>
            <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
            <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
          </svg>
          <svg v-else class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
          </svg>
        </button>
        
        <div class="divider"></div>
        
        <RouterLink class="btn btn-ghost" to="/tasks">任务中心</RouterLink>
        <button class="btn btn-ghost" @click="$emit('show-stats')">
          统计信息
        </button>
        
        <button class="btn btn-ghost" @click="$emit('show-ops')">
          运维
        </button>
        
        <div class="divider"></div>
        
        <div class="user-info">
          <span class="username">{{ authStore.user?.username }}</span>
        </div>
        
        <button class="btn btn-ghost" @click="handleLogout" title="退出登录">
          <svg class="btn-icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
            <polyline points="16 17 21 12 16 7"></polyline>
            <line x1="21" y1="12" x2="9" y2="12"></line>
          </svg>
          退出
        </button>
        
        <button class="btn btn-primary" @click="$emit('add-project')">
          <svg class="btn-icon-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="12" y1="5" x2="12" y2="19"></line>
            <line x1="5" y1="12" x2="19" y2="12"></line>
          </svg>
          添加项目
        </button>
      </div>
    </div>
  </header>
</template>

<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useTheme } from '../composables/useTheme'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { logout } from '../api/client'

const router = useRouter()
const authStore = useAuthStore()
const toast = useToast()
const { currentTheme, toggleTheme } = useTheme()

defineEmits<{
  'show-stats': []
  'show-ops': []
  'add-project': []
}>()

async function handleLogout() {
  try {
    await logout()
    authStore.clearUser()
    toast.success('已退出登录')
    router.push('/login')
  } catch (error: any) {
    toast.error(error.message || '退出失败')
  }
}
</script>

<style scoped>
.app-header {
  background: var(--header-bg);
  backdrop-filter: var(--backdrop-blur);
  -webkit-backdrop-filter: var(--backdrop-blur);
  border-bottom: 1px solid var(--header-border);
  padding: 16px 0;
  position: sticky;
  top: 0;
  z-index: 50;
  transition: background 0.3s, border-color 0.3s;
}

.container {
  max-width: 1600px;
  margin: 0 auto;
  padding: 0 24px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.logo-wrapper {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logo-icon-wrap {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: transparent;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
}

.logo-icon {
  width: 44px;
  height: 44px;
  object-fit: contain;
}

.logo {
  margin: 0;
  font-size: 19px;
  font-weight: 800;
  color: var(--text-primary);
  letter-spacing: -0.2px;
}

.header-actions {
  display: flex;
  gap: 12px;
  align-items: center;
}

.divider {
  width: 1px;
  height: 24px;
  background: var(--border-color);
  margin: 0 4px;
}

.btn-icon {
  background: transparent;
  border: 1px solid var(--border-color);
  color: var(--text-secondary);
  padding: 8px;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.btn-icon:hover {
  background: var(--bg-color);
  color: var(--text-primary);
  border-color: var(--primary-color);
}

.icon {
  width: 20px;
  height: 20px;
}

.btn {
  padding: 8px 16px;
  border-radius: 8px;
  border: none;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  gap: 6px;
}

.btn-ghost {
  background: transparent;
  color: var(--text-secondary);
}

.btn-ghost:hover {
  background: var(--bg-color);
  color: var(--text-primary);
}

.btn-primary {
  background: var(--primary-color);
  color: white;
  box-shadow: var(--shadow-sm);
}

.btn-primary:hover {
  background: var(--primary-hover);
  box-shadow: var(--shadow-md);
  transform: translateY(-1px);
}

.btn-icon-svg {
  width: 16px;
  height: 16px;
}

.user-info {
  display: flex;
  align-items: center;
  padding: 4px 12px;
}

.username {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-secondary);
}

@media (max-width: 860px) {
  .container {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .header-actions {
    width: 100%;
    flex-wrap: wrap;
    gap: 8px;
  }

  .divider {
    display: none;
  }
}
</style>

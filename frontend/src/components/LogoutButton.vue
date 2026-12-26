<script setup lang="ts">
import { useRouter } from 'vue-router'
import DeckIcon from './DeckIcon.vue'
import { logout } from '../api/auth'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'

const auth = useAuthStore()
const router = useRouter()
const toast = useToast()

async function signOut() {
  try {
    await logout()
    if (auth.isCloud) {
      auth.notifySessionChange()
      auth.restartSession()
      return
    }
    auth.setUser(null)
    await router.replace('/login')
    toast.success('已退出登录')
  } catch (error) {
    toast.error(error instanceof Error ? error.message : '退出失败')
  }
}
</script>

<template>
  <button type="button" @click="signOut" title="退出登录" aria-label="退出"><DeckIcon name="signout" /><span>退出</span></button>
</template>

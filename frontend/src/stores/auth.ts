// Auth Store - Manages user authentication state
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

import type { User } from '../api/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const isOwner = computed(() => user.value?.role === 'admin')

  function setUser(value: User | null) {
    user.value = value
  }

  return { user, isOwner, setUser }
})

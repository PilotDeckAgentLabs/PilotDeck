// Auth Store - Manages user authentication state
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

import type { User } from '../api/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const loginMessage = ref<{ text: string; registrationHint?: string }>()
  const isCloud = computed(() => Boolean(user.value?.libraryId))
  const isOwner = computed(() => user.value?.role === 'admin')

  function setUser(value: User | null) {
    user.value = value
  }

  // Cookies are shared across tabs, while task drafts, reports and tokens live in memory.
  // Drop the entire old page before loading another account, including any selected IDs.
  function restartSession() {
    document.documentElement.hidden = true
    window.location.replace('/login')
  }

  const sessionEvent = 'pilotdeck-session-change'
  const channel = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(sessionEvent) : null
  if (channel) channel.onmessage = restartSession
  else window.addEventListener('storage', event => {
    if (event.key === sessionEvent) restartSession()
  })
  function notifySessionChange() {
    if (channel) channel.postMessage('refresh')
    else localStorage.setItem(sessionEvent, String(Date.now()))
  }

  window.addEventListener('pagehide', event => {
    if (event.persisted && isCloud.value) document.documentElement.hidden = true
  })
  window.addEventListener('pageshow', event => {
    if (event.persisted && isCloud.value) restartSession()
  })

  return { user, loginMessage, isOwner, isCloud, setUser, restartSession, notifySessionChange }
})

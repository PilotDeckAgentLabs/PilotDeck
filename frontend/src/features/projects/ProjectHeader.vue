<script setup lang="ts">
import ConsoleHeader from '../../components/ConsoleHeader.vue'
import DeckIcon from '../../components/DeckIcon.vue'
import { useAuthStore } from '../../stores/auth'
const auth = useAuthStore()
defineEmits<{
  'show-stats': []
  'show-ops': []
  'add-project': []
}>()
</script>

<template>
  <ConsoleHeader class="project-header">
    <template #tools>
      <span v-if="!auth.isCloud" class="username" :title="auth.user?.username">{{ auth.user?.username }}</span>
      <button @click="$emit('show-stats')"><DeckIcon name="progress" />统计信息</button>
      <button v-if="!auth.isCloud" @click="$emit('show-ops')">运维</button>
    </template>
    <button class="primary" @click="$emit('add-project')"><DeckIcon name="plus" />添加项目</button>
  </ConsoleHeader>
</template>

<style scoped>
.username { color: var(--text-secondary); max-width: 96px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; margin-right: 6px }
@media (max-width: 1260px) { .username { display: none } }
</style>

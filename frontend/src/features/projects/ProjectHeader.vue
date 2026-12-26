<script setup lang="ts">
import ConsoleHeader from '../../components/ConsoleHeader.vue'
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
      <span class="username">{{ auth.user?.username }}</span>
      <button @click="$emit('show-stats')">统计信息</button>
      <button @click="$emit('show-ops')">运维</button>
    </template>
    <button class="primary" @click="$emit('add-project')">＋ 添加项目</button>
  </ConsoleHeader>
</template>

<style scoped>
.project-header { position: sticky; top: 0; z-index: 50; backdrop-filter: var(--backdrop-blur) }
.username { color: var(--text-secondary); margin-right: 6px }
@media (max-width: 1100px) { .username { display: none } }
</style>

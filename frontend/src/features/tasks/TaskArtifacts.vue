<script setup lang="ts">
import { computed } from 'vue'
import { useToast } from '../../composables/useToast'

const props = defineProps<{ artifact: string }>()
const locations = computed(() => props.artifact.split(/\r?\n/)
  .filter(line => line.trim())
  .map(line => ({ text: line, href: safeLink(line) })))

function safeLink(line: string) {
  try {
    const u = new URL(line)
    return ['http:', 'https:'].includes(u.protocol) && !u.username && !u.password && !u.search
      ? u.href : undefined
  } catch { return undefined }
}
const toast = useToast()
async function copyArtifact(path: string) {
  try { await navigator.clipboard.writeText(path); toast.success('已复制制品位置') }
  catch { toast.error('请选中制品位置手动复制') }
}
</script>

<template>
  <div v-for="({ text, href }, index) in locations" :key="index" class="artifact file-ref">
    <a v-if="href" :href="href" target="_blank" rel="noopener noreferrer">{{ text }} ↗</a>
    <code v-else>{{ text }}</code>
    <button type="button" class="no-print" @click="copyArtifact(text)">复制{{ href ? '链接' : '路径' }}</button>
  </div>
</template>

<style scoped>
.artifact.file-ref {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  margin: 8px 0;
  overflow-wrap: anywhere;
}
.file-ref code { user-select: all; white-space: pre-wrap }
.file-ref button { font-size: 13px; white-space: nowrap }
@media print {
  .artifact.file-ref { display: block; padding: 0; background: transparent }
}
</style>

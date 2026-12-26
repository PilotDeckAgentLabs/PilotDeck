<script setup lang="ts">
import DeckIcon from '../../components/DeckIcon.vue'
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
  <div v-if="locations.length" class="artifact-list">
    <div v-for="({ text, href }, index) in locations" :key="index" class="artifact file-ref">
      <a v-if="href" :href="href" target="_blank" rel="noopener noreferrer">{{ text }} ↗</a>
      <code v-else>{{ text }}</code>
      <button type="button" class="no-print" @click="copyArtifact(text)">
        <DeckIcon name="copy" /> 复制{{ href ? '链接' : '路径' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.artifact-list { border: 1px solid var(--border-color); border-radius: 10px; margin: 12px 0 }
.artifact.file-ref {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  padding: 6px 9px 6px 14px;
  margin: 0;
  border-radius: 0;
  background: transparent;
  overflow-wrap: anywhere;
}
.file-ref + .file-ref { border-top: 1px solid var(--border-color) }
.file-ref a { text-underline-offset: 3px }
.file-ref code { user-select: all; white-space: pre-wrap; font-size: 13px; color: var(--text-primary) }
.file-ref button {
  display: inline-flex; align-items: center; gap: 5px; padding: 7px 8px;
  font-size: 13px; white-space: nowrap; color: var(--accent);
  background: transparent; border: none;
}
.file-ref svg { width: 15px; height: 15px }
@media (max-width: 860px) {
  .artifact.file-ref { gap: 8px; padding: 4px 6px 4px 10px }
  .file-ref button { min-height: 40px }
}
@media print {
  .artifact-list { border: none }
  .file-ref button { display: none }
  .artifact.file-ref { display: block; padding: 3px 0 }
  .file-ref code { color: inherit }
}
</style>

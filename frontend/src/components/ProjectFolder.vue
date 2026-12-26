<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ name: string }>()
// Retain the same folder color across project sorting, search and task views.
const palette = computed(() => {
  let value = 0
  for (const char of props.name) value = (31 * value + char.charCodeAt(0)) >>> 0
  return value % 6
})
</script>

<template>
  <span class="project-folder" :data-palette="palette" aria-hidden="true">
    <svg viewBox="0 0 40 36" fill="none" aria-hidden="true">
      <path d="M2 8a5 5 0 0 1 5-5h9l5 5h11a5 5 0 0 1 5 5v14a5 5 0 0 1-5 5H7a5 5 0 0 1-5-5Z" fill="currentColor"/>
      <path d="M6 12a2 2 0 0 1 2-2h23a2 2 0 0 1 2 2v15H6Z" fill="#fff" fill-opacity=".86"/>
      <path d="M2 17a4 4 0 0 1 4-4h29a4 4 0 0 1 4 5l-2 11q-1 4-5 4H8q-5 0-5-5Z" fill="var(--folder-front)"/>
      <path d="M2 17a4 4 0 0 1 4-4h29a4 4 0 0 1 4 5L32 27H3Z" fill="white" opacity=".12"/>
    </svg>
  </span>
</template>

<style scoped>
.project-folder {
  --folder: #2275bb; --folder-front: #50a0f1;
  display: grid; place-items: center; flex: none; width: 1em; height: 1em; border-radius: .29em;
  color: var(--folder); background: color-mix(in srgb, var(--folder-front) 14%, transparent);
}
.project-folder svg { width: .67em; height: .64em }
[data-palette="1"] { --folder: #545edc; --folder-front: #7884fb }
[data-palette="2"] { --folder: #c85878; --folder-front: #ee87a8 }
[data-palette="3"] { --folder: #0b917d; --folder-front: #31bbaa }
[data-palette="4"] { --folder: #b55e13; --folder-front: #f5a64e }
[data-palette="5"] { --folder: #8b4fcd; --folder-front: #ad82ef }
</style>

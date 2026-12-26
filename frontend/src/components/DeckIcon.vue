<script setup lang="ts">
const paths = {
  signout: 'M10 4H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h5 M9 12h12m-4-4 4 4-4 4',
  launch: 'M5 19 19 5M7 5h12v12',
  completed: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M8 12l3 3 5-6',
  person: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 7 0 0 1 16 0',
  tasks: 'M4 5h3v3H4z M11 6.5h9 M4 12l1.5 1.5 3-3 M11 12h9 M4 17h3v3H4z M11 18.5h9',
  spaces: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 17.5h7 M17.5 14v7',
  folder: 'M3 7V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M3 10h18',
  plug: 'M9 3v5 M15 3v5 M6 8h12v3a6 6 0 0 1-12 0V8 M12 17v4',
  sun: 'M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1 M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  moon: 'M20.5 14A9 9 0 0 1 10 3.5 8.7 8.7 0 1 0 20.5 14Z',
  more: 'M5 12h.1 M12 12h.1 M19 12h.1',
  reload: 'M20 5v5h-5 M19.7 10A8 8 0 1 0 19 16',
  plus: 'M12 5v14 M5 12h14',
  search: 'M16 10a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0 M14.5 14.5 21 21',
  inbox: 'M3 13l3-9h12l3 9v6H3z M3 13h5l2 3h4l2-3h5',
  check: 'M4 12l5 5L20 6',
  decision: 'M5 5h14v15H5z M9 3h6v4H9z M9 13l2 2 4-4',
  progress: 'M2 12h5l3-8 4 16 3-8h5',
  report: 'M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6 M9 16h4',
  arrow: 'M4 12h16 M14 6l6 6-6 6',
  right: 'm9 6 6 6-6 6',
  close: 'M6 6l12 12 M6 18 18 6',
  filter: 'M3 7h4m4 0h10 M3 17h10m4 0h4 M7 5h4v4H7z M13 15h4v4h-4z',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2',
  flag: 'M5 21V4c4-4 9 4 15 0v10c-6 4-11-4-15 0',
  message: 'M3 4h18v13H9l-6 4z M8 9h8 M8 12h5',
  copy: 'M8 8h12v13H8z M4 16V3h11',
}
defineProps<{ name: keyof typeof paths }>()
</script>

<template>
  <svg aria-hidden="true" class="deck-icon" width="18" height="18" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" :stroke-width="name==='more' ? 3.5 : 1.8" stroke-linecap="round" stroke-linejoin="round">
    <path :d="paths[name]" />
  </svg>
</template>

<style scoped>
.deck-icon { flex: none; vertical-align: middle }
</style>

<script setup lang="ts">
const shapes={
  menu:'M3 6h18M3 12h18M3 18h13',add:'M12 4v16M4 12h16',
  up:'M12 20V4m-7 7 7-7 7 7',close:'m6 6 12 12M6 18 18 6',
  expand:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',collapse:'M9 4v5H4m16 0h-5V4M4 15h5v5m6 0v-5h5',
  layers:'m12 3 10 5-10 5L2 8l10-5Zm-10 9 10 5 10-5M2 16l10 5 10-5',
  undo:'m9 5-6 6 6 6M4 11h10a6 6 0 0 1 6 6v2',new:'M13 4H6a3 3 0 0 0-3 3v11a3 3 0 0 0 3 3h11a3 3 0 0 0 3-3v-7M17 3l4 4-10 10-5 1 1-5L17 3Z',
  file:'M14 2H5v20h14V7l-5-5ZM14 2v6h5M8 13h8m-8 4h5',right:'m9 6 6 6-6 6',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',stop:'M6 6h12v12H6Z',
  edit:'m16 4 4 4-12 12H4v-4L16 4ZM14 6l4 4',search:'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  settings:'M4 7h4m4 0h8M4 17h8m4 0h4M8 7a2 2 0 1 0 4 0 2 2 0 0 0-4 0Zm4 10a2 2 0 1 0 4 0 2 2 0 0 0-4 0Z',
  check:'m4 13 5 5L20 6'
}
defineProps<{name:keyof typeof shapes}>()
</script>
<template><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" :fill="name==='stop'?'currentColor':'none'" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path :d="shapes[name]"/></svg></template>

<script setup lang="ts">
import {t} from './zh'
defineProps<{text:string}>()
</script>
<template>
  <template v-for="(part,index) in t.answerParts(text)" :key="index">
    <span v-if="index%2" class="quantity">{{part}}</span><template v-else>{{part}}</template>
  </template>
</template>
<style scoped>
.quantity{white-space:nowrap;font-variant-numeric:tabular-nums}
</style>

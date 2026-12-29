<script setup lang="ts" generic="Row extends { id: string }">
import {computed,onBeforeUnmount,onMounted,ref,watch} from 'vue'
const props=defineProps<{rows: Row[]}>()
const scroll=ref<HTMLDivElement>()
const offset=ref(0)
const pinId=ref(false)
let observer:ResizeObserver|undefined
onMounted(()=>{
  const panel=scroll.value
  const id=panel?.querySelector('th')
  if(!panel||!id)return
  // A long identifier can be wider than the viewport when the visible rows change.
  // Let it scroll away if pinning it would hide most of the data.
  observer=new ResizeObserver(()=>{
    pinId.value=panel.scrollWidth>panel.clientWidth&&id.offsetWidth*2<=panel.clientWidth
  })
  observer.observe(panel)
  observer.observe(id)
})
onBeforeUnmount(()=>observer?.disconnect())
const rowHeight=34
// Retain a screen of rows on both sides of the 250px viewport.
const windowSize=32
// Small tables remain searchable and selectable as one continuous block.
const windowed=computed(()=>props.rows.length>windowSize*8)
const first=computed(()=>!windowed.value?0:Math.max(0,Math.min(
  props.rows.length-windowSize,Math.floor(offset.value/rowHeight)-8
)))
const visible=computed(()=>windowed.value?props.rows.slice(first.value,first.value+windowSize):props.rows)
const space=computed(()=>({
  '--row-height':rowHeight+'px',
  '--leading':first.value*rowHeight+'px',
  '--trailing':(props.rows.length-first.value-visible.value.length)*rowHeight+'px'
}))
watch(()=>props.rows,()=>{
  offset.value=0
  scroll.value?.scrollTo(0,0)
})
</script>
<template>
  <div class="scroll" ref="scroll" @scroll="offset=scroll?.scrollTop??0">
    <table :class="{windowed,pinId}" :style="space" :aria-rowcount="rows.length+1">
      <thead><tr><slot name="heading"/></tr></thead>
      <tbody>
        <tr v-for="(row,i) in visible" :key="row.id" :aria-rowindex="first+i+2">
          <slot :row="row"/>
        </tr>
      </tbody>
    </table>
    <slot v-if="!rows.length" name="empty"/>
  </div>
</template>
<style scoped>
.pinId :deep(th){z-index:2}
.pinId :deep(:is(th,td):first-child){position:sticky;left:0;background:var(--bg);box-shadow:1px 0 var(--line);z-index:1}
.pinId :deep(th:first-child){z-index:3}
.windowed :deep(td){white-space:nowrap;box-sizing:border-box;height:var(--row-height);line-height:18px}
.windowed tbody::before,.windowed tbody::after{content:'';display:table-row}
.windowed tbody::before{height:var(--leading)}
.windowed tbody::after{height:var(--trailing)}
</style>

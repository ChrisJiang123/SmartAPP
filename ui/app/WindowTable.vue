<script setup lang="ts" generic="Row extends { id: string }">
import {computed,nextTick,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import {vReadingEdges} from './zoneEdges'
const props=defineProps<{rows: Row[];target?:{id:string;turn:number;field?:string}}>()
const scroll=ref<HTMLDivElement>()
const offset=ref(0)
const pinId=ref(false)
let observer:ResizeObserver|undefined
let alignedLeft:number|undefined
let details:HTMLDetailsElement|null=null
function showOnOpen(){
  if(details?.open)reveal()
}
onMounted(()=>{
  const panel=scroll.value
  const head=panel?.querySelector('thead')?.rows[0]
  if(!panel||!head)return
  // A closed native details element can retain its last measured width
  // and height. Reopening it need not trigger a resize notification.
  details=panel.closest('details')
  details?.addEventListener('toggle',showOnOpen)
  // A long identifier can be wider than the viewport when the visible rows change.
  // Let it scroll away if pinning it would hide most of the data.
  let open=false,width=0
  observer=new ResizeObserver(()=>{
    const shown=panel.clientHeight>0
    if(shown&&!open)reveal()
    else if(shown&&width!==panel.clientWidth&&props.target?.field&&alignedLeft!=null){
      // A wider viewport may clamp scrollLeft. Otherwise, keep the column
      // the reader deliberately scrolled to until another lookup or reopen.
      const expected=Math.min(alignedLeft,panel.scrollWidth-panel.clientWidth)
      const row=panel.querySelector('tr[aria-current=true]')
      if(row&&Math.round(panel.scrollLeft)===Math.round(expected))showField(panel,row,props.target.field)
      else alignedLeft=undefined
    }
    width=panel.clientWidth
    open=shown
    const [id,...columns]=Array.from(head.cells,cell=>cell.getBoundingClientRect().width)
    // Every reading must fit beside a pinned ID, even a precise coordinate.
    pinId.value=panel.scrollWidth>width&&id*2<=width&&columns.every(size=>id+size<=width)
  })
  observer.observe(panel)
  for(const label of Array.from(head.cells))observer.observe(label)
})
onBeforeUnmount(()=>{
  observer?.disconnect()
  details?.removeEventListener('toggle',showOnOpen)
})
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
function showField(panel:HTMLDivElement,row:Element,field?:string){
  alignedLeft=undefined
  panel.scrollLeft=0
  if(!field)return
  const cell=Array.from(row.children).find(child=>child.getAttribute('data-field')===field)
  if(!cell)return
  const right=panel.getBoundingClientRect().left+panel.clientLeft+panel.clientWidth
  const hidden=cell.getBoundingClientRect().right-right
  if(hidden>0)panel.scrollLeft=Math.ceil(hidden)
  alignedLeft=panel.scrollLeft
}
// Move only the inner panel. scrollIntoView would also shift the conversation.
function reveal(){
  const panel=scroll.value, target=props.target
  if(!panel?.clientHeight||!target)return
  const index=props.rows.findIndex(row=>row.id===target.id)
  if(index<0)return
  if(windowed.value){
    // Materialize the target before measuring its actual screen position.
    offset.value=index*rowHeight
    panel.scrollTop=offset.value
  }
  nextTick(()=>{
    if(panel!==scroll.value||target!==props.target||!panel.clientHeight)return
    const row=panel.querySelector('tr[aria-current=true]')
    const head=panel.querySelector('thead')
    if(!row||!head)return
    const top=panel.getBoundingClientRect().top+head.clientHeight
    const rect=row.getBoundingClientRect()
    showField(panel,row,target.field)
    panel.scrollTop+=rect.top-top-(panel.clientHeight-head.clientHeight-rect.height)/2
  })
}
watch([()=>props.target?.id,()=>props.target?.turn,()=>props.rows],reveal,{flush:'post'})
</script>
<template>
  <div class="scroll" ref="scroll" @scroll="offset=scroll?.scrollTop??0">
    <table v-reading-edges="pinId" :class="{windowed,pinId}" :style="space" :aria-rowcount="rows.length+1">
      <thead><tr><slot name="heading"/></tr></thead>
      <tbody>
        <tr v-for="(row,i) in visible" :key="row.id" :aria-current="row.id===target?.id?true:undefined" :aria-rowindex="first+i+2">
          <slot :row="row"/>
        </tr>
      </tbody>
    </table>
    <slot v-if="!rows.length" name="empty"/>
  </div>
</template>
<style scoped>
.scroll{max-height:min(250px,var(--reading-height,250px))}
.pinId :deep(th){z-index:2}
.pinId :deep(:is(th,td):first-child){position:sticky;left:0;background:var(--bg);box-shadow:1px 0 var(--line);z-index:1}
.pinId :deep(th:first-child){z-index:3}
.windowed :deep(td){white-space:nowrap;box-sizing:border-box;height:var(--row-height);line-height:18px}
.windowed tbody::before,.windowed tbody::after{content:'';display:table-row}
.windowed tbody::before{height:var(--leading)}
.windowed tbody::after{height:var(--trailing)}
tbody tr[aria-current=true],tbody tr[aria-current=true] :deep(td){background:var(--soft)}
tbody tr[aria-current=true] :deep(td[aria-current=true]){box-shadow:inset 0 -2px var(--ink);font-weight:600}
tbody tr[aria-current=true] :deep(td:first-child){box-shadow:inset 3px 0 var(--ink),1px 0 var(--line);font-weight:600}
</style>

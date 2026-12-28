<script setup lang="ts">
import {ref} from 'vue'
import {api} from './types'
import {t} from './zh'

const emit=defineEmits<{cleared:[]}>()
type Review={ticket:string;chats:number;versions:number;datasets:number;pending:number}
const review=ref<Review>(),busy=ref(false),error=ref(false)
async function inspect(){
  busy.value=true
  error.value=false
  try{review.value=await api<Review>('records/review',{})}
  catch{error.value=true}
  finally{busy.value=false}
}
async function clear(){
  if(busy.value||!review.value)return
  busy.value=true
  try{
    const reply=await api<{checkpointPending:boolean}>('records/clear',{ticket:review.value.ticket})
    if(reply.checkpointPending)window.alert(t.recordCheckpoint)
    emit('cleared')
  }catch{
    review.value=undefined
    error.value=true
    busy.value=false
  }
}
</script>
<template>
  <section class="record-settings">
    <template v-if="review">
      <strong>{{t.reviewCount(review.chats,review.versions,review.datasets)}}</strong>
      <p>{{t.recordWarning}}</p>
      <div class="confirmation">
        <button data-control="settings" :disabled="busy" @click="review=undefined">{{t.keepRecords}}</button>
        <button data-control="settings" class="clear" :disabled="busy" @click="clear">{{t.confirmClear}}</button>
      </div>
    </template>
    <button v-else data-control="settings" :disabled="busy" @click="inspect">{{t.manageRecords}}</button>
    <p v-if="error" role="alert">{{t.recordError}}</p>
  </section>
</template>
<style scoped>
.record-settings{font-size:13px;margin-top:10px;padding-top:6px;border-top:1px solid var(--line)}
.record-settings p{margin:6px 0;color:var(--mute);line-height:1.55;font-size:12px}
.confirmation{display:flex;justify-content:space-between;gap:6px}
.record-settings button{padding:0;text-decoration:underline}
.record-settings .clear{color:#c0412f}
@media(prefers-color-scheme:dark){.record-settings .clear{color:#ff9180}}
</style>

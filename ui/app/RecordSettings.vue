<script setup lang="ts">
import {ref} from 'vue'
import {api} from './types'
import {t} from './zh'

const emit=defineEmits<{cleared:[]}>()
type Review={ticket:string;chats:number;versions:number;datasets:number;pending:number}
type Policy={days:number|null;removed:number;failed:boolean}
const retention=ref<Policy>(),days=ref('')
const review=ref<Review>(),busy=ref(false),error=ref(false)
async function inspect(){
  busy.value=true
  error.value=false
  try{
    retention.value=await api<Policy>('records/retention')
    days.value=retention.value.days?.toString()??''
    review.value=await api<Review>('records/review',{})
  }
  catch{error.value=true}
  finally{busy.value=false}
}
function validDays(){
  return /^[1-9]\d*$/.test(days.value)&&Number.isSafeInteger(Number(days.value))
}
async function applyPolicy(value:number|null){
  if(busy.value||(value!==null&&!validDays()))return
  busy.value=true
  error.value=false
  try{
    retention.value=await api<Policy>('records/retention',{days:value,confirmed:true})
    days.value=retention.value.days?.toString()??''
  }catch{error.value=true}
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
      <section v-if="retention" class="retention">
        <p>{{retention.days?t.keepFor(retention.days):t.forever}}</p>
        <p v-if="retention.failed" role="alert">{{t.retentionFailed}}</p>
        <p v-else-if="retention.removed">{{t.expiredCount(retention.removed)}}</p>
        <label>{{t.keepDays}}
          <input data-control="settings" :disabled="busy" type="text" inputmode="numeric" v-model="days" :placeholder="t.days"/>
        </label>
        <template v-if="days!==String(retention.days??'') && days">
          <p v-if="validDays()">{{t.expiryWarning(days)}}</p>
          <p v-else>{{t.wholeDays}}</p>
          <button data-control="settings" :disabled="busy||!validDays()" @click="applyPolicy(Number(days))">{{t.enableRetention}}</button>
        </template>
        <button v-if="retention.days||retention.failed" data-control="settings" :disabled="busy" @click="applyPolicy(null)">{{t.disableRetention}}</button>
      </section>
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
.retention{padding-bottom:6px;border-bottom:1px solid var(--line)}
.retention label{display:flex;align-items:center;justify-content:space-between}
.retention input{background:var(--bg);border:1px solid var(--line);border-radius:8px;width:82px;padding:5px;font:inherit;text-align:right}
.retention button{margin-right:12px}
.confirmation{display:flex;justify-content:space-between;gap:6px}
.record-settings button{padding:0;text-decoration:underline}
.record-settings .clear{color:#c0412f}
@media(prefers-color-scheme:dark){.record-settings .clear{color:#ff9180}}
</style>

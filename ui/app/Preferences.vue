<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {api} from './types'
import {t} from './zh'
import RecordSettings from './RecordSettings.vue'
type Prefs={provider:'glm'|'local';policy:'D0'|'local';configured:boolean;writeMode:'ask'|'project'|'full'}
const emit=defineEmits<{change:[value:Prefs];cleared:[]}>()
const prefs=ref<Prefs>()
const invalid=ref(false)
async function restore(event:Event){
  const writeMode=(event.target as HTMLSelectElement).value
  if(saving.value||!invalid.value||!Object.hasOwn(t.writeModes,writeMode))return
  saving.value=true
  error.value=false
  try{
    prefs.value=await api<Prefs>('preferences',{provider:'local',policy:'local',writeMode})
    invalid.value=false
    emit('change',prefs.value)
  }catch{error.value=true;(event.target as HTMLSelectElement).value=''}
  finally{saving.value=false}
}
const error=ref(false),saving=ref(false)
const key=ref('')
onMounted(async()=>{
  try{
    const status=await api<Prefs|{invalid:true}>('preferences?recovery=true')
    if('invalid' in status)invalid.value=true
    else prefs.value=status
  }catch{error.value=true}
})
async function save(forget=false){
  if(!prefs.value || saving.value)return
  saving.value=true
  error.value=false
  try{
    const {provider,policy,writeMode}=prefs.value
    prefs.value=await api<Prefs>('preferences',{provider,policy,writeMode,forget,key:forget?null:key.value||null})
    emit('change',prefs.value)
  }catch{error.value=true}
  finally{saving.value=false;key.value=''}
}
</script>
<template>
  <div class="preferences">
    <template v-if="invalid">
      <small role="alert">{{t.restoreSettings}}</small>
      <label>{{t.writeLabel}} <select data-control="settings" :aria-label="t.writeLabel" :disabled="saving" @change="restore">
        <option value="" disabled selected>{{t.restoreChoice}}</option>
        <option v-for="(name,mode) in t.writeModes" :value="mode" :key="mode">{{name}}</option>
      </select></label>
    </template>
    <template v-else-if="prefs">
      <label>{{t.model}} <select data-control="settings" :disabled="saving" v-model="prefs.provider" @change="key='';save()">
        <option value="local">{{t.offline}}</option><option value="glm">{{t.cloud}}</option>
      </select></label>
      <template v-if="prefs.provider==='glm'">
        <div v-if="prefs.configured"><small>{{t.stored}}</small><button data-control="settings" @click="save(true)">{{t.removeKey}}</button></div>
        <input v-else data-control="settings" type="password" autocomplete="off" maxlength="512" v-model="key" :placeholder="t.key" @keydown.enter.prevent="save()"/>
      </template>
      <label>{{t.privacy}} <select data-control="settings" :disabled="saving" v-model="prefs.policy" @change="save()">
        <option value="local">{{t.locked}}</option><option value="D0">{{t.onlySchema}}</option>
      </select></label>
      <label>{{t.writeLabel}} <select data-control="settings" :aria-label="t.writeLabel" :disabled="saving" v-model="prefs.writeMode" @change="save()">
        <option v-for="(name,mode) in t.writeModes" :value="mode" :key="mode">{{name}}</option>
      </select></label>
      <small>{{t.writeHints[prefs.writeMode]}}</small>
      <small v-if="prefs.provider==='glm'">{{prefs.policy==='local'?t.blocked:t.keyHint}}</small>
    </template>
    <RecordSettings @cleared="emit('cleared')"/>
    <small v-if="error" role="alert">{{t.settingsError}}</small>
  </div>
</template>
<style scoped>
label, .preferences div{display:flex;align-items:center;justify-content:space-between;font-size:14px;padding:6px 0}
select,input{font:inherit;color:inherit;border:1px solid var(--line);background:var(--bg);border-radius:8px;padding:5px}
input{width:100%;font-size:14px;padding:8px}
small{font-size:12px;display:block;color:var(--mute)} button{font-size:12px;text-decoration:underline}
</style>

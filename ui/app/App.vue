<script setup lang="ts">
import {computed, nextTick, onMounted, onBeforeUnmount, ref, shallowRef} from 'vue'
import type {Chat,State,MapData,Upload} from './types'
import {api} from './types'
import {t} from './zh'
import {download} from './export'
import Icon from './Icon.vue'
import MapPane from '../preview/MapPane.vue'
import Thumbnail from '../preview/Thumbnail.vue'

const state=shallowRef<State>()
const preview=shallowRef<MapData|null>(null), prior=shallowRef<MapData|null>(null)
const log=ref<HTMLElement>(), picker=ref<HTMLInputElement>(), input=ref<HTMLTextAreaElement>()
const drawer=ref(false), settings=ref(false), full=ref(false), drag=ref(false)
const query=ref(''), text=ref(''), error=ref(''), sending=ref(false), reading=ref(false)
const chats=ref<Chat[]>([]), files=shallowRef<Upload[]>([])
const busy=computed(()=>state.value?.busy)
const current=computed(()=>state.value?.current)
const entries=computed(()=>state.value?.entries||[])
const last=computed(()=>entries.value.at(-1))
const blank=computed(()=>!entries.value.length && !busy.value && !sending.value)
const filtered=computed(()=>chats.value.filter(c=>c.label && c.label.toLowerCase().includes(query.value.toLowerCase())))
const hint=computed(()=>busy.value?t.steer:last.value?.options?t.ask:blank.value?t.first:current.value?t.next:t.again)
const choices=computed(()=>files.value.length?t.attached:t.suggestions)
const header=computed(()=>busy.value?.steps.at(-1))
let timer:number, generation=0
function close(){preview.value=null;prior.value=null;full.value=false}
function display(value:State){
  preview.value=value.current
  prior.value=value.before
}
function bottom(){
  nextTick(()=>{if(log.value)log.value.scrollTop=log.value.scrollHeight})
}
function resize(){
  if(input.value){
    input.value.style.height='auto'
    input.value.style.height=input.value.scrollHeight+'px'
  }
}
function reset(){
  drawer.value=false
  settings.value=false
  query.value=''
  text.value=''
  error.value=''
  files.value=[]
  nextTick(()=>{resize();input.value?.focus()})
}
function accept(value:State,initial=false){
  const changed=value.current?.version!==current.value?.version
  state.value=value
  if(initial || changed)display(value)
  bottom()
  window.clearTimeout(timer)
  if(value.busy){
    const ticket=generation
    timer=window.setTimeout(async()=>{
      try{
        const latest=await api<State>('chats/'+value.id)
        if(ticket===generation)accept(latest)
      }catch{error.value=t.fail}
    },130)
  }
}
async function select(id?:string){
  const ticket=++generation
  try{
    const s=await api<State>(id?'chats/'+id:'chats',id?undefined:{})
    if(ticket!==generation)return
    reset();full.value=false;accept(s,true)
  }catch{error.value=t.fail}
}
async function list(){
  chats.value=await api<Chat[]>('chats')
}
async function menu(){
  drawer.value=!drawer.value;settings.value=false
  if(drawer.value){
    try{await list()}catch{error.value=t.fail}
  }
}
let requests=Promise.resolve()
function say(sentence=text.value){
  if(!sentence.trim()||!state.value||reading.value)return
  const id=state.value.id,uploads=files.value
  text.value=''
  files.value=[]
  nextTick(()=>{resize();input.value?.focus()})
  // Serialize submissions while leaving the composer available for an immediate correction.
  requests=requests.then(async()=>{
    if(id!==state.value?.id)return
    const ticket=++generation
    sending.value=true
    try{
      const result=await api<State>('chats/'+id+'/say',{text:sentence.trim(),files:uploads})
      if(generation===ticket){error.value='';accept(result)}
    }catch{
      error.value=t.fail
      if(!text.value)edit(sentence)
      if(!files.value.length)files.value=uploads
    }finally{sending.value=false}
  })
}
async function stop(){
  const ticket=++generation
  try{
    const s=await api<State>('chats/'+state.value?.id+'/stop',{})
    if(ticket===generation)accept(s)
  }catch{error.value=t.fail}
}
function keydown(e:KeyboardEvent){
  if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){
    e.preventDefault()
    void say()
  }
}
async function upload(items:FileList|null){
  drag.value=false
  if(!items?.length)return
  error.value=''
  reading.value=true
  try{
    const incoming=Array.from(items)
    if(incoming.some(f=>!/\.(geojson|json)$/i.test(f.name))||incoming.length+files.value.length>2)
      throw new Error()
    const decoder=new TextDecoder('utf-8',{fatal:true})
    const data=await Promise.all(incoming.map(async f=>({name:f.name,content:decoder.decode(await f.arrayBuffer())})))
    files.value=[...files.value,...data]
    input.value?.focus()
  }catch{error.value=t.fileError}
  finally{if(picker.value)picker.value.value='';reading.value=false}
}
async function open(v:number){
  try{
    const item=await api<State>('chats/'+state.value?.id+'/version/'+v)
    if(item.id===state.value?.id)display(item)
  }catch{error.value=t.fail}
}
function edit(value:string){
  text.value=value
  nextTick(()=>{resize();input.value?.focus()})
}
function escape(){
  if(full.value)full.value=false
  else if(drawer.value)drawer.value=false
  else if(files.value.length)files.value=[]
  else close()
}
onMounted(async()=>{
  try{await list();await select(chats.value[0]?.id)}
  catch{error.value=t.fail}
})
onBeforeUnmount(()=>{generation++;window.clearTimeout(timer)})
</script>
<template>
<main :class="{split:preview,full,blank}" @keydown.esc="escape" @dragover.prevent="drag=true" @drop.prevent="upload($event.dataTransfer?.files??null)">
  <section class="chat">
    <button data-control="drawer" class="icon menu" :aria-label="t.menu" @click="menu"><Icon name="menu"/></button>
    <div ref="log" class="log" aria-live="polite" v-if="!blank">
      <div class="conversation">
        <article v-for="(entry,i) in entries" :key="state!.id+'-'+i">
          <div class="me">
            <button v-if="entry===last" data-control="edit_message" class="icon edit" :aria-label="t.edit" @click="edit(entry.user)"><Icon name="edit"/></button>
            <div><small v-if="entry.files?.length">{{entry.files.join(' · ')}}</small>{{entry.user}}</div>
          </div>
          <section class="response">
            <details class="step" v-if="entry.steps?.length && entry.notices">
              <summary data-control="step_toggle">{{t.check}}</summary>
              <ol><li v-for="line in entry.steps" :key="line">{{line}}</li></ol>
              <p v-for="line in entry.notices" :key="line">{{line}}</p>
            </details>
            <p>{{entry.answer}}</p>
            <div v-if="entry.options && entry===last && !busy" class="options">
              <button v-for="option in entry.options" data-control="option" :key="option" @click="say(option)">{{option}}</button>
            </div>
            <template v-if="entry.version">
              <div class="result" v-if="current && entry.version===current.version && entries.findLastIndex(e=>e.version===entry.version)===i">
                <div class="card">
                  <Thumbnail :data="current"/>
                  <div>
                    <strong>{{current.query.title}}</strong>
                    <small>{{t.version(current.version)}} · {{t.summary(current.count)}} · {{t.explore}}</small>
                    <div class="actions">
                      <button data-control="result_open" @click="display(state!)">{{t.open}}</button>
                      <button data-control="result_export" @click="download(current)">{{t.export}}</button>
                      <button v-if="current.parent" data-control="undo" @click="say(t.undo)">{{t.undo}}</button>
                    </div>
                  </div>
                </div>
                <details class="table">
                  <summary data-control="step_toggle">{{t.title}} · {{current.count}}</summary>
                  <div class="scroll"><table>
                    <thead><tr><th>{{t.id}}</th><th>{{t.distance}}</th><th>{{t.area}}</th></tr></thead>
                    <tbody><tr v-for="row in current.rows" :key="row.id"><td>{{row.id}}</td><td>{{row.distance.toFixed(2)}}</td><td>{{row.area.toFixed(2)}}</td></tr></tbody>
                  </table><p v-if="!current.count">{{t.none}}</p></div>
                </details>
              </div>
              <button v-else class="past" data-control="result_open" @click="open(entry.version)">{{t.version(entry.version)}} · {{t.previous}} <Icon name="right"/></button>
            </template>
          </section>
        </article>
        <template v-if="busy">
          <div class="me"><div>{{busy.words.join('\n')}}</div></div>
          <details class="step processing">
            <summary data-control="step_toggle"><i></i>{{header?t.steps+header+'…':t.status}} <span v-if="busy.steps.length">{{busy.steps.length}} / 4</span></summary>
            <ol><li v-for="line in busy.steps" :key="line">{{line}}</li></ol>
          </details>
        </template>
      </div>
    </div>
    <div class="dock">
      <h1 v-if="blank">{{t.hello}}</h1>
      <div v-if="error" class="error" role="alert">{{error}}</div>
      <div class="composer">
        <div class="attachments" v-if="files.length || reading">
          <button v-for="(file,i) in files" :key="i" data-control="attach" :aria-label="t.clear+file.name" @click="files=files.filter((_,j)=>j!==i)"><Icon name="file"/>{{file.name}}<Icon name="close"/></button>
          <small v-if="reading">{{t.loading}}</small>
        </div>
        <div class="line">
          <input hidden ref="picker" data-control="attach" type="file" multiple accept=".geojson,.json" @change="upload(picker?.files??null)"/>
          <button class="icon plus" data-control="attach" :title="t.attach" :aria-label="t.attach" @click="picker?.click()"><Icon name="add"/></button>
          <textarea data-control="input" ref="input" :aria-label="t.input" rows="1" maxlength="2000" :placeholder="hint" v-model="text" @keydown="keydown" @input="resize"></textarea>
          <button v-if="text.trim() || !blank" class="icon send" data-control="send_stop" :aria-label="busy?t.stop:t.send" :disabled="!busy&&!text.trim()" @click="busy?stop():say()"><Icon :name="busy?'stop':'up'"/></button>
        </div>
      </div>
      <div class="suggestions" v-if="blank">
        <button v-for="line in choices" :key="line" data-control="suggestion" v-show="!text" @click="say(line)">{{line}}</button>
      </div>
    </div>
  </section>
  <MapPane v-if="preview" :data="preview" :before="prior" :full="full" @close="close" @expand="full=!full"/>
  <div v-if="drawer" class="curtain" @click.self="drawer=false">
    <aside class="drawer">
      <button data-control="drawer" class="icon" :aria-label="t.close" @click="drawer=false"><Icon name="menu"/></button>
      <button data-control="new_chat" @click="select()"><Icon name="new"/>{{t.newChat}}</button>
      <label class="search"><Icon name="search"/><input data-control="search_chat" v-model="query" :placeholder="t.search"/></label>
      <small>{{t.recent}}</small>
      <div class="recent">
        <button v-for="c in filtered" :key="c.id" data-control="chat_item" :class="{selected:c.id===state?.id}" @click="select(c.id)">{{c.label}}</button>
        <small v-if="!filtered.length">{{query?t.noMatch:t.empty}}</small>
      </div>
      <button data-control="settings" @click="settings=!settings"><Icon name="settings"/>{{t.settings}}</button>
      <div v-if="settings" class="preferences">
        <p>{{t.model}}<span>{{t.offline}}</span></p><p>{{t.privacy}}<span>{{t.locked}}</span></p>
      </div>
    </aside>
  </div>
  <div v-if="drag" class="drop" @dragleave="drag=false">{{t.drop}}</div>
</main>
</template>

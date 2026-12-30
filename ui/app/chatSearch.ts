import {computed, ref, shallowRef, watch} from 'vue'
import type {Ref} from 'vue'
import {api, type Chat} from './types'
import {t} from './zh'

export type Hit={id:string;turn:number;part:'user'|'answer';snippet:string}
type Result={hits:Hit[];partial:boolean}
type Row=Chat&{hit?:Hit}

const searchKey=(value:string)=>value.normalize('NFKC').trim().toLowerCase()

export function useChatSearch(query:Ref<string>,chats:Ref<Chat[]>){
  const hits=shallowRef(new Map<string,Hit>())
  const searching=ref(false),notice=ref('')
  const filtered=computed(()=>{
    const key=searchKey(query.value)
    const titles:Row[]=[],messages:Row[]=[]
    // Append body hits after the instant title matches. Loading more results
    // must not change the meaning of a keyboard selection already on screen.
    for(const chat of chats.value){
      if(!chat.label)continue
      if(searchKey(chat.label).includes(key))titles.push(chat)
      else if(hits.value.has(chat.id))messages.push({...chat,hit:hits.value.get(chat.id)})
    }
    return titles.concat(messages)
  })
  watch([query,chats],([raw],_,onCleanup)=>{
    const text=raw.trim()
    hits.value=new Map()
    notice.value=''
    searching.value=!!text
    if(!text)return
    const request=new AbortController()
    const timer=window.setTimeout(async()=>{
      try{
        const result=await api<Result>('chats/search',{text},request.signal)
        if(request.signal.aborted)return
        hits.value=new Map(result.hits.map(hit=>[hit.id,hit]))
        if(result.partial)notice.value=t.searchPartial
      }catch{
        if(!request.signal.aborted)notice.value=t.searchUnavailable
      }finally{
        if(!request.signal.aborted)searching.value=false
      }
    },150)
    onCleanup(()=>{
      window.clearTimeout(timer)
      request.abort()
    })
  })
  return {filtered,searching,notice}
}

import {computed, ref, shallowRef, watch} from 'vue'
import type {Ref} from 'vue'
import {api, type Chat} from './types'
import {t} from './zh'
import {messageLimit,exceedsLimit} from './textLimit'

export type Hit={id:string;turn:number;part:'user'|'answer';snippet:string;offsets?:[number,number]}
type Result={hits:(Hit&{snippetOffsets?:[number,number]})[];partial:boolean}
type Row=Chat&{hit?:Hit;parts?:[string,string,string];detail?:{full:string;tail:string}}

function hitParts(hit:Result['hits'][number]):Row['parts']{
  if(!hit.snippetOffsets)return
  const [start,end]=hit.snippetOffsets
  const points=Array.from(hit.snippet)
  if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||start>=end||end>points.length)return
  return [points.slice(0,start).join(''),points.slice(start,end).join(''),points.slice(end).join('')]
}

const searchKey=(value:string)=>value.normalize('NFKC').trim().toLowerCase()

export function clearMatch(){
  CSS.highlights?.delete('chat-hit')
}

export function markMatch(target:HTMLElement,hit:Hit){
  if(!hit.offsets||!CSS.highlights)return
  const [start,end]=hit.offsets
  if(start<0||start>=end)return
  // Search counts code points. DOM ranges count UTF-16 units and a quantity
  // may live in its own span. Keep the actual text and the selection untouched.
  const walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT)
  const range=document.createRange()
  let before=0
  for(let node=walker.nextNode();node;node=walker.nextNode()){
    const points=Array.from(node.textContent||'')
    const after=before+points.length
    if(before<=start&&start<after)range.setStart(node,points.slice(0,start-before).join('').length)
    if(end<=after){
      range.setEnd(node,points.slice(0,end-before).join('').length)
      CSS.highlights.set('chat-hit',new Highlight(range))
      return range
    }
    before=after
  }
}

function showNames(rows:Row[],hits:Map<string,Hit>){
  // A title match keeps its place and Enter action. Add context only from
  // the same visible opening question, never from a later message or reply.
  const labels=new Set<string>(),repeated=new Set<string>()
  for(const {label} of rows){
    if(labels.has(label))repeated.add(label)
    labels.add(label)
  }
  if(!repeated.size)return rows
  return rows.map(row=>{
    const hit=hits.get(row.id),label=row.label
    if(!repeated.has(label)||hit?.turn!==1||hit.part!=='user'||!hit.snippet.startsWith(label))return row
    const tail=hit.snippet.slice(label.length)
    if(!tail.trim()||tail==='…')return row
    // Include the end of the current clause when the 36-character label
    // splits a coordinate reference or a measurement in the middle.
    const boundary=Math.max(label.lastIndexOf('，'),label.lastIndexOf('。'),label.lastIndexOf(','))
    return {...row,detail:{full:hit.snippet,tail:hit.snippet.slice(boundary+1).trimStart()}}
  })
}

export function useChatSearch(query:Ref<string>,chats:Ref<Chat[]>){
  const hits=shallowRef(new Map<string,Result['hits'][number]>())
  const searching=ref(false),notice=ref('')
  let scheduled:(()=>void)|undefined
  const searchNow=()=>scheduled?.()
  const tooLong=computed(()=>exceedsLimit(query.value))
  const filtered=computed(()=>{
    if(tooLong.value)return []
    const key=searchKey(query.value)
    const titles:Row[]=[],messages:Row[]=[]
    // Append body hits after the instant title matches. Loading more results
    // must not change the meaning of a keyboard selection already on screen.
    for(const chat of chats.value){
      if(!chat.label)continue
      if(searchKey(chat.label).includes(key))titles.push(chat)
      else{
        const hit=hits.value.get(chat.id)
        if(hit)messages.push({...chat,hit,parts:hitParts(hit)})
      }
    }
    const named=key&&hits.value.size?showNames(titles,hits.value):titles
    return named.concat(messages)
  })
  watch([query,chats],([raw],_,onCleanup)=>{
    const text=raw.trim()
    hits.value=new Map()
    notice.value=tooLong.value?t.searchLimit(messageLimit):''
    searching.value=!!text&&!tooLong.value
    if(!searching.value)return
    const request=new AbortController()
    const send=async()=>{
      // An explicit request can arrive before the typing delay expires.
      // Only its own scheduled callback may take the pending query.
      if(scheduled!==send||request.signal.aborted)return
      scheduled=undefined
      window.clearTimeout(timer)
      try{
        const result=await api<Result>('chats/search',{text,locate:true},request.signal)
        if(request.signal.aborted)return
        hits.value=new Map(result.hits.map(hit=>[hit.id,hit]))
        if(result.partial)notice.value=t.searchPartial
      }catch{
        if(!request.signal.aborted)notice.value=t.searchUnavailable
      }finally{
        if(!request.signal.aborted)searching.value=false
      }
    }
    const timer=window.setTimeout(send,150)
    scheduled=send
    onCleanup(()=>{
      if(scheduled===send)scheduled=undefined
      window.clearTimeout(timer)
      request.abort()
    })
  })
  return {filtered,searching,notice,searchNow,tooLong}
}

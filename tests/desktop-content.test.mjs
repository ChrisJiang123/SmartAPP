import assert from 'node:assert/strict'
import test from 'node:test'
import {EventEmitter} from 'node:events'
import {visibleText,waitForComposer,waitForContent,windowProgress} from './desktop-content.mjs'

test('K11_02 captures the startup stage and releases listeners without exposing a request',async()=>{
  const events=[],page=new EventEmitter()
  const failure=Error('private message')
  page.waitForSelector=async selector=>{
    assert.equal(selector,'textarea')
    page.emit('domcontentloaded')
    page.emit('requestfailed',{resourceType:()=>'script',url:()=>'/private'})
    page.emit('requestfailed',{resourceType:()=>'private'})
    page.emit('response',{status:()=>503,request:()=>({resourceType:()=>'stylesheet'})})
    throw failure
  }
  page.waitForFunction=()=>assert.fail('no input to focus')
  await assert.rejects(waitForComposer(page,performance.now(),3,line=>events.push(line)),error=>error===failure)
  assert.deepEqual(page.eventNames(),[])
  assert.equal(events.length,1)
  assert.match(events[0],/desktop 3 startup/)
  assert.match(events[0],/"stage":"input"/)
  assert.match(events[0],/"dom":true/)
  assert.match(events[0],/"script":1/)
  assert.match(events[0],/"stylesheet":1/)
  assert.doesNotMatch(events[0],/private/)
})

test('K11_02 retains the visible and focused input checks on each startup',async()=>{
  const page=new EventEmitter()
  page.waitForSelector=async selector=>assert.equal(selector,'textarea')
  page.waitForFunction=async()=>{throw Error('focus')}
  await assert.rejects(waitForComposer(page,performance.now(),1,line=>assert.match(line,/"stage":"focus"/)),/focus/)
  assert.deepEqual(page.eventNames(),[])
  page.waitForFunction=async()=>{page.emit('load')}
  const result=await waitForComposer(page,performance.now(),2,()=>{})
  assert.equal(result.stage,'ready')
  assert.equal(result.loaded,true)
  assert(result.windowMs>=0&&result.readyMs>=result.windowMs)
  assert.deepEqual(page.eventNames(),[])
})

function surface(t){
  const nodes=new Map()
  const callbacks=new Set()
  const previous={document:globalThis.document,MutationObserver:globalThis.MutationObserver}
  globalThis.document={documentElement:{},querySelector:key=>nodes.get(key)??null,
    querySelectorAll:key=>nodes.has(key)?[nodes.get(key)]:[]}
  globalThis.MutationObserver=class{
    constructor(call){this.call=call}
    observe(element,config){
      assert.equal(element,document.documentElement)
      assert(config.subtree&&config.childList&&config.attributes&&config.characterData)
      callbacks.add(this.call)
    }
    disconnect(){callbacks.delete(this.call)}
  }
  t.after(()=>{
    for(const [key,value] of Object.entries(previous)){
      if(value===undefined)delete globalThis[key]
      else globalThis[key]=value
    }
    assert.equal(callbacks.size,0)
  })
  return {callbacks,set(key,textContent=''){
    nodes.set(key,{textContent})
    for(const call of callbacks)call()
  }}
}

test('K11_03 waits for the requested version and map together',async t=>{
  const page=surface(t)
  page.set('.card small','第 12 版')
  const pending=waitForContent({label:'第 2 版',timeout:1000})
  page.set('.preview .canvas canvas')
  assert.equal(page.callbacks.size,1)
  page.set('.card small','投影 · 第 2 版 · 3 个点')
  assert.equal(await pending,true)
  assert.equal(page.callbacks.size,0)
  assert.equal(await waitForContent({label:'第 2 版',timeout:1000}),true)
  assert.equal(page.callbacks.size,0)
})

test('K11_03 an existing version alone is insufficient',async t=>{
  const page=surface(t)
  page.set('.card small','第 1 版')
  const pending=waitForContent({label:'第 1 版',timeout:1000})
  assert.equal(page.callbacks.size,1)
  page.set('.preview .canvas canvas')
  assert.equal(await pending,true)
})

test('K11_02 waits for the blank conversation and releases its observer on timeout',async t=>{
  const page=surface(t)
  page.set('main')
  await assert.rejects(waitForContent({label:null,timeout:2}),/main\.blank/)
  assert.equal(page.callbacks.size,0)
  const pending=waitForContent({label:null,timeout:1000})
  page.set('main.blank')
  assert.equal(await pending,true)
  await waitForContent({label:null,timeout:1000})
})

test('K11_03 missing version identifies the requested result',async t=>{
  surface(t)
  await assert.rejects(waitForContent({label:'第 7 版',timeout:2}),/第 7 版/)
})

test('K11_03 a title change wakes the original visible locator before the deadline',async t=>{
  const page=surface(t)
  page.set('.mapname','第 1 版 · 500 米')
  const calls=[]
  page.waitForFunction=(fn,arg,options)=>{
    assert.equal(options.timeout,1000)
    return fn(arg)
  }
  page.locator=selector=>{
    assert.equal(selector,'.mapname')
    return {filter({hasText}){
      assert.equal(hasText,'第 2 版')
      return {async waitFor({timeout}){
        calls.push(timeout)
        throw Error('still hidden')
      }}
    }}
  }
  const result=visibleText(page,'.mapname','第 2 版',1000)
  assert.equal(page.callbacks.size,1)
  page.set('.mapname','第 12 版')
  assert.equal(page.callbacks.size,1)
  assert.deepEqual(calls,[])
  page.set('.mapname','第 2 版 · 800 米')
  await assert.rejects(result,/still hidden/)
  assert.equal(calls.length,1)
  assert(calls[0]>0&&calls[0]<=1000)
})

test('K11_03 wait for the exact map layer and disconnect if missing',async t=>{
  const page=surface(t)
  page.set('.mapname','第 2 版 · 第 1 层')
  page.waitForFunction=(fn,arg)=>fn(arg)
  page.locator=()=>assert.fail('wrong map')
  await assert.rejects(visibleText(page,'.mapname',/第 2 版.*第 2 层/,5),/\.mapname/)
  assert.equal(page.callbacks.size,0)
})

test('K11_03 a spent deadline cannot start an unlimited visibility wait',async()=>{
  const page={waitForFunction:()=>new Promise(resolve=>setTimeout(resolve,8)),
    locator:()=>assert.fail('deadline spent')}
  await assert.rejects(visibleText(page,'.mapname','第 2 版',1),/timed out/)
})

test('K11_02 ignore an earlier matching answer when waiting for the last answer',async t=>{
  const page=surface(t),seen=[]
  const rows=[{textContent:'测点 A10'},{textContent:'测点 B10'}]
  document.querySelectorAll=()=>rows
  page.waitForFunction=(fn,arg)=>fn(arg)
  page.locator=key=>{
    assert.equal(key,'article .answer')
    return {last:()=>({filter:({hasText})=>({waitFor:async()=>seen.push(hasText)})})}
  }
  const result=visibleText(page,'article .answer','测点 A10',1000,true)
  page.set('article')
  assert.equal(page.callbacks.size,1)
  assert.deepEqual(seen,[])
  rows[1].textContent='测点\n  a10'
  page.set('article')
  await result
  assert.deepEqual(seen,['测点 A10'])
})

test('K11_03 pass the same expression to the full response locator',async t=>{
  const page=surface(t)
  const words=/已覆盖\s*3 个地块.*EPSG:4547/
  const rows=[{textContent:'已覆盖 3 个地块，EPSG:4547'},{textContent:'最近的消息'}]
  document.querySelectorAll=()=>rows
  let waited=false
  page.waitForFunction=(fn,arg)=>fn(arg)
  page.locator=key=>{
    assert.equal(key,'.response > p')
    return {filter:({hasText})=>({waitFor:async()=>{
      assert.equal(hasText,words)
      waited=true
    }})}
  }
  await visibleText(page,'.response > p',words,1000)
  assert(waited)
  assert.equal(page.callbacks.size,0)
})


test('K11_02 K11_03 K11_08 completed window timing includes captures without exposing their names',()=>{
  const lines=[],entries=new Map(),times=[600.2,921.6,1492.1]
  const report=windowProgress(()=>times.shift(),line=>lines.push(line))
  entries.set('private-case','private-digest')
  report(1,entries.size)
  entries.set('next-private','next-digest')
  report(2,entries.size)
  assert.deepEqual(lines,[
    'Window checks {"window":1,"elapsedMs":321,"totalMs":321,"captures":1}',
    'Window checks {"window":2,"elapsedMs":571,"totalMs":892,"captures":2}'
  ])
})

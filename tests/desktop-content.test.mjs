import assert from 'node:assert/strict'
import test from 'node:test'
import {waitForContent} from './desktop-content.mjs'

function surface(t){
  const nodes=new Map()
  const callbacks=new Set()
  const previous={document:globalThis.document,MutationObserver:globalThis.MutationObserver}
  globalThis.document={documentElement:{},querySelector:key=>nodes.get(key)??null}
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

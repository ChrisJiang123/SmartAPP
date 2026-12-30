import assert from 'node:assert/strict'
import {EventEmitter} from 'node:events'
import test from 'node:test'
import {closeWindow} from './desktop-exit.mjs'

function fixture(){
  const child=Object.assign(new EventEmitter(),{exitCode:null,signalCode:null})
  const view=Object.assign(new EventEmitter(),{isClosed:()=>false})
  const events=[]
  const shutdown=()=>{
    view.isClosed=()=>true
    view.emit('close')
  }
  const exit=code=>{
    child.exitCode=code
    child.emit('exit',code,null)
  }
  const close=fn=>closeWindow({process:()=>child,close:fn},view,2,line=>events.push(line))
  return {child,view,events,shutdown,exit,close}
}

test('window dismissal is not process completion',async()=>{
  const f=fixture()
  let done=false
  const closing=f.close(async()=>f.shutdown()).then(()=>{done=true})
  await new Promise(resolve=>setImmediate(resolve))
  assert(!done)
  assert.deepEqual(f.events,['desktop 2 closing','desktop 2 window closed'])
  f.exit(0)
  await closing
  assert.deepEqual(f.events.slice(-2),['desktop 2 exited 0','desktop 2 closed'])
  assert.equal(f.child.listenerCount('exit'),0)
})

test('do not count a crash or an earlier dismissal as a successful shutdown',async()=>{
  for(const fault of ['crash','dismissed','error']){
    const f=fixture()
    if(fault==='dismissed')f.shutdown()
    await assert.rejects(f.close(async()=>{
      if(fault==='error')throw new Error('close failed')
      f.shutdown()
      f.exit(fault==='crash'?1:0)
    }))
    assert(!f.events.includes('desktop 2 closed'))
    assert.equal(f.child.listenerCount('exit'),0)
    assert.equal(f.view.listenerCount('close'),0)
  }
})

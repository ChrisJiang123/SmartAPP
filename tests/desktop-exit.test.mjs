import assert from 'node:assert/strict'
import {EventEmitter} from 'node:events'
import test from 'node:test'
import {closeWindow,observeClosure} from './desktop-exit.mjs'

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

test('K11-04 Windows shutdown trace writes only known phases even across split lines',async()=>{
  const err=new EventEmitter()
  const proc=Object.assign(new EventEmitter(),{stderr:err})
  const log=[]
  const app={process:()=>proc,evaluate:async()=>{}}
  await observeClosure(app,4,line=>log.push(line))
  err.emit('data',Buffer.from('unknown Error: sensitive-path\\private-file\n'))
  err.emit('data',Buffer.from('SMARTAPP_CLOSE before-'))
  err.emit('data',Buffer.from('quit\r\nSMARTAPP_CLOSE will-quit\nSMARTAPP_CLOSE bad-phase\n'))
  err.emit('data',Buffer.from('ConnectionResetError: [WinError 10054] local path\n'))
  err.emit('data',Buffer.from('SMARTAPP_CLOSE quit\n'))
  proc.emit('close',0)
  assert.deepEqual(log,[
    'desktop 4 stderr error',
    'desktop 4 before-quit',
    'desktop 4 will-quit',
    'desktop 4 connection reset',
    'desktop 4 quit'
  ])
  assert.equal(err.listenerCount('data'),0)
})

test('K11-04 failed startup removes test listeners and propagates the error',async()=>{
  const proc=Object.assign(new EventEmitter(),{stderr:new EventEmitter()})
  await assert.rejects(observeClosure({
    process:()=>proc,evaluate:async()=>{throw Error('not available')}
  },1),/not available/)
  assert.equal(proc.stderr.listenerCount('data'),0)
  assert.equal(proc.listenerCount('close'),0)
})

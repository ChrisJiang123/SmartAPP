import assert from 'node:assert/strict'
import {EventEmitter} from 'node:events'
import {PassThrough} from 'node:stream'
import test from 'node:test'
import {track} from './backend-exit.mjs'

function start(){
  const child=Object.assign(new EventEmitter(),{stdout:new PassThrough()})
  const ready=track(child)
  return {ready,write:value=>child.stdout.write(value),end:(status=0)=>{
    child.stdout.end()
    child.emit('close',status,null)
  },fail:()=>child.emit('error',Error('private error path'))}
}

test('K11-04 child exit requires a successful observer and a zero service exit',async()=>{
  for(const [signal,code] of [['done 0',0],['done 0',1],['done 3',0],['',0],['done 0\ndone 0',0]]){
    const f=start()
    f.write('rea')
    f.write('dy\r\n')
    const watcher=await f.ready
    const exited=watcher.wait()
    f.write(signal+'\r\n')
    f.end(code)
    if(signal==='done 0'&&code===0)await exited
    else await assert.rejects(exited,/backend exit/)
  }
})

test('K11-04 must attach before closing the window, with no paths in failure text',async()=>{
  for(const cause of ['spawn','exit','extra','wrong-order']){
    const f=start()
    if(cause==='spawn')f.fail()
    if(cause==='extra')f.write('private-file\nready\n')
    if(cause==='wrong-order')f.write('done 0\nready\n')
    f.end(1)
    await assert.rejects(f.ready,{message:'backend observer unavailable'})
  }
})

test('K11-04 an early service exit does not count as clean shutdown',async()=>{
  const f=start()
  f.write('ready\n')
  const watcher=await f.ready
  f.write('done 0\n')
  f.end()
  await assert.rejects(watcher.wait(),/already stopped/)
})

import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {writeFile} from 'node:fs/promises'
import {join,resolve,dirname,basename} from 'node:path'
import {_electron as electron} from 'playwright'
import {observeBackend} from './backend-exit.mjs'
import {observeClosure,closeWindow} from './desktop-exit.mjs'

const executablePath=process.env.SMARTAPP_TEST_EXE
const work=resolve(process.argv[2])
assert(executablePath&&dirname(work)===resolve('.run')&&basename(work).startsWith('重开验证-'))
const root=join(work,'项目')
const rows=[]
const turns=['用示例数据试试','改成 800 米','撤销','重做']
const versions=[1,2,1,2]
const env={...process.env}
delete env.ELECTRON_RUN_AS_NODE
for(const [i,text] of turns.entries()){
  const app=await electron.launch({executablePath,args:['--user-data-dir='+root],env,timeout:18000})
  let closed=false
  try{
    assert.equal(await app.evaluate(({app})=>app.getPath('userData')),root)
    const page=await app.firstWindow({timeout:18000})
    page.setDefaultTimeout(7500)
    const editor=page.locator('textarea')
    await editor.waitFor()
    await observeClosure(app,i+1)
    const backend=await observeBackend(app,executablePath)
    const say=async words=>{await editor.fill(words);await editor.press('Enter')}
    const read=async version=>{
      await page.locator('.mapname').filter({hasText:'第 '+version+' 版'}).waitFor()
      await page.locator('.preview .canvas canvas').first().waitFor()
      const detail=page.locator('summary').filter({hasText:/^地块明细/})
      await detail.waitFor()
      const count=Number((await detail.innerText()).match(/地块明细\s*·\s*(\d+)/)?.[1])
      assert(count>0)
      assert.equal(await page.locator('table[aria-rowcount]').getAttribute('aria-rowcount'),String(count+1))
      return count
    }
    const initial=i?versions[i-1]:null
    if(!i)await page.locator('main.blank').waitFor()
    const openedParcels=i?await read(initial):null
    await say(text)
    const version=versions[i]
    const parcels=await read(version)
    await say('查看来源')
    const record=page.locator('.lineage').nth(i)
    await record.waitFor()
    assert.equal(await record.locator('li').count(),version)
    await record.locator('details:not(.origins) summary').click()
    const sourceHashes=(await record.locator('code').allTextContents()).map(x=>x.trim()).sort()
    assert.equal(sourceHashes.length,2)
    const bytes=await page.screenshot({path:join(work,'reopen-'+(i+1)+'.png')})
    const capture=createHash('sha256').update(bytes).digest('hex')
    if(i===0){
      // Unlike cancelling immediately after fetch, wait for response headers
      // from the installed service before interrupting the body reader.
      const proof=await page.evaluate(async()=>{
        async function history(){
          const reply=await fetch('/api/chats')
          if(!reply.ok)throw Error('history unavailable')
          return reply.text()
        }
        const before=await history()
        const controller=new AbortController()
        const response=await fetch('/api/chats',{signal:controller.signal})
        controller.abort()
        let aborted=false
        try{await response.text()}catch(error){aborted=error.name==='AbortError'}
        const after=await history()
        const rows=JSON.parse(after)
        return {status:response.status,aborted,sameHistory:before===after,
          version:rows.length===1?rows[0].head:null}
      })
      assert.deepEqual(proof,{status:200,aborted:true,sameHistory:true,version})
      assert.equal(await read(version),parcels)
      await writeFile(join(work,'interruption.json'),JSON.stringify({...proof,capture}))
    }
    if(i===2){
      // Only cancel a read of this temporary project's own history.
      const cancelled=await page.evaluate(async()=>{
        const request=new AbortController()
        const reading=fetch('/api/chats',{signal:request.signal})
        request.abort()
        try{await reading;return false}catch(error){return error.name==='AbortError'}
      })
      assert(cancelled)
    }
    await Promise.all([backend.wait(),closeWindow(app,page,i+1)])
    closed=true
    rows.push({initial,version,parcels,openedParcels,sourceHashes,capture,serviceClosed:true})
  }finally{
    if(!closed)await app.close().catch(()=>{})
  }
}
await writeFile(join(work,'evidence.json'),JSON.stringify(rows))

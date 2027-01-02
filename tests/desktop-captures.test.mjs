import assert from 'node:assert/strict'
import {mkdtemp, readFile, rmdir, unlink, writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import test from 'node:test'
import {capture,verifyCaptures,visibleControls} from './desktop-captures.mjs'

const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64')
async function folder(t){
  const dir=await mkdtemp(join(tmpdir(),'SmartApp 桌面-'))
  const files=new Set()
  t.after(async()=>{
    for(const file of files)await unlink(file).catch(err=>{if(err.code!=='ENOENT')throw err})
    await rmdir(dir)
  })
  const page={async screenshot({path}){
    files.add(path)
    await writeFile(path,png)
    return png
  }}
  return {dir,page,records:new Map(),file:join(dir,'map.png')}
}

test('K11_03 checks only files recorded by this run',async t=>{
  const {dir,page,records}=await folder(t)
  await page.screenshot({path:join(dir,'previous.png')})
  await assert.rejects(verifyCaptures(dir,records),/No captures/)
  await capture(page,dir,records,'map')
  await capture(page,dir,records,'working')
  assert.equal(await verifyCaptures(dir,records),2)
  assert.deepEqual([...records.keys()],['map','working'])
})

test('K11_03 reject duplicate and invalid names before another screenshot',async t=>{
  const {dir,page,records,file}=await folder(t)
  await capture(page,dir,records,'map')
  const noWrite={screenshot(){assert.fail('unexpected write')}}
  for(const key of ['map','Map','../map','folder/map','']){
    await assert.rejects(capture(noWrite,dir,records,key),/capture name/)
  }
  assert.deepEqual(await readFile(file),png)
  assert.equal(await verifyCaptures(dir,records),1)
})

test('K11_03 a missing or replaced picture fails the current run',async t=>{
  const {dir,page,records,file}=await folder(t)
  await capture(page,dir,records,'map')
  const replaced=Buffer.from(png)
  replaced[41]^=1
  await writeFile(file,replaced)
  await assert.rejects(verifyCaptures(dir,records),/map/)
  await unlink(file)
  await assert.rejects(verifyCaptures(dir,records),/ENOENT/)
})

test('K11_03 do not record a truncated capture',async t=>{
  const {dir,records}=await folder(t)
  const broken={screenshot:async()=>png.subarray(0,24)}
  await assert.rejects(capture(broken,dir,records,'map'),/Invalid PNG/)
  assert.equal(records.size,0)
})

test('K11_08 every visible control needs a known identifier',async()=>{
  const page={locator:()=>({evaluateAll:fn=>fn([{dataset:{control:'menu'}},{dataset:{control:'new_chat'}}])})}
  assert.deepEqual(await visibleControls(page,['menu','new_chat']),['menu','new_chat'])
  await assert.rejects(visibleControls(page,['menu']),/new_chat/)
  const unnamed={locator:()=>({evaluateAll:fn=>fn([{dataset:{}}])})}
  await assert.rejects(visibleControls(unnamed,['menu']),/null/)
})

test('K11_03 retain the case of the existing preview names',async t=>{
  const {dir,page,records}=await folder(t)
  await capture(page,dir,records,'thumb-LineString')
  assert(records.has('thumb-LineString'))
  await assert.rejects(capture(page,dir,records,'thumb-linestring'),/capture name/)
})

test('K11_03 reject correct PNGs that show only part of the viewport',async t=>{
  const {dir,page,records}=await folder(t)
  for(const [name,width,height] of [['width',2,1],['height',1,2]]){
    await assert.rejects(capture(page,dir,records,name,{width,height}),/viewport/)
    assert.equal(records.size,0)
  }
  await capture(page,dir,records,'full',{width:1,height:1})
  assert.equal(await verifyCaptures(dir,records),1)
})

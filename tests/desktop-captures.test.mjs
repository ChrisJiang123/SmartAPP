import assert from 'node:assert/strict'
import {mkdtemp, readFile, rmdir, unlink, writeFile} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import test from 'node:test'
import {capture,checkPngChunks,verifyCaptures,viewportSource,visibleControls} from './desktop-captures.mjs'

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

function stubPage(send){
  let detached=0
  return {
    context:()=>({newCDPSession:async()=>({send,detach:async()=>{detached++}})}),
    released:()=>detached
  }
}

test('K11_03 use the full CSS viewport on scaled Windows displays',async t=>{
  const {page:ordinary,dir,records,file}=await folder(t)
  await ordinary.screenshot({path:file})
  for(const scale of [1,1.25,1.5,2]){
    let reads=0
    const page=stubPage(async(method,options)=>{
      if(method==='Page.getLayoutMetrics')return {visualViewport:{pageX:0,pageY:0,scale:1}}
      assert.equal(method,'Page.captureScreenshot')
      assert.deepEqual(options.clip,{x:0,y:0,width:1,height:reads+1,scale:1/scale})
      assert.equal(options.format,'png')
      assert.equal(options.captureBeyondViewport,false)
      assert.equal(options.optimizeForSpeed,true)
      reads++
      return {data:png.toString('base64')}
    })
    const source=await viewportSource(page,scale,7500)
    await capture(page,dir,records,'map',{width:1,height:1},source)
    assert.equal(await verifyCaptures(dir,records),1)
    await assert.rejects(capture(page,dir,records,'wrong',{width:1,height:2},source),/does not match viewport/)
    assert.equal(records.size,1)
    assert.equal(reads,2)
    await source.close()
    assert.equal(page.released(),1)
    records.clear()
  }
})

test('K11_08 release the capture session after failures and timeouts',async()=>{
  for(const [send,message] of [
    [()=>{throw Error('renderer closed')},/renderer closed/],
    [()=>new Promise(()=>{}),/timed out/],
    [()=>({visualViewport:{pageX:0,pageY:0,scale:2}}),/viewport/]
  ]){
    const page=stubPage(send)
    const source=await viewportSource(page,1,25)
    await assert.rejects(source.png({width:1,height:1}),message)
    await source.close()
    assert.equal(page.released(),1)
    await assert.rejects(source.png({width:1,height:1}),/closed/)
  }
  for(const scale of [0,-1,NaN,Infinity]){
    await assert.rejects(viewportSource(stubPage(()=>{}),scale,7500),/scale/)
  }
})

test('K11_03 check each PNG chunk on disk even when the stored digest agrees',async t=>{
  const {page:ordinary,dir,records,file}=await folder(t)
  await ordinary.screenshot({path:file})
  const {crc32,deflateSync}=await import('node:zlib')
  function chunk(name,bytes){
    const row=Buffer.alloc(bytes.length+12)
    row.writeUInt32BE(bytes.length)
    row.write(name,4,'ascii')
    bytes.copy(row,8)
    row.writeUInt32BE(crc32(row.subarray(4,-4)),row.length-4)
    return row
  }
  const head=chunk('IHDR',Buffer.from('00000001000000010802000000','hex'))
  const data=chunk('IDAT',deflateSync(Buffer.from([0,20,80,160])))
  const end=chunk('IEND',Buffer.alloc(0))
  const wide=Buffer.from(data)
  wide.writeUInt32BE(0xFFFFFFFF)
  const damaged=Buffer.from(data)
  damaged[9]^=1
  const noPixels=chunk('tEXt',Buffer.from('Label\0map'))
  for(const image of [data,damaged,wide,noPixels]){
    const content=Buffer.concat([png.subarray(0,8),head,image,end])
    const page={async screenshot(){await writeFile(file,content);return content}}
    await capture(page,dir,records,'map',{width:1,height:1})
    if(image===data)assert.equal(await verifyCaptures(dir,records,checkPngChunks),1)
    else await assert.rejects(verifyCaptures(dir,records,checkPngChunks),/PNG.*map/)
    records.clear()
  }
})

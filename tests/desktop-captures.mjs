import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFile,writeFile} from 'node:fs/promises'
import {join} from 'node:path'
import {crc32} from 'node:zlib'

const signature=Buffer.from('89504e470d0a1a0a','hex')
const end=Buffer.from('0000000049454e44ae426082','hex')
export const checksum=bytes=>createHash('sha256').update(bytes).digest('hex')

// Bound to the test window only. Electron's additional Chromium session
// uses display pixels even though the renderer emulates the CSS viewport.
export async function viewportSource(page,scale,timeout){
  assert(Number.isFinite(scale)&&scale>0,'Invalid display scale')
  const session=await page.context().newCDPSession(page)
  let closed=false
  async function read({width,height}){
    const {visualViewport:view}=await session.send('Page.getLayoutMetrics')
    assert(view.scale===1&&view.pageX===0&&view.pageY===0,'Unexpected viewport')
    const {data}=await session.send('Page.captureScreenshot',{
      format:'png',captureBeyondViewport:false,optimizeForSpeed:true,
      clip:{x:0,y:0,width,height,scale:1/scale}
    })
    return Buffer.from(data,'base64')
  }
  return {
    async png(viewport){
      assert(!closed,'Capture session closed')
      let timer
      const limit=new Promise((_,reject)=>{
        timer=setTimeout(()=>reject(Error('Viewport capture timed out')),timeout)
      })
      try{return await Promise.race([read(viewport),limit])}
      finally{clearTimeout(timer)}
    },
    async close(){
      if(!closed){
        closed=true
        await session.detach()
      }
    }
  }
}

export async function capture(page,dir,records,name,viewport,source){
  // A second write would replace this run's evidence with a later frame.
  const duplicate=[...records.keys()].some(key=>key.toLowerCase()===name.toLowerCase())
  assert(/^[A-Za-z0-9-]+$/.test(name)&&!duplicate,'Invalid or duplicate capture name: '+name)
  const path=join(dir,name+'.png')
  const image=source?await source.png(viewport):await page.screenshot({path})
  assert(image.length>45&&image.subarray(0,8).equals(signature)&&
    image.toString('ascii',12,16)==='IHDR'&&image.readUInt32BE(16)>0&&image.readUInt32BE(20)>0&&
    image.subarray(-12).equals(end),'Invalid PNG: '+name)
  // A complete PNG can still omit the bottom of a stacked conversation
  // or the right edge of a split map. Check dimensions before accepting it.
  if(viewport!==undefined){
    assert(viewport&&image.readUInt32BE(16)===viewport.width&&image.readUInt32BE(20)===viewport.height,
      'Capture does not match viewport: '+name)
  }
  if(source)await writeFile(path,image)
  records.set(name,checksum(image))
}

// A matching file digest cannot detect a frame already damaged at capture.
export function checkPngChunks(bytes,name){
  const problem='Invalid PNG chunks: '+name
  assert(bytes.subarray(0,8).equals(signature)&&bytes.subarray(-12).equals(end),problem)
  let start=8,data=false
  while(start<bytes.length){
    assert(start+12<=bytes.length,problem)
    const size=bytes.readUInt32BE(start)
    const stop=start+8+size
    assert(stop+4<=bytes.length,problem)
    const type=bytes.toString('latin1',start+4,start+8)
    assert.equal(crc32(bytes.subarray(start+4,stop)),bytes.readUInt32BE(stop),problem)
    if(start===8)assert(type==='IHDR'&&size===13,problem)
    else assert(type!=='IHDR',problem)
    if(type==='IDAT'&&size)data=true
    if(type==='IEND'){
      assert(data&&stop+4===bytes.length&&size===0,problem)
      return
    }
    start=stop+4
  }
  assert.fail(problem)
}

export async function verifyCaptures(dir,records,inspect){
  assert(records.size>0,'No captures in this run')
  // Never infer coverage from the output directory. It can include older runs.
  for(const [name,expected] of records){
    const saved=await readFile(join(dir,name+'.png'))
    assert.equal(checksum(saved),expected,'Capture mismatch: '+name)
    inspect?.(saved,name)
  }
  return records.size
}

export async function visibleControls(page,whitelist){
  const tags=await page.locator('button:visible,textarea:visible,summary:visible,input:visible,select:visible,a:visible').evaluateAll(nodes=>nodes.map(n=>n.dataset.control))
  assert(tags.every(n=>whitelist.includes(n)),JSON.stringify(tags))
  return tags
}

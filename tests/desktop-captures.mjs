import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFile} from 'node:fs/promises'
import {join} from 'node:path'

const signature=Buffer.from('89504e470d0a1a0a','hex')
const end=Buffer.from('0000000049454e44ae426082','hex')
export const checksum=bytes=>createHash('sha256').update(bytes).digest('hex')

export async function capture(page,dir,records,name,viewport){
  // A second write would replace this run's evidence with a later frame.
  const duplicate=[...records.keys()].some(key=>key.toLowerCase()===name.toLowerCase())
  assert(/^[A-Za-z0-9-]+$/.test(name)&&!duplicate,'Invalid or duplicate capture name: '+name)
  const image=await page.screenshot({path:join(dir,name+'.png')})
  assert(image.length>45&&image.subarray(0,8).equals(signature)&&
    image.toString('ascii',12,16)==='IHDR'&&image.readUInt32BE(16)>0&&image.readUInt32BE(20)>0&&
    image.subarray(-12).equals(end),'Invalid PNG: '+name)
  // A complete PNG can still omit the bottom of a stacked conversation
  // or the right edge of a split map. Check dimensions before accepting it.
  if(viewport!==undefined){
    assert(viewport&&image.readUInt32BE(16)===viewport.width&&image.readUInt32BE(20)===viewport.height,
      'Capture does not match viewport: '+name)
  }
  records.set(name,checksum(image))
}

export async function verifyCaptures(dir,records){
  assert(records.size>0,'No captures in this run')
  // Never infer coverage from the output directory. It can include older runs.
  for(const [name,expected] of records){
    const saved=await readFile(join(dir,name+'.png'))
    assert.equal(checksum(saved),expected,'Capture mismatch: '+name)
  }
  return records.size
}

export async function visibleControls(page,whitelist){
  const tags=await page.locator('button:visible,textarea:visible,summary:visible,input:visible,select:visible,a:visible').evaluateAll(nodes=>nodes.map(n=>n.dataset.control))
  assert(tags.every(n=>whitelist.includes(n)),JSON.stringify(tags))
  return tags
}

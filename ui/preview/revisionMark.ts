import type Map from 'ol/Map'
import type {ChangeMap,MapData} from '../app/types'

// These are the three opaque swatches in the change PNG. A preview with
// another palette cannot serve as a class-by-class comparison.
const swatches=new Set([0xc0c9ca,0xd06328,0x246ea7])
function complete(data:ChangeMap){
  return !data.previewGrid&&!data.previewWarning&&data.preview.startsWith('data:image/png;base64,')
}
async function read(data:ChangeMap){
  const image=new Image()
  image.src=data.preview
  await image.decode()
  const {width,height}=data
  if(image.naturalWidth!==width||image.naturalHeight!==height)return
  const canvas=document.createElement('canvas')
  canvas.width=width
  canvas.height=height
  const context=canvas.getContext('2d')
  if(!context)return
  context.drawImage(image,0,0)
  return context.getImageData(0,0,width,height)
}
function colour(pixels:Uint8ClampedArray,offset:number){
  return (pixels[offset]<<16)|(pixels[offset+1]<<8)|pixels[offset+2]
}
async function outline(before:ChangeMap,after:ChangeMap){
  const [a,b]=await Promise.all([read(before),read(after)])
  if(!a||!b)return
  const mask=document.createElement('canvas')
  mask.width=b.width
  mask.height=b.height
  const ctx=mask.getContext('2d')
  if(!ctx)return
  const cells=ctx.createImageData(b.width,b.height)
  let changed=false
  for(let i=0;i<b.data.length;i+=4){
    if(a.data[i+3]!==255||b.data[i+3]!==255)continue
    const x=colour(a.data,i),y=colour(b.data,i)
    if(!swatches.has(x)||!swatches.has(y))return
    if(x===y)continue
    changed=true
    cells.data[i]=255
    cells.data[i+1]=183
    cells.data[i+2]=50
    cells.data[i+3]=255
  }
  if(!changed)return
  ctx.putImageData(cells,0,0)
  return mask
}

export function markRevision(map:Map,host:HTMLElement,prior:MapData|null,next:MapData,visible:(shown:boolean)=>void){
  const reduced=matchMedia('(prefers-reduced-motion: reduce)')
  if(reduced.matches||next.analysis!=='change'||prior?.analysis!=='change'
    ||prior.dataset!==next.dataset||prior.version!==next.parent||prior.crs!==next.crs
    ||prior.width!==next.width||prior.height!==next.height
    ||!next.extent.every((n,i)=>n===prior.extent[i])
    ||!complete(prior)||!complete(next)||prior.preview===next.preview)return
  const overlay=document.createElement('canvas')
  overlay.className='revision-ring'
  overlay.setAttribute('aria-hidden','true')
  let disposed=false,timer:number|undefined
  function remove(){
    if(disposed)return
    disposed=true
    window.clearTimeout(timer)
    reduced.removeEventListener('change',remove)
    host.removeEventListener('pointerdown',remove)
    host.removeEventListener('wheel',remove)
    host.removeEventListener('keydown',remove)
    map.un('change:size',remove)
    overlay.remove()
    visible(false)
  }
  host.addEventListener('pointerdown',remove)
  host.addEventListener('wheel',remove,{passive:true})
  host.addEventListener('keydown',remove)
  reduced.addEventListener('change',remove)
  void outline(prior,next).then(mask=>{
    if(!mask||disposed||!host.isConnected)return remove()
    map.renderSync()
    const [west,south,east,north]=next.extent
    const [x,y]=map.getPixelFromCoordinate([west,north])
    const [right,bottom]=map.getPixelFromCoordinate([east,south])
    overlay.width=host.clientWidth
    overlay.height=host.clientHeight
    const ctx=overlay.getContext('2d')
    if(!ctx||right<=x||bottom<=y)return remove()
    ctx.imageSmoothingEnabled=false
    // Only draw an outer rim. The class colour under each changed cell stays visible.
    for(const [dx,dy] of [[-3,0],[3,0],[0,-3],[0,3]]){
      ctx.drawImage(mask,x+dx,y+dy,right-x,bottom-y)
    }
    ctx.globalCompositeOperation='destination-out'
    ctx.drawImage(mask,x,y,right-x,bottom-y)
    host.append(overlay)
    visible(true)
    map.on('change:size',remove)
    timer=window.setTimeout(remove,3000)
  }).catch(remove)
  return remove
}

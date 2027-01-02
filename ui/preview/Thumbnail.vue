<script setup lang="ts">
import {computed,onBeforeUnmount,onMounted,ref,watch} from 'vue'
import type {MapData} from '../app/types'
import {pointRole,pointColors} from './pointStyle'
import type {Geometry} from 'geojson'
const props=defineProps<{data:MapData}>()
const raster=computed(()=>props.data.analysis==='ndvi'||props.data.analysis==='change')
const el=ref<HTMLCanvasElement>()
let layout:ResizeObserver|undefined
function render(){
  layout?.disconnect()
  const c=el.value!.getContext('2d')!
  c.canvas.style.removeProperty('background-size')
  c.canvas.style.removeProperty('background-position')
  const d=props.data
  if(d.analysis==='ndvi'||d.analysis==='change'){
    c.resetTransform()
    c.clearRect(0,0,c.canvas.width,c.canvas.height)
    const img=new Image()
    img.onload=()=>{
      if(props.data!==d||el.value!==c.canvas)return
      // Match the map's projected footprint and keep the original classes and NoData edges.
      const [west,south,east,north]=d.extent
      const w=east-west,h=north-south
      const {width,height}=c.canvas
      const scale=Math.min(width/w,height/h)
      const dx=Math.max(1,Math.round(w*scale)),dy=Math.max(1,Math.round(h*scale))
      c.imageSmoothingEnabled=false
      const x=Math.floor((width-dx)/2),y=Math.floor((height-dy)/2)
      c.drawImage(img,x,y,dx,dy)
      // object-fit:contain may also centre the canvas inside its CSS box.
      // Limit the hatch to the actual image, including one-pixel strips.
      const align=()=>{
        const box=c.canvas.getBoundingClientRect()
        const factor=Math.min(box.width/width,box.height/height)
        const left=(box.width-factor*width)/2+factor*x
        const top=(box.height-factor*height)/2+factor*y
        c.canvas.style.backgroundSize=dx*factor+'px '+dy*factor+'px'
        c.canvas.style.backgroundPosition=left+'px '+top+'px'
      }
      align()
      layout=new ResizeObserver(align)
      layout.observe(c.canvas)
    }
    img.src=d.preview
    return
  }
  if(d.analysis==='projection'||d.analysis==='survey'){
    let minE=Infinity,minN=Infinity,maxE=-Infinity,maxN=-Infinity
    for(const row of d.rows){
      minE=Math.min(minE,row.east);maxE=Math.max(maxE,row.east)
      minN=Math.min(minN,row.north);maxN=Math.max(maxN,row.north)
    }
    const ratio=maxE===minE&&maxN===minN?1:Math.min(192/(maxE-minE),132/(maxN-minN))
    c.resetTransform();c.fillStyle='#f2f6f8';c.fillRect(0,0,224,164)
    const radius=Math.min(5,Math.max(1,Math.sqrt(192*132/d.rows.length)/3))
    for(const row of d.rows){
      c.fillStyle=pointColors[pointRole(row)]
      c.beginPath()
      c.arc(112+(row.east-(minE+maxE)/2)*ratio,82-(row.north-(minN+maxN)/2)*ratio,radius,0,Math.PI*2)
      c.fill()
    }
    return
  }
  const shapes=[...d.parcels.map(p=>p.geometry),...d.water,d.zone]
  let w=Infinity,e=-Infinity,n=-Infinity,s=Infinity
  function visit(g:Geometry,draw=false){
    function line(coords:unknown[]){
      if(typeof coords[0]==='number'){
        const [east,north]=coords as number[]
        if(draw)c.lineTo(east-originE,north-originN)
        else { w=Math.min(w,east);e=Math.max(e,east);n=Math.max(n,north);s=Math.min(s,north) }
      }else{
        if(draw && typeof (coords[0] as unknown[])?.[0]==='number'){
          const [a,b]=coords[0] as number[]
          c.moveTo(a-originE,b-originN)
        }
        coords.forEach(v=>line(v as unknown[]))
      }
    }
    if('coordinates' in g)line(g.coordinates)
  }
  // Shift before passing coordinates to the canvas. Large northings can erase centimetre offsets.
  let originE=0,originN=0
  shapes.forEach(g=>visit(g))
  originE=(e+w)/2;originN=(n+s)/2
  const ratio=Math.min(202/(e-w),142/(n-s))
  c.resetTransform();c.fillStyle='#f7f8f4';c.fillRect(0,0,224,164)
  c.translate(112,82);c.scale(ratio,-ratio)
  for(const p of d.parcels){
    c.fillStyle=p.hit&&!p.coverage?'#ef704e':'#dfe5d9';c.strokeStyle='#c6cdbf';c.lineWidth=.8/ratio
    c.beginPath();visit(p.geometry,true);c.fill('evenodd');c.stroke()
    if(p.coverage){c.fillStyle='#ef704e';c.beginPath();visit(p.coverage,true);c.fill('evenodd')}
  }
  c.save()
  c.beginPath();visit(d.zone,true)
  c.fillStyle='#70beef15';c.fill('evenodd')
  c.strokeStyle='#247db4';c.lineWidth=2.5/ratio
  c.setLineDash([6/ratio,5/ratio]);c.stroke()
  c.restore()
  for(const g of d.water){
    c.fillStyle=c.strokeStyle='#247db4';c.lineWidth=3/ratio;c.lineCap='round'
    if(g.type==='Point'||g.type==='MultiPoint'){
      const points=g.type==='Point'?[g.coordinates]:g.coordinates
      for(const [east,north] of points){
        c.beginPath()
        c.arc(east-originE,north-originN,4/ratio,0,2*Math.PI)
        c.fill()
      }
      continue
    }
    c.beginPath();visit(g,true);c.stroke();if(g.type.includes('Polygon'))c.fill('evenodd')
  }
}
onBeforeUnmount(()=>layout?.disconnect())
onMounted(render);watch(()=>props.data,render,{flush:'post'})
</script>
<template>
  <canvas width="224" :height="raster?168:164" ref="el" class="thumb" :class="{raster}"></canvas>
</template>
<style scoped>
.thumb.raster{
  object-fit:contain;image-rendering:pixelated;
  background-image:var(--invalid-pixel-hatch);background-size:0 0;background-repeat:no-repeat
}
</style>

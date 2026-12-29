<script setup lang="ts">
import {onMounted,ref,watch} from 'vue'
import type {MapData} from '../app/types'
import {pointRole,pointColors} from './pointStyle'
import type {Geometry} from 'geojson'
const props=defineProps<{data:MapData}>()
const el=ref<HTMLCanvasElement>()
function render(){
  const c=el.value!.getContext('2d')!
  const d=props.data
  if(d.analysis==='ndvi'||d.analysis==='change'){
    const img=new Image()
    img.onload=()=>{
      if(props.data.analysis!==d.analysis||props.data.rasterId!==d.rasterId)return
      c.resetTransform();c.clearRect(0,0,224,164)
      const s=Math.min(224/d.width,164/d.height)
      c.drawImage(img,(224-d.width*s)/2,(164-d.height*s)/2,d.width*s,d.height*s)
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
        if(draw)c.lineTo(east,north)
        else { w=Math.min(w,east);e=Math.max(e,east);n=Math.max(n,north);s=Math.min(s,north) }
      }else{
        if(draw && typeof (coords[0] as unknown[])?.[0]==='number'){
          const [a,b]=coords[0] as number[]
          c.moveTo(a,b)
        }
        coords.forEach(v=>line(v as unknown[]))
      }
    }
    if('coordinates' in g)line(g.coordinates)
  }
  shapes.forEach(g=>visit(g))
  const ratio=Math.min(202/(e-w),142/(n-s))
  c.resetTransform();c.fillStyle='#f7f8f4';c.fillRect(0,0,224,164)
  c.translate(112,82);c.scale(ratio,-ratio);c.translate(-(e+w)/2,-(n+s)/2)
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
    c.beginPath();visit(g,true);c.stroke();if(g.type.includes('Polygon'))c.fill('evenodd')
    if(g.type==='Point'){c.beginPath();c.arc(g.coordinates[0],g.coordinates[1],4/ratio,0,2*Math.PI);c.fill()}
  }
}
onMounted(render);watch(()=>props.data,render)
</script>
<template><canvas width="224" height="164" ref="el" class="thumb"></canvas></template>

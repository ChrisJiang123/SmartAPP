<script setup lang="ts">
import {computed,ref,onMounted,onBeforeUnmount,watch,shallowRef} from 'vue'
import Map from 'ol/Map'
import ImageLayer from 'ol/layer/Image'
import ImageStatic from 'ol/source/ImageStatic'
import View from 'ol/View'
import Feature from 'ol/Feature'
import Polygon from 'ol/geom/Polygon'
import Point from 'ol/geom/Point'
import GeoJSON from 'ol/format/GeoJSON'
import VectorLayer from 'ol/layer/Vector'
import VectorSource from 'ol/source/Vector'
import Projection from 'ol/proj/Projection'
import {extend,createEmpty} from 'ol/extent'
import {Style,Stroke,Fill,Circle as CircleStyle,Text} from 'ol/style'
import {defaults} from 'ol/interaction/defaults'
import type {Geometry} from 'geojson'
import type {MapData,PointLocation,DistanceMark} from '../app/types'
import {distanceLayer} from './distanceLine'
import {pointRole,pointColors} from './pointStyle'
import {markRevision} from './revisionMark'
import {t} from '../app/zh'
import Icon from '../app/Icon.vue'
import 'ol/ol.css'

const p=defineProps<{data:MapData;before:MapData|null;revision:boolean;full:boolean;target?:PointLocation & {turn:number};parcelTarget?:{id:string;geometry:Geometry;turn:number;distance?:DistanceMark}}>()
defineEmits(['close','expand'])
const host=ref<HTMLElement>(),left=ref<HTMLElement>()
const heading=ref<HTMLElement>(),legend=ref<HTMLElement>(),scaleBox=ref<HTMLElement>(),comparison=ref<HTMLElement>()
// A single changed pixel can be entirely on the old side of a half-open comparison.
const initialSplit=(d:MapData)=>d.analysis==='change'||d.analysis==='ndvi'?0:50
const split=ref(initialSplit(p.data)),showLayers=ref(false),scale=ref(''),bar=ref(0)
const mixed=computed(()=>p.before!==null&&split.value>0&&split.value<100)
const shown=computed(()=>p.before&&split.value===100&&
  (p.data.analysis==='change'||p.data.analysis==='ndvi')?p.before:p.data)
const referenceFile=computed(()=>'parcels' in p.data?p.data.referenceFile:undefined)
const referenceName=computed(()=>'parcels' in p.data
  ?p.data.query.site_label||(p.data.siteExample?t.water:t.referenceLayer)
  :t.referenceLayer)
const visible=ref({parcels:true,zone:true,water:true})
const layerButton=ref<HTMLButtonElement>()
function dismissLayers(event:KeyboardEvent){
  if(!showLayers.value||event.isComposing||event.keyCode===229)return
  event.stopPropagation()
  showLayers.value=false
  layerButton.value?.focus()
}
const parcelId=defineModel<string>('parcelId')
const layerKeys=computed(():(keyof typeof visible.value)[]=>{
  if(p.data.analysis==='change')return p.data.zonal?.parcels?.length?['parcels']:[]
  return 'parcels' in p.data?['parcels','zone','water']:[]
})
const groups=shallowRef<VectorLayer[]>([])
const maps:Map[]=[]
const recolorLayers:(()=>void)[]=[]
let pointLabels:VectorLayer|undefined
let parcelOutline:VectorLayer|undefined
let segmentLayer:VectorLayer|undefined
let parcelFrame:number[]|undefined
const showParcel=computed(()=>p.parcelTarget&&visible.value.parcels&&split.value===0)
const shownDistance=computed(()=>showParcel.value&&visible.value.water?p.parcelTarget?.distance:undefined)
const parcelCaption=computed(()=>shownDistance.value&&p.parcelTarget
  ?t.parcelDistance(p.parcelTarget.id,shownDistance.value.metres)
  :t.locatedParcel(p.parcelTarget?.id??''))
const parcelParts=computed(()=>{
  const label=parcelCaption.value
  const id=p.parcelTarget?.id??''
  // Reserve the last four characters and closing quote even when a long
  // name fills the map. Never split a surrogate pair or a combining mark.
  const parts=Array.from(new Intl.Segmenter('zh').segment(t.locatedParcel(id)))
  const cut=parts.at(-5)?.index
  if(!cut||parts.length<=8)return [label]
  return [label.slice(0,cut),label.slice(cut)]
})
const parcelLine=ref<HTMLElement>()
watch([parcelLine,parcelParts],([line,parts],_,cleanup)=>{
  const tail=line?.lastElementChild
  if(!line||!tail||parts.length<2)return
  // Two inline spans keep the exact text when selecting the caption.
  // A flex row would put a newline into a copied parcel identifier.
  const measure=()=>line.style.setProperty('--parcel-tail',Math.ceil(tail.getBoundingClientRect().width)+'px')
  const observer=new ResizeObserver(measure)
  observer.observe(tail)
  measure()
  cleanup(()=>{
    observer.disconnect()
    line.style.removeProperty('--parcel-tail')
  })
},{flush:'post'})
let timer:number
const markVisible=ref(false)
let stopMark:(()=>void)|undefined
const dark=matchMedia('(prefers-color-scheme:dark)')
const fmt=new GeoJSON()
function read(g:Geometry){
  // The service already aligned all layers to the same metric plane.
  return new Feature(fmt.readGeometry(g,{dataProjection:view.getProjection(),featureProjection:view.getProjection()})!)
}
let view: View
let frame=createEmpty(),autoFit=true,fitting=false
let observer:ResizeObserver|undefined
function rasterView(){
  return p.data.analysis==='ndvi'||p.data.analysis==='change'
}
function verticalPadding(el:HTMLElement,height:number){
  const top=Math.min(82,height*0.23)
  const bottom=Math.min(p.before?94:72,height*0.22)
  if((!rasterView()&&!parcelFrame)||!heading.value)return [top,bottom]
  const viewport=el.getBoundingClientRect()
  const labels=heading.value.querySelectorAll('.mapname small')
  // Reserve a second parameter line so sliding between versions keeps
  // the same geographic point under the thumb.
  const extra=rasterView()&&p.before&&labels.length===1?labels[0].getBoundingClientRect().height:0
  const upper=Math.ceil(heading.value.getBoundingClientRect().bottom-viewport.top+extra)+8
  const lower=Math.ceil(Math.max(0,...[legend.value,scaleBox.value,comparison.value]
    .map(node=>node?viewport.bottom-node.getBoundingClientRect().top:0)))+8
  if(upper+lower>=height)return [top,bottom]
  return [upper,lower]
}
function fitFrame(){
  const el=host.value
  const region=parcelFrame??frame
  if(!el||!autoFit||!region.every(Number.isFinite))return
  const width=el.clientWidth,height=el.clientHeight
  if(!width||!height)return
  fitting=true
  try{
    for(const layerMap of maps)layerMap.updateSize()
    const side=parcelFrame?width*.16:Math.min(40,width*0.08)
    const [top,bottom]=verticalPadding(el,height)
    // A centimetre buffer can otherwise disappear at the same zoom as a tiny raster.
    // Keep a bounded context for a lone point or coincident points.
    const target=view.getResolutionForExtent(region,[width-2*side,height-top-bottom])
    if(target>0){
      const zoom=Math.ceil(view.getZoomForResolution(target)??view.getMaxZoom())
      if(Number.isFinite(zoom)&&zoom>view.getMaxZoom())view.setMaxZoom(zoom)
    }
    view.fit(region,{size:[width,height],padding:[top,side,bottom,side],maxZoom:target>0?view.getMaxZoom():19})
  }finally{fitting=false}
}
function style(fill:string,stroke:string,width=1,dash?:number[]){
  return new Style({fill:new Fill({color:fill}),stroke:new Stroke({color:stroke,width,lineDash:dash})})
}
function addParcels(map:Map,parcels:{id:string;geometry:Geometry}[],compare:boolean){
  const features=parcels.map(({id,geometry})=>{
    const f=read(geometry)
    f.setId(id)
    return f
  })
  const rim=style('transparent','#ffffffdc',3.5)
  const edge=style('transparent','#2c3542',1.4)
  const focus=style('#ffeb802a','#ffdf48',3.5)
  const layer=new VectorLayer({source:new VectorSource({features}),declutter:true,
    style:f=>{
      const id=String(f.getId()),active=parcelId.value===id
      const tag=new Style({text:new Text({text:id,font:'600 13px system-ui',
        fill:new Fill({color:'#17202e'}),stroke:new Stroke({color:active?'#ffef98':'white',width:4})})})
      return active?[edge,focus,tag]:[rim,edge,tag]
    }
  })
  layer.set('group','parcels')
  groups.value.push(layer)
  map.addLayer(layer)
  if(compare)return
  map.on('pointermove',e=>{
    if(!e.dragging)parcelId.value=map.forEachFeatureAtPixel(e.pixel,f=>String(f.getId()),{layerFilter:l=>l===layer})
  })
}
function parcelStyles(scheme:boolean){
  const base=scheme?style('#2a3431','#515f59'):style('#ebeee5','#bac4b4')
  const active=style(scheme?'#dc6645':'#ef704e',scheme?'#242d2b':'#fff9f5',1.45)
  const line=scheme?'#72bdf0':pointColors.control
  const waterStyle=new Style({stroke:new Stroke({width:5,color:line}),fill:new Fill({color:line}),
    image:new CircleStyle({radius:5,fill:new Fill({color:line}),stroke:new Stroke({color:'white',width:2})})})
  const zoneStyle=style(scheme?'#69b2ea14':'#70beef15',line,1.5,[6,5])
  return {base,active,waterStyle,zoneStyle,scheme}
}
// Keep the original transparent PNG, including its sampling grid. A separate
// background inside the image footprint leaves the rest of the map unmarked.
function shadeInvalid(map:Map,source:ImageStatic,extent:number[]){
  const backing=document.createElement('div')
  backing.className='raster-extent'
  backing.setAttribute('aria-hidden','true')
  source.once('imageloadend',()=>{
    // An image arriving after a version switch cannot own the new viewport.
    if(!map.getTargetElement())return
    map.on('postrender',()=>{
      const size=map.getSize()
      if(!size)return
      // Raster rotation is disabled. Clip the two projected corners to the
      // viewport to avoid constructing a giant surface at high magnification.
      const [west,top]=map.getPixelFromCoordinate([extent[0],extent[3]])
      const [east,bottom]=map.getPixelFromCoordinate([extent[2],extent[1]])
      backing.hidden=east<=0||west>=size[0]||bottom<=0||top>=size[1]
      if(backing.hidden)return
      const inset=[top,size[0]-east,size[1]-bottom,west].map(v=>Math.max(0,v)+'px').join(' ')
      if(backing.style.inset!==inset)backing.style.inset=inset
      if(!backing.parentElement)map.getViewport()?.prepend(backing)
    })
  })
}
function makeMap(el:HTMLElement,d:MapData,compare:boolean){
  if(d.analysis==='ndvi'||d.analysis==='change'){
    const source=new ImageStatic({
      url:d.preview,imageExtent:d.extent,projection:view.getProjection(),interpolate:false
    })
    const raster=new ImageLayer({source})
    const map=new Map({target:el,view,controls:[],layers:[raster],
      interactions:compare?[]:defaults({altShiftDragRotate:false,pinchRotate:false})})
    if(d.analysis==='change')shadeInvalid(map,source,d.extent)
    if(d.analysis==='change' && d.zonal?.parcels?.length)addParcels(map,d.zonal.parcels,compare)
    maps.push(map)
    extend(frame,d.extent)
    return
  }
  if(d.analysis==='projection'||d.analysis==='survey'){
    const marker=(color:string,width=1.5)=>new Style({image:new CircleStyle({
      radius:5,fill:new Fill({color}),stroke:new Stroke({color:'white',width}),declutterMode:'obstacle'
    })})
    const scheme=dark.matches
    let control=marker(scheme?'#72bdf0':pointColors.control,2)
    const check=marker(pointColors.check),outside=marker(pointColors.outside)
    const source=new VectorSource({features:d.rows.map(row=>new Feature({
      geometry:new Point([row.east,row.north]),key:row.id,position:pointRole(row)
    }))})
    // A label collision must never hide its measurement symbol.
    const layer=new VectorLayer({source,declutter:true,style:f=>
      f.get('position')==='control'?control:f.get('position')==='outside'?outside:check
    })
    const text=new Text({offsetY:-16,font:'12px system-ui',
      fill:new Fill({color:scheme?'#eee':'#222'}),stroke:new Stroke({color:scheme?'#1b1b1b':'#fff',width:3})})
    const labelStyle=new Style({text})
    const labels=new VectorLayer({source,declutter:true,style:f=>{
      if(!compare&&p.target?.id===f.get('key')&&split.value===0)return
      text.setText(String(f.get('key')))
      return labelStyle
    }})
    recolorLayers.push(()=>{
      control=marker(dark.matches?'#72bdf0':pointColors.control,2)
      text.setFill(new Fill({color:dark.matches?'#eee':'#222'}))
      text.setStroke(new Stroke({color:dark.matches?'#1b1b1b':'#fff',width:3}))
      layer.changed()
      labels.changed()
    })
    if(!compare)pointLabels=labels
    const outline=d.analysis==='survey'?[new VectorLayer({
      source:new VectorSource({features:[new Feature(new Polygon([d.hull]))]}),
      style:style('#247db411','#247db4',1.4,[6,4])
    })]:[]
    const map=new Map({target:el,view,controls:[],layers:[...outline,labels,layer],
      interactions:compare?[]:defaults({altShiftDragRotate:false,pinchRotate:false})})
    maps.push(map)
    extend(frame,source.getExtent()!)
    return
  }
  const old=new Set(p.before && p.before.analysis!=='projection' && p.before.analysis!=='ndvi' && p.before.analysis!=='change' && p.before.analysis!=='survey'?p.before.parcels.filter(o=>o.hit).map(o=>o.id):[])
  let {base,active,waterStyle,zoneStyle,scheme}=parcelStyles(dark.matches)
  const changed:Feature[]=[]
  const parcels=new VectorLayer({source:new VectorSource({features:d.parcels.map(o=>{
    const f=read(o.geometry)
    f.set('hit',o.hit&&!o.coverage);f.set('key',o.id)
    if(!compare && p.before && old.has(o.id)!==o.hit)changed.push(f)
    return f
  })}),style:(f,res)=>{
    const s=f.get('hit')?active:base
    if(res>1.5)return s
    const label=new Style({text:new Text({text:f.get('key'),font:'12px system-ui',
       fill:new Fill({color:f.get('hit')?'#321810':scheme?'#ebeee5':'#44503f'})})})
    return [s,label]
  }})
  const coverage=new VectorLayer({source:new VectorSource({features:d.parcels.flatMap(o=>o.coverage?[read(o.coverage)]:[])}),style:active})
  coverage.set('group','parcels')
  groups.value.push(coverage)
  const zone=new VectorLayer({source:new VectorSource({features:[read(d.zone)]}),style:zoneStyle})
  const water=new VectorLayer({source:new VectorSource({features:d.water.map(read)}),style:waterStyle})
  recolorLayers.push(()=>{
    const next=parcelStyles(dark.matches)
    base=next.base
    active=next.active
    scheme=next.scheme
    parcels.changed()
    coverage.setStyle(active)
    zone.setStyle(next.zoneStyle)
    water.setStyle(next.waterStyle)
  })
  for(const [key,layer] of Object.entries({parcels,zone,water})){
    layer.set('group',key)
    groups.value.push(layer)
  }
  const map=new Map({target:el,view,controls:[],layers:[parcels,coverage,zone,water],
    interactions:compare?[]:defaults({altShiftDragRotate:false,pinchRotate:false})})
  maps.push(map)
  // Both halves share the same view, including buffers wider than the original features.
  for(const layer of [parcels,water,zone])extend(frame,layer.getSource()!.getExtent()!)
  if(!compare){
    // Keep the selection fill identical to the legend during the three
    // seconds of highlighting, even when comparing versions or themes.
    const change=new VectorLayer({source:new VectorSource({features:changed}),style:[
      style('transparent','#64471f',4.5),style('transparent','#f7b457',2.5)
    ]})
    if(changed.length){
      change.set('group','parcels')
      groups.value.push(change)
      map.addLayer(change)
      timer=window.setTimeout(()=>map.removeLayer(change),3000)
    }
  }
}
function updateLayers(){
  for(const layer of groups.value)layer.setVisible(visible.value[layer.get('group') as keyof typeof visible.value])
}
function destroy(){
  stopMark?.()
  stopMark=undefined
  observer?.disconnect()
  window.clearTimeout(timer)
  maps.splice(0).forEach(m=>{m.setTarget(undefined);m.dispose()})
  groups.value=[]
  recolorLayers.length=0
  pointLabels=undefined
  parcelOutline=undefined
  segmentLayer=undefined
  parcelFrame=undefined
}
const targetPixel=shallowRef<number[]>()
const pointCaption=ref<HTMLElement>()
const captionSpace=ref(0),captionTop=ref(0),captionBottom=ref(0)
watch(pointCaption,(label,_,cleanup)=>{
  if(!label){captionSpace.value=0;return}
  const lower=[legend,scaleBox,comparison]
  const measure=()=>{
    const ring=label.parentElement
    const head=heading.value
    captionTop.value=head?head.offsetTop+head.offsetHeight+4:0
    const limit=host.value?.offsetHeight??0
    captionBottom.value=Math.min(limit,...lower.map(item=>item.value?.offsetTop??limit))-4
    if(ring)captionSpace.value=label.offsetHeight+ring.offsetHeight/2+6
  }
  const layout=new ResizeObserver(measure)
  layout.observe(label)
  if(heading.value)layout.observe(heading.value)
  for(const item of [host,...lower])if(item.value)layout.observe(item.value)
  measure()
  cleanup(()=>layout.disconnect())
},{flush:'post'})
function placeTarget(){
  if(!p.target||!maps.length){targetPixel.value=undefined;return}
  const pixel=maps[0].getPixelFromCoordinate([p.target.east,p.target.north])
  if(!pixel||!pixel.every(Number.isFinite)){targetPixel.value=undefined;return}
  const size=maps[0].getSize()
  if(!size||pixel[0]<0||pixel[0]>=size[0]||pixel[1]<0||pixel[1]>=size[1]){
    targetPixel.value=undefined
    return
  }
  const old=targetPixel.value
  if(!old||pixel[0]!==old[0]||pixel[1]!==old[1]||size[0]!==old[2]){
    targetPixel.value=[pixel[0],pixel[1],size[0]]
  }
}
function focusTarget(){
  pointLabels?.changed()
  targetPixel.value=undefined
  if(!p.target||!maps.length)return
  // Do not reveal the previous side of a split over the requested point.
  split.value=0
  stopMark?.()
  autoFit=false
  view.cancelAnimations()
  view.setCenter([p.target.east,p.target.north])
  maps[0].renderSync()
  placeTarget()
}
function showOutline(){
  parcelOutline?.setVisible(!!showParcel.value)
  segmentLayer?.setVisible(!!shownDistance.value)
}
function focusParcel(){
  if(!maps.length)return
  if(segmentLayer){
    maps[0].removeLayer(segmentLayer)
    segmentLayer=undefined
  }
  if(parcelOutline){
    maps[0].removeLayer(parcelOutline)
    parcelOutline=undefined
    parcelFrame=undefined
    autoFit=false
  }
  if(!p.parcelTarget){
    if(rasterView()&&!autoFit){
      autoFit=true
      fitFrame()
    }
    return
  }
  stopMark?.()
  // Use the stored outline, already clipped to the scene on a change map.
  const boundary=read(p.parcelTarget.geometry)
  parcelFrame=boundary.getGeometry()!.getExtent()
  parcelOutline=new VectorLayer({
    source:new VectorSource({features:[boundary]}),
    style:[style('transparent','#ffffff',6),style('transparent','#6739cc',3)]
  })
  split.value=0
  maps[0].addLayer(parcelOutline)
  if(p.parcelTarget.distance){
    segmentLayer=distanceLayer(p.parcelTarget.distance)
    maps[0].addLayer(segmentLayer)
    // Extend a copy, never the cached extent of the parcel geometry.
    parcelFrame=extend(parcelFrame.slice(),segmentLayer.getSource()!.getExtent()!)
    const reference=p.parcelTarget.distance.referenceOutline
    if(reference)extend(parcelFrame,read(reference).getGeometry()!.getExtent())
  }
  showOutline()
  view.cancelAnimations()
  autoFit=true
  fitFrame()
  maps[0].renderSync()
}
function mount(){
  destroy()
  autoFit=true
  frame=createEmpty()
  const degrees=p.data.analysis==='projection'&&p.data.unit==='degree'
  const proj=new Projection({code:p.data.crs===null?'LOCAL:'+p.data.version:'EPSG:'+p.data.crs,units:degrees?'degrees':'m',
    extent:degrees?[-180,-90,180,90]:undefined})
  view=new View({projection:proj,enableRotation:false,center:[0,0],zoom:10,maxZoom:27})
  function update(){
    const resolution=view.getResolution()||1
    const target=resolution*110
    const unit=10**Math.floor(Math.log10(target))
    const n=unit*(target>=5*unit?5:target>=2*unit?2:1)
    scale.value=degrees?String(Number(n.toPrecision(4)))+' '+t.degree:n>=1000?(n/1000)+' '+t.km:Number(n.toPrecision(4))+' '+t.m
    bar.value=n/resolution
  }
  view.on('change:resolution',update)
  makeMap(host.value!,p.data,false)
  if(p.before && left.value)makeMap(left.value,p.before,true)
  updateLayers()
  fitFrame()
  view.on('change:resolution',()=>{if(!fitting)autoFit=false})
  maps[0].on('pointerdrag',()=>{autoFit=false})
  observer=new ResizeObserver(fitFrame)
  observer.observe(host.value!)
  if(p.parcelTarget)focusParcel()
  if(rasterView()||'parcels' in p.data){
    for(const item of [heading,legend,scaleBox,comparison])if(item.value)observer.observe(item.value)
  }
  update()
  if(p.data.analysis==='projection'||p.data.analysis==='survey'){
    maps[0].on('postrender',placeTarget)
    focusTarget()
  }
  if(!p.target&&!p.parcelTarget&&p.revision&&split.value===0)stopMark=markRevision(maps[0],host.value!,p.before,p.data,active=>{markVisible.value=active})
}
watch([()=>p.parcelTarget?.turn,()=>p.parcelTarget?.id],()=>{
  if(p.parcelTarget)visible.value.parcels=true
  focusParcel()
},{flush:'post'})
watch([showParcel,shownDistance],showOutline,{flush:'sync'})
watch([()=>p.target?.turn,()=>p.target?.id],focusTarget,{flush:'post'})
watch(split,(value,previous)=>{
  stopMark?.()
  if(p.target&&(value===0||previous===0))pointLabels?.changed()
},{flush:'sync'})
function refreshColors(){
  // Keep the same map, interaction, comparison and revision timers.
  // Raster images already contain their own colours.
  for(const recolor of recolorLayers)recolor()
}
onMounted(()=>{mount();dark.addEventListener('change',refreshColors)})
watch(()=>p.data,(next,previous)=>{
  // A previous comparison can be parked all the way across the new result.
  if(next.version!==previous.version||next.dataset!==previous.dataset||next.analysis!==previous.analysis)
    split.value=initialSplit(next)
  mount()
},{flush:'post'})
watch(visible,()=>{
  parcelId.value=undefined
  updateLayers()
  // Hit testing uses the last rendered layer set. A pointer can arrive
  // before the next animation frame after hiding or showing the parcels.
  if(p.data.analysis==='change')for(const map of maps)map.renderSync()
},{deep:true})
watch(parcelId,()=>{for(const layer of groups.value)if(layer.get('group')==='parcels')layer.changed()})
onBeforeUnmount(()=>{destroy();dark.removeEventListener('change',refreshColors)})
</script>
<template>
  <aside class="preview" :class="{raster:rasterView(),points:shown.analysis==='projection'||shown.analysis==='survey'}">
    <div class="canvas" ref="host" @mouseleave="parcelId=undefined"></div>
    <div v-if="target&&targetPixel&&split===0" class="locatedPoint"
      role="img" :aria-label="t.pointId+' '+target.id"
      :style="{left:targetPixel[0]+'px',top:targetPixel[1]+'px',
        '--left-space':targetPixel[0]+'px','--right-space':targetPixel[2]-targetPixel[0]+'px'}">
      <span ref="pointCaption" :class="{below:targetPixel[1]<captionTop+captionSpace}"
        :style="{'--top-room':captionTop-targetPixel[1]+'px',
          '--bottom-room':targetPixel[1]-captionBottom+'px'}">{{target.id}}</span>
    </div>
    <div v-if="before" class="canvas old" ref="left" :style="{clipPath:'inset(0 '+(100-split)+'% 0 0)'}"></div>
    <div v-if="before&&split>0&&split<100" class="divider" :style="{left:split+'%'}"></div>
    <div class="maphead" ref="heading" @keydown.esc="dismissLayers">
      <div class="mapname"><strong>{{shown.query.title}}</strong><small v-if="shown.analysis==='survey'">{{t.version(shown.version)}} · EPSG:{{shown.crs}} · {{shown.query.datum}}</small><small v-else-if="shown.analysis==='change'"><template v-if="mixed">{{t.after}} </template>{{t.version(shown.version)}} · EPSG:{{shown.crs}} · {{t.threshold(shown.query.band,shown.query.threshold)}}</small><small v-else-if="shown.analysis==='ndvi'"><template v-if="mixed">{{t.after}} </template>{{t.version(shown.version)}} · EPSG:{{shown.crs}} · {{shown.width}} × {{shown.height}} · {{t.indexBands(shown.query.red_band,shown.query.nir_band)}}</small><small v-else-if="shown.analysis==='projection'&&shown.crs===null">{{t.version(shown.version)}} · {{t.localLabel(shown.query)}}</small><small v-else-if="shown.analysis==='projection'">{{t.version(shown.version)}} · EPSG:{{shown.crs}} · {{shown.crs===3857?t.webLabel:shown.unit==='degree'?t.geoLabel:t.utmZone(shown.crs)||shown.query.meridian+'°'}}</small><small v-else>{{t.version(shown.version)}} · {{shown.query.radius}} {{t.m}} · {{t[shown.query.side]}}</small>
        <small v-if="showParcel&&parcelTarget" ref="parcelLine" class="locatedParcel" role="status" :title="parcelCaption" :aria-label="parcelCaption"><span v-for="(part,index) in parcelParts" :key="index">{{part}}</span></small>
        <small v-if="markVisible" role="status" class="revision-note">{{t.changeHighlight}}</small>
        <small v-if="shown!==data">{{t.editTarget(data.version)}}</small>
        <small v-if="mixed&&before?.analysis==='change'">{{t.before}} {{t.version(before.version)}} · {{t.threshold(before.query.band,before.query.threshold)}}</small>
        <small v-if="mixed&&before?.analysis==='ndvi'">{{t.before}} {{t.version(before.version)}} · {{t.indexBands(before.query.red_band,before.query.nir_band)}}</small>
      </div>
      <div class="toolbar">
        <button v-if="layerKeys.length" ref="layerButton" data-control="layers" :aria-label="t.layers" :aria-expanded="showLayers" @click="showLayers=!showLayers"><Icon name="layers"/></button>
        <button data-control="expand" :aria-label="full?t.collapse:t.full" @click="$emit('expand')"><Icon :name="full?'collapse':'expand'"/></button>
        <button data-control="close_preview" :aria-label="t.close" @click="$emit('close')"><Icon name="close"/></button>
      </div>
      <div v-if="showLayers && layerKeys.length" class="layers">
        <label v-for="key in layerKeys" :key="key">
          <input data-control="layers" type="checkbox" v-model="visible[key]"/>{{key==='water'?referenceName:t[key]}}
        </label>
        <small class="referenceSource" v-if="referenceFile">
          {{t.referenceFile(referenceFile.position)}}
          <span :title="referenceFile.name">{{referenceFile.name}}</span>
        </small>
      </div>
    </div>
    <div class="legend" ref="legend">
      <template v-if="data.analysis==='survey'"><span><i class="survey-control"></i>{{t.control}}</span><span><i class="survey-check"></i>{{t.checkPoint}}</span><span><i class="survey-outside"></i>{{data.stats.spaceOutside!=null?t.spaceLegend:t.outside}}</span></template>
      <template v-else-if="data.analysis==='change'">
        <span><i class="increase"></i>{{t.changeFields.increase}}</span>
        <span><i class="decrease"></i>{{t.changeFields.decrease}}</span>
        <span><i class="stable"></i>{{t.changeFields.stable}}</span>
        <span><i class="invalid-pixel"></i>{{t.pixelClass.nodata}}</span>
      </template>
      <span v-else-if="data.analysis==='ndvi'" class="ndvi-scale">NDVI　−1 <i></i> 1</span>
      <span v-else-if="data.analysis==='projection'"><i class="blue"></i>{{t.points}}</span><template v-else><span v-if="visible.parcels"><i class="orange"></i>{{p.data.analysis==='buffer'?t.coverage:t.hit}}</span><span v-if="visible.water"><i class="blue"></i>{{referenceName}}</span></template>
      <small v-if="(shown.analysis==='ndvi'||shown.analysis==='change')&&shown.previewGrid">{{shown.previewWarning?t.previewMiss[shown.previewWarning]:t.sampledGrid(shown.previewGrid.width,shown.previewGrid.height)}}</small>
      <small>{{data.demo?t.exampleLabel(data.siteExample,data.parcelExample,data.sampleScenes):t.explore}} · {{t.note}}</small>
    </div>
    <div class="scale" ref="scaleBox"><span>{{scale}}</span><div :style="{width:bar+'px'}"></div></div>
    <div v-if="before" class="compare" ref="comparison">
      <span>{{t.before}} <small>{{t.version(before.version)}}</small></span>
      <input data-control="compare" :aria-label="t.compare" type="range" min="0" max="100"
        :aria-valuetext="t.compareSplit(before.version,data.version,split)" v-model.number="split"/>
      <span>{{t.after}} <small>{{t.version(data.version)}}</small></span>
    </div>
  </aside>
</template>
<style scoped>
.canvas :deep(.raster-extent){position:absolute;pointer-events:none}
.legend .invalid-pixel{height:12px}
.canvas :deep(.raster-extent),.legend .invalid-pixel{
  background:repeating-linear-gradient(135deg,color-mix(in srgb,var(--ink) 23%,var(--paper)) 0 1px,var(--paper) 1px 6px)
}
.mapname:has(.locatedParcel){min-width:0}
.mapname .locatedParcel{white-space:pre;overflow:hidden;border-left:3px solid #6739cc;padding-left:6px;pointer-events:auto;user-select:text}
.locatedParcel span{display:inline-block;vertical-align:top}
.locatedParcel span:first-child{max-width:calc(100% - var(--parcel-tail,0px));overflow:hidden;text-overflow:ellipsis}
.locatedParcel span+span{max-width:65%;white-space:pre-wrap;overflow-wrap:anywhere}
.locatedPoint{
  pointer-events:none;position:absolute;transform:translate(-50%,-50%);
  width:28px;height:28px;border-radius:50%;box-sizing:border-box;
  border:2px solid #c9640b;box-shadow:0 0 0 2px #fff,0 1px 7px #0004
}
.locatedPoint span{
  position:absolute;left:50%;bottom:max(calc(100% + 6px),calc(50% + var(--bottom-room)));
  /* Clamp the label, never the marker's geographic position. */
  transform:translateX(clamp(calc(10px - var(--left-space)),-50%,calc(var(--right-space) - 100% - 10px)));
  font-size:13px;line-height:20px;font-weight:600;white-space:break-spaces;
  width:max-content;overflow-wrap:anywhere;text-align:center;
  color:#fff;background:#833e08;border-radius:7px;padding:2px 9px;
  max-width:min(300px,42vw)
}
.locatedPoint span.below{top:max(calc(100% + 6px),calc(50% + var(--top-room)));bottom:auto}
@media(max-width:895px){
  /* In the stacked layout the map is broad but shares its height with
     the chat. Wrap across the available width before adding more lines. */
  .locatedPoint span{max-width:min(540px,calc(100vw - 56px));font-size:12px;line-height:17px}
  .points .maphead{top:5px}
  .points .mapname{padding-block:2px}
}
@media(prefers-color-scheme:dark){
  .locatedPoint{border-color:#ffb260;box-shadow:0 0 0 2px #202020,0 1px 7px #0006}
  .locatedPoint span{background:#ffc58a;color:#35200a}
}
</style>

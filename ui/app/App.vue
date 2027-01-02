<script setup lang="ts">
import {computed, defineAsyncComponent, h, nextTick, onMounted, onBeforeUnmount, ref, shallowReactive, shallowRef, watch} from 'vue'
import type {Chat,State,MapData,ChangeMap,Upload,Row,PointLocation} from './types'
import {api,readProgress,type ProgressRead} from './types'
import {useLogPosition,useLookupPosition} from './logPosition'
import {useZonePosition} from './zonePosition'
import {vReadingEdges} from './zoneEdges'
import {clearMatch, markMatch, useChatSearch, type Hit} from './chatSearch'
import {t} from './zh'
import {download,downloadChecks,needsCsvNotice} from './export'
import {AttachmentError,prepareAttachments} from './attachments'
import Icon from './Icon.vue'
import VectorExtents from './VectorExtents.vue'
import WindowTable from './WindowTable.vue'
import QuantityText from './QuantityText.vue'
import SurveyResults from './SurveyResults.vue'
import Bands from './Bands.vue'
import Lineage from './Lineage.vue'
import Branches from './Branches.vue'
import Preferences from './Preferences.vue'
import Thumbnail from '../preview/Thumbnail.vue'

// The first conversation needs only the composer. Keep the reserved
// column in place on the first map while the local renderer is loading.
const MapPane=defineAsyncComponent({
  loader:()=>import('../preview/MapPane.vue'),
  delay:0,
  loadingComponent:{render:()=>h('aside',{class:'preview mapStatus',role:'status'},t.loadingMap)},
  errorComponent:{inheritAttrs:false,render:()=>h('aside',{class:'preview mapStatus',role:'alert'},t.mapUnavailable)}
})
const workspace=ref<string>(t.workspace)
const state=shallowRef<State>()
const preview=shallowRef<MapData|null>(null), prior=shallowRef<MapData|null>(null)
const freshRevision=ref(false)
const log=ref<HTMLElement>(), picker=ref<HTMLInputElement>(), input=ref<HTMLTextAreaElement>()
const wide=window.matchMedia('(min-width:1081px)')
function leaveSearch(){
  if(search.value)nextTick(()=>input.value?.focus())
  search.value=false
  query.value=''
}
function dismissDrawer(){
  drawer.value=false
  settings.value=false
  leaveSearch()
}
let appliedWide=wide.matches
function adapt(){
  // During resize the query already reports the new width before its change
  // callback runs. Apply each transition once, before a newer sidebar action.
  if(appliedWide===wide.matches)return
  appliedWide=wide.matches
  dismissDrawer()
  drawer.value=appliedWide
}
const drawer=ref(wide.matches), settings=ref(false), full=ref(false), drag=ref(false)
const query=ref(''), text=ref(''), error=ref(''), sending=ref('')
const messageLimit=2000
function exceedsLimit(message:string){
  // The request sends trimmed Unicode code points. maxlength counts UTF-16
  // units and truncates a paste before we can warn about a missing ending.
  const value=message.trim()
  return value.length>messageLimit&&(
    value.length>2*messageLimit||Array.from(value).length>messageLimit
  )
}
const tooLong=computed(()=>exceedsLimit(text.value))
type BatchReader=ReturnType<typeof prepareAttachments>
type Opening={reads:BatchReader[];interrupted:boolean;keepSidebar?:boolean}
const opening=shallowRef<Opening>()
const readQueues=shallowReactive(new Map<string,{tail:Promise<void>}>())
const reading=computed(()=>readQueues.has(state.value?.id??''))
const chats=ref<Chat[]>([]), files=shallowRef<Upload[]>([])
type AttachmentOverview={summary:string;issues:string[];layers:{name:string;summary:string;issues:string[]}[]}
const overview=shallowRef<AttachmentOverview>()
watch(files,async (batch,_previous,onCleanup)=>{
  overview.value=undefined
  if(!batch.length)return
  const controller=new AbortController()
  onCleanup(()=>controller.abort())
  try{
    const data=await api<AttachmentOverview>('attachments/summary',{files:batch},controller.signal)
    if(files.value===batch)overview.value=data
  }catch{
    if(!controller.signal.aborted&&files.value===batch)overview.value={summary:t.summaryFail,issues:['read'],layers:[]}
  }
})
const busy=computed(()=>state.value?.busy)
const current=computed(()=>state.value?.current)
const vegetationRoles=['red_band','nir_band'] as const
const rasterLabels=computed<Record<string,string>>(()=>current.value?.analysis==='change'?t.changeFields:t.ndviFields)
const rasterMetrics=computed(()=>{
  const d=current.value
  if(!d || (d.analysis!=='change' && d.analysis!=='ndvi'))return []
  const keys=new Set(d.validity?.rows.map(row=>row.class))
  return Object.keys(rasterLabels.value).filter(key=>!keys.has(key))
})
const areaDisplay=computed(()=>{
  const data=current.value
  return data?.analysis==='buffer'&&data.displayFactor&&data.displayUnit?
    {factor:data.displayFactor,unit:data.displayUnit}:{factor:1,unit:t.m2}
})
const parcelHeaders=computed(()=>{
  const fields=current.value?.analysis==='buffer'?[t.distance,t.area,t.covered,t.remaining]:[t.distance,t.area]
  return fields.map(label=>t.columnParts(label.replace(t.m2,areaDisplay.value.unit)))
})
function metricValue(value:number){
  return !value||value>=0.01?value.toFixed(2):String(Number(value.toPrecision(8)))
}
function coordinateValue(value:number,id:string,unit?:'m'|'degree'){
  const shown=value.toFixed(unit==='degree'?9:4)
  // Nonzero positions on opposite sides of an axis must stay distinct
  // from the point on that axis, in metres and in degrees.
  const rounded=Number(shown)
  return (rounded===0||locatedPoint.value?.id===id)&&rounded!==value?String(value):shown
}
function distanceValue(value:number,radius:number,id:string){
  const shown=metricValue(value)
  const target=locatedParcel.value
  if(target?.id===id&&'distance' in target&&target.distance?.metres===value&&Number(shown)!==value){
    return String(value)
  }
  // Do not turn different sides of a radius into an apparent tie.
  return Math.sign(value-radius)===Math.sign(Number(shown)-radius)?shown:String(value)
}
type BalanceKey=typeof t.balanceKeys[number]
type AreaLedger=Partial<Record<BalanceKey,number>>
const counterparts:Record<BalanceKey,BalanceKey[]>={
  area:['covered','remaining'],zoneArea:['covered','outside'],
  covered:['area','zoneArea'],remaining:['area'],outside:['zoneArea']
}
function balanceValue(ledger:AreaLedger,key:BalanceKey,raw=false){
  return areaReading(ledger[key],counterparts[key].map(peer=>ledger[peer]),raw)
}
function parcelArea(row:Row,key:'area'|'covered'|'remaining'){
  const measured=locatedParcel.value
  const value=row[key]
  const related=key==='area'?[row.covered,row.remaining]:[row.area]
  const shown=areaReading(value,related,false)
  if(value==null||areaDisplay.value.factor!==1||measured?.id!==row.id||
     !('field' in measured)||measured.field!==key||Number(shown)===value)return shown
  const lookup=last.value?.parcelLookup
  return lookup&&'row' in lookup&&lookup.row?.[key]===value?String(value):shown
}
function areaReading(squareMetres:number|undefined,related:(number|undefined)[],raw:boolean){
  if(squareMetres==null)return ''
  const factor=raw?1:areaDisplay.value.factor
  const format=(value:number)=>raw?String(Number(value.toPrecision(10))):
    factor===1?metricValue(value):String(Number(value.toPrecision(8)))
  const value=squareMetres*factor
  const shown=format(value)
  // The whole and either part can look equal after rounding. Compare
  // both ways so an imprecise total cannot hide a precise remainder.
  for(const other of related){
    if(other!=null&&Math.sign(squareMetres-other)!==Math.sign(Number(shown)-Number(format(other*factor)))){
      return Number(shown)===value?shown:String(value)
    }
  }
  return shown
}
const entries=computed(()=>state.value?.entries||[])
const last=computed(()=>entries.value.at(-1))
const countCategory={
  assigned_count:'pixels',
  increase_count:'increase',decrease_count:'decrease',stable_count:'stable',
  invalid_count:'nodata',before_only_invalid_count:'beforeInvalid',
  after_only_invalid_count:'afterInvalid',both_invalid_count:'bothInvalid',
} as const
type PixelClass=keyof typeof t.pixelClass
type ZoneRow=NonNullable<ChangeMap['zonal']>['rows'][number]
function classCount(row:ZoneRow,category:PixelClass){
  if(category==='pixels')return row.status==='outside_grid'?null:row.pixels
  const change=category==='increase'||category==='decrease'||category==='stable'
  // An assigned but invalid centre still contributes to the missing counts.
  // The earliest tables have no nodata column. Use the same difference for all.
  const missing=row.pixels-row.valid
  const value=category==='nodata'?missing:row[category]
  if(value==null||!Number.isInteger(value)||value<0||value>(change?row.valid:missing))return
  return (change?row.valid:row.pixels)?value:null
}
const locatedZone=computed(()=>{
  const lookup=last.value?.parcelLookup,data=preview.value
  if(lookup?.analysis!=='change'||data?.analysis!=='change'||!data.zonal||
     data.version!==lookup.version||current.value?.version!==lookup.version||data.crs!==lookup.crs)return
  const row=data.zonal.rows.find(item=>item.id===lookup.id)
  if(!row||row.valid!==lookup.zone.valid||row.status!==lookup.zone.status||
     row.changed!==lookup.zone.changed)return
  // Initial tables used zero for missing observations. Compare the same
  // value as the query result while preserving actual observed zeros.
  const area=!data.zonal.inside&&!row.extent&&!row.valid&&row.area===0?null:row.area
  if(area!==lookup.zone.area)return
  const metric=lookup.zoneMetric,count=lookup.zoneCount
  let category:PixelClass|undefined
  if(count){
    if(metric||row.pixels!==lookup.zone.pixels)return
    if(count.field==='change_count'||count.field==='valid_count'){
      const valid=row.pixels?row.valid:null
      const changed=row.valid?row.changed:null
      if(count.count!==(count.field==='change_count'?changed:valid))return
    }else{
      category=countCategory[count.field]
      const value=classCount(row,category)
      if(value===undefined||count.count!==value)return
    }
  }
  if(metric){
    const change=metric.field==='change_percent'
    if(row.pixels!==lookup.zone.pixels||metric.numerator!==(change?row.changed:row.valid)||
       metric.denominator!==(change?row.valid:row.pixels))return
    if(data.zonal.inside&&metric.percent!==(change?row.changedPercent:row.validPercent))return
  }
  return {id:row.id,mapped:lookup.mapped,turn:entries.value.length,
    category,metric:metric?.field??count?.field,hasArea:!metric&&!count&&row.valid>0&&row.area!=null}
})
const zoneCategory=computed(()=>locatedZone.value?.category)
const locatedParcel=computed(()=>{
  if(locatedZone.value?.mapped&&preview.value?.analysis==='change'){
    const {id,turn}=locatedZone.value
    const shape=preview.value.zonal?.parcels?.find(item=>item.id===id)
    return shape?{id,geometry:shape.geometry,turn}:undefined
  }
  const result=last.value?.parcelLookup,data=preview.value
  if(!result||!data||!('parcels' in data)||data.version!==result.version||
     data.version!==current.value?.version||data.analysis!==result.analysis||data.crs!==result.crs)return
  // Resolve the real outline from the current map, never from an answer or row number.
  const shape=data.parcels.find(item=>item.id===result.id)
  if(!shape||shape.hit!==result.hit)return
  const field=result.row?.id===shape.id?result.measurement:undefined
  const outline={id:shape.id,geometry:shape.geometry,turn:entries.value.length,field}
  const segment=result.segment
  if(result.measurement!=='distance'||!segment||!result.row||result.row.id!==shape.id)return outline
  const metres=data.rows.find(row=>row.id===shape.id)?.distance
  if(metres==null||metres<0||metres!==result.row.distance||
    ![metres,segment.parcel?.east,segment.parcel?.north,segment.reference?.east,
      segment.reference?.north].every(Number.isFinite))return outline
  // An older measurement may have endpoints only. Never guess the
  // selected feature by its name, the current zoom or a rounded distance.
  const index=result.referenceFeature
  if(index!=null&&(!Number.isInteger(index)||index<1||index>data.water.length))return outline
  const reference=index!=null?data.water[index-1]:undefined
  const referenceOutline=reference?.type==='Polygon'||reference?.type==='MultiPolygon'?reference:undefined
  return {...outline,distance:{...segment,metres,referenceOutline}}
})
const locatedPoint=computed(()=>{
  const lookup=last.value?.pointLookup, point=lookup?.point, data=preview.value
  if(!data||!point||data.version!==lookup?.version||data.version!==current.value?.version||
     (data.analysis!=='projection'&&data.analysis!=='survey'))return
  // A saved answer can survive an undo, a branch or a project reopen. Only
  // the exact mapped row of the version on screen can supply the marker.
  const matches=(r:PointLocation)=>r.id===point.id&&r.east===point.east&&r.north===point.north
  const marker={id:point.id,east:point.east,north:point.north,turn:entries.value.length}
  const {peak,residual}=lookup
  if(residual){
    if(peak||lookup.coordinate||data.analysis!=='survey')return
    const row=data.rows.find(matches)
    const {field,role,value}=residual
    if(!row||row.role!==role||!Number.isFinite(value)||row[field]!==value||
       !['deltaE','deltaN','deltaH','horizontal','spatial'].includes(field))return
    return {...marker,field}
  }
  if(!peak)return data.rows.some(matches)?marker:undefined
  if(data.analysis!=='survey')return
  const row=data.rows.find(matches)
  if(!row||row.role!=='check'||peak.count!==1||peak.ids?.length!==1||peak.ids[0]!==row.id)return
  const field=peak.metric==='height'?'deltaH':peak.metric
  if(field!=='deltaH'&&field!=='horizontal'&&field!=='spatial')return
  const value=row[field]
  if(value==null||value!==peak.value||peak.magnitude!==(field==='deltaH'?Math.abs(value):value))return
  return {...marker,field} as const
})
const projectionTarget=computed(()=>{
  const marker=locatedPoint.value, data=current.value, coordinate=last.value?.pointLookup?.coordinate
  if(!marker||data?.analysis!=='projection')return
  if(!coordinate)return marker
  const {axis,value}=coordinate
  const field=data.unit==='degree'?
    (axis==='longitude'?'east':axis==='latitude'?'north':undefined):
    (axis==='east'||axis==='north'?axis:undefined)
  return field&&marker[field]===value?{...marker,field}:undefined
})
function currentAxis(id:string,field:'east'|'north'){
  const target=projectionTarget.value
  return target?.id===id&&'field' in target&&target.field===field?true:undefined
}
const blank=computed(()=>!entries.value.length && !busy.value && sending.value!==state.value?.id)
const {filtered,searching,searchNow,notice:searchNotice}=useChatSearch(query,chats)
const parcelId=ref<string>()
// The expanded statistics table always describes the active result, even while previewing history.
const tableParcelId=computed({
  get:()=>preview.value?.version===current.value?.version?parcelId.value:undefined,
  set:(id:string|undefined)=>{
    if(preview.value?.version===current.value?.version)parcelId.value=id
  }
})
const paired=computed(()=>files.value.filter(f=>/\.tiff?$/i.test(f.name)).length===2)
const hint=computed(()=>{
  if(busy.value)return t.steer
  if(paired.value)return files.value.length===2?t.pairHint:t.zonalHint
  if(files.value.length){
    const image=files.value.length===1&&/\.tiff?$/i.test(files.value[0].name)
    return image?t.imageFileHint:t.newFilesHint
  }
  const entry=last.value
  if(state.value?.pending){
    if(entry?.choiceKind==='gpkg_layer')return t.gpkgLayerHint
    if(entry?.choiceKind==='gpkg_id')return t.gpkgFieldHint
    if(entry?.checkedVector)return entry.checkedVector.query.epsg==null?t.checkTarget:t.checkRevision
    const request=entry?.pairPending
    if(request?.needPairValues)return t.pairValues
    if(request)return request.band==null?t.pairBand:t.pairLimit
    if(entry?.zonalPending||entry?.parcelInspection)return t.parcelSource
    const buffer=entry?.bufferRequest
    if(buffer){
      if(buffer.source==null&&buffer.epsg!=null)return t.bufferSource
      if(buffer.source!=null&&buffer.epsg==null)return t.bufferTarget
      if(buffer.radius==null)return t.bufferRadius
      if(buffer.source!=null&&buffer.epsg!=null)return t.bufferCorrection
    }
  }
  if(entry?.checkedBand)return t.pairLimit
  if(entry?.bands?.canChoose)return t.bandHint
  if(entry?.choiceKind==='source_epsg')return t.sourceHint
  if(entry?.options)return t.ask
  if(blank.value)return t.first
  const result=current.value
  if(!result)return t.again
  if(entry?.retainedVersion===result.version&&!state.value?.pending)return t.retainedHint
  if(result.analysis==='change')return t.changeHint
  if(result.analysis==='ndvi'||result.analysis==='survey')return t.ndviHint
  if(result.analysis==='buffer')return t.bufferHint
  if(result.analysis!=='projection')return t.next
  if(result.crs===null)return t.customHint
  if(result.crs===3857)return t.webHint
  if(t.utmZone(result.crs))return t.utmHint
  if(result.crs===4326)return t.utmZone(result.sourceCrs)?t.utmGeoHint:t.webGeoHint
  return result.unit==='degree'?t.geoHint:t.projectionHint(result.query.prefix)
})
const choices=computed(()=>paired.value?[]:files.value.length===1&&/\.tiff?$/i.test(files.value[0].name)?t.identify:files.value.length?files.value.filter(f=>/\.(geojson|json|gpkg|shp|csv)$/i.test(f.name)).length<2?t.inspect:t.attached:t.suggestions)
const history=ref<string[]>([]),position=ref(-1)
const expanded=ref(true),search=ref(false),searchBox=ref<HTMLInputElement>()
const clock=ref(Date.now())
const prefs=ref({provider:'local',policy:'local'})
const tick=window.setInterval(()=>{clock.value=Date.now()},30000)
const title=computed(()=>{
  const label=chats.value.find(c=>c.id===state.value?.id)?.label
  const first=entries.value[0]?.user
  // Project.save keeps at most 36 Unicode code points. Only expand that
  // exact prefix of the open chat, leaving other project labels intact.
  if(label&&Array.from(label).length===36&&first?.startsWith(label))return first
  return label||t.newChat
})
function ago(stamp:number){
  const mins=Math.floor((clock.value-stamp)/60000)
  if(mins<1)return t.started
  if(mins<60)return mins+t.minAgo
  if(mins<1440)return Math.floor(mins/60)+t.hourAgo
  return Math.floor(mins/1440)+t.dayAgo
}
// A late list refresh can move a conversation while its row is selected.
// Leave no active row if the explicit choice temporarily disappears.
const keyboardChoice=ref<string>()
const searchIndex=computed(()=>keyboardChoice.value===undefined?0:
  filtered.value.findIndex(row=>row.id===keyboardChoice.value))
const highlighted=computed(()=>expanded.value?filtered.value[searchIndex.value]:undefined)
let openSearchHit=false
watch(query,()=>{keyboardChoice.value=undefined;expanded.value=true;openSearchHit=false})
watch(searching,busy=>{
  if(busy||!openSearchHit)return
  openSearchHit=false
  if(search.value&&document.activeElement===searchBox.value&&highlighted.value)void select(highlighted.value.id,undefined,highlighted.value.hit)
},{flush:'post'})
function commitSearch(){
  const field=searchBox.value
  if(!field)return
  const value=field.value
  // The v-model watcher owns the request. Only release it if the text
  // survived replacement, clearing, and closing the sidebar this tick.
  nextTick(()=>{
    if(search.value&&field===searchBox.value&&query.value===value)searchNow()
  })
}
function searchInput(event:Event){
  keepSidebar()
  if(!(event instanceof InputEvent)||event.isComposing)return
  if(['insertFromPaste','insertReplacementText','insertFromDrop'].includes(event.inputType)||
     (event.inputType==='insertText'&&Array.from(event.data??'').length>1))commitSearch()
}
function searchKeys(event:KeyboardEvent){
  if(event.isComposing||event.keyCode===229){
    event.stopPropagation()
    return
  }
  if(event.key==='Enter'){
    event.preventDefault()
    openSearchHit=!highlighted.value&&searching.value
    if(openSearchHit)searchNow()
    if(highlighted.value)void select(highlighted.value.id,undefined,highlighted.value.hit)
    return
  }
  if(!['ArrowDown','ArrowUp'].includes(event.key))return
  // Enter belongs to the choice visible at that time. Moving the selection
  // cancels that request, including while a body search is being refreshed.
  openSearchHit=false
  if(!filtered.value.length)return
  event.preventDefault()
  expanded.value=true
  const count=filtered.value.length
  const up=event.key==='ArrowUp'
  const current=searchIndex.value
  const next=current<0?(up?count-1:0):(current+(up?-1:1)+count)%count
  keyboardChoice.value=filtered.value[next].id
}
function showMatch(){
  if(search.value&&highlighted.value)document.getElementById('match-'+highlighted.value.id)?.scrollIntoView({block:'nearest'})
}
// A new query can reset the selection while the list remains scrolled to the end.
// Wait for the filtered rows, and leave focus in the search field.
watch([query,searchIndex,()=>highlighted.value?.id],showMatch,{flush:'post'})
// Additional lines can push an unchanged keyboard selection below the list.
watch(searching,busy=>{
  if(!busy&&keyboardChoice.value&&document.activeElement===searchBox.value)showMatch()
},{flush:'post'})
function keepSidebar(){
  // This interaction took place after the user started opening a chat.
  if(opening.value)opening.value.keepSidebar=true
}
function find(){
  adapt()
  clearMatch()
  keepSidebar()
  full.value=false
  keyboardChoice.value=undefined
  drawer.value=true
  expanded.value=true
  search.value=true
  settings.value=false
  nextTick(()=>{searchBox.value?.focus();showMatch()})
}
function preferences(){
  adapt()
  keepSidebar()
  drawer.value=true
  settings.value=!settings.value
}
function navigate(step:number){
  const idx=position.value+step
  if(history.value[idx])void select(history.value[idx],idx)
}
function shortcuts(event:KeyboardEvent){
  if(event.isComposing||event.keyCode===229||event.defaultPrevented)return
  if(event.ctrlKey && !event.altKey){
    if(event.key.toLowerCase()==='n'){event.preventDefault();void select()}
    if(event.key.toLowerCase()==='k'){event.preventDefault();find()}
    if(event.key.toLowerCase()==='b'){event.preventDefault();void menu()}
  }
  if(event.altKey && event.key==='ArrowLeft') navigate(-1)
  if(event.altKey && event.key==='ArrowRight') navigate(1)
}
const header=computed(()=>busy.value?.steps.at(-1))
let timer:number, generation=0
// Selecting a different version, closing the pane, or accepting a new result supersedes any pending preview.
let previewTicket=0
const previewWarning=ref('')
function close(){previewWarning.value='';previewTicket++;parcelId.value=undefined;preview.value=null;prior.value=null;full.value=false}
function display(value:State,revision=false){
  freshRevision.value=revision
  previewWarning.value=''
  previewTicket++
  parcelId.value=undefined
  preview.value=value.current
  prior.value=value.before
}
async function saveChecks(version:number,sha256:string,kind:'ndvi'|'survey'|'buffer'='survey'){
  if(!state.value)return
  try{await downloadChecks(state.value.id,version,sha256,kind)}catch{error.value=t.fail}
}
async function saveResult(data:MapData,uncovered=false){
  if(!state.value)return
  try{await download(data,state.value.id,uncovered)}catch{error.value=t.fail}
}
const {atBottom,bottom,pause,reveal}=useLogPosition(log)
const toggleStatistics=useZonePosition(log,locatedZone,bottom,reveal)
const toggleLookup=useLookupPosition(log,computed(()=>locatedPoint.value??locatedParcel.value),bottom,reveal)
function resize(){
  if(input.value){
    input.value.style.height='auto'
    input.value.style.height=input.value.scrollHeight+'px'
  }
}
type Draft={
  text:string;files:Upload[];error:string
  selection?:{start:number;end:number;direction:HTMLTextAreaElement['selectionDirection'];top:number}
}
// Unsent files stay in this window only. Never serialize them into chat history.
const drafts=new Map<string,Draft>()
// A receipt confirms acceptance, not a commit. Keep the submitted files in
// this window until the matching background job has finished.
type Submission={text:string;files:Upload[]}
const inFlight=new Map<string,{receipt:string;turns:number;batch:Submission[]}>()
const interrupted=new Map<string,number>()
let submission=0
function settle(value:LiveState){
  if(value.busy)return
  const id=value.id
  const pending=inFlight.get(id)
  if(!pending)return
  if(value.unsavedReceipt===pending.receipt&&value.warning){
    inFlight.delete(id)
    if(lastSent?.id===id)lastSent=undefined
    interrupted.set(id,submission)
    for(const draft of pending.batch)recoverDraft(id,draft.text,draft.files,value.warning)
  }else if(value.entries.length>pending.turns)inFlight.delete(id)
}
const pendingDrafts=shallowReactive(new Map<string,Draft[]>())
const pendingCount=computed(()=>pendingDrafts.get(state.value?.id??'')?.length??0)
function cycleDraft(){
  const id=state.value?.id
  if(!id||reading.value)return
  const queue=pendingDrafts.get(id)
  if(!queue?.length)return
  const [draft,...rest]=queue
  if(text.value||files.value.length)rest.push({text:text.value,files:files.value,error:error.value})
  if(rest.length)pendingDrafts.set(id,rest)
  else pendingDrafts.delete(id)
  files.value=draft.files
  error.value=draft.error
  edit(draft.text)
}
let session=0,listTicket=0
function rememberDraft(){
  const id=state.value?.id
  if(!id)return
  if(!text.value&&!files.value.length){
    drafts.delete(id)
    return
  }
  const editor=input.value
  const selection=editor&&editor.value===text.value?{
    start:editor.selectionStart,end:editor.selectionEnd,direction:editor.selectionDirection,top:editor.scrollTop
  }:undefined
  drafts.set(id,{text:text.value,files:files.value,error:error.value,selection})
}
function resumeDraft(id:string){
  const draft=drafts.get(id)
  if(!draft)return
  drafts.delete(id)
  text.value=draft.text
  files.value=draft.files
  error.value=draft.error
  const position=draft.selection
  if(!position)return
  // Restore the user's selection only after Vue has put this draft back.
  // DOM offsets use UTF-16 units even when the request counts code points.
  nextTick(()=>{
    const editor=input.value
    if(!editor||state.value?.id!==id||editor.value!==draft.text)return
    editor.setSelectionRange(position.start,position.end,position.direction)
    editor.scrollTop=position.top
  })
}
function recoverDraft(id:string,sentence:string,uploads:Upload[],message:string){
  // A delayed failure belongs to the conversation that submitted it, even after navigation.
  if(id===state.value?.id){
    error.value=message
    if(!text.value&&!files.value.length&&!reading.value){
      // The failed request can finish while the user is typing elsewhere.
      text.value=sentence
      files.value=uploads
      nextTick(resize)
      return
    }
  }else if(!drafts.has(id)&&!readQueues.has(id)){
    drafts.set(id,{text:sentence,files:uploads,error:message})
    return
  }
  // Keep each submission and its exact attachments together. Retries require Enter.
  pendingDrafts.set(id,[...(pendingDrafts.get(id)??[]),{text:sentence,files:uploads,error:message}])
}
function reset(preserveSidebar=false){
  clearMatch()
  if(!preserveSidebar){
    if(window.innerWidth<=1080)drawer.value=false
    search.value=false
    settings.value=false
    query.value=''
  }
  text.value=''
  error.value=''
  files.value=[]
  nextTick(()=>{
    resize()
    if(!preserveSidebar)input.value?.focus()
  })
}
const reconnecting=ref(false)
// A first busy response can offer one more server-side wait. Without
// that offer, and after any error, keep the ordinary client-side delay.
const firstReadDelay=1, pollDelay=130
function schedulePoll(delay=pollDelay,stage?:ProgressRead){
  window.clearTimeout(timer)
  const id=state.value?.id,ticket=generation
  if(!id||!busy.value)return
  timer=window.setTimeout(async()=>{
    if(ticket!==generation)return
    try{
      const {state:latest,followUp}=await readProgress<LiveState>(id,stage)
      if(latest.id!==id)throw new Error()
      if(ticket===generation)accept(latest,{follow:atBottom(),followUp})
    }catch(e){
      if(ticket!==generation)return
      if(unreadable(e)){
        reconnecting.value=false
        if(state.value)state.value={...state.value,busy:null}
        error.value=t.chatIntegrity
        return
      }
      // Only repeat a read. Replaying say or stop could create a second change.
      reconnecting.value=true
      schedulePoll(Math.min(4000,Math.max(pollDelay,delay)*2))
    }
  },stage?firstReadDelay:delay)
}
function unreadable(reason:unknown){return reason instanceof Error&&reason.message==='409'}
function chatError(reason:unknown){return unreadable(reason)?t.chatIntegrity:t.fail}
function failedAction(ticket:number,reason:unknown){
  if(ticket!==generation)return
  error.value=chatError(reason)
  schedulePoll()
}
type LiveState=Omit<State,'current'>&{
  current:State['current']|{unavailable:true;version:number;parent:number}
}
function accept(response:LiveState,{initial=false,follow=true,submitted=false,followUp=false}={}){
  reconnecting.value=false
  const result=response.current
  const value:State=result&&'unavailable' in result
    ?{...response,current:null,before:null}
    :{...response,current:result}
  const changed=value.current?.version!==current.value?.version||
    value.before?.version!==state.value?.before?.version
  const entry=value.entries.at(-1)
  const lookup=entry?.pointLookup?.point?entry.pointLookup:entry?.parcelLookup
  const showLocation=lookup&&lookup.version===value.current?.version&&
    value.entries.length>entries.value.length&&preview.value?.version!==lookup.version
  state.value=value
  settle(response)
  if(initial || changed || showLocation)display(value,!initial&&changed)
  if(!value.busy)void list().catch(()=>{if(state.value===value)error.value=t.fail})
  if(follow)bottom()
  else if(initial)pause()
  schedulePoll(pollDelay,submitted?'turn':followUp?'progress':undefined)
}
function showMessage(hit:Hit,ticket:number){
  // Resolve the saved turn after the restored draft and side map have both
  // been laid out. Scrolling the log must leave the current map version alone.
  nextTick(()=>{
    const area=log.value
    if(!area||ticket!==generation||state.value?.id!==hit.id)return
    const article=area.querySelectorAll('article')[hit.turn-1]
    const target=article?.querySelector<HTMLElement>(hit.part==='user'?'.promptText':'.answer')
    if(!target||!target.textContent?.includes(hit.snippet.replace(/^…|…$/g,''))){
      bottom()
      return
    }
    reveal(markMatch(target,hit)??target)
  })
}
async function select(id?:string,index?:number,hit?:Hit){
  const ticket=++generation
  // A drop made after navigation starts belongs to that destination. Never
  // let a second selection redirect those files into an unrelated draft.
  const previous=opening.value
  const target:Opening={reads:[],interrupted:!!previous&&(previous.interrupted||previous.reads.length>0)}
  opening.value=target
  try{
    const s=await api<LiveState>(id?'chats/'+id:'chats',id?undefined:{})
    if(ticket!==generation)return
    if(index!==undefined)position.value=index
    else if(history.value[position.value]!==s.id){
      history.value=history.value.slice(0,position.value+1)
      history.value.push(s.id)
      position.value=history.value.length-1
    }
    rememberDraft()
    reset(!!target.keepSidebar&&drawer.value&&(search.value||settings.value))
    resumeDraft(s.id)
    full.value=false
    accept(s,{initial:true,follow:!hit})
    if(hit)showMessage(hit,ticket)
    for(const read of target.reads)queueUpload(s.id,read)
    if(target.interrupted)error.value=t.dropInterrupted
  }catch(e){
    failedAction(ticket,e)
    if(ticket===generation&&(target.interrupted||target.reads.length))error.value=chatError(e)+t.dropInterrupted
  }finally{
    if(opening.value===target)opening.value=undefined
  }
}
function discardHistory(){
  // The desktop shell blocks navigation, including reload. Reset the entire session here.
  window.clearTimeout(timer)
  session++
  lastSent=undefined
  reconnecting.value=false
  listTicket++
  drafts.clear()
  inFlight.clear()
  interrupted.clear()
  pendingDrafts.clear()
  opening.value=undefined
  readQueues.clear()
  state.value=undefined
  chats.value=[]
  history.value=[]
  position.value=-1
  close()
  reset()
  void select()
}
async function list(){
  const ticket=++listTicket
  const rows=await api<Chat[]>('chats')
  if(ticket!==listTicket)return
  chats.value=rows
  const live=new Set(rows.map(c=>c.id))
  for(const id of drafts.keys())if(!live.has(id))drafts.delete(id)
  for(const id of inFlight.keys())if(!live.has(id))inFlight.delete(id)
  for(const id of interrupted.keys())if(!live.has(id))interrupted.delete(id)
  for(const id of pendingDrafts.keys())if(!live.has(id))pendingDrafts.delete(id)
}
async function menu(){
  adapt()
  if(drawer.value&&!full.value){dismissDrawer();return}
  full.value=false
  drawer.value=true
  settings.value=false
  try{await list()}catch{error.value=t.fail}
}
let requests=Promise.resolve()
let lastSent:{id:string;seen:number;acceptedAt:number;receipt:string}|undefined
function say(sentence=text.value,source:'composer'|'action'='composer'){
  if(opening.value||!sentence.trim()||exceedsLimit(sentence)||!state.value||reading.value)return
  // An action in the conversation uses that turn's data. An unrelated composer
  // attachment must never be silently submitted or removed by that action.
  clearMatch()
  const id=state.value.id,seen=state.value.entries.length,scope=session
  const order=++submission
  const uploads=source==='composer'?files.value:[]
  if(source==='composer'){
    text.value=''
    files.value=[]
  }
  nextTick(()=>{resize();input.value?.focus()})
  // Serialize submissions while leaving the composer available for an immediate correction.
  requests=requests.then(async()=>{
    if(scope!==session)return
    if(opening.value||id!==state.value?.id||order<=(interrupted.get(id)??0)){
      recoverDraft(id,sentence,uploads,t.unsentDraft)
      return
    }
    const ticket=++generation
    sending.value=id
    try{
      // Several corrections may have been typed against the same visible turn.
      // Advance only through this editor's acknowledgements, never a later state snapshot.
      const prior=lastSent?.id===id&&lastSent.seen<=seen&&seen<=lastSent.acceptedAt?lastSent:undefined
      lastSent=undefined
      const result=await api<LiveState&{receipt?:string;acceptedAt?:number}>('chats/'+id+'/say',{
        text:sentence.trim(),files:uploads,seen:prior?.acceptedAt??seen,after:prior?.receipt,
      })
      if(scope!==session)return
      const {receipt,acceptedAt}=result
      if(receipt&&acceptedAt!==undefined){
        if(!result.warning)lastSent={id,seen,acceptedAt,receipt}
        const previous=inFlight.get(id)
        // Edits accepted at the same position share a single transaction.
        const batch=previous?.turns===acceptedAt?previous.batch:[]
        batch.push({text:sentence,files:uploads})
        inFlight.set(id,{receipt,turns:acceptedAt,batch})
      }
      if(generation===ticket){
        error.value=''
        accept(result,{submitted:true})
      }else settle(result)
      if(result.warning&&(!receipt||result.unsavedReceipt!==receipt)){
        recoverDraft(id,sentence,uploads,result.warning)
      }
    }catch(e){
      if(scope===session)recoverDraft(id,sentence,uploads,chatError(e))
      if(ticket===generation)schedulePoll()
    }finally{sending.value=''}
  })
}
async function stop(){
  const ticket=++generation
  try{
    const s=await api<LiveState>('chats/'+state.value?.id+'/stop',{})
    if(ticket===generation)accept(s)
  }catch(e){failedAction(ticket,e)}
}
function keydown(e:KeyboardEvent){
  if(opening.value)return
  if(e.altKey&&!e.ctrlKey&&!e.shiftKey&&!e.isComposing&&e.key==='ArrowUp'&&pendingCount.value){
    e.preventDefault()
    cycleDraft()
    return
  }
  if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){
    e.preventDefault()
    void say()
  }
}
function upload(source:FileList|DataTransfer|null){
  drag.value=false
  if(!source)return
  const read=prepareAttachments(source)
  if(picker.value)picker.value.value=''
  if(opening.value){opening.value.reads.push(read);return}
  if(!state.value){error.value=t.fileError;return}
  // Focus at the user's drop, never when a background read completes.
  // They may have moved on to typing in the sidebar by then.
  if(!search.value&&!settings.value&&!full.value)input.value?.focus({preventScroll:true})
  queueUpload(state.value.id,read)
}
function queueUpload(id:string,read:BatchReader){
  // Switching chats keeps the queue. Escape or a session reset invalidates
  // its identity so a late result cannot join the next batch for the same chat.
  let queue=readQueues.get(id)
  if(!queue){
    error.value=''
    queue={tail:Promise.resolve()}
    readQueues.set(id,queue)
  }
  const active=()=>readQueues.get(id)===queue
  const pending:Promise<void>=queue.tail.then(async()=>{
    if(!active())return
    const draft=()=>drafts.get(id)??{text:'',files:[],error:''}
    try{
      const data=await read(state.value?.id===id?files.value:draft().files)
      if(!active())return
      if(state.value?.id===id){
        files.value=[...files.value,...data]
      }else{
        const saved=draft()
        drafts.set(id,{...saved,files:[...saved.files,...data]})
      }
    }catch(e){
      if(!active())return
      const message=e instanceof AttachmentError?e.message:t.fileError
      if(state.value?.id===id)error.value=message
      else drafts.set(id,{...draft(),error:message})
    }finally{
      if(active()&&queue.tail===pending)readQueues.delete(id)
    }
  })
  queue.tail=pending
}
async function open(v:number){
  const id=state.value?.id
  if(!id)return
  const ticket=++previewTicket
  try{
    const item=await api<LiveState>('chats/'+id+'/version/'+v)
    if(ticket!==previewTicket||state.value?.id!==id)return
    if(item.id!==id||item.current?.version!==v)throw new Error()
    if('unavailable' in item.current){
      previewWarning.value=item.viewWarning??t.previewIntegrity
      return
    }
    display({...item,current:item.current})
    previewWarning.value=item.warning??''
  }catch(e){
    if(ticket===previewTicket&&state.value?.id===id)previewWarning.value=e instanceof Error&&e.message==='409'?t.previewIntegrity:t.fail
  }
}
function editMessage(value:string){
  if(opening.value)return
  const id=state.value?.id
  if(!id||reading.value)return
  if(files.value.length||text.value&&text.value!==value){
    pendingDrafts.set(id,[{text:text.value,files:files.value,error:error.value},...(pendingDrafts.get(id)??[])])
    files.value=[]
    error.value=''
  }
  edit(value)
}
function edit(value:string){
  text.value=value
  nextTick(()=>{resize();input.value?.focus()})
}
function escape(event:KeyboardEvent){
  if(opening.value||event.isComposing||event.keyCode===229)return
  if(full.value)full.value=false
  else if(settings.value&&search.value){
    settings.value=false
    nextTick(()=>searchBox.value?.focus())
  }
  else if(settings.value||search.value||(!wide.matches&&drawer.value)){
    settings.value=false
    if(!wide.matches)drawer.value=false
    if(search.value)leaveSearch()
    else nextTick(()=>input.value?.focus({preventScroll:true}))
  }
  else if(files.value.length||reading.value){
    if(state.value)readQueues.delete(state.value.id)
    files.value=[]
  }
  else close()
}
// A map or sidebar changes the available width without resizing the window.
let lastWidth=0
const observeComposer=new ResizeObserver(([entry])=>{
  const width=entry.contentRect.width
  if(width<=0||width===lastWidth)return
  lastWidth=width
  requestAnimationFrame(resize)
})
onMounted(async()=>{
  if(input.value)observeComposer.observe(input.value)
  wide.addEventListener('change',adapt)
  window.addEventListener('keydown',shortcuts)
  try{
    workspace.value=(await api<{name:string}>('project')).name
    await list()
    await select(chats.value[0]?.id)
    const status=await api<typeof prefs.value|{invalid:true}>('preferences?recovery=true')
    if('invalid' in status)error.value=t.invalidSettings
    else prefs.value=status
  }
  catch{error.value=t.fail}
})
onBeforeUnmount(()=>{clearMatch();observeComposer.disconnect();wide.removeEventListener('change',adapt);generation++;window.clearTimeout(timer);window.clearInterval(tick);window.removeEventListener('keydown',shortcuts)})
</script>
<template>
<main :class="{split:preview,full,blank,rail:drawer}" @keydown.esc="escape" @dragover.prevent="drag=true" @dragleave="!$event.relatedTarget && (drag=false)" @drop.prevent="upload($event.dataTransfer)">
  <header class="chrome">
    <div class="navigation">
      <button data-control="drawer" class="menu" :aria-label="t.toggle" :title="t.toggle+'  Ctrl+B'" @click="menu"><Icon name="panel"/></button>
      <button data-control="chat_item" :title="t.back" :aria-label="t.back" :disabled="position<=0" @click="navigate(-1)"><Icon name="back"/></button>
      <button data-control="chat_item" :title="t.forward" :aria-label="t.forward" :disabled="position>=history.length-1" @click="navigate(1)"><Icon name="forward"/></button>
    </div>
    <div class="threadTitle" v-if="!blank"><b :title="title">{{title}}</b><small :title="workspace">{{workspace}}</small></div>
    <div class="windowActions" v-if="!full">
      <button data-control="attach" class="fileOpen" :title="t.openData" @click="picker?.click()"><Icon name="folder"/>{{t.load}}</button>
      <button v-if="current" data-control="result_open" :title="t.results" @click="preview?close():display(state!)"><Icon name="panel"/></button>
    </div>
  </header>
  <div class="curtain" v-if="drawer" @click.self="dismissDrawer">
    <aside class="drawer">
      <button data-control="new_chat" @click="select()" :class="{chosen:blank}"><Icon name="new"/>{{t.newChat}}<kbd>Ctrl N</kbd></button>
      <button v-if="!search" data-control="search_chat" @click="find"><Icon name="search"/>{{t.search}}<kbd>Ctrl K</kbd></button>
      <label v-else class="search"><Icon name="search"/><input data-control="search_chat" ref="searchBox" v-model="query" @focus="keepSidebar" @input="searchInput" @compositionend="commitSearch" :placeholder="t.search" :aria-label="t.search"
        role="combobox" aria-autocomplete="list" :aria-controls="expanded?'chat-matches':undefined" :aria-expanded="expanded"
        :aria-activedescendant="highlighted?'match-'+highlighted.id:undefined" @blur="openSearchHit=false" @keydown="searchKeys"/></label>
      <button data-control="suggestion" @click="say(t.suggestions[0],'action')"><Icon name="spark"/>{{t.suggestions[0]}}</button>
      <div class="sectionHeading">{{t.project}}</div>
      <button class="folder" data-control="chat_item" :aria-expanded="expanded" @click="expanded=!expanded">
        <Icon name="folder"/><span :title="workspace">{{workspace}}</span><Icon :name="expanded?'down':'right'"/>
      </button>
      <div class="recent" v-if="expanded" id="chat-matches" :role="search?'listbox':undefined" :aria-label="search?t.search:undefined">
        <button v-for="c in filtered" :key="c.id" data-control="chat_item" :title="c.hit?.snippet||c.detail?.full||(c.id===state?.id?title:c.label)" :id="'match-'+c.id"
          :role="search?'option':undefined" :aria-selected="search?c.id===highlighted?.id:undefined"
          :class="{selected:c.id===(search?highlighted?.id:state?.id)}" @click="select(c.id,undefined,c.hit)">
          <span v-if="c.hit" class="chatMatch"><span>{{c.label}}</span><span class="hitLine"><template v-if="c.parts">{{c.parts[0]}}<mark>{{c.parts[1]}}</mark>{{c.parts[2]}}</template><template v-else>{{c.hit.snippet}}</template></span></span>
          <span v-else-if="c.detail" class="chatMatch"><span>{{c.label}}</span><span class="hitLine titleTail">{{c.detail.tail}}</span></span>
          <span v-else>{{c.id===state?.id?title:c.label}}</span><small>{{ago(c.updated)}}</small>
        </button>
        <small v-if="searchNotice" role="status">{{searchNotice}}</small>
        <small v-else-if="searching" role="status">{{t.searchingMessages}}</small>
        <small v-else-if="!filtered.length">{{query?t.noMatch:t.noChats}}</small>
      </div>
      <div class="settingsFoot" @focusin="keepSidebar" @input="keepSidebar">
        <button data-control="settings" :class="{selected:settings}" @click="preferences"><Icon name="settings"/>{{t.settings}}</button>
        <Preferences v-if="settings" @change="prefs=$event;if(error===t.invalidSettings)error=''" @cleared="discardHistory"/>
      </div>
    </aside>
  </div>
  <section class="chat">
    <div ref="log" class="log" aria-live="polite" v-if="!blank">
      <div class="conversation">
        <article v-for="(entry,i) in entries" :key="state!.id+'-'+i">
          <template v-if="entry.interrupted?.length">
            <div class="me"><div>{{entry.interrupted.join('\n')}}</div></div>
            <section class="response"><small>{{t.interruptedFiles}}</small></section>
          </template>
          <div class="me">
            <button v-if="entry===last" data-control="edit_message" class="icon edit" :aria-label="t.edit" @click="editMessage(entry.user)"><Icon name="edit"/></button>
            <div><small v-if="entry.files?.length">{{entry.files.join(' · ')}}</small><span class="promptText">{{entry.user}}</span></div>
          </div>
          <section class="response">
            <details class="step" v-if="entry.steps?.length && entry.notices">
              <summary data-control="step_toggle">{{entry.inspection?t.inspection:t.check}}</summary>
              <ol><li v-for="line in entry.steps" :key="line">{{line}}</li></ol>
              <p v-for="line in entry.notices" :key="line">{{line}}</p>
              <template v-for="(layer,index) in entry.inspection" :key="index">
                <VectorExtents v-if="layer.name && layer.crs && layer.calculationCrs && layer.bounds?.length===4 && layer.calculationBounds?.length===4"
                  :name="layer.name" :source="layer.crs" :target="layer.calculationCrs"
                  :original="layer.bounds" :projected="layer.calculationBounds"/>
                <section v-if="layer.format==='survey' && layer.examples?.length" class="pairExamples" :aria-label="t.pairExamples">
                  <p v-if="layer.fields"><b>{{t.pairFields}}</b>　{{layer.fields.join(' · ')}}</p>
                  <p>{{t.pairAxes}}</p>
                  <div v-for="row in layer.examples" :key="row.line" class="pairExample">
                    <b>{{row.role==='control'?t.control:t.checkPoint}} {{row.id}}<small>{{t.pairLine(row.line)}}</small></b>
                    <div><span>{{t.pairSource}}</span>{{row.source.east}} · {{row.source.north}} · {{row.source.height}}</div>
                    <div><span>{{t.pairReference}}</span>{{row.reference.east}} · {{row.reference.north}} · {{row.reference.height}}</div>
                  </div>
                </section>
              </template>
            </details>
            <small v-if="entry.archiveNote">{{entry.archiveNote}}</small>
            <p class="answer"><QuantityText :text="entry.answer"/></p>
            <button v-if="entry.bufferBundle" class="exportChecks" data-control="result_export" @click="saveChecks(entry.bufferBundle.version,entry.bufferBundle.sha256,'buffer')"><Icon name="download"/>{{t.bufferZip}}</button>
            <button v-if="entry.ndviBundle" class="exportChecks" data-control="result_export" @click="saveChecks(entry.ndviBundle.version,entry.ndviBundle.sha256,'ndvi')"><Icon name="download"/>{{t.ndviZip}}</button>
            <button v-if="entry.surveyBundle" class="exportChecks" data-control="result_export" @click="saveChecks(entry.surveyBundle.version,entry.surveyBundle.sha256)"><Icon name="download"/>{{t.surveyZip}}</button>
            <Bands v-if="entry.bands" :report="entry.bands"/>
            <Branches v-if="entry.branches?.length" :nodes="entry.branches" :settings="entry.branchParams" @open="open"/>
            <Lineage v-if="entry.lineage" :rows="entry.lineage" @open="open" @resize="bottom"/>
            <ul v-if="entry.problems?.length" class="problems">
              <li v-for="problem in entry.problems" :key="problem">{{problem}}</li>
            </ul>
            <div v-if="entry.options && entry===last && !busy" class="options">
              <button v-for="(option,i) in entry.options" data-control="option" :key="option" @click="say(entry.optionLabels?.[i]??option,'action')">{{entry.optionLabels?.[i]??option}}</button>
            </div>
            <template v-if="entry.version">
              <div class="result" v-if="current && entry.version===current.version && entries.findLastIndex(e=>e.version===entry.version)===i">
                <div class="card">
                  <Thumbnail :data="current"/>
                  <div>
                    <strong>{{current.query.title}}</strong>
                    <small>{{t.version(current.version)}} · {{current.analysis==='survey'?t.controlCount(current.stats.controls,current.stats.checks):current.analysis==='change'?current.zonal?t.zoneCount(current.zonal.changed,current.zonal.inside?.valid,current.count):t.changed(current.count):current.analysis==='ndvi'?t.ndviCount(current.count):current.analysis==='projection'?t.pointSummary(current.count):current.analysis==='buffer'?t.bufferSummary(current.count,current.rows.length):t.summary(current.count)}} · {{t.explore}}</small>
                    <div class="actions">
                      <button data-control="result_open" @click="display(state!)">{{t.open}}</button>
                      <button data-control="result_export" @click="saveResult(current)">{{current.analysis==='change'?t.changeZip:current.analysis==='ndvi'?t.exportTiff:t.export}}</button>
                      <button v-if="current.analysis==='buffer'&&current.gpkgId" data-control="result_export" @click="saveResult(current,true)">{{current.coverageCount!=null?t.exportCoverage:t.exportUncovered}}</button>
                      <button v-if="current.parent" data-control="undo" @click="say(t.undo,'action')">{{t.undo}}</button>
                    </div>
                  </div>
                </div>
                <p class="csvNotice" v-if="needsCsvNotice(current)">{{t.csvNotice}}</p>
                <SurveyResults v-if="current.analysis==='survey'" :data="current" :target="locatedPoint" @resize="bottom" @residuals="toggleLookup($event,!!locatedPoint)"/>
                <details v-else-if="current.analysis==='ndvi'||current.analysis==='change'" class="table" @toggle="toggleStatistics">
                  <summary data-control="step_toggle">{{current.analysis==='change' && current.zonal?t.zonalTitle:t.ndviStats}} · {{current.width}} × {{current.height}}</summary>
                  <div class="scroll">
                    <table v-if="current.analysis==='change' && current.zonal" v-reading-edges="!!zoneCategory" class="zonal">
                      <caption v-if="current.zonal.inside&&current.zonal.outside">{{t.zoneBalance(current.width*current.height,current.zonal.inside.pixels,current.zonal.outside.pixels)}} · {{t.gridCovered}} {{t.gridRate(current.zonal.inside.gridPercent,current.zonal.inside.extent)}}</caption>
                      <thead><tr><th>{{t.id}}</th><th>{{t.zonalClass}}</th>
                        <template v-if="current.zonal.inside"><th>{{t.gridCovered}}</th><th>{{t.validRatio}}</th><th>{{t.changeRatio}}</th></template>
                        <th>{{t.validPixels}}</th><th>{{t.changePixels}}</th>
                        <th v-if="zoneCategory">{{t.pixelClass[zoneCategory]}}</th>
                        <th>{{t.changeFields.area}}</th></tr></thead>
                      <tbody @mouseleave="tableParcelId=undefined"><tr v-for="row in current.zonal.rows" :key="row.id"
                        :aria-current="row.id===locatedZone?.id?true:undefined"
                        :class="{focused:row.id===tableParcelId}" @mouseenter="tableParcelId=row.id">
                        <td><span>{{row.id}}</span></td><td>{{t.statuses[row.status]}}</td>
                        <template v-if="current.zonal.inside">
                          <td>{{t.gridRate(row.gridPercent,row.extent)}}</td>
                          <td :aria-current="row.id===locatedZone?.id&&locatedZone.metric==='valid_percent'?true:undefined">{{t.pixelRate(row.validPercent,row.valid,row.pixels)}}</td>
                          <td :aria-current="row.id===locatedZone?.id&&locatedZone.metric==='change_percent'?true:undefined">{{t.pixelRate(row.changedPercent,row.changed,row.valid)}}</td>
                        </template>
                        <td :aria-current="row.id===locatedZone?.id&&locatedZone.metric==='valid_count'?true:undefined">{{row.pixels?row.valid:'—'}}</td>
                        <td :aria-current="row.id===locatedZone?.id&&locatedZone.metric==='change_count'?true:undefined">{{row.valid?row.changed:'—'}}</td>
                        <td v-if="zoneCategory" :aria-current="row.id===locatedZone?.id?true:undefined">{{classCount(row,zoneCategory)??'—'}}</td>
                        <td>{{row.valid&&row.area!=null?Number(row.area.toPrecision(9)):'—'}}</td>
                      </tr></tbody>
                    </table>
                    <table v-if="current.analysis==='ndvi'" class="ndviRoles">
                      <thead><tr>
                        <th>{{t.role}}</th><th>{{t.appliedLayer}}</th><th>{{t.selectionBasis}}</th>
                        <th v-if="current.labelledBands">{{t.labelledLayer}}</th>
                      </tr></thead>
                      <tbody><tr v-for="band in vegetationRoles" :key="band">
                        <td>{{band==='red_band'?t.red:t.nir}}</td>
                        <td>{{t.bandLayer(current.query[band])}}</td>
                        <td>{{current.bandSources?.[band]?t.bandEvidence[current.bandSources[band]]:t.originSource.unknown}}</td>
                        <td v-if="current.labelledBands">{{t.bandLayer(current.labelledBands[band])}}</td>
                      </tr></tbody>
                    </table>
                    <table><tbody>
                      <tr v-for="field in rasterMetrics" :key="field"><td>{{current.analysis==='change' && current.zonal?t.fullRaster(rasterLabels[field]):rasterLabels[field]}}</td><td>{{Number(current.stats[field].toPrecision(9))}}</td></tr>
                      <template v-if="current.analysis==='change' && current.rates">
                        <tr class="changeRate"><td>{{t.effectiveChange}}</td><td>{{t.wholeRate(current.stats.changed,current.stats.valid,current.rates.changedPercent)}}</td></tr>
                        <tr class="coverageRate"><td>{{t.effectiveCoverage}}</td><td>{{t.wholeRate(current.stats.valid,current.width*current.height,current.rates.validPercent)}}</td></tr>
                      </template>
                    </tbody></table>
                    <table v-if="current.validity" class="validity">
                      <caption>{{t.gridTotal(current.validity.total,current.validity.nodata)}}<div v-if="current.readback" class="readback">{{t.checkedGrids(current.readback.grids,current.readback.pixels)}}</div></caption>
                      <thead><tr><th>{{t.gridClass}}</th><th>{{t.gridPixels}}</th><th>{{t.gridArea}}</th><th>{{t.gridShare}}</th></tr></thead>
                      <tbody><tr v-for="row in current.validity.rows" :key="row.class">
                        <td>{{rasterLabels[row.class]}}</td><td>{{row.pixels}}</td><td>{{t.gridAreaValue(row.pixels,row.area_m2)}}</td><td>{{t.gridShareText(row.pixels,current.validity.total,row.grid_percent,current.analysis==='ndvi')}}</td>
                      </tr></tbody>
                    </table>
                  </div>
                </details>
                <details v-else-if="current.analysis==='projection'" class="table" @toggle="toggleLookup($event,!!locatedPoint)">
                  <summary data-control="step_toggle">{{t.pointTitle}} · {{current.rows.length}}</summary>
                  <WindowTable :rows="current.rows" :target="projectionTarget">
                    <template #heading><th>{{t.pointId}}</th><th>{{current.unit==='degree'?t.longitude:t.pointEast}}</th><th>{{current.unit==='degree'?t.latitude:t.pointNorth}}</th></template>
                    <template #default="{row}"><td>{{row.id}}</td><td data-field="east" :aria-current="currentAxis(row.id,'east')">{{coordinateValue(row.east,row.id,current.unit)}}</td><td data-field="north" :aria-current="currentAxis(row.id,'north')">{{coordinateValue(row.north,row.id,current.unit)}}</td></template>
                  </WindowTable>
                </details>
                <details v-else class="table" @toggle="toggleLookup($event,!!locatedParcel)">
                  <summary data-control="step_toggle">{{t.title}} · {{current.rows.length}}<template v-if="current.analysis==='buffer'"> · {{current.rowOrder==='source'?t.parcelOrder:t.distanceOrder}}</template><template v-if="areaDisplay.unit!==t.m2"> · {{areaDisplay.unit}}</template></summary>
                  <dl v-if="current.analysis==='buffer'&&current.zoneArea!=null&&current.covered!=null&&current.remaining!=null&&current.outside!=null" class="balance" :aria-label="t.balanceTitle">
                    <div v-for="key in t.balanceKeys" :key="key">
                      <dt>{{t.balance[key]}}</dt>
                      <dd>{{balanceValue(current,key)}} {{areaDisplay.unit}}</dd>
                      <dd v-if="areaDisplay.factor!==1" class="raw">{{balanceValue(current,key,true)}} {{t.m2}}</dd>
                    </div>
                  </dl>
                  <p v-if="areaDisplay.unit!==t.m2">{{t.rawExport}}</p>
                  <WindowTable class="parcelTable" :rows="current.rows" :target="locatedParcel">
                    <template #heading>
                      <th>{{t.id}}</th>
                      <th v-for="[label,unit] in parcelHeaders" :key="label"><span>{{label}}</span><span>{{unit}}</span></th>
                    </template>
                    <template #default="{row}"><td>{{row.id}}</td><td data-field="distance">{{distanceValue(row.distance,current.query.radius,row.id)}}</td><td data-field="area">{{parcelArea(row,'area')}}</td><template v-if="current.analysis==='buffer'"><td data-field="covered">{{parcelArea(row,'covered')}}</td><td data-field="remaining">{{parcelArea(row,'remaining')}}</td></template></template>
                    <template #empty><p>{{t.none}}</p></template>
                  </WindowTable>
                </details>
              </div>
              <button v-else class="past" data-control="result_open" @click="open(entry.version)">{{t.version(entry.version)}} · {{t.previous}} <Icon name="right"/></button>
            </template>
          </section>
        </article>
        <template v-if="busy">
          <div class="me"><div>{{busy.words.join('\n')}}</div></div>
          <details class="step processing">
            <summary data-control="step_toggle"><i></i>{{header?t.steps+header+'…':t.status}} <span v-if="busy.steps.length">{{busy.steps.length}} / {{busy.total}}</span></summary>
            <ol><li v-for="line in busy.steps" :key="line">{{line}}</li></ol>
          </details>
        </template>
      </div>
    </div>
    <div class="dock">
      <h1 v-if="blank">{{t.hello}}</h1>
      <div v-if="tooLong || error || previewWarning || state?.warning || state?.viewWarning || reconnecting || pendingCount" class="error" role="alert">
        <span v-if="tooLong" id="draftLimit">{{t.draftLimit(messageLimit)}}</span>
        {{error || previewWarning || state?.warning || state?.viewWarning || (reconnecting?t.reconnecting:'')}}
        <span v-if="pendingCount">{{t.otherDrafts(pendingCount)}}</span>
      </div>
      <small v-if="preview&&current&&preview.version!==current.version" class="viewing" role="status">{{t.viewing(preview.version,current.version)}}</small>
      <div class="composer">
        <div class="attachments" v-if="files.length || reading">
          <button v-for="(file,i) in files" :key="i" data-control="attach" :disabled="!!opening" :title="file.name" :aria-label="t.clear+file.name" @click="files=files.filter((_,j)=>j!==i)"><Icon name="file"/><span>{{file.name}}</span><Icon name="close"/></button>
          <small v-if="reading">{{t.loading}}</small>
        </div>
        <div v-if="files.length" class="overview" role="status" aria-live="polite">
          <template v-if="overview?.layers.length">
            <p v-for="(item,i) in overview.layers" :key="i" :class="{issue:item.issues.length}">
              <strong v-if="overview.layers.length>1">{{item.name}} · </strong>{{item.summary}}
            </p>
          </template>
          <p v-else :class="{issue:overview?.issues.length}">{{overview?.summary??t.readOverview}}</p>
        </div>
        <textarea :readonly="!!opening" :aria-busy="!!opening" data-control="input" ref="input" :aria-label="t.input" rows="1" :aria-invalid="tooLong||undefined" :aria-describedby="tooLong?'draftLimit':undefined" :placeholder="hint" v-model="text" @keydown="keydown" @input="resize"></textarea>
        <div class="line">
          <input hidden ref="picker" data-control="attach" type="file" multiple accept=".geojson,.json,.gpkg,.zip,.csv,.tif,.tiff,.shp,.dbf,.shx,.prj,.cpg" @change="upload(picker?.files??null)"/>
          <button class="icon plus" data-control="attach" :title="t.attach" :aria-label="t.attach" @click="picker?.click()"><Icon name="add"/></button>
          <button class="model" data-control="settings" :aria-label="t.model" @click="preferences">{{prefs.provider==='glm'?t.cloud:t.localModel}}<Icon name="down"/></button>
          <button class="icon send" data-control="send_stop" :aria-label="busy?t.stop:t.send" :disabled="!!opening||(!busy&&(!text.trim()||tooLong||reading))" @click="busy?stop():say()"><Icon :name="busy?'stop':'up'"/></button>
        </div>
      </div>
      <div class="context">
        <span><Icon name="screen"/>{{t.local}}</span>
        <span><Icon name="shield"/>{{prefs.provider==='glm' && prefs.policy==='D0'?t.onlySchema:t.lockedMode}}</span>
        <span class="location" :title="workspace"><Icon name="folder"/><bdi>{{workspace}}</bdi></span>
      </div>
      <div class="suggestions" v-if="blank">
        <button v-for="line in choices.slice(drawer&&!files.length?1:0,drawer&&!files.length?3:2)" :key="line" data-control="suggestion" v-show="!text" @click="say(line)">{{line}}</button>
      </div>
    </div>
  </section>
  <MapPane v-if="preview" :key="preview.dataset" v-model:parcel-id="parcelId" :data="preview" :before="prior" :target="locatedPoint" :parcel-target="locatedParcel" :revision="freshRevision" :full="full" @close="close" @expand="full=!full"/>
  <div v-if="drag" class="drop">{{t.drop}}</div>
</main>
</template>

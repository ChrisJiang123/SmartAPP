import type {Geometry} from 'geojson'
export type Row = {id:string; area:number; distance:number; covered?:number; remaining?:number}
type Base = {
  count:number; crs:number; version:number; parent:number; demo:boolean;siteExample?:boolean; parcelExample?:boolean; sampleScenes?:Record<string,string>; notices:string[]; dataset:string
}
export type LocalGrid={gaussian_height?:number; gaussian_latitude?:number; scale_factor?:number; central?:number; false_east?:number; false_north?:number}
export type PointMap=Omit<Base,'crs'> & {
  crs:number|null; customWkt?:string
  analysis:'projection'
  query:LocalGrid & {title:string; meridian?:number; prefix?:boolean; target?:number}
  unit?:'m'|'degree'
  sourceCrs:number; roundtripMm:number
  rows:{id:string;east:number;north:number}[]
}
type BandRole='red_band'|'nir_band'
export type NdviMap=Base & {
  previewGrid?:{width:number;height:number;method:'nearest'}
  previewWarning?:'empty'|'stable'
  labelledBands?:Record<BandRole,number>
  bandSources?:Record<BandRole,'labels'|'wavelength'|'user'>
  readback?:{grids:number;pixels:number;tiles:number}
  validity?:{total:number;nodata:number;rows:{class:string;pixels:number;area_m2:number;grid_percent:number}[]}
  analysis:'ndvi'; preview:string; extent:number[]; rasterId:string; width:number; height:number
  query:{title:string; red_band:number; nir_band:number}
  stats:Record<string,number>
}
export type ChangeMap=Omit<NdviMap,'analysis'|'query'> & {
  rates?:{changedPercent:number;validPercent:number}
  analysis:'change'; query:{title:string;band:number;threshold:number;source?:number|null}
  zonal?:{parcels?:{id:string; geometry:Geometry}[]; inside?:{pixels:number;valid?:number;gridPercent:number;extent:string};outside?:{pixels:number};rows:{id:string;status:string;pixels:number;changed:number;valid:number;increase?:number;decrease?:number;stable?:number;beforeInvalid?:number;afterInvalid?:number;bothInvalid?:number;area:number|null;extent?:string;gridPercent?:number;validPercent?:number|null;changedPercent?:number|null}[]; shared:number;changed:number}
}
type SpatialModel='position_vector'|'coordinate_frame'|'translation_scale'
export type SurveyMap=Base & {
  analysis:'survey'; hull:number[][]; query:{title:string;epsg:number;datum:string;variant?:SpatialModel;target_epsg?:number}
  stats:Record<string,number | null>&{controls:number;checks:number}; fit:Record<string,number|number[]>
  rows:{id:string;role:'control'|'check';east:number;north:number;deltaE:number;deltaN:number;deltaH:number;spatial?:number;spacePosition?:'control'|'inside'|'boundary'|'outside'|'flat';horizontal:number;outsideM:number;position:'control'|'inside'|'boundary'|'outside'}[]
}
export type MapData = PointMap | NdviMap | ChangeMap | SurveyMap | Base & {
  query:{title:string; radius:number; site_label?:string; area_unit?:string; side:'all'|'east'|'west'}
  analysis?:'near'|'buffer'
  referenceFile?:{position:number; name:string}
  rowOrder?:'source'
  area:number; mu:number; covered?:number; remaining?:number; zoneArea?:number; outside?:number; displayUnit?:string; displayFactor?:number; rows: Row[]; gpkgId?:string; uncoveredCount?:number; coverageCount?:number
  parcels: {id:string; hit:boolean; geometry:Geometry; coverage?:Geometry}[]
  water:Geometry[]; zone:Geometry
}
export type ParameterOrigin={
  delegation?:{quote:string;turn:number}
  value:string|number|boolean;source:'user'|'inferred'|'default'|'unknown';quote?:string;turn?:number;reason?:string
}
type TextDigest = {name:string;utf8Bytes:number;utf8Sha256:string}
export type HistoryNode = {
  origins?:Record<string,ParameterOrigin>
  version:number; parent:number; dataset:string; command:string; crs:number|null; customWkt?:string; sourceCrs:number|null; demo:boolean; siteExample?:boolean; parcelExample?:boolean; sampleScenes?:Record<string,string>
  params:LocalGrid & {title:string; variant?:SpatialModel;target_epsg?:number;band?:number; threshold?:number; area_unit?:string; site_label?:string; red_band?:number; nir_band?:number; radius?:number; side?:'all'|'east'|'west'; width?:number; meridian?:number; prefix?:boolean}
  sources:{name:string; pairReading?:TextDigest & {encoding:string}; pointDigest?:TextDigest & {normalizedBytes:number;normalizedSha256:string}; shapeReading?:{encoding:string;origin:'cpg'|'detected'|'user';count:number;epsg:number;parts:string[]}; reading?:{key:string;east:string;north:string;crsColumn:string|null;epsg:number;count:number;ignored:number;encoding:string}; bytes:number; sha256:string; archive?:{name:string;member:string;sha256:string}; codec?:string; site_key?:string;site_east?:string;site_north?:string; gpkg_layer?:string;gpkg_id?:string; source_epsg?:number; xy_order?:string}[]
}
type BandCalibration = {band:number; scale:number; offset:number; unit:string|null; defaulted:boolean}
export type BandReport = {
  calibration?:{red:BandCalibration;nir:BandCalibration}
  name:string; width:number; height:number; sha256:string; origin:string|null; namedPair:boolean; canChoose:boolean
  selected: {red_band?:number;nir_band?:number}
  layers:{index:number; preview?:{width:number;height:number;pixels:string}; names:string[]; centerUm:string|null; stats:null|{
    valid:number; min:number|null; max:number|null; mean:number|null
  }}[]
}
export type BranchParams=Omit<HistoryNode['params'],'title'> & {crs:number|null;export_uncovered?:boolean;export_coverage?:boolean}
export type Branch={version:number;parent:number;title:string;command:string|null;status:'ancestor'|'current'|'redo'|'detached'}
type PairCoordinate = {east:number; north:number; height:number}
type PairExample = {id:string; line:number; role:'control'|'check'; source:PairCoordinate; reference:PairCoordinate}
export type ResidualField='deltaE'|'deltaN'|'deltaH'|'horizontal'|'spatial'
type Peak={metric:'height'|'horizontal'|'spatial';count:number;ids:string[];value?:number;magnitude:number}
export type PointLocation={id:string;east:number;north:number}
type PositionEN={east:number;north:number}
type DistanceSegment={parcel:PositionEN;reference:PositionEN;ties:number}
export type DistanceMark=DistanceSegment & {metres:number;referenceOutline?:Geometry}
export type ParcelLocation={id:string;version:number;crs:number}&(
  {analysis:'near'|'buffer';hit:boolean;row?:Row;measurement?:string;segment?:DistanceSegment;referenceFeature?:number}|
  {analysis:'change';mapped:boolean;zone:{status:string;pixels:number;valid:number;changed:number;area:number|null}
   zoneCount?:{field:'change_count'|'valid_count'|'increase_count'|'decrease_count'|'stable_count'|'assigned_count'|'invalid_count'|'before_only_invalid_count'|'after_only_invalid_count'|'both_invalid_count';count:number|null}
   zoneMetric?:{field:'change_percent'|'valid_percent';numerator:number;denominator:number;percent:number|null}}
)
export type Entry = {user:string;parcelLookup?:ParcelLocation;pointLookup?:{version:number;point?:PointLocation;peak?:Peak;residual?:{field:ResidualField;role:'control'|'check';value:number};coordinate?:{axis:'east'|'north'|'longitude'|'latitude';value:number}}; retainedVersion?:number; interrupted?:string[]; surveyBundle?:{version:number;sha256:string}; ndviBundle?:{version:number;sha256:string}; bufferBundle?:{version:number;sha256:string}; branches?:Branch[]; branchParams?:BranchParams[]; archiveNote?:string; bands?:BandReport; lineage?:HistoryNode[]; files?:string[]; answer:string; options?:string[]; optionLabels?:string[]; choiceKind?:string; problems?:string[];
  bufferRequest?:{source?:number;epsg?:number;radius?:number}
  checkedVector?:{action:'check'|'parcel_check';query:{source:number;epsg?:number}}
  pairPending?:{needPairValues?:boolean;band?:number}; zonalPending?:object; parcelInspection?:{grid_only?:boolean;band?:number}; checkedBand?:number
  steps?:string[]; inspection?:{name?:string;crs?:number;bounds?:number[];calculationCrs?:number;calculationBounds?:number[];format?:string;fields?:string[];examples?:PairExample[]}[]; notices?:string[]; version?:number}
export type Chat = {id:string; label:string; head:number; updated:number}
export type State = {id:string; warning?:string; unsavedReceipt?:string; viewWarning?:string; current:MapData|null; before:MapData|null; entries:Entry[];
  pending:string|null; busy:{words:string[]; steps:string[]; total:number}|null}
export type Upload = {name:string; content:string}
export function api<T>(path:string,data?:unknown,signal?:AbortSignal):Promise<T>{
  return request<T>(path,data===undefined?{}:{
    signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
}
export type ProgressRead='turn'|'progress'
export async function readProgress<T>(id:string,stage?:ProgressRead){
  const options=stage?{headers:{'X-SmartApp-Wait':stage}}:{}
  const response=await checked('chats/'+id,options)
  const state:T=await response.json()
  return {state,followUp:stage==='turn'&&response.headers.get('X-SmartApp-Wait')==='progress'}
}
async function checked(path:string,options:RequestInit){
  const response=await fetch('/api/'+path,options)
  if(!response.ok)throw new Error(String(response.status))
  return response
}
async function request<T>(path:string,options:RequestInit):Promise<T>{
  return (await checked(path,options)).json()
}

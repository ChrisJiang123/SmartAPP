import {t} from './zh'
import {fitLabels,hasSpacePosition} from './surveyFields'
import type {MapData} from './types'
const escaped=(value:string)=>/^\s*[=+\-@']/.test(value)
export function needsCsvNotice(data:MapData){
  if(data.analysis==='ndvi'||data.analysis==='change')return false
  return data.rows.some(row=>escaped(row.id))||('parcels' in data&&escaped(data.query.title))
}
function cell(value:string|number){
  if(typeof value==='number')return '"'+String(value)+'"'
  const safe=escaped(value)?"'"+value:value
  return '"'+safe.replaceAll('"','""')+'"'
}
function save(file:Blob,name:string){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(file)
  link.download=name
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}
export async function downloadChecks(key:string,version:number,sha256:string,kind:'ndvi'|'survey'|'buffer'){
  const response=await fetch('/api/chats/'+key+'/version/'+version+'/'+kind+'?sha256='+encodeURIComponent(sha256))
  if(!response.ok)throw new Error(String(response.status))
  save(await response.blob(),'SmartApp-'+(kind==='ndvi'?'NDVI':kind)+'-v'+version+'.zip')
}
export async function download(data:MapData,key:string,uncovered=false){
  if(uncovered&&data.analysis==='buffer'&&data.gpkgId){
    const layer=data.coverageCount!=null?'coverage':'uncovered'
    const response=await fetch('/api/chats/'+key+'/version/'+data.version+'/'+layer)
    if(!response.ok)throw new Error(String(response.status))
    save(await response.blob(),layer+'.gpkg')
    return
  }
  if(data.analysis==='ndvi'||data.analysis==='change'){
    const archive=data.analysis==='change'
    const response=await fetch('/api/chats/'+key+'/version/'+data.version+'/raster'+(archive?'?archive=true':''))
    if(!response.ok)throw new Error(String(response.status))
    save(await response.blob(),archive?'SmartApp-change-v'+data.version+'.zip':'SmartApp-NDVI-v'+data.version+'.tif')
    return
  }
  const note=data.demo?t.exampleLabel(data.siteExample,data.parcelExample):t.note
  if(data.analysis==='survey'){
    const labels=fitLabels(data),fields=Object.keys(labels)
    const model=data.query.variant,position=hasSpacePosition(data)
    const header=[t.pointId,t.role,t.pointEast,t.pointNorth,t.deltaE,t.deltaN,t.deltaH,t.horizontal,model?t.planeLabel:t.locationLabel,model?t.planeDistance:t.outsideM,t.pointSource,t.heightDatum,...(model?[t.pointTarget,t.spatialMethod,t.spatial]:[]),...(position?[t.spaceLabel]:[]),...fields.map(k=>labels[k]),t.explore]
    const rows=data.rows.map(r=>[cell(r.id),cell(r.role==='control'?t.control:t.checkPoint),r.east,r.north,r.deltaE,r.deltaN,r.deltaH,r.horizontal,cell(t.locations[r.position]),r.outsideM,cell('EPSG:'+data.crs),cell(data.query.datum),...(model?[cell('EPSG:'+data.query.target_epsg),cell(t.spatialModels[model]),r.spatial]:[]),...(position?[cell(t.locations[r.spacePosition!])]:[]),...fields.map(k=>data.fit[k]),cell(note)].join(','))
    save(new Blob(['\ufeff',[header.map(cell).join(','),...rows].join('\r\n')],{type:'text/csv;charset=utf-8'}),(model?t.spatialCsv:t.residualCsv)+'-v'+data.version+'.csv')
    return
  }
  const split=data.analysis==='buffer'
  const table=data.analysis==='projection'?
    [[t.pointId,data.unit==='degree'?t.longitude:t.pointEast,data.unit==='degree'?t.latitude:t.pointNorth,t.pointSource,t.pointTarget,t.roundtrip,t.explore,...(data.customWkt?[t.wkt]:[])],
     ...data.rows.map(r=>[r.id,r.east,r.north,'EPSG:'+data.sourceCrs,data.crs===null?t.localLabel(data.query):'EPSG:'+data.crs,String(data.roundtripMm),note,...(data.customWkt?[data.customWkt]:[])])]:
    [[t.id,t.distance,t.area,...(split?[t.covered,t.remaining]:[]),t.explore,t.originKeys.title,t.zone,t.originKeys.calculationCrs,t.parcelVersion,t.originKeys.side,t.selectionBasis],
    ...data.rows.map(r=>[r.id,String(r.distance),String(r.area),...(split?[String(r.covered),String(r.remaining)]:[]),
      note,data.query.title,data.query.radius+' '+t.m,'EPSG:'+data.crs,
      t.version(data.version),t[data.query.side],split?t.bufferScope:t.scope])]
  const csv=table.map(row=>row.map(cell).join(',')).join('\r\n')
  save(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}),(data.analysis==='projection'?t.pointCsv:t.csv)+'-v'+data.version+'.csv')
}

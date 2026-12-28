import {t} from './zh'
import type {MapData} from './types'
function cell(value:string){
  const safe=/^[\s]*[=+\-@]/.test(value)?"'"+value:value
  return '"'+safe.replaceAll('"','""')+'"'
}
export function download(data:MapData){
  const split=data.analysis==='buffer'
  const table=data.analysis==='projection'?
    [[t.pointId,data.unit==='degree'?t.longitude:t.pointEast,data.unit==='degree'?t.latitude:t.pointNorth,t.pointSource,t.pointTarget,t.roundtrip,t.explore],
     ...data.rows.map(r=>[r.id,String(r.east),String(r.north),'EPSG:'+data.sourceCrs,'EPSG:'+data.crs,String(data.roundtripMm),t.note])]:
    [[t.id,t.distance,t.area,...(split?[t.covered,t.remaining]:[]),t.explore,t.version(data.version),t.zone,split?t.bufferScope:t.scope],
    ...data.rows.map(r=>[r.id,String(r.distance),String(r.area),...(split?[String(r.covered),String(r.remaining)]:[]),
      data.demo?t.demo:t.note,data.query.title,data.query.radius+' '+t.m,'EPSG:'+data.crs])]
  const csv=table.map(row=>row.map(cell).join(',')).join('\r\n')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}))
  link.download=(data.analysis==='projection'?t.pointCsv:t.csv)+'-v'+data.version+'.csv'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),30000)
}

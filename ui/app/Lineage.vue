<script setup lang="ts">
import type {HistoryNode} from './types'
import {t} from './zh'
import Icon from './Icon.vue'
defineProps<{rows:HistoryNode[]}>()
defineEmits<{open:[version:number]; resize:[]}>()

function displayOrigin(key:string, value:string|number|boolean){
  if(key==='radius')return value+' '+t.m
  if(key==='unit'&&value==='m')return t.m
  if(key==='side'&&(value==='east'||value==='west'||value==='all'))return t[value]
  if(key==='sites_format'&&value==='csv')return 'CSV'
  if(key==='false_east'||key==='false_north')return value+' '+t.m
  if(key==='width'||key==='meridian'||key==='central')return value+'°'
  if(typeof value==='boolean')return value?t.yes:t.no
  if(key==='variant'&&Object.hasOwn(t.spatialModels,value))return t.spatialModels[value as keyof typeof t.spatialModels]
  return ['source','sourceCrs','target','epsg','target_epsg','calculationCrs'].includes(key)?'EPSG:'+value:value
}
function parameters(node:HistoryNode) {
  const q=node.params
  if(node.command==='map.rename')return q.title
  const bits=[]
  if(q.variant)bits.push(t.spatialModels[q.variant])
  if(q.red_band&&q.nir_band)bits.push(t.red+' '+q.red_band,t.nir+' '+q.nir_band)
  if(q.band && q.threshold)bits.push(t.threshold(q.band,q.threshold))
  if(q.site_label)bits.push(q.site_label)
  if(q.area_unit)bits.push(q.area_unit)
  if(q.radius!=null)bits.push(q.radius+' '+t.m)
  if(q.side)bits.push(t[q.side])
  if(q.width)bits.push(t.originKeys.width+' '+q.width+'°')
  if(q.meridian)bits.push(t.cm+' '+q.meridian+'°',q.prefix?t.prefix:t.noPrefix)
  bits.push((node.sourceCrs?'EPSG:'+node.sourceCrs+' → ':'')+(node.crs===null?t.localLabel(q):'EPSG:'+node.crs)+(q.target_epsg?' → EPSG:'+q.target_epsg:''))
  return bits.join(' · ')
}
</script>
<template>
  <ol class="lineage" :aria-label="t.history">
    <li v-for="(row,i) in rows" :key="row.version">
      <button data-control="result_open" :title="t.previous" @click="$emit('open',row.version)">
        <span>{{t.version(row.version)}}</span>{{t.operations[row.command]||t.earlier}}<Icon name="right"/>
      </button>
      <div>{{parameters(row)}}</div>
      <details class="origins" v-if="row.origins" @toggle="$emit('resize')">
        <summary data-control="step_toggle">{{t.originTitle}}</summary>
        <div v-for="(item,key) in row.origins" :key="key" class="file">
          <strong>{{row.params.radius!=null&&key==='epsg'?t.originKeys.calculationCrs:row.params.radius!=null&&key==='source'?t.originalCrs:t.originKeys[key]||key}} · {{displayOrigin(String(key),item.value)}}</strong>
          <span> · {{t.originSource[item.source]}}</span>
          <p v-if="item.turn">{{t.turnNumber(item.turn)}}　“{{item.quote}}”</p>
          <p v-else>{{item.reason}}</p>
          <p v-if="item.delegation">{{t.delegatedBy}} · {{t.turnNumber(item.delegation.turn)}}　“{{item.delegation.quote}}”</p>
        </div>
      </details>
      <details v-if="rows[i-1]?.dataset!==row.dataset" @toggle="$emit('resize')">
        <summary data-control="step_toggle">{{row.demo?t.exampleLabel(row.siteExample,row.parcelExample,row.sampleScenes):t.sources}} · {{row.sources.length}}</summary>
        <div v-for="file in row.sources" :key="file.name" class="file">
          <strong>{{file.name}}</strong> · {{file.bytes.toLocaleString()}} {{t.bytes}}
          <template v-if="file.shapeReading">
            <div>{{file.shapeReading.encoding.toUpperCase()}} · {{t.shapeCodec[file.shapeReading.origin]}} · EPSG:{{file.shapeReading.epsg}}</div>
            <div>{{t.shapeRead(file.shapeReading.count,file.shapeReading.parts.length)}}</div>
          </template>
          <span v-if="file.pairReading"> · {{file.pairReading.encoding.toUpperCase()}}</span>
          <span v-else-if="file.codec&&!file.reading&&!file.shapeReading"> · {{file.codec.toUpperCase()}}</span>
          <span v-if="file.xy_order"> · {{file.xy_order==='NE'?t.axisNE:t.axisEN}}</span>
          <template v-if="file.reading">
            <div>{{file.reading.encoding.toUpperCase()}} · EPSG:{{file.reading.epsg}}<span v-if="file.reading.crsColumn"> · {{t.csvCrsColumn}} {{file.reading.crsColumn}}</span></div>
            <div>{{t.siteColumns(file.reading.key,file.reading.east,file.reading.north)}}</div>
            <div>{{t.pointRead(file.reading.count,file.reading.ignored)}}</div>
          </template>
          <span v-else-if="file.site_key"> · {{t.siteColumns(file.site_key,file.site_east,file.site_north)}}</span>
          <span v-if="file.gpkg_layer"> · {{t.layerName}} {{file.gpkg_layer}}</span>
          <span v-if="file.gpkg_id"> · {{t.idField}} {{file.gpkg_id}}</span>
          <span v-if="file.source_epsg&&!file.reading"> · EPSG:{{file.source_epsg}}</span>
          <div>{{file.pointDigest||file.pairReading?t.originalBytes+' · ':''}}SHA-256</div><code>{{file.sha256}}</code>
          <template v-if="file.pointDigest||file.pairReading">
            <div>{{t.utf8Text}} · {{(file.pointDigest??file.pairReading)?.utf8Bytes.toLocaleString()}} {{t.bytes}} · SHA-256</div>
            <code>{{(file.pointDigest??file.pairReading)?.utf8Sha256}}</code>
          </template>
          <template v-if="file.pointDigest">
            <div>{{t.pointFields}} · {{file.pointDigest.normalizedBytes.toLocaleString()}} {{t.bytes}} · SHA-256</div>
            <code>{{file.pointDigest.normalizedSha256}}</code>
          </template>
          <template v-if="file.archive">
            <div>{{t.member}} · {{file.archive.member}}</div>
            <div>{{t.archive}} · {{file.archive.name}} · SHA-256</div>
            <code>{{file.archive.sha256}}</code>
          </template>
        </div>
      </details>
    </li>
  </ol>
</template>
<style scoped>
.lineage{list-style:none;padding:0;margin:13px 0 0 6px;font-size:13px;color:var(--mute);overflow-wrap:anywhere}
li{position:relative;padding:0 0 14px 20px}
li:not(:last-child)::before{content:"";position:absolute;top:13px;bottom:-13px;left:0;width:1px;background:var(--line)}
li::after{content:"";position:absolute;left:-4px;top:8px;width:7px;height:7px;border-radius:50%;background:var(--bg);border:1px solid var(--mute)}
li:last-child::after{background:var(--ink);border-color:var(--ink)}
button{font-weight:500;color:var(--ink);font-size:14px}
button span{color:var(--mute);font-weight:400}
button :deep(svg){width:13px;height:13px;color:var(--mute)}
button:hover,summary:hover{text-decoration:underline;text-underline-offset:3px}
summary{list-style:none;display:inline-flex;align-items:center;gap:8px}
.file{padding:8px 12px;background:var(--soft);border-radius:9px;margin:6px 0;line-height:1.5}
.origins p{margin:3px 0 0;user-select:text;white-space:pre-wrap}
.file strong{font-weight:500;color:var(--ink)}
.file div{margin-top:4px;font-size:11px}
code{display:block;word-break:break-all;font-size:12px;user-select:all}
</style>

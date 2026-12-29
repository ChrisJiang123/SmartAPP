<script setup lang="ts">
import {computed} from 'vue'
import type {BandReport} from './types'
import {t} from './zh'
import BandPreview from './BandPreview.vue'
const props=defineProps<{report:BandReport}>()
const previews=computed(()=>props.report.layers.some(b=>b.preview))
const factors=computed(()=>{
  const {calibration,namedPair}=props.report
  if(!calibration)return []
  return (['red','nir'] as const).map(role=>{
    const {band,scale,offset,unit,defaulted}=calibration[role]
    const title=namedPair?(role==='red'?'B04':'B08'):t[role]
    return {title,text:t.bandSettings(band,scale,offset,unit,defaulted)}
  })
})
const hasStats=computed(()=>props.report.layers.some(b=>b.stats))
const hasWavelength=computed(()=>props.report.layers.some(b=>b.centerUm))
function format(n:number|null){return n===null?'—':String(Number(n.toPrecision(8)))}
</script>
<template>
  <section class="bands" :aria-label="t.bandInfo">
    <header><strong>{{report.name}}</strong> · {{report.width}} × {{report.height}}</header>
    <div class="scroll" :class="{previews}">
      <table>
        <thead><tr>
          <th>{{t.layer}}</th><th>{{t.tag}}</th><th v-if="previews">{{t.bandPreviewTitle}}</th>
          <th v-if="hasWavelength">{{t.center}}</th>
          <th v-if="report.origin">{{report.namedPair?t.bandCode:t.role}}</th>
          <template v-if="hasStats"><th>{{t.valid}}</th><th>{{t.min}}</th><th>{{t.max}}</th><th>{{t.mean}}</th></template>
        </tr></thead>
        <tbody><tr v-for="band in report.layers" :key="band.index">
          <td>{{band.index}}</td><td>{{band.names.join(' / ')||'—'}}</td>
          <td v-if="previews"><BandPreview v-if="band.preview" :data="band.preview" :index="band.index" /></td>
          <td v-if="hasWavelength">{{band.centerUm||'—'}}</td>
          <td v-if="report.origin">{{band.index===report.selected.red_band?(report.namedPair?'B04':t.red):band.index===report.selected.nir_band?(report.namedPair?'B08':t.nir):'—'}}</td>
          <template v-if="band.stats">
            <td>{{band.stats.valid}}</td><td>{{format(band.stats.min)}}</td><td>{{format(band.stats.max)}}</td><td>{{format(band.stats.mean)}}</td>
          </template>
        </tr></tbody>
      </table>
    </div>
    <small v-if="hasStats">{{t.raw}}</small>
    <small v-if="previews">{{t.bandScale}}</small>
    <ul v-if="factors.length" class="calibration">
      <li v-for="item in factors" :key="item.title"><strong>{{item.title}}</strong>{{item.text}}</li>
    </ul>
  </section>
</template>
<style scoped>
.bands{margin:12px 0 20px;font-size:13px}
header,small{color:var(--mute);display:block;overflow-wrap:anywhere}
header strong{font-weight:500;color:var(--ink)}
small{margin-top:8px}
.calibration{list-style:none;margin:10px 0 0;padding:0;color:var(--mute);font-variant-numeric:tabular-nums}
.calibration li{display:grid;grid-template-columns:4em minmax(0,1fr);overflow-wrap:anywhere;line-height:1.8}
.calibration strong{font-weight:500;color:var(--ink)}
.previews{max-height:310px}
.previews :is(th,td):nth-child(3){text-align:center}
.previews td:nth-child(3) canvas{margin-inline:auto}
th,td{white-space:nowrap;padding:6px 8px}
td:nth-child(2),th:nth-child(2){text-align:left;white-space:normal;min-width:65px;overflow-wrap:anywhere}
</style>

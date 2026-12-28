<script setup lang="ts">
import {computed} from 'vue'
import type {Branch,BranchParams} from './types'
import {t} from './zh'
const props=defineProps<{nodes:Branch[];settings?:BranchParams[]}>()
defineEmits<{open:[version:number]}>()

function hint(p?:BranchParams){
  if(!p)return ''
  const fields:string[]=[]
  if(p.radius!=null)fields.push(p.radius+' '+t.m)
  if(p.side)fields.push(t[p.side])
  if(p.export_coverage)fields.push(t.originKeys.export_coverage)
  if(p.export_uncovered)fields.push(t.originKeys.export_uncovered)
  if(p.band && p.threshold)fields.push(t.threshold(p.band,p.threshold))
  if(p.red_band && p.nir_band)fields.push(t.red+' '+p.red_band,t.nir+' '+p.nir_band)
  if(p.width)fields.push(t.originKeys.width+' '+p.width+'°')
  if(p.meridian||p.central!=null)fields.push(t.cm+' '+(p.meridian??p.central)+'°')
  if(p.gaussian_height!=null)fields.push(t.originKeys.gaussian_height+' '+p.gaussian_height+' m',t.originKeys.gaussian_latitude+' '+p.gaussian_latitude+'°')
  if(p.scale_factor!=null)fields.push(t.originKeys.scale_factor+' '+p.scale_factor)
  if(p.variant)fields.push(t.spatialModels[p.variant])
  if(p.crs)fields.push('EPSG:'+p.crs)
  if(p.target_epsg)fields.push('→ EPSG:'+p.target_epsg)
  return fields.join(' · ')
}
const height=57
// Give a fork one lane until its last child. Keeping rows chronological
// preserves the version numbers used by follow-up questions.
const graph=computed(()=>{
  const lastChild=new Map<number,number>()
  for(const n of props.nodes){
    if(n.parent&&n.version>n.parent+1)lastChild.set(n.parent,n.version)
  }
  const lanes=new Map<number,number>()
  const ends:number[]=[]
  for(const n of props.nodes){
    const last=lastChild.get(n.version)
    if(last===undefined)continue
    let lane=ends.findIndex(end=>end<n.version)
    if(lane<0)lane=ends.length
    ends[lane]=last
    lanes.set(n.version,lane)
  }
  const axis=12+ends.length*12
  const links=props.nodes.flatMap(node=>{
    if(!node.parent)return []
    const y0=(node.parent-.5)*height
    const y1=(node.version-.5)*height
    const start='M'+axis+' '+y0
    if(node.version===node.parent+1)return [{version:node.version,path:start+'V'+y1}]
    const x=axis-12*((lanes.get(node.parent)??0)+1)
    return [{version:node.version,path:start+'H'+(x+5)+'q-5 0 -5 5V'+(y1-5)+'q0 5 5 5H'+axis}]
  })
  return {axis,links}
})
</script>
<template>
  <div class="branches" :aria-label="t.branches">
    <div class="graph" :style="{'--axis':graph.axis+'px'}">
    <svg :width="graph.axis+8" :height="height*nodes.length" aria-hidden="true">
      <path v-for="link in graph.links" :key="link.version" :d="link.path"/>
      <circle v-for="node in nodes" :key="node.version" :cx="graph.axis" :cy="(node.version-.5)*height" r="4" :class="node.status"/>
    </svg>
    <button v-for="node in nodes" :key="node.version" data-control="result_open" :style="{height:height+'px'}" @click="$emit('open',node.version)">
      <span>{{t.version(node.version)}} · {{t.branchStatus[node.status]}}</span>
      <strong>{{node.title || t.operations[node.command || ''] || t.earlier}}</strong>
      <small v-if="node.parent">{{t.parentVersion(node.parent)}}</small>
      <span v-if="settings?.[node.version-1]" class="summary" :title="hint(settings[node.version-1])">{{hint(settings[node.version-1])}}</span>
    </button>
    </div>
  </div>
</template>
<style scoped>
.branches{position:relative;margin:10px 0;max-height:320px;overflow:auto;isolation:isolate}
.graph{position:relative;min-width:calc(var(--axis) + 265px)}
svg{position:absolute;top:0;left:0;pointer-events:none;z-index:1}
path,circle{stroke:var(--mute);fill:none;stroke-width:1}
circle{fill:var(--bg)}
circle.current{stroke:var(--ink);fill:var(--ink)}
circle.redo{stroke-dasharray:3 2}
button{display:grid;width:100%;grid-template-columns:auto minmax(40px,1fr) auto;gap:0 10px;grid-template-rows:auto auto;align-items:center;padding:0 10px 0 calc(var(--axis) + 15px);background:none;text-align:left;font-size:13px;border-radius:8px}
.summary{grid-column:1/-1;grid-row:2;align-self:start;font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
button:hover{background:var(--soft)}
button:focus-visible{outline-offset:-2px}
span,small{color:var(--mute)}
strong{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;font-weight:500}
</style>

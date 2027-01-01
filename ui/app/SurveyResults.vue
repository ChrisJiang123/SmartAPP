<script setup lang="ts">
import QuantityText from './QuantityText.vue'
import WindowTable from './WindowTable.vue'
import type {SurveyMap,ResidualField} from './types'
import {t} from './zh'
import {fitLabels,fitStats,hasSpacePosition} from './surveyFields'
const props=defineProps<{data:SurveyMap;target?:{id:string;turn:number;field?:ResidualField}}>()
defineEmits<{resize:[];residuals:[event:Event]}>()
function metres(input:number){
  const rounded=input.toFixed(6)
  return input!==0&&Number(rounded)===0?input.toPrecision(6):rounded
}
function selected(id:string,field:string){
  return props.target?.id===id&&props.target.field===field?true:undefined
}
function residual(id:string,field:string,input:number){
  // The selected row is the source of the reply. Keep the original
  // signed height here even though the comparison used its magnitude.
  if(selected(id,field))return input
  return Number(field==='spatial'?input.toPrecision(6):metres(input))
}
function value(input:number|number[]){return Number(Number(input).toPrecision(12))}
</script>
<template>
  <details class="table fit" @toggle="$emit('resize')">
    <summary data-control="step_toggle">{{t.fit}} · {{data.query.datum}}</summary>
    <table><tbody>
      <tr v-if="data.query.variant"><td>{{t.spatialMethod}}</td><td>{{t.spatialModels[data.query.variant]}}</td></tr>
      <tr v-if="data.query.variant"><td>{{t.pointTarget}}</td><td>EPSG:{{data.query.target_epsg}}</td></tr>
      <tr v-for="(label,k) in fitLabels(data)" :key="k"><td>{{label}}</td><td>{{value(data.fit[k])}}</td></tr>
      <tr v-for="(label,k) in fitStats(data)" :key="k"><td>{{label}}</td><td>{{data.stats[k]==null?'':metres(data.stats[k])}}</td></tr>
    </tbody></table>
  </details>
  <details class="table residuals" @toggle="$emit('residuals',$event)">
    <summary data-control="step_toggle">{{t.residuals}}</summary>
    <p v-if="data.stats.hullArea!=null"><QuantityText :text="t.reviewScope(value(data.stats.hullArea),data.stats.inside,data.stats.boundary,data.stats.outside)"/></p>
    <p v-if="data.stats.maxCheckHorizontal!=null&&data.stats.maxCheckHeight!=null"><QuantityText :text="t.checkPeaks(Number(data.stats.maxCheckHorizontal.toPrecision(6)),Number(data.stats.maxCheckHeight.toPrecision(6)),data.stats.maxCheckSpatial==null?null:Number(data.stats.maxCheckSpatial.toPrecision(6)))"/></p>
    <p v-if="data.query.variant">{{t.spatialScope}}</p>
    <p v-if="hasSpacePosition(data)">{{data.stats.spaceOutside===null?t.flatScope:t.hullScope}}</p>
    <WindowTable :rows="data.rows" :target="target">
      <template #heading><th>{{t.pointId}}</th><th>{{data.query.variant?t.planeLabel:t.locationLabel}}</th><th v-if="hasSpacePosition(data)">{{t.spaceLabel}}</th><th>{{t.deltaE}}</th><th>{{t.deltaN}}</th><th>{{t.deltaH}}</th><th>{{t.horizontal}}</th><th>{{data.query.variant?t.planeDistance:t.outsideM}}</th><th v-if="data.query.variant">{{t.spatial}}</th></template>
      <template #default="{row:r}">
        <td>{{r.id}}</td><td>{{t.locations[r.position]}}</td><td v-if="hasSpacePosition(data)">{{t.locations[r.spacePosition!]}}</td>
        <td v-for="field in (['deltaE','deltaN','deltaH','horizontal','outsideM'] as const)" :key="field" :data-field="field" :aria-current="selected(r.id,field)">{{residual(r.id,field,r[field])}}</td>
        <td v-if="data.query.variant" data-field="spatial" :aria-current="selected(r.id,'spatial')">{{residual(r.id,'spatial',r.spatial!)}}</td>
      </template>
    </WindowTable>
  </details>
</template>
<style scoped>
td:first-child,th:first-child{text-align:left}
.residuals :is(td,th){white-space:nowrap}
.fit td{padding-block:4px}
</style>

<script setup lang="ts">
import type {SurveyMap} from './types'
import {t} from './zh'
defineProps<{data:SurveyMap}>()
defineEmits<{resize:[]}>()
function value(input:number|number[]){return Number(Number(input).toPrecision(12))}
</script>
<template>
  <details class="table fit" @toggle="$emit('resize')">
    <summary data-control="step_toggle">{{t.fit}} · {{data.query.datum}}</summary>
    <table><tbody>
      <tr v-for="(label,k) in t.fitLabels" :key="k"><td>{{label}}</td><td>{{value(data.fit[k])}}</td></tr>
      <tr v-for="(label,k) in t.fitStats" :key="k"><td>{{label}}</td><td>{{data.stats[k].toFixed(6)}}</td></tr>
    </tbody></table>
  </details>
  <details class="table residuals" @toggle="$emit('resize')">
    <summary data-control="step_toggle">{{t.residuals}}</summary>
    <div class="scroll"><table>
      <thead><tr><th>{{t.pointId}}</th><th>{{t.locationLabel}}</th><th>{{t.deltaE}}</th><th>{{t.deltaN}}</th><th>{{t.deltaH}}</th><th>{{t.horizontal}}</th><th>{{t.outsideM}}</th></tr></thead>
      <tbody><tr v-for="r in data.rows" :key="r.id">
        <td>{{r.id}}</td><td>{{t.locations[r.position]}}</td>
        <td v-for="field in (['deltaE','deltaN','deltaH','horizontal','outsideM'] as const)" :key="field">{{Number(r[field].toFixed(6))}}</td>
      </tr></tbody>
    </table></div>
  </details>
</template>
<style scoped>
td:first-child,th:first-child{text-align:left}
.residuals :is(td,th){white-space:nowrap}
.fit td{padding-block:4px}
</style>

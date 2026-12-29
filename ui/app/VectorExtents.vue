<script setup lang="ts">
import {computed} from 'vue'
import {t} from './zh'

const p=defineProps<{
  name:string;source:number;target:number;original:number[];projected:number[]
}>()
const grids=computed(()=>[
  {role:t.originalRange,code:p.source,bounds:p.original,angular:[4326,4490].includes(p.source)},
  {role:t.projectedRange,code:p.target,bounds:p.projected,angular:false}
])
function range(bounds:number[],axis:0|1){
  const low=bounds[axis],high=bounds[axis+2]
  // A single point needs one value. Distinct endpoints must remain distinguishable.
  return low===high?String(low):t.interval(low,high)
}
</script>

<template>
  <section class="vectorExtents" :aria-label="t.vectorExtents">
    <strong>{{name}}</strong>
    <div class="ranges">
      <dl v-for="grid in grids" :key="grid.role">
        <dt>{{grid.role}} · EPSG:{{grid.code}}</dt>
        <dd>{{grid.angular?t.longitude:t.easting}}　{{range(grid.bounds,0)}}</dd>
        <dd>{{grid.angular?t.latitude:t.northing}}　{{range(grid.bounds,1)}}</dd>
      </dl>
    </div>
  </section>
</template>

<style scoped>
.vectorExtents{container-type:inline-size;margin:12px 0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
strong,dt{color:var(--ink);font-weight:500}
.ranges{display:grid;gap:8px 18px;margin-top:7px}
dl{margin:0;padding:8px 0 0;border-top:1px solid var(--line);min-width:0}
dd{margin:4px 0 0}
@container (min-width:510px){.ranges{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>

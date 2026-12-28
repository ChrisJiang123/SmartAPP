<script setup lang="ts">
import { ref, watchEffect } from 'vue'
import { t } from './zh'
const props = defineProps<{data:{width:number;height:number;pixels:string};index:number}>()
const canvas = ref<HTMLCanvasElement>()
watchEffect(() => {
  const node = canvas.value
  if (!node) return
  const {width,height,pixels} = props.data
  if (![width,height].every(n=>Number.isInteger(n) && n>0 && n<=80)) return
  if (pixels.length!==4*Math.ceil(width*height/3) || !/^[A-Za-z0-9+/]+={0,2}$/.test(pixels)) return
  const bytes=atob(pixels)
  if (bytes.length!==width*height) return
  node.width=width
  node.height=height
  const ctx=node.getContext('2d')
  if (!ctx) return
  const image=ctx.createImageData(width,height)
  for(let i=0;i<bytes.length;i++){
    const gray=bytes.charCodeAt(i)
    if (!gray) continue
    image.data.set([gray,gray,gray,255],4*i)
  }
  ctx.putImageData(image,0,0)
})
</script>
<template>
  <canvas ref="canvas" role="img" :aria-label="t.bandPreview(index)"></canvas>
</template>
<style scoped>
canvas{display:block;width:72px;height:50px;object-fit:contain;border-radius:5px;box-shadow:0 0 0 1px var(--line);background:repeating-conic-gradient(#a1a1a127 0 25%,#9991 25% 50%) 50% / 9px 9px}
</style>

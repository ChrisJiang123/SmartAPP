import {nextTick, watch, type Ref} from 'vue'

export function useLogPosition(log:Ref<HTMLElement|undefined>){
  let following=true

  function atBottom(){
    const el=log.value
    // scrollTop can be fractional on a scaled Windows display.
    return !el||el.scrollHeight-el.clientHeight-el.scrollTop<=1
  }

  function bottom(){
    following=true
    nextTick(()=>{if(log.value&&following)log.value.scrollTop=log.value.scrollHeight})
  }

  function pause(){following=false}

  watch(log,(el,_,cleanup)=>{
    if(!el)return
    // A resize can clamp the old position or leave it at the previous end.
    // A scroll above both ends is a reader moving away, even in the same frame.
    const extent=()=>el.scrollHeight-el.clientHeight
    let end=extent()
    const scrolledBack=()=>el.scrollTop<Math.min(end,extent())-1
    const scroll=()=>{
      if(end!==extent()&&!scrolledBack()&&!atBottom())return
      following=atBottom()
      // Crossing the sidebar breakpoint can clamp at an intermediate width
      // before the final ResizeObserver callback.
      end=extent()
    }
    const layout=new ResizeObserver(()=>{
      if(following&&scrolledBack())pause()
      end=extent()
      if(following)el.scrollTop=el.scrollHeight
    })
    el.addEventListener('scroll',scroll)
    layout.observe(el)
    if(el.firstElementChild)layout.observe(el.firstElementChild)
    cleanup(()=>{
      el.removeEventListener('scroll',scroll)
      layout.disconnect()
    })
  },{flush:'post'})

  return {bottom,atBottom,pause}
}

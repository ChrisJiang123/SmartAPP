import {nextTick, watch, type Ref} from 'vue'

export function useLogPosition(log:Ref<HTMLElement|undefined>){
  let following=true
  let anchor:Range|undefined
  let anchoredTop=0

  function atBottom(){
    const el=log.value
    // scrollTop can be fractional on a scaled Windows display.
    return !el||(!anchor&&el.scrollHeight-el.clientHeight-el.scrollTop<=1)
  }

  function bottom(){
    anchor=undefined
    following=true
    nextTick(()=>{
      const el=log.value
      if(el&&following)el.scrollTop=el.scrollHeight-el.clientHeight
    })
  }

  function pause(){
    following=false
    anchor=undefined
  }

  function reveal(target:HTMLElement|Range){
    const area=log.value
    if(!area)return
    following=false
    anchor=target instanceof Range?target:undefined
    const bounds=area.getBoundingClientRect(),box=target.getBoundingClientRect()
    area.scrollTop+=box.top-bounds.top-Math.max(0,(bounds.height-box.height)/2)
    anchoredTop=area.scrollTop
  }

  watch(log,(el,_,cleanup)=>{
    if(!el)return
    // A resize can clamp the old position or leave it at the previous end.
    // A scroll above both ends is a reader moving away, even in the same frame.
    const extent=()=>el.scrollHeight-el.clientHeight
    let end=extent()
    const scrolledBack=()=>el.scrollTop<Math.min(end,extent())-1
    const scroll=()=>{
      if(anchor&&el.scrollTop===anchoredTop)return
      if(end!==extent()&&!scrolledBack()&&!atBottom())return
      anchor=undefined
      following=atBottom()
      // Crossing the sidebar breakpoint can clamp at an intermediate width
      // before the final ResizeObserver callback.
      end=extent()
    }
    // A width change can briefly clamp the old position before the sidebar
    // changes line wrapping. Remember that smaller end even if the browser
    // coalesces both scroll events. A larger end is not a user scroll.
    const resizing=()=>{if(following)end=Math.min(end,extent())}
    const layout=new ResizeObserver(()=>{
      if(following&&scrolledBack())pause()
      end=extent()
      // Use the same bounds as atBottom on fractional Windows display scales.
      if(following)el.scrollTop=end
      // Re-measure the original characters after wrapping. A later search or
      // a reader moving away from this line takes precedence.
      else if(anchor){
        if(el.contains(anchor.commonAncestorContainer)&&CSS.highlights.get('chat-hit')?.has(anchor))reveal(anchor)
        else pause()
      }
    })
    window.addEventListener('resize',resizing)
    el.addEventListener('scroll',scroll)
    layout.observe(el)
    if(el.firstElementChild)layout.observe(el.firstElementChild)
    cleanup(()=>{
      window.removeEventListener('resize',resizing)
      el.removeEventListener('scroll',scroll)
      layout.disconnect()
      anchor=undefined
    })
  },{flush:'post'})

  return {bottom,atBottom,pause,reveal}
}

import {shallowRef,watch,type Ref} from 'vue'

type Target={hasArea:boolean}

export function useZonePosition(
  log:Ref<HTMLElement|undefined>,target:Readonly<Ref<Target|undefined>>,
  bottom:()=>void,reveal:(element:HTMLElement)=>void
){
  const reading=shallowRef<HTMLDetailsElement>()

  function place(panel:HTMLElement,zone:Target){
    const row=panel.querySelector('tr[aria-current=true]')?.getBoundingClientRect()
    const head=panel.querySelector('thead')
    if(!panel.clientHeight||!row||!head)return
    // The ID stays pinned. Zero belongs with the area column, while an
    // unavailable observation needs the reason beside the ID.
    panel.scrollLeft=zone.hasArea?panel.scrollWidth:0
    const top=panel.getBoundingClientRect().top+head.clientHeight
    panel.scrollTop+=row.top-top-(panel.clientHeight-head.clientHeight-row.height)/2
  }

  watch(target,zone=>{
    reading.value=undefined
    const table=log.value?.querySelector<HTMLDivElement>('.result .scroll:has(.zonal)')
    if(zone&&table)place(table,zone)
  },{flush:'post'})

  // Only an explicitly opened table can move the conversation. A later
  // answer or a reader scrolling away ends this behaviour.
  watch(reading,(details,_,cleanup)=>{
    const area=log.value,zone=target.value
    const panel=details?.querySelector<HTMLElement>('.scroll')
    if(!details||!panel||!area||!zone)return
    const size=()=>[area.clientWidth,area.clientHeight,panel.clientWidth,panel.clientHeight].join(',')
    const position=()=>[area.scrollTop,panel.scrollTop,panel.scrollLeft].join(',')
    let bounds='',last=''
    const show=()=>{
      if(!details.open||bounds===size())return
      place(panel,zone)
      const viewport=area.getBoundingClientRect()
      const table=details.getBoundingClientRect()
      if(table.top<viewport.top||table.bottom>viewport.bottom)reveal(details)
      bounds=size()
      last=position()
    }
    const scroll=()=>{
      if(bounds===size()&&position()!==last)reading.value=undefined
    }
    const observer=new ResizeObserver(show)
    observer.observe(area)
    observer.observe(panel)
    area.addEventListener('scroll',scroll)
    panel.addEventListener('scroll',scroll)
    show()
    cleanup(()=>{
      observer.disconnect()
      area.removeEventListener('scroll',scroll)
      panel.removeEventListener('scroll',scroll)
    })
  },{flush:'post'})

  return (event:Event)=>{
    const details=event.currentTarget
    if(!(details instanceof HTMLDetailsElement)||!target.value){
      bottom()
      return
    }
    reading.value=details.open?details:undefined
  }
}

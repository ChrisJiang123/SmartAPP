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
    const selected=panel.querySelector('td[aria-current=true]')?.getBoundingClientRect()
    const pinned=head.querySelector('th')?.getBoundingClientRect()
    if(selected&&pinned){
      const room=panel.clientWidth-pinned.width
      const first=panel.scrollLeft+selected.left-pinned.right
      const end=panel.scrollWidth-panel.clientWidth
      // Prefer an intact run through the final area column when it fits.
      // Centring the count can otherwise cut off the last digit of the area.
      if(first>=end)panel.scrollLeft=end
      else if(first+selected.width<=room)panel.scrollLeft=0
      else panel.scrollLeft=first-Math.max(0,room-selected.width)/2
    }else panel.scrollLeft=zone.hasArea?panel.scrollWidth:0
    const top=panel.getBoundingClientRect().top+head.clientHeight
    panel.scrollTop+=row.top-top-(panel.clientHeight-head.clientHeight-row.height)/2
  }

  watch(target,(zone,_,cleanup)=>{
    reading.value=undefined
    const table=log.value?.querySelector<HTMLDivElement>('.result .scroll:has(.zonal)')
    if(!zone||!table)return
    place(table,zone)
    // A new answer can arrive with the table already open. Entering the
    // stacked layout resets horizontal scroll, so restore the column on
    // return to side-by-side panes until the reader scrolls the table.
    if(!table.clientWidth||!table.querySelector('td[aria-current=true]'))return
    let width=table.clientWidth,left=table.scrollLeft,top=table.scrollTop
    const observer=new ResizeObserver(()=>{
      if(!table.clientWidth||reading.value){stop();return}
      if(width===table.clientWidth)return
      place(table,zone)
      width=table.clientWidth
      left=table.scrollLeft
      top=table.scrollTop
    })
    const scroll=()=>{
      if(width===table.clientWidth&&(left!==table.scrollLeft||top!==table.scrollTop))stop()
    }
    function stop(){
      observer.disconnect()
      table?.removeEventListener('scroll',scroll)
    }
    table.addEventListener('scroll',scroll)
    observer.observe(table)
    cleanup(stop)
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

import type {ObjectDirective} from 'vue'

const active=new WeakMap<HTMLTableElement,{update:()=>void;stop:()=>void}>()

// Compare the header boxes once per column. A single attribute covers all
// rows, including tables with thousands of parcels and the short early layout.
export const vReadingEdges:ObjectDirective<HTMLTableElement,boolean|undefined>={
  mounted(table){
    const panel=table.parentElement,head=table.tHead?.rows[0]
    if(!panel||!head)return
    let left=-1
    const update=()=>{
      if(!panel.clientWidth||!head.cells.length)return
      const start=panel.getBoundingClientRect().left+panel.clientLeft
      const right=start+panel.clientWidth
      // Long identifiers scroll with the data. Even after the first
      // column has left the viewport, the panel still clips the numbers.
      const pinned=Math.max(start,head.cells[0].getBoundingClientRect().right)
      const hidden:string[]=[]
      for(let i=1;i<head.cells.length;i++){
        const box=head.cells[i].getBoundingClientRect()
        // CSSOM scroll dimensions are whole pixels, cell borders may be fractional.
        if(box.left<pinned-1||box.right>right+1)hidden.push(String(i+1))
      }
      const value=hidden.join(' ')
      if(table.dataset.clipped!==value)table.dataset.clipped=value
      left=panel.scrollLeft
    }
    const scroll=()=>{if(panel.scrollLeft!==left)update()}
    const observer=new ResizeObserver(update)
    observer.observe(panel)
    observer.observe(table)
    for(const cell of Array.from(head.cells))observer.observe(cell)
    panel.addEventListener('scroll',scroll,{passive:true})
    active.set(table,{update,stop(){
      observer.disconnect()
      panel.removeEventListener('scroll',scroll)
    }})
    update()
  },
  updated(table,{value,oldValue}){
    // Sticky positioning changes the edge without changing the cell's size.
    if(value!==oldValue)active.get(table)?.update()
  },
  beforeUnmount(table){
    active.get(table)?.stop()
    active.delete(table)
  }
}

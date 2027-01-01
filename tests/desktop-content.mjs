// Keep window timing in the local runner's output. A stopped process may
// never write desktop.json, so report every completed close independently.
export function windowProgress(now=()=>performance.now(),write=console.log){
  const started=now()
  let previous=0
  return (number,captures)=>{
    // Accumulate rounded milestones so window times always add up to the total.
    const totalMs=Math.round(now()-started)
    write('Window checks '+JSON.stringify({
      window:number,elapsedMs:totalMs-previous,totalMs,captures
    }))
    previous=totalMs
  }
}

// Keep the existing readiness deadline. If the renderer never loads, avoid
// asking it to evaluate anything just to explain which stage timed out.
export async function waitForComposer(page,started,number,write=console.log){
  const elapsed=()=>Math.round(performance.now()-started)
  const failures={document:0,script:0,stylesheet:0}
  const info={stage:'input',windowMs:elapsed(),dom:false,loaded:false,failures}
  const failed=request=>{
    const kind=request.resourceType()
    if(Object.hasOwn(failures,kind))failures[kind]++
  }
  const handlers={
    domcontentloaded:()=>{info.dom=true},
    load:()=>{info.loaded=true},
    requestfailed:failed,
    response:item=>{if(item.status()>=400)failed(item.request())}
  }
  for(const [event,handler] of Object.entries(handlers))page.on(event,handler)
  try{
    await page.waitForSelector('textarea')
    info.stage='focus'
    await page.waitForFunction(()=>document.activeElement?.tagName==='TEXTAREA')
    info.stage='ready'
    info.readyMs=elapsed()
    return info
  }finally{
    for(const [event,handler] of Object.entries(handlers))page.off(event,handler)
    write('desktop '+number+' startup '+JSON.stringify({...info,elapsedMs:elapsed()}))
  }
}

export async function visibleText(page,selector,hasText,timeout,last=false){
  const deadline=performance.now()+timeout
  const text=typeof hasText==='string'?{value:hasText}:{source:hasText.source,flags:hasText.flags}
  await page.waitForFunction(waitForContent,{selector,text,timeout,last},{timeout})
  const remaining=Math.ceil(deadline-performance.now())
  if(remaining<=0)throw Error('Waiting for '+selector+' timed out')
  const rows=page.locator(selector)
  await (last?rows.last():rows).filter({hasText}).waitFor({timeout:remaining})
}

// Runs inside the page. Wake on the actual DOM change, then let Playwright
// verify visibility independently. Never make a hidden node count as a pass.
export function waitForContent({label,timeout,selector,text,last}){
  const normalize=value=>value.replace(/[\u200b\u00ad]/g,'').trim().replace(/\s+/g,' ').toLowerCase()
  const pattern=text?.source===undefined?undefined:new RegExp(text.source,text.flags)
  const matchesText=element=>{
    const content=element.textContent
    if(!pattern)return normalize(content).includes(normalize(text.value))
    pattern.lastIndex=0
    return pattern.test(content)
  }
  const matches=()=>{
    if(selector){
      const rows=document.querySelectorAll(selector)
      if(last)return rows.length>0&&matchesText(rows[rows.length-1])
      return Array.from(rows).some(matchesText)
    }
    if(label===null)return !!document.querySelector('main.blank')
    return document.querySelector('.card small')?.textContent.includes(label)&&
      !!document.querySelector('.preview .canvas canvas')
  }
  if(matches())return Promise.resolve(true)
  return new Promise((resolve,reject)=>{
    const observer=new MutationObserver(()=>{
      if(!matches())return
      observer.disconnect()
      clearTimeout(timer)
      resolve(true)
    })
    const timer=setTimeout(()=>{
      observer.disconnect()
      reject(Error('Missing desktop content: '+(selector??label??'main.blank')))
    },timeout)
    observer.observe(document.documentElement,{
      childList:true,subtree:true,attributes:true,attributeFilter:['class'],characterData:true
    })
  })
}

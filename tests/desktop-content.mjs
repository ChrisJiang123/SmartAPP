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

// Runs inside the page. Wake on the actual DOM change, then let Playwright
// verify visibility independently. Never make a hidden node count as a pass.
export function waitForContent({label,timeout}){
  const matches=()=>label===null?!!document.querySelector('main.blank'):
    document.querySelector('.card small')?.textContent.includes(label)&&
    !!document.querySelector('.preview .canvas canvas')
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
      reject(Error('Missing desktop content: '+(label??'main.blank')))
    },timeout)
    observer.observe(document.documentElement,{
      childList:true,subtree:true,attributes:true,attributeFilter:['class'],characterData:true
    })
  })
}

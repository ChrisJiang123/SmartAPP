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

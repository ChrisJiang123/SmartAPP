import assert from 'node:assert/strict'
import {capture,checkPngChunks,checksum,verifyCaptures,visibleControls} from './desktop-captures.mjs'
import {observeBackend} from './backend-exit.mjs'
import {visibleText,waitForComposer,waitForContent,windowProgress} from './desktop-content.mjs'
import {closeWindow,observeClosure} from './desktop-exit.mjs'
import { _electron as electron } from 'playwright'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { cp, mkdir, mkdtemp, writeFile, readFile, readdir } from 'node:fs/promises'
import { resolve, join } from 'node:path'
const recordClose=windowProgress()
const task=process.argv[2]||'T01'
if (!['T01','T02'].includes(task))throw Error('No dialogue for this task')
const installed=process.env.SMARTAPP_TEST_EXE
const resultDir=resolve(installed?'out/installed':'out/'+task)
await mkdir(resultDir,{recursive:true})
const root=await mkdtemp(join(resultDir,'试用 空间-'))
const env={...process.env,SMARTAPP_TEST_ROOT:root,PYTHONPATH:resolve('core'),PYTHONUTF8:'1'}
delete env.ELECTRON_RUN_AS_NODE
// Generate the same fixtures during the first launch. Observe failures
// immediately and join before the first interaction, within the same budget.
const inputs=Promise.allSettled([promisify(execFile)(resolve('.venv/Scripts/python.exe'),['tests/desktop_inputs.py'],
  {env,encoding:'utf8',maxBuffer:16*1024*1024})])
const whitelist=[...(await readFile('ui/controls.yaml','utf8')).matchAll(/\{id:\s*([a-z_]+)/g)].map(m=>m[1])
const errors=[],checks=[]
let app,page,backend,editGate
let closedWindows=0,observedFade=false
async function finishWindow(){
  await Promise.all([backend?.wait(),closeWindow(app,page,closedWindows+1)])
  closedWindows++
  recordClose(closedWindows,captures.size)
  if(installed){
    assert(backend)
    checks.push({serviceClosed:closedWindows})
    console.log('desktop '+closedWindows+' service exited 0')
    backend=undefined
  }
  app=undefined
}
const start=async(project)=>{
  const launch=installed?{executablePath:installed,args:['--user-data-dir='+root]}:{args:['.']}
  if(project)launch.args.push('--project',project)
  const started=performance.now()
  app=await electron.launch({...launch,env,timeout:20000})
  assert.equal(await app.evaluate(async({app})=>{
    await app.whenReady()
    return app.getPath('userData')
  }),root)
  // launch() spawns the service before waiting for its local URL. Retain
  // the service handle while Electron creates the first window. Both must
  // be ready before a single interaction with the installed application.
  const [window,service]=await Promise.all([
    app.firstWindow({timeout:18000}),installed?observeBackend(app,installed):undefined
  ])
  page=window
  backend=service
  await observeClosure(app,closedWindows+1)
  observedFade=false
  page.setDefaultTimeout(contentBudget)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())})
  checks.push({startup:await waitForComposer(page,started,closedWindows+1)})
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setContentSize(1366,768))
  await page.setViewportSize({width:1366,height:768})
  await page.locator('.drawer').waitFor()
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const captures=new Map()
async function rasterClearance(){
  return page.evaluate(()=>{
    const pane=document.querySelector('.preview')
    const canvas=pane.querySelector('.canvas:not(.old) canvas')
    const {width,height}=canvas,box=canvas.getBoundingClientRect()
    const bytes=canvas.getContext('2d').getImageData(0,0,width,height).data
    let first=height,last=-1
    for(let y=0;y<height;y++){
      for(let k=y*width*4+3;k<(y+1)*width*4;k+=4){
        if(!bytes[k])continue
        first=Math.min(first,y)
        last=y
        break
      }
    }
    if(last<0)throw Error('empty raster')
    const top=box.top+box.height*first/height
    const bottom=box.top+box.height*(last+1)/height
    const head=pane.querySelector('.maphead').getBoundingClientRect()
    const lower=[...pane.querySelectorAll('.scale,.legend,.compare')]
      .map(el=>el.getBoundingClientRect()).filter(rect=>rect.height>0)
    return {above:top-head.bottom,below:Math.min(...lower.map(r=>r.top))-bottom,
      top,bottom,width:box.width,height:box.height}
  })
}
async function assertRasterVisible(){
  const gap=await rasterClearance()
  assert(gap.above>=0&&gap.below>=0,JSON.stringify(gap))
}
async function shot(name){
  observedFade=await page.evaluate(async seen=>{
    const frame=()=>new Promise(done=>requestAnimationFrame(()=>done()))
    await document.fonts.ready
    // Reading animations flushes pending styles. A repeat fade can finish
    // before the first frame, so that frame also counts toward settling it.
    // Check again on the frame to include transitions started by map layout.
    const running=()=>document.getAnimations().filter(effect=>
      effect.playState==='running'&&Number.isFinite(effect.effect?.getComputedTiming().endTime))
    const fades=new Set()
    const settle=async effects=>{
      for(const effect of effects){
        if(effect.animationName==='preview-in'&&effect.effect?.target?.matches('.preview')){
          fades.add(effect)
          if(seen)effect.finish()
        }
      }
      await Promise.allSettled(effects.map(effect=>effect.finished))
    }
    const first=running()
    if(first.length)await settle(first)
    await frame()
    const next=running()
    if(next.length){
      await settle(next)
      await frame()
    }
    if(first.length||next.length)await frame()
    for(const fade of fades){
      if(getComputedStyle(fade.effect.target).opacity!=='1')throw Error('Incomplete preview fade')
    }
    return seen||fades.size>0
  },observedFade)
  // Both reads inspect the settled frame. Finish both before the next action.
  const [controls,image]=await Promise.allSettled([
    visibleControls(page,whitelist),capture(page,resultDir,captures,name,page.viewportSize())
  ])
  if(controls.status==='rejected')throw controls.reason
  if(image.status==='rejected')throw image.reason
  const tags=controls.value
  if(name==='empty'){
    const conversationControls=await page.locator('.chat button:visible,.chat textarea:visible,.chat input:visible').count()
    checks.push({conversationControls,windowControls:tags.length,originalWindowLimitMet:tags.length<=6})
    assert(conversationControls<=6)
    assert.equal(await page.locator('.drawer:visible').count(),1)
  }
  console.log(name,tags.length)
}
async function resizeDuring(width,action){
  // Deliver the new user action once the viewport has its new size but
  // before the corresponding media-query change listener runs.
  await page.evaluate(({width,action})=>{
    window.actionApplied=false
    const resize=()=>{
      if(window.innerWidth!==width)return
      window.removeEventListener('resize',resize)
      if(action==='settings')document.querySelector('.line .model').click()
      else window.dispatchEvent(new KeyboardEvent('keydown',{
        key:action==='search'?'k':'b',ctrlKey:true,bubbles:true,cancelable:true
      }))
      requestAnimationFrame(()=>requestAnimationFrame(()=>{window.actionApplied=true}))
    }
    window.addEventListener('resize',resize)
  },{width,action})
  await page.setViewportSize({width,height:712})
  await page.waitForFunction(()=>window.actionApplied)
}
async function say(text){
  const input=page.locator('textarea')
  await input.fill(text)
  await input.press('Enter')
}
const contentBudget=7500
const latestAnswer=words=>visibleText(page,'article .answer',words,contentBudget,true)
const responseText=words=>visibleText(page,'.response > p',words,contentBudget)
async function newChat(){
  await page.locator('[data-control=new_chat]').click()
  const deadline=performance.now()+contentBudget
  await page.waitForFunction(waitForContent,{label:null,timeout:contentBudget})
  const remaining=Math.ceil(deadline-performance.now())
  assert(remaining>0,'Opening blank conversation timed out')
  await page.locator('main.blank').waitFor({timeout:remaining})
}
// Poll transient UI states on render frames instead of backing off while
// search results, progress details or a new answer are arriving. Require
// Playwright's original locator check within the same overall deadline.
async function visibleSoon(target,timeout=contentBudget){
  const deadline=performance.now()+timeout
  while(!await target.isVisible()){
    const remaining=Math.ceil(deadline-performance.now())
    if(remaining<=0)throw Error('Waiting for '+target+' timed out')
    await page.waitForFunction(()=>new Promise(done=>requestAnimationFrame(()=>done(true))),
      undefined,{timeout:remaining})
  }
  const remaining=Math.ceil(deadline-performance.now())
  if(remaining<=0)throw Error('Waiting for '+target+' timed out')
  await target.waitFor({timeout:remaining})
}
async function revisionGone(ring){
  const deadline=performance.now()+contentBudget
  await page.waitForFunction(()=>!document.querySelector('.preview .revision-ring'))
  const remaining=Math.ceil(deadline-performance.now())
  assert(remaining>0,'Removing the revision outline timed out')
  await ring.waitFor({state:'detached',timeout:remaining})
}
// A visible result alone is insufficient when the map sits above the chat.
// Inspect the whole answer, including the first line, against the scrollport.
async function assertStackedResult(actions,notice=false){
  const layout=await page.locator('article:last-child .result').evaluate(async result=>{
    await document.fonts.ready
    // The first resize changes the dock, then ResizeObserver follows the
    // last message on the next frame. Read after both layout passes.
    const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve))
    await frame()
    await frame()
    await frame()
    await frame()
    const box=node=>node.getBoundingClientRect()
    const log=box(result.closest('.log')),card=box(result.querySelector('.card'))
    const range=document.createRange()
    range.selectNodeContents(result.closest('.response').querySelector('.answer'))
    const text=range.getBoundingClientRect(),panel=box(result)
    const inside=(a,b)=>a.width>0&&a.height>0&&a.top>=b.top&&a.left>=b.left&&a.bottom<=b.bottom&&a.right<=b.right
    const buttons=[...result.querySelectorAll('.actions button')].map(box)
    const group=box(result.querySelector('.actions'))
    const title=box(result.querySelector('strong')),hint=box(result.querySelector('small'))
    const csv=result.querySelector('.csvNotice')
    return {
      stacked:box(document.querySelector('.preview')).bottom<=log.top,
      complete:inside(text,log)&&inside(panel,log)&&text.bottom<=panel.top,
      separate:inside(title,card)&&inside(hint,card)&&title.right<=group.left&&hint.right<=group.left,
      actions:buttons.length,buttons:buttons.every((b,i)=>inside(b,card)&&(!i||buttons[i-1].right<=b.left)),
      notice:!!csv&&inside(box(csv),panel)&&box(csv).top>=card.bottom
    }
  })
  assert.deepEqual(layout,{stacked:true,complete:true,separate:true,actions,buttons:true,notice})
}
async function ready(version){
  const label='第 '+version+' 版'
  await page.waitForFunction(waitForContent,{label,timeout:contentBudget})
  await Promise.all([
    page.locator('.card').filter({hasText:label}).waitFor(),
    page.locator('.preview .canvas canvas').first().waitFor()
  ])
  assert.equal(await page.locator('.preview').count(),1)
}
async function contrastLegend(selectors,expected){
  const state=()=>page.evaluate(()=>({
    map:document.querySelector('.mapname').textContent,
    draft:document.querySelector('textarea').value,
    layers:document.querySelectorAll('.canvas canvas').length
  }))
  const before=await state()
  for(const colorScheme of ['dark','light']){
    await page.emulateMedia({forcedColors:'active',colorScheme})
    const values=await page.evaluate(selectors=>selectors.map(selector=>{
      const node=document.querySelector('.legend '+selector)
      return getComputedStyle(node).backgroundColor
    }),selectors)
    assert.deepEqual(values,expected[colorScheme])
    assert.deepEqual(await state(),before)
  }
  await page.emulateMedia({forcedColors:'none',colorScheme:null})
  assert.deepEqual(await state(),before)
}
async function drag(items){
  await page.locator('main').evaluate((root,data)=>{
    const transfer=new DataTransfer()
    for(const file of data)transfer.items.add(new File([/\.(shp|dbf|shx|prj|cpg|zip|gpkg|tiff?)$/i.test(file.name)?Uint8Array.from(atob(file.content),c=>c.charCodeAt(0)):file.content],file.name,{type:'application/geo+json'}))
    for(const type of ['dragover','drop'])root.dispatchEvent(new DragEvent(type,{dataTransfer:transfer,bubbles:true,cancelable:true}))
  },items)
  await page.locator('.attachments button').nth(items.length-1).waitFor()
}
try{
  await start()
  const [inputResult]=await inputs
  if(inputResult.status==='rejected')throw inputResult.reason
  const desktopInputs=JSON.parse(inputResult.value.stdout)
  const files=desktopInputs.files
  await shot('empty')
  // Inspect the generated CSV without opening a native save dialog in the runner.
  const readCsv=()=>page.evaluate(async()=>{
    const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click
    let blob
    try{
      URL.createObjectURL=file=>{blob=file;return create.call(URL,file)}
      HTMLAnchorElement.prototype.click=()=>{}
      document.querySelector('[data-control=result_export]').click()
      return await blob.text()
    }finally{
      URL.createObjectURL=create
      HTMLAnchorElement.prototype.click=click
    }
  })
  // All identifiers and titles in this fixture are free of quotes and commas.
  const parcelColumns=async(split,version,direction,total,positive)=>{
    const [labels,...rows]=(await readCsv()).split('\r\n').map(row=>row.slice(1,-1).split('","'))
    assert.deepEqual(labels,[
      '地块编号','最近距离（米）','整块面积（平方米）',...(split?['覆盖面积（平方米）','剩余面积（平方米）']:[]),
      '探索预览','标题','距离范围','计算投影','结果版本','地块方向','选择依据'
    ])
    assert.equal(rows.length,total)
    assert.equal(new Set(rows.map(row=>row[0])).size,total)
    for(const row of rows){
      assert.equal(row.length,labels.length)
      assert.deepEqual(row.slice(-6),[split?'缓冲区分析':'水源周边地块','500 米','EPSG:4547','第 '+version+' 版',direction,
        split?'缓冲并集覆盖，排除相切':'按最近距离筛选，含边界'])
    }
    assert.equal(rows.filter(row=>split?Number(row[3])>0:Number(row[1])<=500).length,positive)
  }
  const mapScripts=()=>page.evaluate(()=>performance.getEntriesByType('resource').filter(
    item=>/\/MapPane-[\w-]+\.js$/.test(new URL(item.name).pathname)
  ).length)
  assert.equal(await mapScripts(),0)
  const prefsFile=join(root,'projects','preferences.json')
  const conflict='{"writeMode":"ask","writeMode":"full","policy":"D0"}'
  await writeFile(prefsFile,conflict)
  await page.locator('.settingsFoot [data-control=settings]').first().click()
  await page.locator('.preferences [role=alert]').filter({hasText:'暂停自动导出'}).waitFor()
  assert.equal(await readFile(prefsFile,'utf8'),conflict)
  assert.equal(await page.getByLabel('文件写入').inputValue(),'')
  await shot('preferences-recovery')
  const recover=page.waitForResponse(r=>r.url().endsWith('/api/preferences')&&r.request().method()==='POST')
  await page.getByLabel('文件写入').selectOption('ask')
  assert((await recover).ok())
  await page.locator('.preferences [role=alert]').waitFor({state:'hidden'})
  assert.deepEqual(JSON.parse(await readFile(prefsFile,'utf8')),{writeMode:'ask',policy:'local',provider:'local'})
  await page.locator('.preferences select').first().waitFor()
  assert.equal(await page.locator('.preferences select').first().inputValue(),'local')
  assert.equal(await page.getByLabel('文件写入').inputValue(),'ask')
  await page.locator('.settingsFoot button').first().click()
  await page.locator('.menu').click()
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.locator('.menu').click()
  await drag(files)
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  assert.equal(await mapScripts(),1)
  checks.push({mapOnDemand:true})
  const first=await page.locator('tbody tr').count()
  assert(first>0)
  const answer=page.locator('.response > p').first()
  assert.match(await answer.innerText(),/500 米.*73 个地块.*2,254\.00 亩/)
  await parcelColumns(false,1,'全部',73,73)
  const quantities=await answer.locator('.quantity').evaluateAll(units=>
    units.map(el=>[el.textContent,el.getClientRects().length]))
  assert.deepEqual(quantities,[['500 米',1],['73 个地块',1],['2,254.00 亩',1]])
  async function thumbnailBounds(){
    const limits=await page.locator('canvas.thumb').evaluate(c=>{
      const rgba=c.getContext('2d').getImageData(0,0,c.width,c.height).data
      let top=c.height,bottom=-1
      for(let i=0;i<rgba.length;i+=4){
        if(rgba[i]===36&&rgba[i+1]===125&&rgba[i+2]===180){
          const y=Math.floor(i/(4*c.width))
          top=Math.min(top,y)
          bottom=Math.max(bottom,y)
        }
      }
      return [top,bottom,c.height]
    })
    assert(limits[0]>0&&limits[1]<limits[2]-1&&limits[1]-limits[0]>limits[2]*.8)
  }
  await thumbnailBounds()
  await shot('result')
  const sandboxDownloads=join(root,'测试下载')
  await mkdir(sandboxDownloads)
  await app.evaluate(({app},directory)=>app.setPath('downloads',directory),sandboxDownloads)
  const writeSettings=async mode=>{
    await page.locator('.settingsFoot button').first().click()
    const select=page.getByLabel('文件写入')
    await select.waitFor()
    const saved=page.waitForResponse(r=>r.url().endsWith('/api/preferences')&&r.request().method()==='POST')
    await select.selectOption(mode)
    assert((await saved).ok())
    await page.locator('.preferences select:disabled').first().waitFor({state:'hidden'})
    assert.equal(await select.inputValue(),mode)
    if(mode==='project')await shot('write-mode')
    await page.locator('.settingsFoot button').first().click()
  }
  const eventFile=join(root,'projects','write-events.jsonl')
  const writeCsv=async (dir,mode)=>{
    await page.locator('button[data-control=result_export]').first().click()
    for(let attempt=0;attempt<80;attempt++){
      const name=(await readdir(dir)).find(f=>f.endsWith('.csv'))
      if(name){
        const csv=await readFile(join(dir,name),'utf8')
        if(csv.split('\r\n').length===first+1){
          // The file can be visible before Electron dispatches DownloadItem.done.
          // Only inspect complete JSON lines. Keep the final ordered log check.
          const raw=await readFile(eventFile,'utf8')
          const records=raw.split('\n').slice(0,-1).map(JSON.parse)
          if(records.some(r=>r.mode===mode&&r.state==='completed'&&r.kind==='.csv'))return
        }
      }
      await wait(60)
    }
    throw Error('Missing local CSV export or completion event for '+mode)
  }
  await writeSettings('project')
  await writeCsv(join(root,'projects','SmartApp.smartapp','deliverables'),'project')
  assert.equal((await readdir(sandboxDownloads)).length,0)
  await writeSettings('full')
  await writeCsv(sandboxDownloads,'full')
  await writeSettings('ask')
  const log=(await readFile(eventFile,'utf8')).trim().split('\n').map(JSON.parse)
  assert.deepEqual(log.filter(r=>r.state==='completed').map(r=>r.mode),['project','full'])
  checks.push({projectExport:true,isolatedDownloads:true})
  await say('改成 800 米')
  await ready(2)
  const revisionHint=async expected=>{
    const message=await page.locator('textarea').getAttribute('placeholder')
    assert.match(message,expected)
    assert.match(message,/查看来源/)
    assert.doesNotMatch(message,/\d/)
  }
  await revisionHint(/查询距离/)
  const second=await page.locator('tbody tr').count()
  assert(second>first)
  assert.equal(await page.locator('input[type=range]').count(),1)
  await thumbnailBounds()
  await shot('revision')
  const water=files.map(f=>JSON.parse(f.content).features[0].geometry).find(g=>g.type==='LineString')
  const ys=water.coordinates.map(p=>p[1])
  const required=Math.max(...ys)-Math.min(...ys)+1600
  async function fitted(){
    await page.waitForFunction(height=>{
      const span=document.querySelector('.scale span')
      const pixels=document.querySelector('.scale div')?.getBoundingClientRect().width
      const h=document.querySelector('.preview .canvas')?.clientHeight
      const distance=parseFloat(span?.textContent||'')*(span?.textContent?.includes('千米')?1000:1)
      return h && pixels && (h-2)*distance/pixels>=height
    },required)
  }
  await fitted()
  await page.setViewportSize({width:840,height:620})
  await page.locator('.drawer').waitFor({state:'hidden'})
  await fitted()
  assert.equal(await page.locator('.compare input').inputValue(),'50')
  assert.match(await page.locator('.compare').innerText(),/改前\s*第 1 版\s*改后\s*第 2 版/)
  await shot('revision-narrow')
  await page.setViewportSize({width:1366,height:768})
  await page.locator('.drawer').waitFor()
  await fitted()
  checks.push({first,second,zoneFits:true})
  await say('改成 500 米')
  await say('等等，只算东边那片')
  await visibleText(page,'.mapname','东侧',contentBudget)
  assert.match(await page.locator('.mapname').innerText(),/500/)
  assert((await page.locator('tbody tr').count())<first)
  await shot('east')
  assert.equal(await mapScripts(),1)
  await finishWindow()
  const movedProject=join(root,'异地副本','河岸 复核.smartapp')
  await cp(join(root,'projects','SmartApp.smartapp'),movedProject,{recursive:true})
  await start()
  await page.locator('.card').waitFor()
  await page.locator('.preview .canvas canvas').first().waitFor()
  await visibleText(page,'.mapname','东侧',contentBudget)
  assert.equal(await mapScripts(),1)
  await say('把刚才那张图的标题改成水源保护区')
  await visibleText(page,'.mapname','水源保护区',contentBudget)
  await shot('resume')
  await say('用示例数据试试')
  await visibleText(page,'.mapname','水源周边地块',contentBudget)
  assert.equal(await page.locator('tbody tr').count(),first)
  await shot('sample')
  await page.emulateMedia({forcedColors:'active',colorScheme:'dark'})
  const legend=await page.locator('.legend').evaluate(el=>({
    forced:matchMedia('(forced-colors: active)').matches,
    system:getComputedStyle(el).forcedColorAdjust,
    colors:Array.from(el.querySelectorAll('i'),node=>getComputedStyle(node).backgroundColor)
  }))
  assert.deepEqual(legend,{forced:true,system:'auto',colors:['rgb(220, 102, 69)','rgb(114, 189, 240)']})
  await shot('contrast-parcels')
  await page.emulateMedia({forcedColors:'none',colorScheme:'light'})
  assert.equal(await page.locator('.legend .orange').evaluate(el=>getComputedStyle(el).outlineStyle),'none')
  await newChat()
  await page.locator('.navigation button').nth(1).click()
  await page.locator('.card').waitFor()
  await page.locator('.navigation button').nth(2).click()
  await page.locator('main.blank').waitFor()
  await page.keyboard.press('Control+k')
  await page.locator('.search input').fill('水源')
  assert.equal(await page.locator('.recent button').count(),1)
  await page.keyboard.press('Escape')
  // Playwright otherwise forces a light renderer even on dark Windows.
  await page.emulateMedia({colorScheme:null})
  await app.evaluate(({nativeTheme})=>{nativeTheme.themeSource='dark'})
  await page.waitForFunction(()=>getComputedStyle(document.documentElement).backgroundColor==='rgb(27, 27, 27)')
  await shot('dark')
  await app.evaluate(({nativeTheme})=>{nativeTheme.themeSource='light'})
  await page.waitForFunction(()=>getComputedStyle(document.documentElement).backgroundColor==='rgb(255, 255, 255)')
  checks.push({darkAndLight:true})
  await drag(files)
  await page.locator('.overview p').filter({hasText:'164 个面要素'}).waitFor()
  assert.equal(await page.locator('.overview p').count(),2)
  assert.match(await page.locator('.overview').innerText(),/EPSG:4547.*范围/)
  assert.equal(await page.locator('.response').count(),0)
  await shot('attachments')
  await say('这份数据有什么问题')
  await page.locator('.overview').waitFor({state:'detached'})
  await visibleSoon(page.getByText(/未发现常见/))
  await page.getByText('检查记录').click()
  await shot('inspect')
  await say('查水源附近的地块')
  await visibleSoon(page.locator('.options'))
  await shot('question')
  await say('500 米')
  await ready(1)
  await say('我要那个缓冲区分析')
  await ready(2)
  await page.locator('.preview').getByText('覆盖区域').waitFor()
  assert.equal(await page.locator('thead th').count(),5)
  await page.locator('.table summary').click()
  assert.match(await page.locator('.card small').innerText(),/核对 164 块，73 块有覆盖/)
  assert.match(await page.locator('.table summary').innerText(),/地块明细 · 164/)
  checks.push({coverageCounts:true})
  await parcelColumns(true,2,'全部',164,73)
  checks.push({parcelCsvColumns:true})
  await shot('buffer')
  await say('改成800米')
  await ready(3)
  assert.equal(await page.locator('thead th').count(),5)
  await say('撤销')
  await ready(2)
  assert.equal(await mapScripts(),1)
  await say('重做')
  await ready(3)
  assert.equal(await mapScripts(),1)
  checks.push({mapReused:true})
  await say('这张图是怎么来的？')
  const historyList=page.locator('.lineage')
  await historyList.waitFor()
  assert.equal(await historyList.locator('li').count(),3)
  assert.match(await historyList.locator('li').last().innerText(),/800 米/)
  assert.equal(await historyList.locator('details:not(.origins)').count(),1)
  assert.equal(await historyList.locator('.origins').count(),3)
  await historyList.locator('details:not(.origins) summary').click()
  assert.equal(await historyList.locator('code').count(),2)
  assert.match(await historyList.locator('code').first().innerText(),/^[a-f0-9]{64}$/)
  await shot('lineage')
  await historyList.locator('button').first().click()
  await visibleText(page,'.mapname','第 1 版',contentBudget)
  await historyList.locator('button').last().click()
  await visibleText(page,'.mapname','第 3 版',contentBudget)
  await say('改成900米')
  await ready(4)
  await page.locator('.preview').getByText('覆盖区域').waitFor()
  await visibleText(page,'.mapname','900 米',contentBudget)
  checks.push({lineageVersions:3,sourceHashes:2,resumeFromPreview:true})
  await say('撤销')
  await ready(3)
  await say('改成850米')
  await ready(5)
  {
    const comparison=page.locator('.compare input')
    assert.match(await page.locator('.compare').innerText(),/改前\s*第 3 版\s*改后\s*第 5 版/)
    assert.equal(await comparison.getAttribute('aria-valuetext'),'改前第 3 版显示 50%，改后第 5 版显示 50%')
    await comparison.press('Home')
    assert.equal(await comparison.getAttribute('aria-valuetext'),'改前第 3 版显示 0%，改后第 5 版显示 100%')
    await comparison.press('End')
    assert.equal(await comparison.getAttribute('aria-valuetext'),'改前第 3 版显示 100%，改后第 5 版显示 0%')
    await comparison.press('Home')
    await comparison.press('ArrowRight')
    assert.equal(await comparison.getAttribute('aria-valuetext'),'改前第 3 版显示 1%，改后第 5 版显示 99%')
    checks.push({branchSlider:true})
  }
  await say('撤销')
  await ready(3)
  await say('查看版本树')
  const versions=page.locator('.branches')
  await versions.waitFor()
  assert.equal(await versions.locator('button').count(),5)
  assert.equal(await versions.locator('svg path').count(),4)
  assert.match(await versions.locator('button').nth(3).innerText(),/其他分支/)
  assert.match(await versions.locator('button').last().innerText(),/可重做/)
  assert.match(await versions.locator('.summary').nth(3).innerText(),/900 米/)
  assert.match(await versions.locator('.summary').nth(4).innerText(),/850 米/)
  await shot('version-tree')
  await versions.locator('button').nth(3).click()
  await visibleText(page,'.mapname','第 4 版',contentBudget)
  await visibleText(page,'.mapname','900 米',contentBudget)
  checks.push({treeNodes:5,detachedPreview:true})
  await page.locator('[data-control=layers]').first().click()
  await page.locator('.layers input').first().uncheck()
  await page.locator('[data-control=expand]').click()
  await page.locator('main.full').waitFor()
  await page.locator('[data-control=close_preview]').click()
  await newChat()
  const longShape=desktopInputs.longShape
  await drag(longShape)
  await say('500米')
  await visibleSoon(page.locator('.options button').filter({hasText:'水源'}))
  await page.setViewportSize({width:840,height:620})
  await visibleSoon(page.locator('.options button').filter({hasText:'ˮԴ'}))
  const choicesFit=await page.locator('.options button').evaluateAll(nodes=>nodes.length===2&&nodes.every(n=>
    n.scrollWidth<=n.clientWidth+1&&n.getBoundingClientRect().right<=window.innerWidth+1))
  assert.ok(choicesFit)
  await shot('encoding-long')
  await page.locator('.options button').filter({hasText:'水源'}).click()
  await ready(1)
  await page.setViewportSize({width:1366,height:768})
  checks.push({longEncoding:true})
  await newChat()
  const unicodeShape=desktopInputs.unicodeShape
  await drag(unicodeShape)
  await page.locator('.overview p').filter({hasText:'GB18030'}).waitFor()
  await shot('shp-gb18030')
  await say('检查数据')
  await visibleSoon(page.getByText(/未发现常见/))
  await page.getByText('检查记录').click()
  await visibleSoon(page.getByText(/GB18030/).last())
  checks.push({shpExtendedChinese:true})
  await newChat()
  const shapeFiles=desktopInputs.shapeFiles
  await drag(shapeFiles)
  await say('500米')
  await visibleSoon(page.locator('.options'))
  await shot('encoding')
  await page.locator('.options button').filter({hasText:'GBK'}).click()
  await ready(1)
  assert.equal(await page.locator('tbody tr').count(),1)
  await say('查看来源')
  await page.locator('.lineage details:not(.origins) summary').first().click()
  await visibleSoon(page.locator('.lineage').filter({hasText:'GBK · 用户指定 · EPSG:4547'}))
  assert.match(await page.locator('.lineage').last().innerText(),/4 个配套文件/)
  await shot('shape-source')
  checks.push({shapeFileReading:true})
  await say('地块0的距离是多少')
  const shapeDistance=page.locator('article .answer').last()
  await shapeDistance.filter({hasText:'最近距离为 500 米'}).waitFor()
  assert.match(await shapeDistance.innerText(),/第 1 份文件“水源\.shp”中的第 1 个地物/)
  await page.locator('.mapname .locatedParcel').filter({hasText:'500 米'}).waitFor()
  await shot('shape-distance')
  checks.push({shapeDistance:true})
  await newChat()
  await drag(shapeFiles)
  await say('这份数据有什么问题')
  await visibleSoon(page.getByText(/乱码.*原文件/))
  await visibleSoon(page.locator('.options button').filter({hasText:'GBK'}))
  await shot('inspect-choice')
  await page.locator('.options button').filter({hasText:'GBK'}).click()
  await visibleSoon(page.getByText(/未发现常见/))
  await page.getByText('检查记录').last().click()
  await visibleSoon(page.getByText(/按 GBK 读取/).last())
  await shot('inspect-again')
  await say('500 米')
  await ready(1)
  assert.equal(await page.locator('tbody tr').count(),1)
  checks.push({inspectAfterChoice:true})
  await newChat()
  const positions=[[114,30],[114.003,30.002],[114.006,30.0005],[114.004,30.005],[114.001,30.004]]
  await drag([{name:'测点.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},
      features:positions.map((coordinates,i)=>({type:'Feature',id:'P0'+(i+1),properties:{},geometry:{type:'Point',coordinates}}))
  })}])
  await say('这批坐标转成 2000 三度带 114 度')
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4547',contentBudget)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').count(),positions.length)
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'500000.0000')
  await shot('projection')
  const csv=await readCsv()
  assert.equal(csv.split('\r\n').length,positions.length+1)
  assert.match(csv,/"P01","500000","3320113\.3978\d+","EPSG:4490","EPSG:4547"/)
  const prefixHint=async withPrefix=>{
    const message=await page.locator('textarea').getAttribute('placeholder')
    assert.match(message,withPrefix?/去掉带号/:/加带号/)
    assert.doesNotMatch(message,withPrefix?/加带号/:/去掉带号/)
  }
  await prefixHint(false)
  checks.push({projectedPoints:positions.length,csvChecked:true})
  await say('加带号')
  await ready(2)
  assert.equal(await page.locator('input[type=range]').count(),0)
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).textContent(),'38500000.0000')
  await say('查看来源')
  await prefixHint(true)
  const coordinateSources=page.locator('.lineage .origins').last()
  await coordinateSources.locator('summary').click()
  const originSummary=await coordinateSources.innerText()
  assert.match(originSummary,/第 1 条消息.*114 度/)
  assert.match(originSummary,/第 2 条消息.*加带号/)
  assert.match(originSummary,/原始点坐标系.*EPSG:4490/)
  await shot('projection-origins')
  await newChat()
  const transferPoints=desktopInputs.transferPoints
  await drag(transferPoints)
  await say('换带到六度带，加带号')
  await responseText('六度带的第 20 带')
  const sixChoice=page.locator('.options button').filter({hasText:'中央经线 117°'})
  await sixChoice.waitFor()
  await shot('six-choice')
  await sixChoice.click()
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4498',contentBudget)
  assert.match(await readCsv(),/"EPSG:4547","EPSG:4498"/)
  await prefixHint(true)
  await say('去掉带号')
  await ready(2)
  await visibleText(page,'.mapname','EPSG:4509',contentBudget)
  await say('查看来源')
  await page.locator('.lineage .origins').last().locator('summary').click()
  assert.match(await page.locator('.lineage .origins').last().innerText(),/分带宽度.*6°/)
  await prefixHint(false)
  await shot('six-degree')
  await say('撤销')
  await visibleText(page,'.mapname','EPSG:4498',contentBudget)
  await prefixHint(true)
  await shot('prefix-restored')
  await say('重做')
  await visibleText(page,'.mapname','EPSG:4509',contentBudget)
  await prefixHint(false)
  checks.push({prefixHints:true})
  await say('换带到三度带114度')
  await ready(3)
  await visibleText(page,'.mapname','EPSG:4547',contentBudget)
  checks.push({sixDegreeZone:20,hasPrefix:true,backToThree:true})
  await newChat()
  const planePoints=[[38500000,3320113.3978450196],[38500289.453,3320335.1066],[38500578.9148,3320168.8392]]
  await drag([{name:'三度带点表.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4526'}},
      features:planePoints.map((coordinates,i)=>({type:'Feature',id:'K0'+(i+1),properties:{},geometry:{type:'Point',coordinates}}))
  })}])
  await say('这批坐标转成2000坐标')
  await page.locator('.options button').filter({hasText:'经纬度'}).click()
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4490',contentBudget)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'114.000000000')
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(2).innerText(),'30.000000000')
  assert.match(await page.locator('.scale span').innerText(),/度$/)
  const geoCsv=await readCsv()
  assert.match(geoCsv,/经度（度）.*纬度（度）/)
  assert.match(geoCsv,/"EPSG:4526","EPSG:4490"/)
  await shot('geographic')
  await say('转成2000三度带')
  const meridian=page.locator('.options button').filter({hasText:'中央经线 114°'})
  await meridian.waitFor()
  await shot('meridian')
  await meridian.click()
  await ready(2)
  await visibleText(page,'.mapname','EPSG:4547',contentBudget)
  assert.equal(await page.locator('input[type=range]').count(),0)
  assert.match(await page.locator('.scale span').innerText(),/米$/)
  checks.push({geographicPoints:planePoints.length,geographicCsv:true,bandChoice:true})
  await newChat()
  await say('武汉用什么坐标系')
  await responseText('仅凭地名')
  await drag([{name:'勘测点.csv',content:'点号,经度,纬度,EPSG\n01,114.31,30.54,4490\n02,114.33,30.55,4490'}])
  await say('推荐投影')
  await visibleSoon(page.locator('.options button').filter({hasText:'EPSG:4526'}))
  assert.equal(await page.locator('.options button').count(),2)
  assert.equal(await page.locator('.card').count(),0)
  await shot('projection-choice')
  await page.locator('.options button').filter({hasText:'EPSG:4526'}).click()
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4526',contentBudget)
  checks.push({projectionAdvice:true,noLocationGuess:true})
  await say('转成 CGCS2000 自定义三度带，中央经线 114.25 度，东加常数 700000 米，北加常数 -1200 米')
  await ready(2)
  await visibleText(page,'.mapname','114.25°',contentBudget)
  const localCsv=await readCsv()
  assert.match(localCsv,/WKT2/)
  assert.match(localCsv,/PROJCRS\[/)
  assert.doesNotMatch(localCsv,/EPSG:null/)
  await revisionHint(/东加常数/)
  await say('东加常数改为710000米')
  await ready(3)
  await visibleText(page,'.mapname','710000 米',contentBudget)
  await say('查看来源')
  const localSources=page.locator('.lineage .origins').last()
  await localSources.locator('summary').click()
  assert.match(await localSources.innerText(),/第 5 条消息.*710000/)
  assert.doesNotMatch(await page.locator('main').innerText(),/EPSG:null/)
  await shot('custom-projection')
  await say('中央经线比例因子改为1.000025')
  await ready(4)
  await visibleText(page,'.mapname','比例因子 1.000025',contentBudget)
  const scaledCsv=await readCsv()
  assert.match(scaledCsv,/1\.000025/)
  await shot('custom-scale')
  await say('撤销')
  await ready(3)
  await say('抵偿面椭球高300米，按纬度30度的高斯平均曲率半径')
  await ready(5)
  await visibleText(page,'.mapname','抵偿面椭球高 300 米',contentBudget)
  await visibleSoon(page.locator('.response').last().filter({hasText:'近似设置比例'}))
  await shot('custom-surface')
  checks.push({customGrid:true,wktCsv:true,offsetRevision:true,explicitScale:true})
  await newChat()
  await drag([{name:'手簿.csv',content:'id,x,y\r\n001,3320113.397845,500000\r\n002,3320335.1066,500289.453'}])
  await page.locator('.overview .issue').filter({hasText:'X、Y'}).waitFor()
  await say('转成经纬度')
  await page.locator('.options button').filter({hasText:'X 是北'}).click()
  await visibleSoon(page.getByText(/没有标注原始坐标系/))
  await shot('csv-source')
  await say('EPSG:4547')
  await ready(1)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').count(),2)
  assert.equal(await page.locator('tbody tr').first().locator('td').first().innerText(),'001')
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'114.000000000')
  await shot('csv-points')
  await newChat()
  await drag([{name:'导出的经纬度.csv',content:geoCsv}])
  await say('投影到 EPSG:999999')
  await visibleSoon(page.getByText(/请指定一个可用的目标坐标系/))
  assert.equal(await page.locator('.card').count(),0)
  await say('请将这批测点投影至 EPSG：4547')
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4547',contentBudget)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').count(),planePoints.length)
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'500000.0000')
  await say('EPSG:4526，不加带号')
  await visibleSoon(page.getByText(/编号与带号要求矛盾/))
  assert.equal(await page.locator('.card').count(),1)
  await say('采用三度带第三十八带，加带号')
  await ready(2)
  await visibleText(page,'.mapname','EPSG:4526',contentBudget)
  await shot('target-code')
  checks.push({invalidTarget:true,conflictingPrefix:true,chineseZone:true})
  await drag([{name:'错行.csv',content:'id,E,N,EPSG\n001,500000,3320000,4547\n001,500000,3320000,4547\n003,bad,3320000,4547'}])
  await say('检查数据')
  await visibleSoon(page.locator('.problems li').filter({hasText:'第 4 行'}))
  assert.equal(await page.locator('.problems li').count(),2)
  await ready(2)
  checks.push({csvReimport:planePoints.length,csvSourcePrompt:true,csvInvalidRows:2})
  await newChat()
  const scenes=desktopInputs.scenes
  await drag([scenes[0]])
  await page.locator('.suggestions button').filter({hasText:'B04'}).click()
  await visibleSoon(page.getByText(/B04 在第 3 层，B08 在第 2 层/))
  await shot('bands')
  await drag([scenes[1]])
  await say('识别红光和近红外')
  await visibleSoon(page.locator('.response p').filter({hasText:'红光和近红外分别在第几层'}))
  const unknown=page.locator('.bands').last()
  assert.equal(await unknown.locator('tbody tr').count(),4)
  assert.match(await unknown.locator('tbody tr').first().innerText(),/304/)
  const mini=unknown.locator('canvas')
  assert.equal(await mini.count(),4)
  const alpha=await mini.evaluateAll(nodes=>nodes.map(c=>Array.from(c.getContext('2d').getImageData(0,0,c.width,c.height).data).filter((v,i)=>i%4===3&&v).length))
  assert.deepEqual(alpha,[304,306,306,0])
  const previewBox=await unknown.locator('.scroll').evaluate(scroller=>{
    const title=scroller.querySelector('th:nth-child(3)').getBoundingClientRect()
    const mid=title.x+title.width/2
    return {visible:scroller.scrollHeight<=scroller.clientHeight,
      centered:Array.from(scroller.querySelectorAll('canvas')).every(node=>{
        const box=node.getBoundingClientRect()
        return Math.abs(box.x+box.width/2-mid)<=1
      })}
  })
  assert.deepEqual(previewBox,{visible:true,centered:true})
  await shot('band-stats')
  await say('红光第3层，近红外第1层')
  await visibleSoon(page.getByText(/红光在第 3 层，近红外在第 1 层/))
  checks.push({labelPair:[3,2],validPixels:304,userPair:[3,1]})
  await newChat()
  const raster=desktopInputs.raster
  await drag([raster])
  await say('检查这张影像')
  await visibleSoon(page.locator('.response p').filter({hasText:'像元大小 10 × 10 米'}))
  const checked=page.locator('.bands').last()
  assert.equal(await checked.locator('tbody tr').count(),2)
  assert.match(await checked.locator('tbody tr').first().innerText(),/17920/)
  assert.equal(await page.locator('.card').count(),0)
  await shot('raster-check')
  checks.push({rasterCheck:true,validPerLayer:17920})
  await say('算一下这张影像的植被指数，出张图')
  await ready(1)
  await visibleText(page,'.mapname','EPSG:4547',contentBudget)
  await page.locator('.table summary').click()
  await page.locator('.ndvi-scale').waitFor()
  await page.waitForFunction(()=>{
    const c=document.querySelector('.preview .canvas canvas')
    if(!c)return false
    const bytes=c.getContext('2d').getImageData(0,0,c.width,c.height).data
    return bytes.some((x,i)=>i%4===3&&x>0)
  })
  const roleTable=page.locator('.ndviRoles')
  assert.deepEqual(await roleTable.locator('tbody tr').allTextContents(),['红光第 2 层文件标注','近红外第 1 层文件标注'])
  await shot('ndvi')
  const gridRows=page.locator('.validity tbody tr')
  assert.equal(await gridRows.count(),6)
  assert.match(await page.locator('.readback').innerText(),/1 份 GeoTIFF.*17920 个像元/)
  assert.match(await gridRows.first().innerText(),/有效像元\s+17920\s+1792000\s+100%/)
  await gridRows.last().scrollIntoViewIfNeeded()
  await shot('ndvi-validity')
  const captureExport=selector=>page.evaluate(async selector=>{
    const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click
    let resolve,fail
    const result=new Promise((ok,bad)=>{resolve=ok;fail=bad})
    const timer=setTimeout(()=>fail(Error('Download timed out')),5000)
    try{
      let blob
      URL.createObjectURL=file=>{blob=file;return create.call(URL,file)}
      HTMLAnchorElement.prototype.click=function(){resolve({name:this.download,size:blob.size,type:blob.type})}
      document.querySelector(selector).click()
      return await result
    }finally{
      clearTimeout(timer);URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click
    }
  },selector)
  const exportInfo=await captureExport('[data-control=result_export]')
  assert.equal(exportInfo.type,'image/tiff')
  assert.match(exportInfo.name,/NDVI.*\.tif$/)
  assert(exportInfo.size>1000)
  await say('打包植被指数')
  await visibleSoon(page.locator('button.exportChecks'))
  const ndviZip=await captureExport('button.exportChecks')
  assert.equal(ndviZip.name,'SmartApp-NDVI-v1.zip')
  assert.equal(ndviZip.type,'application/zip')
  assert(ndviZip.size>exportInfo.size)
  await shot('ndvi-archive')
  checks.push({ndviArchive:ndviZip.size})
  await say('把标题改成测区植被指数')
  await ready(2)
  await visibleText(page,'.mapname','测区植被指数',contentBudget)
  checks.push({rasterBytes:exportInfo.size,ndvi:true})
  await newChat()
  await drag([raster])
  await say('计算NDVI，红光第1层，近红外第2层')
  await visibleSoon(page.locator('.problems li').filter({hasText:'红光第 2 层'}))
  assert.equal(await page.locator('.card').count(),0)
  await say('已核对产品说明，计算NDVI，红光第1层，近红外第2层')
  await ready(1)
  await page.locator('.table summary').click()
  await roleTable.waitFor()
  assert.deepEqual(await roleTable.locator('tbody tr').allTextContents(),['红光第 1 层用户指定第 2 层','近红外第 2 层用户指定第 1 层'])
  await roleTable.scrollIntoViewIfNeeded()
  await shot('band-review')
  checks.push({reviewedBands:true,originalLabels:true})
  await newChat()
  const unlabelled=desktopInputs.unlabelled
  await drag([unlabelled])
  await say('求 NDVI，红光第２波段')
  await visibleSoon(page.getByText(/已记下红光在第 2 层。近红外在第几层/))
  assert.equal(await page.locator('.card').count(),0)
  await shot('missing-nir')
  await say('近红外第1层')
  await ready(1)
  await page.locator('.ndvi-scale').waitFor()
  await say('查看来源')
  const answers=page.locator('.lineage .origins')
  await answers.locator('summary').click()
  const answersText=await answers.innerText()
  assert.match(answersText,/第 1 条消息.*红光第２波段/)
  assert.match(answersText,/第 2 条消息.*近红外第1层/)
  await shot('ndvi-origins')
  {
    await say('标题改成试验地植被')
    await ready(2)
    const slider=page.locator('.compare input')
    const title=page.locator('.mapname')
    assert.equal(await slider.inputValue(),'0')
    assert.match(await title.innerText(),/试验地植被.*第 2 版.*红光第 2 层.*近红外第 1 层/s)
    await slider.press('End')
    assert.match(await title.innerText(),/NDVI.*第 1 版.*修改将应用于第 2 版/s)
    await shot('index-previous-title')
    await assertRasterVisible()
    await say('撤销')
    await slider.waitFor({state:'hidden'})
    await say('重做')
    await visibleSoon(title.filter({hasText:'试验地植被'}))
    assert.equal(await slider.inputValue(),'0')
    assert.doesNotMatch(await title.innerText(),/修改将应用/)
    checks.push({indexTitleHistory:true})
  }
  checks.push({filledMissingNir:true,preservedBothAnswers:true})
  await newChat()
  const misaligned=desktopInputs.misaligned
  await drag(misaligned)
  await say('比较两期影像，第 1 波段，阈值 5')
  const warning=page.locator('.problems li').filter({hasText:'500001'})
  await warning.waitFor()
  assert.match(await warning.innerText(),/2×2.*3×1.*左上角/)
  await shot('pair-grid')
  checks.push({alignmentBeforePixels:true})
  await newChat()
  const pair=desktopInputs.pair
  await drag(pair)
  await say('核对两期影像，第1波段')
  await responseText('未读取像元')
  assert.equal(await page.locator('.card').count(),0)
  await shot('pair-inspection')
  await say('比较两期影像，第 1 波段，阈值 20')
  await ready(1)
  await page.locator('.legend .increase').waitFor()
  await page.locator('.table summary').click()
  const changedArea=()=>page.locator('tbody tr').first().locator('td').last().innerText()
  const area1=Number(await changedArea())
  assert(area1>0)
  const checkRates=async rate=>{
    assert.equal(await page.locator('tr.changeRate td:last-child').innerText(),rate)
    assert.equal(await page.locator('tr.coverageRate td:last-child').innerText(),'94.96%')
  }
  await checkRates('7.97%')
  await shot('change')
  {
    const colors=['rgb(208, 99, 40)','rgb(36, 110, 167)','rgb(192, 201, 202)']
    await contrastLegend(['.increase','.decrease','.stable'],{dark:colors,light:colors})
  }
  await say('阈值改成 5')
  await ready(2)
  await visibleText(page,'.mapname','阈值 5',contentBudget)
  await page.locator('.compare').waitFor()
  if(!await page.locator('tbody tr').first().isVisible())await page.locator('.table summary').click()
  const area2=Number(await changedArea())
  assert(area2>area1)
  await checkRates('26.05%')
  const revisedImage=page.locator('.compare input')
  assert.equal(await revisedImage.inputValue(),'0')
  await shot('change-current')
  await revisedImage.fill('50')
  assert.equal(await revisedImage.inputValue(),'50')
  await shot('change-compare')
  const header=page.locator('.mapname')
  assert.match(await header.innerText(),/改后.*阈值 5.*改前.*阈值 20/s)
  await revisedImage.press('End')
  assert.match(await header.innerText(),/第 1 版.*阈值 20/s)
  assert.doesNotMatch(await header.innerText(),/阈值 5/)
  await revisedImage.press('Home')
  assert.match(await header.innerText(),/第 2 版.*阈值 5/s)
  assert.equal(await gridRows.count(),4)
  assert.match(await page.locator('.readback').innerText(),/2 份 GeoTIFF.*215040 个像元/)
  assert.match(await gridRows.nth(1).innerText(),/仅前期无效\s+2250\s+225000/)
  await gridRows.last().scrollIntoViewIfNeeded()
  await shot('change-validity')
  checks.push({ndviClasses:6,pairClasses:4,gridPercent:true})
  await say('撤销')
  await visibleText(page,'.mapname','阈值 20',contentBudget)
  checks.push({changeArea:[area1,area2],restored:true})
  await say('核对本次对话')
  await responseText(/已核对本次对话的 2 个版本.*2 份影像/)
  await visibleText(page,'.mapname','阈值 20',contentBudget)
  await shot('chat-audit')
  await say('重做')
  await visibleText(page,'.mapname','阈值 5',contentBudget)
  checks.push({auditAllVersions:true,retainedRedo:true})
  await newChat()
  const survey=desktopInputs.survey
  await drag([{name:'公共点.csv',content:survey}])
  await say('这份数据有什么问题')
  await page.locator('.options button').filter({hasText:'X 是东坐标'}).click()
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:'未拟合参数'}))
  assert.equal(await page.locator('.card').count(),0)
  await page.getByText('检查记录').last().click()
  await page.locator('.step p:visible').filter({hasText:'参考点范围'}).waitFor()
  const pairRanges=page.locator('.step p:visible')
  assert.match(await pairRanges.filter({hasText:'源点范围'}).innerText(),/高程 H 40 至 47。/)
  assert.match(await pairRanges.filter({hasText:'参考点范围'}).innerText(),/高程 H 40\.45 至 47\.45。/)
  const examples=page.locator('.step .pairExample:visible')
  assert.equal(await examples.count(),4)
  assert.match(await examples.first().innerText(),/控制点 000/)
  assert.match(await examples.last().innerText(),/检查点 005/)
  assert.match(await examples.first().innerText(),/500000 · 3320000 · 40/)
  await shot('survey-check')
  await examples.last().scrollIntoViewIfNeeded()
  await shot('pair-examples')
  checks.push({pairExamples:4})
  checks.push({surveyCheck:true,fitOnlyAfterRequest:true})
  await say('拟合平面四参数')
  await visibleSoon(page.locator('.response p').filter({hasText:'共同使用的米制投影'}))
  await say('EPSG:4547')
  await page.locator('.options button').filter({hasText:'椭球高'}).click()
  await ready(1)
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:'最大外推距离 100.000 米'}))
  await page.locator('.legend').filter({hasText:'控制点'}).waitFor()
  await page.locator('.fit summary').click()
  await shot('survey-fit')
  await contrastLegend(['.survey-control','.survey-check','.survey-outside'],{
    dark:['rgb(114, 189, 240)','rgb(39, 137, 102)','rgb(222, 103, 53)'],
    light:['rgb(36, 125, 180)','rgb(39, 137, 102)','rgb(222, 103, 53)']
  })
  await page.locator('.residuals summary').click()
  assert.equal(await page.locator('.residuals tbody tr').count(),8)
  assert.match(await page.locator('.residuals tbody tr').nth(6).innerText(),/外推/)
  assert.match(await page.locator('.residuals').innerText(),/凸包面积 480000 平方米.*内部 2 个，边界 1 个，外推 1 个/)
  assert.match(await page.locator('.residuals').innerText(),/检查点最大平面残差 0\.03 米，高程残差绝对值最大 0 米/)
  await shot('survey-residuals')
  const reviewColumns=async(text,spatial,classified)=>{
    // Both fixtures have eight simple point names and no embedded delimiters.
    const [head,...rows]=text.trim().split('\r\n').map(line=>line.split(',').map(v=>v.replace(/^"|"$/g,'')))
    assert.equal(rows.length,8)
    const cells=await page.locator('.residuals table').evaluate(el=>Array.from(el.rows,r=>Array.from(r.cells,c=>c.textContent)))
    const selected=await page.locator('.residuals tr[aria-current=true] td:first-child').allTextContents()
    const headings=cells.shift()
    assert.equal(cells.length,8)
    assert.equal(headings.length,7+Number(spatial)+Number(classified))
    assert.equal(head.includes('三维位置'),classified)
    assert.equal(headings.includes('三维位置'),classified)
    for(const [i,row] of rows.entries()){
      assert.equal(row.length,head.length)
      assert.equal(cells[i].length,headings.length)
      assert.equal(row[0],cells[i][0])
      assert.equal(row[8],cells[i][1])
      if(classified)assert.equal(row[head.indexOf('三维位置')],cells[i][2])
      if(spatial)assert.equal(Number(cells[i].at(-1)),selected.includes(row[0])?Number(row[14]):Number(Number(row[14]).toPrecision(6)))
    }
  }
  const checkCsv=await readCsv()
  await reviewColumns(checkCsv,false,false)
  assert.match(checkCsv,/外推距离/)
  assert.match(checkCsv,/"006","检查点"/)
  await say('导出检查点成果包')
  await visibleSoon(page.locator('.exportChecks'))
  await shot('survey-archive')
  const surveyZip=await captureExport('.exportChecks')
  assert.equal(surveyZip.type,'application/zip')
  assert.equal(surveyZip.name,'SmartApp-survey-v1.zip')
  assert(surveyZip.size>700)
  await say('把标题改成检查点残差')
  await ready(2)
  await visibleText(page,'.mapname','检查点残差',contentBudget)
  await say('撤销')
  await ready(1)
  checks.push({fourParameter:true,independentChecks:4,archive:surveyZip.size,titleUndo:true})
  await newChat()
  const commonPoints=desktopInputs.commonPoints
  await drag([{name:'公共点.csv',content:commonPoints}])
  await page.locator('.overview').filter({hasText:'4 个控制点，4 个检查点'}).waitFor()
  await say('拟合布尔沙七参数，源 EPSG:4547，参考 EPSG:32650，椭球高')
  await visibleSoon(page.getByText(/两种方法的旋转符号相反/))
  assert.equal(await page.locator('.card').count(),0)
  await say('位置矢量法')
  await ready(1)
  await visibleText(page,'.mapname','位置矢量法',contentBudget)
  {
    const original=await page.locator('.promptText').first().innerText()
    const heading=page.locator('.threadTitle b')
    assert.equal(await heading.getAttribute('title'),original)
    assert.equal(await page.locator('.recent button.selected').getAttribute('title'),original)
    assert.equal(await heading.innerText(),original)
    assert(await heading.evaluate(el=>el.getBoundingClientRect().right<=el.nextElementSibling.getBoundingClientRect().left))
  }
  await page.locator('.fit summary').click()
  assert.match(await page.locator('.fit').innerText(),/检查点三维 RMSE/)
  await shot('helmert-fit')
  await page.locator('.fit summary').click()
  await page.locator('.residuals summary').click()
  assert.equal(await page.locator('.residuals tbody tr').count(),8)
  assert.match(await page.locator('.residuals').innerText(),/地心残差长度/)
  assert.match(await page.locator('.residuals tbody tr').nth(4).innerText(),/内部\s+外推/)
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:'平面外推 1 个，三维外推 4 个'}))
  const spatialCsv=await readCsv()
  await reviewColumns(spatialCsv,true,true)
  assert.match(spatialCsv,/地心 X 平移/)
  assert.match(spatialCsv,/平面位置.*平面外推距离.*三维位置/)
  assert.match(spatialCsv,/位置矢量法/)
  assert.match(spatialCsv,/EPSG:32650/)
  assert.match(await page.locator('.residuals').innerText(),/凸包面积 9450000000 平方米.*内部 2 个，边界 1 个，外推 1 个/)
  assert.match(await page.locator('.residuals').innerText(),/最大地心残差长度/)
  await shot('helmert-residuals')
  const peakVisible=field=>page.locator('.residuals tr[aria-current=true]').evaluate((row,field)=>{
    const panel=row.closest('.scroll')
    const left=panel.getBoundingClientRect().left+panel.clientLeft
    const id=row.cells[0].getBoundingClientRect()
    const cell=row.querySelector('[data-field="'+field+'"]')
    const number=cell.getBoundingClientRect()
    const heading=row.closest('table').tHead.rows[0].cells[cell.cellIndex].getBoundingClientRect()
    return id.left>=left-1&&id.right<=number.left+1&&number.right<=left+panel.clientWidth+1&&
      Math.abs(number.left-heading.left)<=1&&Math.abs(number.right-heading.right)<=1
  },field)
  await say('哪个检查点的地心残差长度最大')
  await latestAnswer('检查点“P6”的地心残差长度最大')
  await page.locator('.preview .locatedPoint').filter({hasText:'P6'}).waitFor()
  await page.waitForFunction(()=>document.querySelector('.residuals .scroll').scrollLeft>0)
  assert.equal(await page.locator('.residuals tr[aria-current=true] td').first().innerText(),'P6')
  assert(await peakVisible('spatial'))
  await shot('peak-spatial-column')
  checks.push({peakSpatialColumn:true})
  const spatialAnswer=await page.locator('article .answer').last().innerText()
  const spatialNumber=spatialAnswer.match(/地心残差长度最大，为 ([\d.eE+-]+) 米/)
  assert(spatialNumber)
  const selectedResidual=field=>page.locator('.residuals tr[aria-current=true] td[data-field="'+field+'"]').innerText()
  assert.equal(Number(await selectedResidual('spatial')),Number(spatialNumber[1]))
  assert(await peakVisible('spatial'))
  checks.push({signedPeakRow:true})
  await say('查看来源')
  const fittingOrigins=page.locator('.lineage .origins')
  await fittingOrigins.locator('summary').click()
  const fittingText=await fittingOrigins.innerText()
  assert.match(fittingText,/第 1 条消息.*源 EPSG:4547/)
  assert.match(fittingText,/第 1 条消息.*参考 EPSG:32650/)
  assert.match(fittingText,/第 2 条消息.*位置矢量法/)
  assert.doesNotMatch(fittingText,/position_vector|target_epsg/)
  await shot('helmert-origins')
  checks.push({helmert:true,holdoutCount:4,parameterSources:true})
  await page.locator('.residuals summary').click()
  await say('有几个测点')
  await latestAnswer('8 个测点')
  await say('哪个检查点的地心残差长度最大')
  await latestAnswer('检查点“P6”的地心残差长度最大')
  await page.locator('.preview .locatedPoint').filter({hasText:'P6'}).waitFor()
  assert.equal(await page.locator('.residuals').evaluate(el=>el.open),false)
  await page.locator('textarea').fill('下一步核对高程残差')
  await page.locator('.residuals summary').click()
  await page.locator('.residuals tr[aria-current=true]').waitFor()
  await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
  assert(await page.locator('.residuals tr[aria-current=true]').evaluate(row=>{
    const viewport=row.closest('.log').getBoundingClientRect()
    const heading=row.closest('table').tHead.getBoundingClientRect()
    const line=row.getBoundingClientRect()
    return heading.top>=viewport.top-1&&line.top>=heading.bottom-1&&line.bottom<=viewport.bottom+1
  }),'reopening the earlier result should keep the selected point and headings in view')
  assert(await peakVisible('spatial'))
  assert.equal(await page.locator('textarea').inputValue(),'下一步核对高程残差')
  await shot('peak-table-reopen')
  await page.locator('textarea').fill('')
  checks.push({peakTableReopen:true})
  {
    // Simulate a complete early table without the later hull classification.
    // The API fixture checks the corresponding stored project separately.
    await newChat()
    await page.evaluate(()=>{
      const previous=window.fetch
      window.fetch=async(path,options)=>{
        const reply=await previous(path,options)
        if(!/^\/api\/chats\/[^/]+$/.test(String(path)))return reply
        window.fetch=previous
        const state=await reply.json()
        delete state.current.stats.spaceOutside
        for(const row of state.current.rows)delete row.spacePosition
        return Response.json(state)
      }
    })
    await page.locator('.navigation button').nth(1).click()
    await ready(1)
    await page.locator('.residuals summary').click()
    await reviewColumns(await readCsv(),true,false)
    await shot('survey-legacy-columns')
    checks.push({legacySurveyTable:true})
  }
  {
    const cell=page.locator('.residuals tr[aria-current=true] td[aria-current=true]')
    const confirmReading=async(id,field,name,role)=>{
      const reply=page.locator('article .answer').last()
      await reply.filter({hasText:role+'“'+id+'”的'+name+'为'}).waitFor()
      await page.locator('.preview .locatedPoint').filter({hasText:id}).waitFor()
      const details=page.locator('.residuals')
      if(!await details.evaluate(el=>el.open))await details.locator('summary').click()
      await cell.waitFor({timeout:2300})
      assert.equal(await cell.getAttribute('data-field'),field)
      assert.equal(await details.locator('tr[aria-current=true] td').first().innerText(),id)
      const number=(await reply.innerText()).match(/为 ([\d.eE+-]+) 米/)
      assert(number)
      assert.equal(Number(await cell.innerText()),Number(number[1]))
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
      assert(await peakVisible(field))
    }
    await say('点号P6的东残差是多少米')
    await confirmReading('P6','deltaE','东残差','检查点')
    await page.locator('.residuals summary').click()
    await page.locator('.residuals summary').click()
    const residualPanel=page.locator('.residuals .scroll')
    const stableRow=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    const visibleReading=()=>cell.evaluate(td=>{
      const panel=td.closest('.scroll')
      const view=td.closest('.log').getBoundingClientRect()
      const box=td.getBoundingClientRect(),heading=td.closest('table').tHead.rows[0].cells[td.cellIndex]
      const top=heading.getBoundingClientRect()
      const label=td.parentElement.cells[0]
      const number=document.createRange()
      number.selectNodeContents(td)
      const text=number.getBoundingClientRect()
      return label.innerText==='P6'&&td.textContent.startsWith('-')&&
        getComputedStyle(td).opacity==='1'&&getComputedStyle(heading).opacity==='1'&&
        text.left>=label.getBoundingClientRect().right-1&&
        text.right<=panel.getBoundingClientRect().left+panel.clientWidth+1&&
        top.top>=view.top-1&&box.top>=top.bottom-1&&
        box.bottom<=Math.min(view.bottom,panel.getBoundingClientRect().top+panel.clientHeight)+1
    })
    for(const [width,height] of [[1180,768],[720,768],[820,620],[1366,768]]){
      await page.setViewportSize({width,height})
      await stableRow()
      assert(await visibleReading(),'调整为 '+width+' 像素后应能同时看到 P6、列名和完整东残差')
      if(height===620)await shot('signed-narrow')
    }
    await residualPanel.evaluate(el=>{el.scrollLeft=el.scrollWidth})
    await stableRow()
    const manual=await residualPanel.evaluate(el=>el.scrollLeft)
    assert(manual>0)
    await page.setViewportSize({width:1180,height:768})
    await stableRow()
    assert.equal(await residualPanel.evaluate(el=>el.scrollLeft),manual)
    await page.setViewportSize({width:1366,height:768})
    await page.locator('.residuals summary').click()
    await page.locator('.residuals summary').click()
    await stableRow()
    assert(await visibleReading())
    assert.equal(await page.locator('.preview .locatedPoint').innerText(),'P6')
    await say('测点“P0”的北残差')
    await confirmReading('P0','deltaN','北残差','控制点')
    await newChat()
    await page.locator('.navigation button').nth(1).click()
    await ready(1)
    await confirmReading('P0','deltaN','北残差','控制点')
    await shot('signed-residual')
    const clippedSign=await cell.evaluate(td=>{
      const panel=td.closest('.scroll')
      const row=Array.from(td.closest('table').tBodies[0].rows).find(row=>row.cells[0].textContent==='P4')
      const east=row.querySelector('td[data-field=deltaE]')
      const text=document.createRange()
      text.selectNodeContents(east)
      panel.scrollLeft+=text.getBoundingClientRect().left-row.cells[0].getBoundingClientRect().right+5
      return east.textContent
    })
    assert.equal(clippedSign,'-0.2')
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert(await cell.evaluate(td=>{
      const table=td.closest('table'),row=Array.from(table.tBodies[0].rows).find(row=>row.cells[0].textContent==='P4')
      const east=row.querySelector('td[data-field=deltaE]')
      const title=table.tHead.rows[0].cells[east.cellIndex]
      return getComputedStyle(east).opacity==='0'&&getComputedStyle(title).opacity==='0'&&
        getComputedStyle(td).opacity==='1'
    }),'横向滚动不能把 P4 的东残差 -0.2 显示成 0.2')
    await cell.evaluate(td=>{td.closest('.scroll').scrollLeft=0})
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert(await cell.evaluate(td=>{
      const table=td.closest('table'),row=Array.from(table.tBodies[0].rows).find(row=>row.cells[0].textContent==='P4')
      const east=row.querySelector('td[data-field=deltaE]')
      return east.innerText==='-0.2'&&getComputedStyle(east).opacity==='1'&&
        getComputedStyle(table.tHead.rows[0].cells[east.cellIndex]).opacity==='1'
    }),'滚回后要能重新看到带负号的原数和标题')
    checks.push({signedResidual:true})
  }
  await newChat()
  await drag(files)
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  await say('我要那个缓冲区分析')
  await ready(2)
  {
    await say('只看东侧')
    await ready(3)
    await parcelColumns(true,3,'东侧',84,33)
    assert.match(await page.locator('.card small').innerText(),/核对 84 块，33 块有覆盖/)
    await shot('buffer-table-scope')
    await say('标题改成“东区, 开放地块”')
    await ready(4)
    const named=await readCsv()
    assert.equal(named.split('\r\n').slice(1).filter(line=>line.includes('"东区, 开放地块","500 米","EPSG:4547","第 4 版","东侧"')).length,84)
    await say('撤销')
    await ready(3)
    await newChat()
    await page.locator('.navigation button').nth(1).click()
    await ready(3)
    await parcelColumns(true,3,'东侧',84,33)
    await say('撤销')
    await ready(2)
    await parcelColumns(true,2,'全部',164,73)
    checks.push({parcelScopeReopen:true})
  }
  await newChat()
  await drag([{name:'导航点.csv',content:'点号,经度,纬度,EPSG\n01,114,30,4326\n02,114.01,30.01,4326'}])
  await say('转成 Web 墨卡托')
  await ready(1)
  await visibleText(page,'.mapname','EPSG:3857',contentBudget)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),(6378137*114*Math.PI/180).toFixed(4))
  await shot('web')
  await say('转回 WGS84 经纬度')
  await ready(2)
  await visibleText(page,'.mapname','EPSG:4326',contentBudget)
  assert.match(await readCsv(),/"EPSG:4326","EPSG:4326"/)
  checks.push({webPointRoundtrip:true})
  await newChat()
  await drag([{name:'南区点.csv',content:'点号,经度,纬度,EPSG\n01,153,-33,4326\n=1+1,153.01,-33.01,4326\n\'001,153.02,-33.02,4326'}])
  await say('转成 WGS 84 UTM')
  const south=page.locator('.options button').filter({hasText:'EPSG:32756'})
  await south.waitFor()
  await responseText('56S')
  assert.equal(await page.locator('.card').count(),0)
  await south.click()
  await ready(1)
  await visibleText(page,'.mapname','EPSG:32756',contentBudget)
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'500000.0000')
  assert.match(await readCsv(),/"EPSG:4326","EPSG:32756"/)
  assert.match(await page.locator('.mapname small').innerText(),/UTM 56S/)
  assert.match(await page.locator('textarea').getAttribute('placeholder'),/转回经纬度/)
  assert.match(await readCsv(),/"'=1\+1"/)
  assert.match(await readCsv(),/"''001"/)
  await shot('utm-south')
  await say('转回经纬度')
  await ready(2)
  await visibleText(page,'.mapname','EPSG:4326',contentBudget)
  assert.match(await readCsv(),/"01","153","-33","EPSG:4326","EPSG:4326"/)
  checks.push({utmSuggestion:32756,hemisphere:'S',originalRestored:true})
  await newChat()
  const gpkgFixture=desktopInputs.gpkgFixture
  await drag([gpkgFixture])
  await page.locator('.overview').filter({hasText:'1 个矢量图层'}).waitFor()
  await say('查看图层')
  await responseText('未读取要素')
  await page.getByText('检查记录').click()
  assert.match(await page.locator('details.step').innerText(),/uncovered.*MULTIPOLYGON.*EPSG:4547.*parcel_id/)
  assert.equal(await page.locator('.card').count(),0)
  await shot('gpkg-catalog')
  checks.push({gpkgCatalog:true,readOnlyDirectory:true})
  await say('这些地块有没有重叠')
  await page.locator('.options button').filter({hasText:'使用编号“parcel_id”'}).click()
  await responseText(/已核对 2 个地块.*未发现内部重叠.*EPSG:4547/)
  assert.equal(await page.locator('.card').count(),0)
  await shot('gpkg-parcel-check')
  checks.push({checkedParcelRows:true,noResultVersion:true})
  await newChat()
  const staleParcel=desktopInputs.staleParcel
  await drag([staleParcel])
  await say('检查地块')
  await page.locator('.options button').filter({hasText:'使用编号“parcel_id”'}).click()
  await responseText(/几何包络.*主键.*第 2 行.*超出登记.*实际边界/)
  assert.equal(await page.locator('.card').count(),0)
  await shot('gpkg-extent')
  checks.push({staleBoundsReported:true})
  await newChat()
  const gpkgBatch=desktopInputs.gpkgBatch
  await drag(gpkgBatch)
  await say('学校周边500米缓冲，面积按公顷显示')
  await page.locator('.options button').filter({hasText:'使用图层“田块”'}).click()
  await visibleSoon(page.locator('.options button').filter({hasText:'使用编号“宗地号”'}))
  assert.equal(await page.locator('.card').count(),0)
  await shot('gpkg-id')
  await page.locator('.options button').filter({hasText:'使用编号“宗地号”'}).click()
  await ready(1)
  await responseText(/覆盖 2 个地块.*2 公顷/)
  assert.match(await readCsv(),/"地-001"/)
  await say('查看来源')
  await page.locator('.lineage details:not(.origins) summary').click()
  assert.match(await page.locator('.lineage').innerText(),/图层 田块.*编号字段 宗地号/)
  await shot('gpkg-map')
  checks.push({gpkgLayer:true,gpkgField:true,gpkgIdsInExport:true})
  await say('地块“地-001”的编号用的是哪个字段')
  const chosenParcelField=page.locator('article .answer').last()
  await chosenParcelField.filter({hasText:'“田块”图层，编号字段为“宗地号”'}).waitFor()
  assert.match(await chosenParcelField.innerText(),/按主键“fid”升序排列，它在第 1 行/)
  await page.locator('.mapname .locatedParcel').filter({hasText:'“地-001”'}).waitFor()
  await shot('gpkg-identifier')
  checks.push({gpkgIdentifier:true})
  await newChat()
  const badFields=desktopInputs.badFields
  await drag([gpkgBatch[0],badFields])
  await say('学校周边500米缓冲，面积按公顷显示')
  await page.locator('.options button').filter({hasText:'使用编号“乡镇”'}).click()
  await visibleSoon(page.locator('.problems li').filter({hasText:'第 2 行与第 1 行'}))
  await visibleSoon(page.locator('.options button').filter({hasText:'使用编号“parcel_id”'}))
  assert.equal(await page.locator('.options button').filter({hasText:'使用编号“乡镇”'}).count(),0)
  assert.equal(await page.locator('.card').count(),0)
  await shot('gpkg-retry')
  await page.locator('.options button').filter({hasText:'使用编号“parcel_id”'}).click()
  await ready(1)
  await responseText(/覆盖 2 个地块.*2 公顷/)
  assert.match(await readCsv(),/"001"/)
  checks.push({gpkgRetry:true,keptOriginalRequest:true})
  await newChat()
  const siteBatch=desktopInputs.siteBatch
  siteBatch[0].content=Buffer.from(siteBatch[0].content,'base64').toString('utf8')
  await drag(siteBatch)
  await say('学校周边500米缓冲，面积按公顷显示')
  await page.locator('.options button').filter({hasText:'选择列“测站编码”'}).click()
  await responseText(/哪一列是东坐标/)
  await shot('site-columns')
  await page.locator('.options button').filter({hasText:'选择列“横距”'}).click()
  await responseText(/哪一列是北坐标/)
  await page.locator('.options button').filter({hasText:'选择列“纵距”'}).click()
  await ready(1)
  await responseText(/覆盖 1 个地块.*1 公顷/)
  await say('查看来源')
  await page.locator('.lineage details:not(.origins) summary').click()
  assert.match(await page.locator('.lineage').innerText(),/点号 测站编码.*东向 横距.*北向 纵距/)
  assert.match(await page.locator('.lineage').innerText(),/读取 1 个点，未参与坐标计算的列数为 1/)
  {
    const {createHash}=await import('node:crypto')
    const sha=text=>createHash('sha256').update(text).digest('hex')
    const csvSource=page.locator('.lineage .file').filter({hasText:siteBatch[0].name})
    const utf8=siteBatch[0].content.replace(/^\uFEFF/,'')
    const normalized='id,x,y\n001,500000,3300000'
    assert.deepEqual(await csvSource.locator('code').allTextContents(),[siteBatch[0].content,utf8,normalized].map(sha))
    const sourceText=await csvSource.innerText()
    assert(sourceText.includes('UTF-8 文本 · '+Buffer.byteLength(utf8)+' 字节'))
    assert(sourceText.includes('点号、东、北三列 · '+Buffer.byteLength(normalized)+' 字节'))
    assert(!sourceText.includes('保留,原文'))
    assert(await csvSource.evaluate(el=>el.scrollWidth<=el.clientWidth))
    checks.push({pointDigests:true})
  }
  await shot('site-sources')
  checks.push({siteColumns:true,checkedColumnSources:true})
  await say('地块0离学校多远')
  const schoolDistance=page.locator('article .answer').last()
  await schoolDistance.filter({hasText:'到学校的最近距离为 0 米'}).waitFor()
  assert.match(await schoolDistance.innerText(),/第 1 份文件“学校\.csv”中的第 1 个地物/)
  await page.locator('.mapname .locatedParcel').filter({hasText:'“0”'}).waitFor()
  await shot('table-distance')
  checks.push({tableDistance:true})
  await newChat()
  await drag([siteBatch[1],{name:'核对.csv',content:'北坐标,点号,东坐标,备注\n3300000,Q,待查,样例\n3300010,,500030,样例'}])
  const csvBuffer='用 CSV 点表做 240 米缓冲区，与地块相交并统计覆盖面积。'
  await say(csvBuffer)
  await visibleSoon(page.locator('.problems li').filter({hasText:'第 3 行'}))
  assert.equal(await page.locator('.card').count(),0)
  await drag([siteBatch[1],{name:'新表.csv',content:'北坐标,点号,东坐标,备注\n3300000,Q,500000,样例\n3300010,R,500030,样例'}])
  await say(csvBuffer)
  await responseText('没有标注原始坐标系')
  await say('EPSG:4547')
  await ready(1)
  await visibleText(page,'.mapname','240 米',contentBudget)
  await say('查看来源')
  await page.locator('.lineage details:not(.origins) summary').click()
  assert.match(await page.locator('.lineage').innerText(),/点号 点号.*东向 东坐标.*北向 北坐标/)
  assert.match(await page.locator('.lineage').innerText(),/读取 2 个点，未参与坐标计算的列数为 1/)
  await shot('csv-buffer-source')
  await say('半径改成120米')
  await ready(2)
  await visibleText(page,'.mapname','120 米',contentBudget)
  checks.push({csvBuffer:true,wrongRowsBlocked:true,sourceAfterCorrection:true})
  await newChat()
  const malformed='{"type":"FeatureCollection","features":[],"features":[]}'
  await drag([{name:'字段核对.geojson',content:malformed}])
  await page.locator('.overview .issue').filter({hasText:'重复字段'}).waitFor()
  await say('检查数据')
  await responseText('重复字段')
  assert.equal(await page.locator('.card').count(),0)
  await shot('duplicate-fields')
  await newChat()
  checks.push({duplicateFields:true,escapedIdentifiers:true})
  const idSet=desktopInputs.idSet
  const collision=JSON.parse(idSet[1].content)
  collision.features[1].id='1'
  await drag([idSet[0],{name:idSet[1].name,content:JSON.stringify(collision)}])
  await say('水源附近800米缓冲')
  await visibleSoon(page.locator('.problems li').filter({hasText:'第 1 个要素使用了顺序编号'}))
  assert.equal(await page.locator('.card').count(),0)
  await shot('parcel-id-conflict')
  await drag(idSet)
  await page.locator('.overview').filter({hasText:'按原文件顺序临时编号'}).waitFor()
  await say('水源附近800米缓冲')
  await ready(1)
  assert.match(await readCsv(),/"1"/)
  checks.push({parcelIdConflict:true,temporaryIdsDisclosed:true})
  await newChat()
  const crossingSet=desktopInputs.crossingSet
  await drag(crossingSet)
  await page.locator('.overview .issue').filter({hasText:'自相交'}).waitFor()
  await say('水源附近800米缓冲')
  await visibleSoon(page.locator('.problems li').filter({hasText:/第 2 个要素.*自相交/}))
  assert.equal(await page.locator('.card').count(),0)
  assert.doesNotMatch(await page.locator('.problems').innerText(),/3300|5000|隐私编号/)
  await shot('parcel-geometry')
  checks.push({locatedSelfIntersection:true,hiddenRawCoordinates:true})
  await newChat()
  const mislabelled=JSON.parse(files[0].content)
  mislabelled.crs.properties.name='EPSG:4526'
  await drag([{name:'带号核对.geojson',content:JSON.stringify(mislabelled)},files[1]])
  await say('离水源 500 米以内的地块有哪些')
  const detail=page.locator('.problems li').last()
  await detail.waitFor()
  assert.match(await detail.innerText(),/带号核对.geojson.+EPSG:4526.+带号 38/)
  assert.equal(await page.locator('.card').count(),0)
  await shot('layer-prefix')
  await drag(files)
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  checks.push({layerPrefix:true,correctedWithoutOverwrite:true})
  await newChat()
  await drag([files[0],{name:'水渠.geojson',content:files[1].content}])
  await say('水渠两侧做缓冲，半径 300 米，源 EPSG:4547，面积按公顷显示')
  await visibleSoon(page.getByText(/请填写计算投影的 EPSG 编号/))
  assert.equal(await page.locator('.card').count(),0)
  await say('EPSG:4526')
  await ready(1)
  await page.locator('.legend').filter({hasText:'水渠'}).waitFor()
  await visibleSoon(page.locator('.response p').filter({hasText:/公顷.+EPSG:4547.+EPSG:4526/}))
  await revisionHint(/缓冲半径/)
  await shot('buffer-declared')
  await say('改成 450 米')
  await ready(2)
  await visibleText(page,'.mapname','450 米',contentBudget)
  await say('查看来源')
  await visibleSoon(page.locator('.lineage').filter({hasText:'EPSG:4547 → EPSG:4526'}))
  checks.push({declaredBuffer:true,areaUnit:'ha',preservedAfterEdit:true})
  await say('导出未覆盖面')
  await ready(3)
  const gpkg=page.locator('button[data-control=result_export]').filter({hasText:'导出未覆盖面'})
  await gpkg.waitFor()
  await shot('uncovered')
  const readPackage=async element=>element.evaluate(async button=>{
    const create=URL.createObjectURL,click=HTMLAnchorElement.prototype.click
    let timer
    try{
      return await new Promise((resolve,reject)=>{
        let blob
        timer=setTimeout(()=>reject(Error('GeoPackage download timed out')),6000)
        URL.createObjectURL=file=>{blob=file;return create.call(URL,file)}
        HTMLAnchorElement.prototype.click=async function(){
          resolve({name:this.download,header:await blob.slice(0,15).text(),size:blob.size})
        }
        button.click()
      })
    }finally{
      clearTimeout(timer);URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click
    }
  })
  const packageInfo=await readPackage(gpkg)
  assert.equal(packageInfo.header,'SQLite format 3')
  assert.equal(packageInfo.name,'uncovered.gpkg')
  checks.push({uncoveredBytes:packageInfo.size})
  await say('请把覆盖面积换算成平方千米，重新统计')
  await ready(4)
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:'平方公里'}))
  const areaDetails=page.locator('.table').filter({hasText:'地块明细'}).last()
  await areaDetails.locator('summary').click()
  assert.match(await areaDetails.innerText(),/整块面积（平方公里）/)
  assert.match(await areaDetails.innerText(),/覆盖面积（平方公里）/)
  const balance=areaDetails.locator('.balance')
  assert.equal(await balance.locator('dt').count(),5)
  assert.equal(await balance.locator('.raw').filter({hasText:'平方米'}).count(),5)
  assert.equal(await balance.locator('dd').filter({hasText:'平方公里'}).count(),5)
  assert.match(await balance.innerText(),/超出所选地块/)
  const rawAreas=await readCsv()
  assert.match(rawAreas,/整块面积（平方米）.*覆盖面积（平方米）/)
  const squareKm=page.locator('.response .quantity').filter({hasText:'平方公里'}).last()
  await squareKm.waitFor()
  assert.match(await squareKm.innerText(),/^\d+(?:\.\d+)? 平方公里$/)
  assert.equal(await squareKm.evaluate(el=>el.getClientRects().length),1)
  await shot('area-unit')
  await say('撤销')
  await ready(3)
  await page.locator('.table summary').filter({hasText:'公顷'}).waitFor()
  checks.push({displayUnitRevision:true,metricExport:true})
  await say('导出覆盖面')
  await ready(5)
  const positive=page.locator('button[data-control=result_export]').filter({hasText:'导出覆盖面'})
  await positive.waitFor()
  assert.equal(await gpkg.count(),0)
  const areaFile=await readPackage(positive)
  assert.equal(areaFile.name,'coverage.gpkg')
  assert.equal(areaFile.header,'SQLite format 3')
  await shot('coverage')
  await say('撤销')
  await ready(3)
  await gpkg.waitFor()
  await say('打包缓冲区结果')
  await visibleSoon(page.locator('.exportChecks'))
  const bufferZip=await captureExport('.exportChecks')
  assert.equal(bufferZip.name,'SmartApp-buffer-v3.zip')
  assert.equal(bufferZip.type,'application/zip')
  assert(bufferZip.size>areaFile.size)
  await shot('buffer-archive')
  await say('把覆盖面积换算成平方千米，重新统计并导出。')
  await ready(6)
  await page.locator('article:last-of-type .exportChecks').waitFor()
  const revisionZip=await captureExport('article:last-of-type .exportChecks')
  assert.equal(revisionZip.name,'SmartApp-buffer-v6.zip')
  assert.equal(revisionZip.size,bufferZip.size)
  await shot('buffer-revision-zip')
  await say('撤销')
  await ready(3)
  await gpkg.waitFor()
  checks.push({coverageBytes:areaFile.size,restoredComplement:true,archive:bufferZip.size})
  await newChat()
  const guideInput=desktopInputs.guideInput
  await drag(guideInput)
  await say('学校周边100米缓冲，源 EPSG:4490')
  const candidate=page.locator('.options button').filter({hasText:'计算投影 EPSG:4547'})
  await candidate.waitFor()
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:'候选 EPSG:4547'}))
  assert.equal(await page.locator('.card').count(),0)
  await shot('buffer-projection')
  await candidate.click()
  await ready(1)
  await visibleSoon(page.locator('.response > p:visible').filter({hasText:/100 米缓冲区覆盖 1 个地块.*EPSG:4547/}))
  assert.equal(await page.locator('.legend').filter({hasText:'学校'}).count(),1)
  await say('查看来源')
  const bufferSources=page.locator('.lineage .origins')
  await bufferSources.locator('summary').click()
  const sourceText=await bufferSources.innerText()
  assert.match(sourceText,/原始坐标系 · EPSG:4490.*用户指定\s+第 1 条消息.*源 EPSG:4490/)
  assert.match(sourceText,/计算投影 · EPSG:4547.*用户指定\s+第 2 条消息.*计算投影 EPSG:4547/)
  assert.match(sourceText,/半径 · 100 米.*用户指定\s+第 1 条消息.*100米/)
  await shot('buffer-origins')
  checks.push({suggestedProjection:4547,explicitChoice:true,bufferOrigins:true})
  await newChat()
  await drag(guideInput)
  await say('学校周边做缓冲区，源 EPSG:4490，计算投影 EPSG:4547，半径请你来定。')
  await ready(1)
  await say('查看来源')
  const delegatedRadius=page.locator('.lineage .origins')
  await delegatedRadius.locator('summary').click()
  assert.match(await delegatedRadius.innerText(),/半径 · 300 米.*默认值\s+按你的要求采用缓冲区分析预设半径 300 米/)
  await delegatedRadius.getByText(/选择预设的依据.*第 1 条消息.*半径请你来定/).waitFor()
  await shot('delegated-radius')
  checks.push({delegatedRadius:true})
  await newChat()
  await drag(guideInput)
  await say('目标投影采用 EPSG 4547，学校周边一百米缓冲')
  await responseText('源 EPSG 编号')
  await say('源 EPSG:4490 或 4326')
  await responseText('存在多个候选')
  assert.equal(await page.locator('.card').count(),0)
  await say('输入数据坐标系为 ＥＰＳＧ：４４９０')
  await ready(1)
  await say('查看来源')
  const reversedRoles=page.locator('.lineage .origins')
  await reversedRoles.locator('summary').click()
  const reversedText=await reversedRoles.innerText()
  assert.match(reversedText,/原始坐标系 · EPSG:4490.*用户指定\s+第 3 条消息.*输入数据坐标系为 ＥＰＳＧ：４４９０/)
  assert.match(reversedText,/计算投影 · EPSG:4547.*用户指定\s+第 1 条消息.*目标投影采用 EPSG 4547/)
  await shot('crs-roles')
  checks.push({reversedCrsRoles:true,competingCodesRefused:true})
  await newChat()
  await drag(guideInput)
  await say('源 EPSG:4490，计算投影 EPSG:4547，学校周边 ０．２ＫＭ ／ ３００米 做缓冲，按公顷显示')
  const radiusButtons=page.locator('.options button')
  await radiusButtons.first().waitFor()
  assert.deepEqual(await radiusButtons.allTextContents(),['０．２ＫＭ','３００米'])
  assert.equal(await page.locator('.card').count(),0)
  await shot('radius-options')
  await radiusButtons.first().click()
  await ready(1)
  await visibleText(page,'.mapname','200 米',contentBudget)
  await responseText(/200 米缓冲区.*公顷/)
  await say('查看来源')
  const radiusTrace=page.locator('.lineage .origins')
  await radiusTrace.locator('summary').click()
  assert.match(await radiusTrace.innerText(),/半径 · 200 米.*用户指定\s+第 2 条消息.*０．２ＫＭ/)
  checks.push({radiusChoice:true,originalUnits:true,keptAreaUnit:true})
  await newChat()
  const regions=desktopInputs.regions
  await drag(regions)
  assert.match(await page.locator('textarea').getAttribute('placeholder'),/按地块统计/)
  await say('比较两期影像，第 1 波段，阈值 5，按地块统计变化面积')
  await visibleSoon(page.getByText(/地块的源坐标系是什么/))
  await say('EPSG:4547')
  await ready(1)
  await page.locator('.table summary').click()
  await page.locator('table.zonal').waitFor()
  assert.equal(await page.locator('table.zonal tbody tr').count(),3)
  assert.match(await page.locator('table.zonal caption').innerText(),/全图 107520 个像元，地块内 107520 个，地块外 0 个.*100%/)
  assert.match(await page.locator('table.zonal thead').innerText(),/面积覆盖率.*有效像元占比.*有效像元变化率/s)
  const scroller=page.locator('.scroll:has(table.zonal)')
  const coordinates=await scroller.evaluate(el=>{
    const id=el.querySelector('.zonal tbody td')
    const caption=el.querySelector('.zonal caption')
    const left=id.getBoundingClientRect().left
    el.scrollLeft=el.scrollWidth
    return {left,right:id.getBoundingClientRect().left,width:el.clientWidth,caption:caption.getBoundingClientRect().width,scrolled:el.scrollLeft}
  })
  assert.ok(coordinates.scrolled>0&&Math.abs(coordinates.left-coordinates.right)<1)
  assert.ok(coordinates.caption<=coordinates.width+1)
  const metricPosition=await page.locator('.zonal+table').evaluate(el=>{
    const frame=el.parentElement.getBoundingClientRect()
    return {start:el.getBoundingClientRect().left-frame.left,end:frame.right-el.getBoundingClientRect().right}
  })
  assert.ok(metricPosition.start>=-1 && metricPosition.end>=-1)
  assert.match(await page.locator('.card small').last().innerText(),/地块内 .*个变化像元/)
  assert.match(await page.locator('.zonal+table').innerText(),/全图变化面积/)
  const scopeMessage=await page.locator('.response > p').last().innerText()
  assert.match(scopeMessage,/^地块内变化面积为.+全图变化面积为/s)
  assert(scopeMessage.split('。').length<=4)
  await shot('zonal-area')
  await scroller.evaluate(el=>{el.scrollLeft=0})
  const areaSum=await page.locator('table.zonal tbody tr td:last-child').allTextContents()
  assert.equal(areaSum.reduce((a,b)=>a+Number(b),0),area2)
  const parcelLayer=page.locator('.layers input')
  const parcelRow=page.locator('table.zonal tr.focused td:first-child')
  await page.locator('.preview .canvas').first().hover({position:{x:300,y:310}})
  await parcelRow.filter({hasText:'1'}).waitFor()
  await page.locator('table.zonal tbody tr').first().hover()
  await parcelRow.filter({hasText:'0'}).waitFor()
  await shot('change-zonal')
  await page.locator('button[data-control=layers]').click()
  assert.equal(await parcelLayer.count(),1)
  await parcelLayer.uncheck()
  await page.locator('.preview .canvas').first().hover({position:{x:300,y:310}})
  await shot('change-plain')
  assert.equal(await parcelRow.count(),0)
  await parcelLayer.check()
  await page.locator('.preview .canvas').first().hover({position:{x:560,y:300}})
  await parcelRow.filter({hasText:'2'}).waitFor()
  {
    const observe=()=>page.evaluate(async()=>{
      const frame=()=>new Promise(done=>requestAnimationFrame(()=>done()))
      const target=document.querySelector('.preview .canvas .ol-viewport')
      const layer=document.querySelector('.layers input')
      const read=()=>document.querySelector('table.zonal tr.focused td:first-child')?.innerText
      const move=()=>{
        const rect=target.getBoundingClientRect()
        target.dispatchEvent(new PointerEvent('pointermove',{bubbles:true,clientX:rect.left+560,
          clientY:rect.top+300,pointerId:4,pointerType:'mouse',isPrimary:true}))
      }
      await frame();await frame()
      layer.click()
      await Promise.resolve();await Promise.resolve()
      move()
      await frame();await frame()
      const first=read()
      move()
      await frame()
      return {checked:layer.checked,first,second:read()}
    })
    const hidden=await observe()
    const shown=await observe()
    assert.equal(hidden.first,undefined)
    assert.equal(hidden.second,undefined)
    assert.equal(shown.first,'2')
    assert.equal(shown.second,'2')
  }
  checks.push({parcelStats:true,areaSum:area2})
  await say('阈值改为10')
  await ready(2)
  await page.locator('.table summary').last().click()
  await page.locator('table.zonal').waitFor()
  await page.locator('.past').filter({hasText:'第 1 版'}).first().click()
  await page.locator('.viewing').filter({hasText:'正在查看第 1 版'}).waitFor()
  const historical=page.locator('.preview .canvas').first()
  await historical.hover({position:{x:300,y:310}})
  await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
  assert.equal(await parcelRow.count(),0)
  await page.locator('table.zonal tbody tr').first().hover()
  assert.equal(await parcelRow.count(),0)
  await page.locator('.card [data-control=result_open]').click()
  await visibleText(page,'.mapname','第 2 版',contentBudget)
  await historical.hover({position:{x:300,y:310}})
  await parcelRow.filter({hasText:'1'}).waitFor()
  checks.push({zonalPreviewIsolated:true})
  {
    const task='比较两期影像，第 1 波段，阈值 5，按地块统计变化面积'
    for (const clarify of [false,true]) {
      await newChat()
      await drag(regions)
      await say(task+(clarify?'，源 EPSG:4547':'，地块的源坐标系为 EPSG:4547'))
      if(clarify){
        await responseText('这个编号指的是影像还是地块')
        assert.equal(await page.locator('.card,.preview').count(),0)
        await shot('parcel-question')
        await say('宗地坐标系是 ＥＰＳＧ：４５４７')
      }
      await ready(1)
      await page.locator('.table summary').click()
      await page.locator('table.zonal').waitFor()
      assert.deepEqual(await page.locator('table.zonal tbody tr td:last-child').allTextContents(),areaSum)
      assert.equal(await page.locator('.card').count(),1)
      if(clarify)await shot('parcel-answer')
      await say('查看来源')
      const trace=page.locator('.lineage .origins').last()
      await trace.locator('summary').click()
      const words=await trace.innerText()
      assert.match(words,/第 1 条消息.*第 1 波段/)
      assert.match(words,clarify?/第 2 条消息.*ＥＰＳＧ：４５４７/:/第 1 条消息.*EPSG:4547/)
      if(clarify)await shot('parcel-reference')
    }
    checks.push({parcelClarification:true})
  }
  {
    const prefix='比较两期影像，第 1 波段，按地块统计变化面积，地块的源坐标系为 EPSG:4547，阈值 '
    for(const threshold of [5,20]){
      await newChat()
      await drag(desktopInputs.regions)
      await say(prefix+threshold)
      await ready(1)
    }
    await page.keyboard.press('Control+k')
    const search=page.locator('.search input')
    await search.fill('第 1 波段，按地块统计变化面积')
    const matches=page.locator('.recent [role=option]')
    const selection=page.locator('.recent [aria-selected=true]')
    await selection.waitFor()
    await search.press('ArrowDown')
    const id=await selection.getAttribute('id')
    const tails=matches.locator('.titleTail')
    await tails.nth(1).waitFor({timeout:2300})
    assert.deepEqual((await tails.allTextContents()).map(text=>text.split('阈值 ').at(-1)),['20','5'])
    assert.equal(await selection.getAttribute('id'),id)
    assert.equal(await selection.getAttribute('title'),prefix+'5')
    assert.equal(await search.getAttribute('aria-activedescendant'),id)
    assert(await search.evaluate(el=>el===document.activeElement))
    await shot('search-title-tail')
    await search.press('Enter')
    await ready(1)
    await visibleText(page,'.mapname','阈值 5',contentBudget)
    assert.equal(await page.locator('.threadTitle b').getAttribute('title'),prefix+'5')
    checks.push({sameTitleResults:true})
  }
  await newChat()
  const shapePair=desktopInputs.shapePair
  await drag(shapePair)
  await say('比较两期影像，第 1 波段，阈值 5，按地块统计变化面积')
  await page.locator('.options button').filter({hasText:'UTF-8'}).click()
  await ready(1)
  await page.locator('.table summary').click()
  const ids=await page.locator('table.zonal tbody tr td:first-child').allTextContents()
  assert.deepEqual(ids,['东区','地块'])
  await shot('change-shp')
  await say('阈值改为10')
  await ready(2)
  await page.locator('.table summary').last().click()
  assert.equal(await page.locator('table.zonal tbody tr').count(),2)
  await say('查看来源')
  const evidence=page.locator('.lineage .origins').last()
  await evidence.locator('summary').click()
  const originText=await evidence.innerText()
  assert.match(originText,/阈值改为10/)
  assert.match(originText,/第 1 波段/)
  assert.match(originText,/PRJ/)
  assert.match(originText,/默认值/)
  await shot('change-origins')
  checks.push({shpChange:true,parameterSources:true})
  await newChat()
  const zonesPackage=desktopInputs.zonesPackage
  await drag([regions[0],zonesPackage,regions[1]])
  await say('比较两期影像，第 1 波段，阈值 5，按地块统计变化面积')
  await page.locator('.options button').filter({hasText:'使用编号“parcel_id”'}).click()
  await ready(1)
  await page.locator('.table summary').click()
  assert.deepEqual(await page.locator('table.zonal tbody tr td:first-child').allTextContents(),['0','1','2'])
  assert.deepEqual(await page.locator('table.zonal tbody tr td:last-child').allTextContents(),areaSum)
  await shot('change-gpkg')
  await say('查看来源')
  const gpkgSources=page.locator('.lineage .origins').last()
  await gpkgSources.locator('summary').click()
  assert.match(await gpkgSources.innerText(),/GeoPackage.*4547/)
  assert.doesNotMatch(await gpkgSources.innerText(),/PRJ/)
  checks.push({gpkgChange:true,sameParcelAreas:true})
  await newChat()
  const folder=await mkdtemp(join(root,'项目 中文-'))
  const dragFolder=async path=>{
    const session=await page.context().newCDPSession(page)
    try{
      for(const type of ['dragEnter','dragOver','drop'])
        await session.send('Input.dispatchDragEvent',{type,x:560,y:330,
          data:{items:[],files:[path],dragOperationsMask:1}})
    }finally{await session.detach()}
  }
  const inner=join(folder,'资料')
  await mkdir(inner)
  await writeFile(join(inner,files[0].name),files[0].content)
  await writeFile(join(folder,files[1].name),files[1].content)
  await dragFolder(folder)
  await page.locator('.attachments button').nth(1).waitFor()
  assert.equal(await page.locator('.attachments button').count(),2)
  await page.locator('.overview p').nth(1).waitFor()
  await shot('folder')
  checks.push({dropSummary:true,issueBeforeSend:true,readOnly:true})
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  assert.equal(await page.locator('tbody tr').count(),first)
  await newChat()
  const scenesFolder=await mkdtemp(join(root,'两期 影像-'))
  await writeFile(join(scenesFolder,'前期.tif'),'a')
  await writeFile(join(scenesFolder,'后期.tif'),'b')
  await dragFolder(scenesFolder)
  await page.getByRole('alert').filter({hasText:'时相'}).waitFor()
  assert.equal(await page.locator('.attachments button').count(),0)
  await writeFile(join(folder,'空白.txt'),'unsupported')
  await dragFolder(folder)
  await page.getByRole('alert').filter({hasText:'空白.txt'}).waitFor()
  assert.equal(await page.locator('.attachments button').count(),0)
  const splitShape=await mkdtemp(join(root,'散落组件-'))
  await mkdir(join(splitShape,'子目录'))
  await writeFile(join(splitShape,'地块.shp'),'a')
  await writeFile(join(splitShape,'子目录','地块.DBF'),'b')
  await dragFolder(splitShape)
  await page.getByRole('alert').filter({hasText:'不同目录'}).waitFor()
  const crowded=await mkdtemp(join(root,'超出上限-'))
  for(let i=0;i<11;i++)await writeFile(join(crowded,i+'.csv'),'a')
  await dragFolder(crowded)
  await page.getByRole('alert').filter({hasText:'10 个'}).waitFor()
  assert.equal(await page.locator('.attachments button').count(),0)
  checks.push({folder:true,orderChecked:true,atomicImport:true})
  await newChat()
  // The previous conversation was also blank. Wait for the new one to replace it.
  await page.getByRole('alert').filter({hasText:'10 个'}).waitFor({state:'hidden'})
  const zippedInput=desktopInputs.zippedInput
  await drag([zippedInput])
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  await visibleSoon(page.getByText(/已从 现场资料.zip 在内存中读取 2 份文件/))
  assert.equal(await page.locator('tbody tr').count(),first)
  await say('查看来源')
  await page.locator('.lineage details:not(.origins) summary').click()
  const digests=await page.locator('.lineage code').allTextContents()
  assert.equal(digests.length,4)
  assert.equal(digests[1],digests[3])
  assert.notEqual(digests[0],digests[2])
  await shot('zip-sources')
  checks.push({zip:true,verifiedMemberHashes:true})
  await newChat()
  const parcels=JSON.parse(files[0].content)
  parcels.features=Array.from({length:5500},(_,i)=>{
    const e=499500+i%100*10,n=3319700+Math.floor(i/100)*10
    return {type:'Feature',id:i,properties:{},geometry:{type:'Polygon',coordinates:[[[e,n],[e+9,n],[e+9,n+9],[e,n+9],[e,n]]]}}
  })
  await drag([{name:files[0].name,content:JSON.stringify(parcels)},files[1]])
  await say('离水源 500 米以内的地块有哪些')
  await visibleSoon(page.locator('.processing'))
  // Submit while the first computation is still active. Writing a screenshot
  // before the follow-up can let that first version finish on a fast machine.
  await say('等等，只算东边那片')
  await visibleControls(page,whitelist)
  await capture(page,resultDir,captures,'working',page.viewportSize())
  await visibleText(page,'.mapname','东侧',25000)
  assert.equal(await page.locator('article').count(),1)
  assert.match(await page.locator('.mapname').innerText(),/第 1 版/)
  await page.setViewportSize({width:840,height:680})
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.locator('.menu').click()
  await page.locator('.drawer').waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.setViewportSize({width:1366,height:768})
  await page.locator('.drawer').waitFor()
  assert.equal(await app.evaluate(({app})=>app.getPath('userData')),root)
  await page.locator('.settingsFoot button').first().click()
  await page.getByRole('button',{name:'管理本机记录'}).click()
  await page.locator('.record-settings .clear').waitFor()
  await shot('clear-review')
  const keepDays=page.getByLabel('自动保留天数')
  await keepDays.fill('30')
  await visibleSoon(page.getByText(/从下次启动起/))
  await page.getByRole('button',{name:'确认自动清理'}).click()
  await visibleSoon(page.getByText('启动时自动清理超过 30 天未更新的对话。'))
  await shot('retention')
  await page.getByRole('button',{name:'保留记录'}).click()
  assert((await page.locator('.recent button').count())>0)
  await page.getByRole('button',{name:'管理本机记录'}).click()
  const fresh=page.waitForResponse(r=>r.url().endsWith('/api/records/clear'))
  await page.locator('.record-settings .clear').click()
  assert((await fresh).ok())
  await page.locator('main.blank').waitFor()
  await page.locator('textarea').waitFor()
  await visibleSoon(page.getByText('暂无对话'))
  assert.equal(await page.locator('.preview').count(),0)
  assert.equal(await page.locator('article').count(),0)
  assert((await readdir(join(root,'projects','SmartApp.smartapp','deliverables'))).some(f=>f.endsWith('.csv')))
  await finishWindow()
  await start()
  await visibleSoon(page.getByText('暂无对话'))
  assert.equal(await page.locator('article').count(),0)
  await page.locator('.settingsFoot button').first().click()
  await page.getByRole('button',{name:'管理本机记录'}).click()
  await visibleSoon(page.getByText('启动时自动清理超过 30 天未更新的对话。'))
  await page.getByRole('button',{name:'关闭自动清理'}).click()
  await visibleSoon(page.getByText('自动清理已关闭。'))
  checks.push({reviewed:true,historyCleared:true,keptExports:true,reopenedEmpty:true,retention:true})
  await finishWindow()
  await start(movedProject)
  // Only import the second service now. It must not open the project
  // until the export and last-row assertions have both passed.
  const editor=promisify(execFile)(resolve('.venv/Scripts/python.exe'),['-c',[
    'import sys,time',
    'from pathlib import Path',
    'from sa_tools.project import Project',
    'from sa_agent.work import Service',
    'if sys.stdin.readline().strip() != "edit":sys.exit(2)',
    'svc=Service(Project(Path(sys.argv[1])))',
    'key=svc.db.chats()[0]["id"]',
    'assert svc.state(key)["current"]["version"]==1',
    'svc.submit(key,"撤销",[])',
    'for _ in range(500):',
    '    if not svc.state(key)["busy"]:break',
    '    time.sleep(.01)',
    'assert not svc.state(key)["current"]'
  ].join('\n'),movedProject],{env,encoding:'utf8'})
  const pendingEdit=Promise.allSettled([editor])
  editGate=editor.child.stdin
  editGate.on('error',error=>errors.push(error.message))
  // The fifth window has its own disposable project. Prepare it while the
  // fourth uses the moved copy. Join the writer before closing this window.
  const swapped=join(root,'更换附件.smartapp')
  const preparedHistory=Promise.allSettled([promisify(execFile)(resolve('.venv/Scripts/python.exe'),['-c',[
    'import sys',
    'from pathlib import Path',
    'sys.path.insert(0,"tests")',
    'from test_input_steering import Service,Project,replace',
    'from test_radius_history import earlier_distance',
    'earlier_distance(Path(sys.argv[1]),value="499.99999999999998米")',
    'from test_recorded_threshold import earlier as earlier_threshold',
    'earlier_threshold(Path(sys.argv[1]),zonal=True)',
    'from test_search_resume import seed as seed_search',
    'seed_search(Path(sys.argv[1]))',
    'from test_coefficient_audit import prior as prior_coefficients',
    'prior_coefficients(Path(sys.argv[1]))',
    'from test_threshold_audit import previous as previous_threshold',
    'previous_threshold(Path(sys.argv[1]),prompt="比例阈值复查样例，第 1 波段，阈值 1")',
    'from test_difference_audit import previous',
    'previous(Path(sys.argv[1]),prompt="差值复查样例，第 1 波段，阈值 1")',
    'from test_integer_audit import prior',
    'prior(Path(sys.argv[1]),prompt="大整数影像对照，第 1 波段，阈值 5")',
    'from test_historical_review import earlier',
    'earlier(Path(sys.argv[1]))',
    'svc=Service(Project(Path(sys.argv[1])))',
    'assert replace(svc,svc.db.create())["current"]["analysis"]=="ndvi"',
  ].join('\n'),swapped],{env,encoding:'utf8'})])
  await page.locator('.drawer .folder').filter({hasText:'河岸 复核'}).waitFor()
  await page.locator('.card').waitFor()
  await say('把刚才那张图的标题改成异地复核区')
  await visibleText(page,'.mapname','异地复核区',contentBudget)
  await shot('moved-project')
  checks.push({movedProject:true,editedCopy:true})
  await newChat()
  const identifiers=["=10","'=10","''=10","001",'含,"号']
  await drag([{name:'特殊编号.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},
      features:positions.map((coordinates,i)=>({type:'Feature',id:identifiers[i],properties:{},geometry:{type:'Point',coordinates}}))
  })}])
  await say('这批坐标转成 2000 三度带 114 度')
  await ready(1)
  const exportedIds=(await readCsv()).split('\r\n').slice(1)
  assert.equal(exportedIds.length,identifiers.length)
  const prefixes=["'=10","''=10","'''=10","001",'含,""号']
  assert(exportedIds.every((line,i)=>line.startsWith('"'+prefixes[i]+'",')))
  await page.locator('.csvNotice').filter({hasText:'单引号'}).waitFor()
  {
    const original=page.viewportSize()
    await page.setViewportSize({width:720,height:620})
    await assertStackedResult(2,true)
    await page.setViewportSize(original)
  }
  await page.locator('.table summary').click()
  assert.deepEqual(await page.locator('tbody td:first-child').allTextContents(),identifiers)
  await shot('csv-identifiers')
  checks.push({preservedIds:true})
  await newChat()
  {
  const longSurvey=Array.from({length:640},(_,i)=>{
    const e=500000+i%32*5,n=3320000+Math.floor(i/32)*5
    return ['P'+String(i).padStart(4,'0'),i%2?'check':'control',e,n,25,e+1.2,n-1.5,25.3].join(',')
  })
  await drag([{name:'联测.csv',content:['id,role,e,n,h,ref_e,ref_n,ref_h',...longSurvey].join('\n')}])
  await say('平面四参数，EPSG:4547，椭球高')
  await ready(1)
  await page.locator('.residuals summary').click()
  const scroller=page.locator('.residuals .scroll')
  const pointRows=scroller.locator('tbody tr')
  assert.equal(await scroller.locator('table').getAttribute('aria-rowcount'),'641')
  assert((await pointRows.count())<64)
  const ids=(await readCsv()).split('\r\n').slice(1).map(row=>row.split(',')[0].replaceAll('"',''))
  assert.equal(ids.length,640)
  assert.deepEqual(ids.slice().sort(),longSurvey.map(row=>row.split(',')[0]))
  for(const ratio of [0,.5,1,0]){
    await scroller.evaluate((el,y)=>el.scrollTop=(el.scrollHeight-el.clientHeight)*y,ratio)
    const index=ratio===1?639:Math.floor(640*ratio)
    const item=scroller.locator('tr[aria-rowindex="'+(index+2)+'"] td:first-child')
    await item.waitFor()
    assert.equal(await item.innerText(),ids[index])
    assert(await item.evaluate(cell=>{
      const row=cell.getBoundingClientRect(),box=cell.closest('.scroll').getBoundingClientRect()
      return row.top>=box.top-1&&row.bottom<=box.bottom+1
    }))
    if(ratio===1)await shot('survey-last-row')
  }
  const markerColors=async selector=>page.locator(selector).evaluateAll(canvases=>{
    const colors=new Set()
    for(const canvas of canvases){
      const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
      for(let i=0;i<pixels.length;i+=4){
        if(pixels[i+3]===255)colors.add((pixels[i]<<16)|(pixels[i+1]<<8)|pixels[i+2])
      }
    }
    return [0x247db4,0x278966,0xde6735].map(color=>colors.has(color))
  })
  const denseMarkers=await markerColors('.preview .canvas canvas')
  assert.deepEqual(denseMarkers,[true,true,true])
  assert.deepEqual(await markerColors('canvas.thumb'),denseMarkers)
  checks.push({denseMarkers,fullResidualExport:ids.length,visibleRows:await pointRows.count()})
  const ledger=page.locator('.residuals summary')
  const locate=async id=>{
    await say('定位点号 '+id)
    await page.waitForFunction(name=>document.querySelector('.locatedPoint span')?.innerText===name,id)
  }
  const onScreen=async id=>{
    await page.waitForFunction(key=>{
      const panel=document.querySelector('.residuals .scroll')
      const hit=panel.querySelector('tr[aria-current=true]')
      if(!hit||hit.cells[0].innerText!==key)return false
      const row=hit.getBoundingClientRect(),box=panel.getBoundingClientRect()
      const header=panel.querySelector('th').getBoundingClientRect()
      return row.top>=header.bottom-1&&row.bottom<=box.bottom+1&&panel.scrollLeft===0
    },id)
    assert.equal(await scroller.locator('tr[aria-current=true]').count(),1)
    assert.equal(await scroller.locator('tr[aria-current=true]').getAttribute('aria-rowindex'),String(ids.indexOf(id)+2))
    assert((await pointRows.count())<64)
  }
  await ledger.click()
  await locate('P0639')
  assert.equal(await scroller.isVisible(),false)
  await ledger.click()
  await onScreen('P0639')
  await shot('point-row-end')
  await locate('P0321')
  await onScreen('P0321')
  await scroller.evaluate(el=>{el.scrollTop=0;el.scrollLeft=el.scrollWidth})
  await scroller.locator('tr[aria-rowindex="2"]').waitFor()
  assert.equal(await scroller.locator('tr[aria-current=true]').count(),0)
  await locate('P0321')
  await onScreen('P0321')
  await scroller.evaluate(el=>{
    const log=el.closest('.log')
    log.scrollTop+=el.getBoundingClientRect().top-log.getBoundingClientRect().top-16
  })
  await shot('point-row-middle')
  checks.push({locatedResidualRow:true})
  }
  await newChat()
  {
    const features=Array.from({length:289},(_,i)=>({
      type:'Feature',id:'T'+String(i).padStart(3,'0'),properties:{},
      geometry:{type:'Point',coordinates:[114+i%17*.0001,30+Math.floor(i/17)*.0001]}
    }))
    await drag([{name:'测点网.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},features
    })}])
    await say('这批坐标转成 2000 三度带 114 度')
    await ready(1)
    await page.locator('.table summary').click()
    const table=page.locator('.table .scroll')
    await table.evaluate(el=>el.scrollTop=el.scrollHeight)
    await table.locator('tbody tr:last-child').filter({hasText:'T288'}).waitFor()
    assert.equal(await table.locator('table').getAttribute('aria-rowcount'),'290')
    assert((await table.locator('tbody tr').count())<64)
    assert.equal((await readCsv()).split('\r\n').length,290)
    await shot('projection-last-row')
    checks.push({fullProjectionExport:289})
    // Advance the disposable project in another service before sending a stale request.
    editGate.end('edit\n')
    const [edit]=await pendingEdit
    if(edit.status==='rejected')throw edit.reason
    editGate=undefined
    await say('重做')
    await page.locator('[role=alert]').filter({hasText:'未保存'}).waitFor()
    assert.equal(await page.locator('textarea').inputValue(),'重做')
    assert.equal(await page.locator('.card').count(),0)
    await shot('changed-window')
    await page.locator('textarea').press('Enter')
    await ready(1)
    await page.locator('[role=alert]').waitFor({state:'hidden'})
    checks.push({staleWindow:true,draftRetained:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const composer=page.locator('textarea')
    const back=page.locator('.navigation button').nth(1)
    const forward=page.locator('.navigation button').nth(2)
    await composer.fill('图层甲，暂不发出')
    await drag([files[0]])
    await newChat()
    assert.equal(await composer.inputValue(),'')
    assert.equal(await page.locator('.attachments button').count(),0)
    await composer.fill('图层乙，暂不发出')
    await back.click()
    await ready(1)
    assert.equal(await composer.inputValue(),'图层甲，暂不发出')
    await page.locator('.attachments button').filter({hasText:files[0].name}).waitFor()
    await shot('return-draft')
    await forward.click()
    await page.locator('main.blank').waitFor()
    assert.equal(await composer.inputValue(),'图层乙，暂不发出')
    assert.equal(await page.locator('.attachments button').count(),0)
    await back.click()
    await ready(1)
    let fail
    const delayed=new Promise(resolve=>{fail=resolve})
    const arrival=page.waitForRequest(r=>r.url().endsWith('/say'))
    const failed=page.waitForResponse(r=>r.url().endsWith('/say'))
    await page.route('**/api/chats/*/say',async route=>{
      await delayed
      await route.fulfill({status:200,contentType:'application/json',body:'{'})
    },{times:1})
    await composer.press('Enter')
    await arrival
    await forward.click()
    await page.locator('main.blank').waitFor()
    fail()
    await failed
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
    assert.equal(await composer.inputValue(),'图层乙，暂不发出')
    assert.equal(await page.locator('.attachments button').count(),0)
    assert.equal(await page.locator('[role=alert]').count(),0)
    await back.click()
    await ready(1)
    assert.equal(await composer.inputValue(),'图层甲，暂不发出')
    await page.locator('.attachments button').filter({hasText:files[0].name}).waitFor()
    await page.locator('[role=alert]').waitFor()
    await page.locator('.attachments button').first().click()
    await say('半径改成 333 米')
    await ready(2)
    await forward.click()
    await page.locator('main.blank').waitFor()
    await back.click()
    await ready(2)
    assert.equal(await composer.inputValue(),'')
    assert.equal(await page.locator('.attachments button').count(),0)
    checks.push({draftRecovered:true,lateSubmissionIsolated:true})
  }
  {
    for(const n of ['３８１','３８２']){
      await newChat()
      await say('查一下示例水源附近'+n+'米的地块')
      await ready(1)
      await visibleSoon(page.locator('.recent button').filter({hasText:n+'米'}).first())
    }
    await page.keyboard.press('Control+k')
    const field=page.locator('.search input')
    await field.fill(' 水源附近38 ')
    const results=page.locator('.recent button')
    assert.equal(await results.count(),2)
    assert.equal(await field.getAttribute('aria-activedescendant'),await results.first().getAttribute('id'))
    await field.evaluate(el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',isComposing:true,bubbles:true})))
    await field.press('ArrowDown')
    assert.equal(await results.nth(1).getAttribute('aria-selected'),'true')
    assert.equal(await field.getAttribute('aria-activedescendant'),await results.nth(1).getAttribute('id'))
    await field.press('ArrowUp')
    assert.equal(await results.first().getAttribute('aria-selected'),'true')
    await field.press('ArrowDown')
    await shot('search-keyboard')
    await field.press('Enter')
    await visibleText(page,'.mapname','381 米',contentBudget)
    await page.locator('textarea').fill('保留我的草稿')
    await page.keyboard.press('Control+k')
    {
      // Exercise a committed search before the normal typing timer can run.
      // Keep the real fetch and observe only this synthetic field value.
      const sent=await field.evaluate(async el=>{
        const original=window.fetch,issued=[]
        window.fetch=function(url,options){
          if(url==='/api/chats/search')issued.push(JSON.parse(options.body).text)
          return original.call(this,url,options)
        }
        try{
          el.value='未出现的索引词'
          el.dispatchEvent(new InputEvent('input',{data:'词',inputType:'insertText',bubbles:true}))
          await Promise.resolve()
          const before=issued.length
          for(let i=0;i<2;i++)el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}))
          return {before,issued}
        }finally{window.fetch=original}
      })
      assert.deepEqual(sent,{before:0,issued:['未出现的索引词']})
      await field.fill('')
    }
    {
      const dispatched=await field.evaluate(async el=>{
        const original=window.fetch,issued=[]
        window.fetch=function(url,options){
          if(url==='/api/chats/search')issued.push(JSON.parse(options.body).text)
          return original.call(this,url,options)
        }
        const put=(value,inputType,data)=>{
          el.value=value
          el.dispatchEvent(new InputEvent('input',{inputType,data,bubbles:true}))
        }
        try{
          put('已替换的内容','insertFromPaste',null)
          put('新搜索词','insertReplacementText','新搜索词')
          await Promise.resolve()
          await Promise.resolve()
          put('宗地坐标系是','insertText','宗地坐标系是')
          await Promise.resolve()
          await Promise.resolve()
          put('已清空','insertFromPaste',null)
          put('','deleteContentBackward',null)
          await Promise.resolve()
          await Promise.resolve()
          put('完整输入','insertFromPaste',null)
          await Promise.resolve()
          await Promise.resolve()
          return issued
        }finally{window.fetch=original}
      })
      assert.deepEqual(dispatched,['新搜索词','宗地坐标系是','完整输入'])
      await field.fill('')
    }
    for(const finalInput of [false,true]){
      const composition=await field.evaluate(async(el,finalInput)=>{
        const original=window.fetch,issued=[]
        window.fetch=function(url,options){
          if(url==='/api/chats/search')issued.push(JSON.parse(options.body).text)
          return original.call(this,url,options)
        }
        try{
          el.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}))
          el.value='ting wan'
          el.dispatchEvent(new InputEvent('input',{isComposing:true,data:'ting wan',bubbles:true}))
          el.dispatchEvent(new KeyboardEvent('keydown',{isComposing:true,key:'Enter',bubbles:true}))
          await Promise.resolve()
          await Promise.resolve()
          const before=issued.length
          el.value='汀湾复查'
          el.dispatchEvent(new CompositionEvent('compositionend',{data:'汀湾复查',bubbles:true}))
          if(finalInput)el.dispatchEvent(new InputEvent('input',{inputType:'insertText',data:'汀湾复查',bubbles:true}))
          await Promise.resolve()
          await Promise.resolve()
          return {before,issued,focused:document.activeElement===el}
        }finally{window.fetch=original}
      },finalInput)
      assert.deepEqual(composition,{before:0,issued:['汀湾复查'],focused:true})
      await field.fill('')
    }
    {
      const over='𠮷'.repeat(1999)+'地块'
      const queries=[]
      const observe=req=>{if(req.url().endsWith('/chats/search')&&req.postDataJSON().text.startsWith('𠮷'))queries.push(req.postDataJSON().text)}
      page.on('request',observe)
      try{
        await page.keyboard.insertText(over)
        await field.press('Enter')
        assert.equal(await field.inputValue(),over)
        assert.equal(await page.locator('#chat-matches [role=status]').textContent(),'请把搜索词缩短到 2000 个字符以内。')
        assert.equal(await page.locator('#chat-matches [role=option]').count(),0)
        assert(await field.evaluate(el=>document.activeElement===el))
        assert.deepEqual(queries,[])
        const folder=page.locator('button.folder')
        assert.equal(await field.getAttribute('aria-invalid'),'true')
        assert.equal(await field.getAttribute('aria-describedby'),'searchLimit')
        assert(await page.locator('#searchLimit').isVisible())
        await folder.click()
        assert.equal(await field.getAttribute('aria-expanded'),'false')
        assert.equal(await field.getAttribute('aria-describedby'),null)
        await field.focus()
        assert.equal(await field.getAttribute('aria-expanded'),'true')
        assert.equal(await field.getAttribute('aria-describedby'),'searchLimit')
        await field.fill(' 水源附近38 ')
        assert.equal(await field.getAttribute('aria-invalid'),null)
        assert.equal(await field.getAttribute('aria-describedby'),null)
        assert.equal(await page.locator('#searchLimit').count(),0)
        assert.equal(await results.count(),2)
        // Hold a valid body reply across replacement with an overlong query.
        await field.evaluate(el=>{
          const original=window.fetch
          window.fetch=async function(url,...args){
            if(url!=='/api/chats/search'||JSON.parse(args[0].body).text!=='地块')return original.call(this,url,...args)
            window.fetch=original
            const result=await original.call(this,url,...args)
            const data=await result.json()
            window.savedHitCount=data.hits.length
            await new Promise(resolve=>{window.resumeSearch=resolve})
            return Response.json(data)
          }
          el.value='地块'
          el.dispatchEvent(new InputEvent('input',{inputType:'insertFromPaste',data:'地块',bubbles:true}))
        })
        await page.waitForFunction(()=>!!window.resumeSearch)
        assert(await page.evaluate(()=>window.savedHitCount>0))
        await field.fill('河'.repeat(1998)+'东地块')
        await field.press('Enter')
        await page.evaluate(async()=>{
          window.resumeSearch()
          delete window.resumeSearch
          delete window.savedHitCount
          await new Promise(requestAnimationFrame)
          await new Promise(requestAnimationFrame)
        })
        assert.equal(await results.count(),0)
        assert.equal(await field.getAttribute('aria-activedescendant'),null)
        assert.equal(await field.getAttribute('aria-describedby'),'searchLimit')
        assert(await field.evaluate(el=>document.activeElement===el))
        await shot('search-limit')
        const limit=over.slice(0,-1)
        const reply=page.waitForResponse(res=>res.url().endsWith('/chats/search')&&res.request().postDataJSON().text===limit)
        await field.fill('　'+limit+'  ')
        await field.press('Enter')
        assert.equal((await reply).status(),200)
        assert.deepEqual(queries,[limit])
        assert.equal(await field.getAttribute('aria-invalid'),null)
        assert.equal(await field.inputValue(),'　'+limit+'  ')
        assert.equal(await page.locator('#searchLimit').count(),0)
        assert(await field.evaluate(el=>document.activeElement===el))
      }finally{page.off('request',observe)}
      await field.fill('')
    }
    await field.fill('未找到的编号')
    await field.press('Enter')
    assert.equal(await results.count(),0)
    assert.equal(await field.getAttribute('aria-activedescendant'),null)
    await field.press('Escape')
    await page.waitForFunction(()=>document.activeElement?.tagName==='TEXTAREA')
    assert.equal(await page.locator('textarea').inputValue(),'保留我的草稿')
    checks.push({searchKeyboard:true,imePreserved:true,normalizedSearch:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    await say('改成 725 米')
    await ready(2)
    await say('改成 925 米')
    await ready(3)
    const name=page.locator('.mapname')
    const earlier=n=>page.locator('.past').filter({hasText:'第 '+n+' 版'}).first()
    const mapAt=n=>name.filter({hasText:'第 '+n+' 版'}).waitFor()
    const toggle=page.locator('.windowActions [data-control=result_open]')
    async function delayFirst(action,fail=false){
      let release
      const delayed=new Promise(resolve=>{release=resolve})
      let holding
      const entered=new Promise(resolve=>{holding=resolve})
      const match='**/api/chats/*/version/1'
      await page.route(match,async route=>{
        holding()
        await delayed
        if(fail)await route.fulfill({status:200,contentType:'application/json',body:'{'})
        else await route.continue()
      },{times:1})
      await earlier(1).click()
      await entered
      const response=page.waitForResponse(r=>r.url().endsWith('/version/1'))
      try{await action()}finally{release()}
      assert.equal(await (await response).finished(),null)
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
    }
    await delayFirst(async()=>{
      await earlier(2).click()
      await mapAt(2)
    })
    assert.match(await name.innerText(),/725 米/)
    await page.locator('.viewing').filter({hasText:'正在查看第 2 版'}).waitFor()
    assert.match(await page.locator('.viewing').innerText(),/基于第 3 版/)
    await shot('history-preview')
    await delayFirst(async()=>{
      await page.locator('[data-control=close_preview]').click()
      await name.waitFor({state:'hidden'})
    })
    assert.equal(await name.count(),0)
    await toggle.click()
    await mapAt(3)
    assert.equal(await page.locator('.viewing').count(),0)
    await delayFirst(async()=>{
      await say('改成 825 米')
      await ready(4)
    })
    assert.match(await name.innerText(),/825 米/)
    await delayFirst(async()=>{
      await newChat()
      await page.locator('textarea').fill('下一张图')
    },true)
    assert.equal(await page.locator('[role=alert]').count(),0)
    assert.equal(await page.locator('textarea').inputValue(),'下一张图')
    await page.locator('.navigation button').nth(1).click()
    await ready(4)
    await earlier(1).click()
    await mapAt(1)
    await page.locator('textarea').evaluate(el=>el.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',isComposing:true,bubbles:true})))
    assert.equal(await name.count(),1)
    await page.locator('.card [data-control=result_open]').click()
    await mapAt(4)
    assert.equal(await page.locator('.viewing').count(),0)
    checks.push({latestPreview:true,previewClose:true,historyContext:true,previewFailureIsolated:true})
  }
  {
    const create=page.waitForResponse(r=>r.url().endsWith('/api/chats')&&r.request().method()==='POST')
    await newChat()
    const {id}=await (await create).json()
    await say('用示例数据试试')
    await ready(1)
    const path='/api/chats/'+id
    const invalid={status:200,contentType:'application/json',body:'{'}
    let submits=0
    const intercept=async route=>{submits++;await route.continue()}
    await page.route('**'+path+'/say',intercept)
    const processing=page.locator('details.processing')
    const message=page.locator('.dock [role=alert]')
    const editor=page.locator('textarea')
    const progressReads=[]
    const track=request=>{
      if(request.method()==='GET'&&request.url().endsWith(path))progressReads.push(request.headers()['x-smartapp-wait'])
    }
    page.on('request',track)
    await page.route('**'+path,route=>route.fulfill(invalid),{times:1})
    await say('改成 521 米')
    await visibleSoon(processing)
    await editor.fill('下一条修改')
    await message.filter({hasText:'正在重新读取'}).waitFor()
    await processing.waitFor({state:'hidden'})
    assert.equal(await message.count(),0)
    assert.equal(await editor.inputValue(),'下一条修改')
    await ready(2)
    page.off('request',track)
    assert.equal(progressReads[0],'turn')
    assert(progressReads.length>=2&&progressReads.slice(1).every(value=>value===undefined))
    checks.push({firstReadWake:true})
    assert.equal(submits,1)
    // A late poll failure must not surface in a different conversation.
    let release,entered
    const held=new Promise(resolve=>{release=resolve})
    const requested=new Promise(resolve=>{entered=resolve})
    await page.route('**'+path,async route=>{entered();await held;await route.fulfill(invalid)},{times:1})
    await say('改成 522 米')
    await visibleSoon(processing)
    await requested
    const stale=page.waitForResponse(r=>r.url().endsWith(path))
    await newChat()
    await editor.fill('另一个对话')
    release()
    await (await stale).finished()
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
    assert.equal(await message.count(),0)
    assert.equal(await editor.inputValue(),'另一个对话')
    await page.locator('.navigation button').nth(1).click()
    await ready(3)
    // Stop and navigation failures leave the original progress reader usable.
    for(const action of ['stop','navigate']){
      let finish,arrived
      const delay=new Promise(resolve=>{finish=resolve})
      const receive=new Promise(resolve=>{arrived=resolve})
      await page.route('**'+path,async route=>{arrived();await delay;await route.continue()},{times:1})
      await say(action==='stop'?'改成 523 米':'改成 524 米')
      await visibleSoon(processing)
      await receive
      try{
        if(action==='stop'){
          const pending='保留下一句'.repeat(401)
          await editor.fill(pending)
          await page.locator('#draftLimit').waitFor()
          const stop=page.locator('[data-control=send_stop]')
          assert.equal(await stop.getAttribute('aria-label'),'停止')
          assert(await stop.isEnabled())
          await editor.fill('')
          await page.locator('#draftLimit').waitFor({state:'detached'})
          await page.route('**'+path+'/stop',route=>route.fulfill(invalid),{times:1})
          await page.locator('[data-control=send_stop]').click()
        }else{
          await page.route('**/api/chats',route=>route.fulfill(invalid),{times:1})
          await page.locator('[data-control=new_chat]').click()
        }
        await message.waitFor()
      }finally{finish()}
      await processing.waitFor({state:'hidden'})
      await ready(action==='stop'?4:5)
    }
    assert.equal(submits,4)
    await page.unroute('**'+path+'/say',intercept)
    await say('改成 628 米')
    await ready(6)
    await message.waitFor({state:'hidden'})
    checks.push({pollResumed:true,stalePollIsolated:true,failedStopRecovered:true,failedSelectionRecovered:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const editor=page.locator('textarea')
    const drawer=page.locator('.drawer')
    const field=page.locator('.search input')
    const results=page.locator('.recent button')
    const visibleCount=await results.count()
    assert(visibleCount>0)
    await editor.fill('当前地图的修改暂不发出')
    await page.locator('[data-control=expand]').click()
    await page.locator('main.full').waitFor()
    await page.keyboard.press('Control+k')
    await field.waitFor()
    await page.waitForFunction(()=>document.activeElement?.matches('.search input'))
    assert.equal(await page.locator('main.full').count(),0)
    await field.fill('这里没有任何匹配的对话')
    assert.equal(await results.count(),0)
    await page.keyboard.press('Control+b')
    await drawer.waitFor({state:'hidden'})
    await page.waitForFunction(()=>document.activeElement?.tagName==='TEXTAREA')
    await page.keyboard.press('Control+b')
    await drawer.waitFor()
    assert.equal(await field.count(),0)
    assert.equal(await results.count(),visibleCount)
    await page.keyboard.press('Control+k')
    await field.fill('这里没有任何匹配的对话')
    await page.setViewportSize({width:980,height:700})
    await drawer.waitFor({state:'hidden'})
    await page.keyboard.press('Control+b')
    await drawer.waitFor()
    assert.equal(await field.count(),0)
    assert.equal(await results.count(),visibleCount)
    await page.locator('.curtain').click({position:{x:700,y:100}})
    await drawer.waitFor({state:'hidden'})
    assert.equal(await editor.inputValue(),'当前地图的修改暂不发出')
    await ready(1)
    const draft='查看这些地块，保留原来的范围并把图上的标题改为水源周边地块。'.repeat(3)
    await editor.fill(draft)
    const narrow=await editor.evaluate(el=>el.clientHeight)
    await page.setViewportSize({width:1366,height:768})
    await drawer.waitFor()
    await page.locator('[data-control=close_preview]').click()
    await page.locator('.preview').waitFor({state:'hidden'})
    await page.waitForFunction(h=>document.querySelector('textarea').clientHeight<h,narrow)
    // Closing the map after crossing the sidebar breakpoint generates two width changes.
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))))
    const shorter=await editor.evaluate(el=>el.clientHeight)
    await page.locator('.card [data-control=result_open]').click()
    await ready(1)
    await page.waitForFunction(h=>document.querySelector('textarea').clientHeight>h,shorter)
    assert.equal(await editor.inputValue(),draft)
    await shot('draft-resize')
    checks.push({fullMapSearch:true,sidebarFilterCleared:true,draftReflow:true})
  }
  {
    await newChat()
    const tiny=desktopInputs.tiny
    await drag([{name:'微小外推.csv',content:tiny}])
    await say('求四参数，EPSG:4547，椭球高')
    await ready(1)
    await visibleSoon(page.locator('.response > p:visible').filter({hasText:/最大外推距离 1\.\d+e-07 米/}))
    await page.locator('.fit summary').click()
    const heightRow=page.locator('.fit tr').filter({hasText:'检查点高程 RMSE'})
    const height=Number(await heightRow.locator('td').last().innerText())
    assert(height>0&&height<1e-7)
    await page.locator('.residuals summary').click()
    const cells=page.locator('.residuals tbody tr').last().locator('td')
    assert.equal(await cells.nth(1).innerText(),'外推')
    const distance=Number(await cells.last().innerText())
    assert(distance>0&&distance<5e-7)
    assert(Number(await cells.nth(4).innerText())<0)
    const totals=await page.locator('.residuals p').first().locator('.quantity').evaluateAll(spans=>spans.map(el=>[el.textContent,el.getClientRects().length]))
    assert.deepEqual(totals,[['6000 平方米',1],['1 个',1],['1 个',1],['1 个',1]])
    const measures=await page.locator('.residuals p').nth(1).evaluate(p=>{
      const fragments=[]
      const parts=document.createTreeWalker(p,NodeFilter.SHOW_TEXT)
      while(parts.nextNode()){
        const node=parts.currentNode
        for(const match of node.textContent.matchAll(/\d+(?:\.\d+)?e-\d+ 米/g)){
          const r=new Range()
          r.setStart(node,match.index)
          r.setEnd(node,match.index+match[0].length)
          fragments.push([match[0],r.getClientRects().length])
        }
      }
      return fragments
    })
    assert.equal(measures.length,2)
    assert(measures.every(([,lines])=>lines===1),JSON.stringify(measures))
    await shot('survey-tiny')
    checks.push({tinyOutside:distance,tinyCheckHeight:height})
  }
  {
    const create=page.waitForResponse(r=>r.url().endsWith('/api/chats')&&r.request().method()==='POST')
    await newChat()
    const {id}=await (await create).json()
    await say('用示例数据试试')
    await ready(1)
    for(let version=2;version<=5;version++){
      await say('改成 '+(700+version)+' 米')
      await ready(version)
    }
    const scroll=page.locator('.log')
    const gap=()=>scroll.evaluate(el=>el.scrollHeight-el.clientHeight-el.scrollTop)
    let resume,entered
    const held=new Promise(resolve=>{resume=resolve})
    const requestStarted=new Promise(resolve=>{entered=resolve})
    await page.route('**/api/chats/'+id,async route=>{
      entered()
      await held
      await route.continue()
    },{times:1})
    await say('改成 706 米')
    await visibleSoon(page.locator('details.processing'))
    await requestStarted
    const widthChange=async width=>{
      await page.setViewportSize({width,height:768})
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
    }
    try{
      await page.locator('textarea').fill('我还在对照第一版')
      await scroll.evaluate(el=>{el.scrollTop=0})
      assert(await gap()>100)
      await widthChange(720)
      assert.equal(await scroll.evaluate(el=>el.scrollTop),0)
      await shot('reading-while-busy')
    }finally{resume()}
    await ready(6)
    assert.equal(await scroll.evaluate(el=>el.scrollTop),0)
    assert.equal(await page.locator('textarea').inputValue(),'我还在对照第一版')
    await widthChange(1366)
    assert.equal(await scroll.evaluate(el=>el.scrollTop),0)
    await shot('reading-history')
    await say('改成 707 米')
    await ready(7)
    assert(Math.abs(await gap())<=1)
    await widthChange(720)
    assert(Math.abs(await gap())<=1)
    await shot('follow-next-result')
    await widthChange(1366)
    assert(Math.abs(await gap())<=1)
    checks.push({readingHistory:true,followOwnMessage:true,resizeBusy:true})
    await widthChange(720)
    assert(Math.abs(await gap())<=1)
    // Read the resized conversation and toggle the sidebar twice before
    // the browser dispatches the pending scroll event.
    await page.evaluate(()=>{
      window.addEventListener('resize',()=>{
        void document.querySelector('.log').scrollTop
        for(let i=0;i<2;i++)window.dispatchEvent(new KeyboardEvent('keydown',{
          key:'b',ctrlKey:true,bubbles:true,cancelable:true
        }))
      },{once:true})
    })
    await widthChange(1366)
    assert(Math.abs(await gap())<=1)
    assert.equal(await page.locator('.drawer:visible').count(),1)
    checks.push({sameFrameSidebar:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    // Hold the first acknowledgement until all three edits have been composed.
    // Deliver each original response only after its save has actually finished.
    await page.evaluate(()=>{
      const original=window.fetch
      const held=new Promise(resolve=>{window.releaseFirst=resolve})
      window.submitted=[]
      window.fetch=async(input,options)=>{
        const path=String(input)
        if(!path.endsWith('/say'))return original(input,options)
        window.submitted.push(JSON.parse(options.body).seen)
        const reply=await original(input,options)
        if(window.submitted.length===1)await held
        const until=performance.now()+6000
        while(performance.now()<until){
          const state=await (await original(path.slice(0,-4))).json()
          if(!state.busy)break
          await new Promise(resolve=>requestAnimationFrame(resolve))
        }
        if(window.submitted.length===3)window.fetch=original
        return reply
      }
    })
    try{
      await say('改成 500 米')
      await say('只算东边那片')
      await say('把标题改成东岸')
    }finally{await page.evaluate(()=>window.releaseFirst())}
    await ready(4)
    assert.deepEqual(await page.evaluate(()=>window.submitted),[1,1,2])
    assert.match(await page.locator('.mapname').innerText(),/东岸/)
    assert.equal(await page.locator('.dock [role=alert]').count(),0)
    assert.equal(await page.locator('textarea').inputValue(),'')
    await shot('queued-edits')
    checks.push({queuedEdits:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    await newChat()
    const input=page.locator('textarea')
    const pending=page.locator('.dock [role=alert]').filter({hasText:'Alt+↑'})
    const back=page.locator('.navigation button').nth(1)
    const forward=page.locator('.navigation button').nth(2)
    await page.evaluate(()=>{
      const original=window.fetch
      const held=new Promise(resolve=>{window.releaseUnsent=resolve})
      window.fetch=async(path,options)=>{
        if(!String(path).endsWith('/say'))return original(path,options)
        window.fetch=original
        await held
        throw new Error('offline')
      }
    })
    try{
      await drag([files[0]])
      await say('第一次提交')
      await drag([files[1]])
      await say('第二次提交')
      await input.fill('继续编辑')
      await back.click()
      await ready(1)
    }finally{await page.evaluate(()=>window.releaseUnsent())}
    await page.waitForFunction(()=>!document.querySelector('.dock [role=alert]'))
    await forward.click()
    await page.locator('main.blank').waitFor()
    await pending.waitFor()
    assert.equal(await input.inputValue(),'继续编辑')
    assert.equal(await page.locator('.attachments button').count(),0)
    for(const [text,file] of [['第一次提交',files[0]],['第二次提交',files[1]]]){
      await input.press('Alt+ArrowUp')
      assert.equal(await input.inputValue(),text)
      const item=page.locator('.attachments button')
      assert.equal(await item.count(),1)
      assert.equal((await item.innerText()).trim(),file.name)
      await item.click()
      await input.fill('')
    }
    await input.press('Alt+ArrowUp')
    assert.equal(await input.inputValue(),'继续编辑')
    assert.equal(await page.locator('.attachments button').count(),0)
    assert.equal(await pending.count(),0)
    assert.equal(await page.locator('main.blank').count(),1)
    checks.push({unsentDrafts:3})
  }
  {
    // Exercise both CSV writers with marked responses without embedding any sample coordinates.
    await page.evaluate(()=>{
      const fetch=window.fetch
      window.restoreOrigin=()=>{window.fetch=fetch}
      window.fetch=async(...args)=>{
        const response=await fetch(...args)
        if(!response.ok||!String(args[0]).startsWith('/api/chats/'))return response
        const doc=await response.clone().json()
        if(!doc.current)return response
        doc.current.demo=true
        if(doc.current.analysis==='projection')doc.current.siteExample=true
        return Response.json(doc)
      }
    })
    try{
      for(const [name,content,request,count,label] of [
        ['平面.csv','点号,E,N,EPSG\n1,500100,3300100,4547\n0,500000,3300000,4547\n','转成 2000 三度带 114 度，加带号',2,'目标点与示例一致，仅供演示'],
        ['同名点.csv',survey.replace('x,y,z,ref_x,ref_y,ref_z','e,n,h,ref_e,ref_n,ref_h'),'求四参数，EPSG:4547，椭球高',8,'示例数据，地点虚构'],
      ]){
        await newChat()
        // Both the unsent draft and a new chat can have the blank layout.
        await page.waitForFunction(()=>document.querySelector('textarea').value==='')
        await drag([{name,content}])
        await say(request)
        await ready(1)
        assert.match(await page.locator('.preview').innerText(),new RegExp(label))
        const rows=(await readCsv()).split('\r\n').slice(1)
        assert.equal(rows.length,count)
        assert(rows.every(row=>row.endsWith('"'+label+'"')))
      }
    }finally{await page.evaluate(()=>window.restoreOrigin())}
    checks.push({exampleCsvRows:10})
  }
  {
    await newChat()
    const draft=page.locator('textarea')
    const note='再单独检查这个附件'
    await draft.fill(note)
    await drag([files[0]])
    await page.evaluate(()=>{
      const send=window.fetch
      window.sentFiles=[]
      window.fetch=async(path,options)=>{
        if(String(path).endsWith('/say'))window.sentFiles.push(JSON.parse(options.body).files.length)
        return send(path,options)
      }
      window.restoreSend=()=>{window.fetch=send}
    })
    const retained=async()=>{
      assert.equal(await draft.inputValue(),note)
      const item=page.locator('.attachments button')
      assert.equal(await item.count(),1)
      assert.equal((await item.innerText()).trim(),files[0].name)
    }
    try{
      await page.locator('.drawer [data-control=suggestion]').click()
      await page.waitForFunction(()=>window.sentFiles.length===1)
      assert.deepEqual(await page.evaluate(()=>window.sentFiles),[0])
      await ready(1)
      await retained()
      await page.locator('.me').last().hover()
      await page.locator('[data-control=edit_message]').click()
      assert.equal(await draft.inputValue(),'用示例数据试试')
      assert.equal(await page.locator('.attachments button').count(),0)
      await draft.fill('')
      await draft.press('Alt+ArrowUp')
      await retained()
      await page.locator('.attachments button').click()
      await say('改成 500 米')
      await ready(2)
      await draft.fill(note)
      await drag([files[0]])
      await page.locator('[data-control=undo]').click()
      await visibleText(page,'.mapname','第 1 版',contentBudget)
      await retained()
      assert.deepEqual(await page.evaluate(()=>window.sentFiles),[0,0,0])
    }finally{await page.evaluate(()=>window.restoreSend())}
    checks.push({separateDraft:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const batch=Array.from({length:10},(_,i)=>({
      name:'区域'+(i+1)+'-分期调查-地块范围与水系资料-'.repeat(5)+'.geojson',
      content:files[i%2].content
    }))
    await drag(batch)
    const input=page.locator('textarea')
    const note=Array.from({length:10},(_,i)=>'只检查第 '+(i+1)+' 组地块').join('\n')
    await input.fill(note)
    const buttons=page.locator('.attachments button')
    for(const [width,height] of [[1366,768],[980,580],[760,540]]){
      await page.setViewportSize({width,height})
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
      const boxes=await page.evaluate(()=>['.preview','.log','.attachments','textarea','[data-control=send_stop]'].map(selector=>{
        const {top,bottom,left,right,height}=document.querySelector(selector).getBoundingClientRect()
        return {selector,top,bottom,left,right,height}
      }))
      for(const box of boxes){
        assert(box.top>=0&&box.left>=0&&box.bottom<=height+1&&box.right<=width+1,JSON.stringify(box))
        assert(box.height>0,JSON.stringify(box))
      }
      assert(boxes[1].height>=40,JSON.stringify(boxes))
      assert(boxes[0].height>=150,JSON.stringify(boxes))
    }
    await buttons.last().scrollIntoViewIfNeeded()
    assert.equal((await buttons.last().innerText()).trim(),batch[9].name)
    await shot('compact-attachments')
    await buttons.last().click()
    assert.equal(await buttons.count(),9)
    assert.equal(await input.inputValue(),note)
    await page.setViewportSize({width:1366,height:768})
    await page.locator('.drawer').waitFor()
    checks.push({compactAttachments:10})
  }
  {
    await newChat()
    await page.locator('textarea').fill('离水源 500 米以内的地块有哪些')
    await page.locator('main').evaluate((root,data)=>{
      const read=File.prototype.arrayBuffer
      const hold=new Promise(resolve=>{window.skipWait=resolve})
      File.prototype.arrayBuffer=async function(){
        if(this.name===data[0].name)await hold
        return read.call(this)
      }
      const block=File.prototype.arrayBuffer
      try{
        for(const file of data){
          const transfer=new DataTransfer()
          transfer.items.add(new File([file.content],file.name))
          root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
        }
      }finally{
        queueMicrotask(()=>{window.skipWait();if(File.prototype.arrayBuffer===block)File.prototype.arrayBuffer=read})
      }
    },files)
    await page.locator('.attachments button').first().waitFor()
    await page.locator('.attachments small').waitFor({state:'hidden'})
    assert.deepEqual(await page.locator('.attachments button').allInnerTexts(),files.map(f=>f.name))
    await page.locator('textarea').press('Enter')
    await ready(1)
    assert.match(await page.locator('.response').last().innerText(),/73 个地块/)
    checks.push({consecutiveDrops:2})
  }
  {
    const input=page.locator('textarea')
    const waiting=page.locator('.attachments small')
    const attached=page.locator('.attachments button')
    const send=page.locator('[data-control=send_stop]')
    const back=page.locator('.navigation button').nth(1)
    const forward=page.locator('.navigation button').nth(2)
    for(const finishInBackground of [false,true]){
      await newChat()
      // Both chats are empty. Wait for the previous draft to leave the composer.
      await page.waitForFunction(()=>document.querySelector('textarea').value===''&&!document.querySelector('.attachments'))
      await input.fill('只检查甲的地块')
      await page.locator('main').evaluate((root,file)=>{
        const original=File.prototype.arrayBuffer
        const hold=new Promise(resolve=>{window.completeRead=resolve})
        File.prototype.arrayBuffer=async function(){
          File.prototype.arrayBuffer=original
          window.readStarted=true
          await hold
          const data=await original.call(this)
          window.readFinished=true
          return data
        }
        window.readStarted=false
        window.readFinished=false
        const transfer=new DataTransfer()
        transfer.items.add(new File([file.content],file.name))
        root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
      },files[0])
      await page.waitForFunction(()=>window.readStarted)
      await waiting.waitFor()
      await page.locator('[data-control=new_chat]').click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='')
      await input.fill('只检查乙的水源')
      await drag([files[1]])
      const finish=async()=>{
        await page.evaluate(()=>window.completeRead())
        await page.waitForFunction(()=>window.readFinished)
      }
      if(finishInBackground)await finish()
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),files[1].name)
      await back.click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='只检查甲的地块')
      if(!finishInBackground){
        assert(await waiting.isVisible())
        assert(await send.isDisabled())
        await finish()
      }
      await waiting.waitFor({state:'hidden'})
      assert(await send.isEnabled())
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),files[0].name)
      await forward.click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='只检查乙的水源')
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),files[1].name)
    }
    checks.push({backgroundDrops:2})
  }
  {
    const input=page.locator('textarea')
    const attached=page.locator('.attachments button')
    const fresh=async()=>{
      await input.fill('正在切换文件组')
      await page.locator('[data-control=new_chat]').click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='')
      await page.locator('main.blank').waitFor()
    }
    const group=await mkdtemp(join(root,'组件来源-'))
    await writeFile(join(group,'样区.shp'),'a')
    const directory=async()=>{
      const session=await page.context().newCDPSession(page)
      try{
        for(const type of ['dragEnter','dragOver','drop'])
          await session.send('Input.dispatchDragEvent',{type,x:560,y:330,
            data:{items:[],files:[group],dragOperationsMask:1}})
      }finally{await session.detach()}
    }
    const single=async names=>page.locator('main').evaluate((root,names)=>{
      const transfer=new DataTransfer()
      for(const name of names)transfer.items.add(new File(['x'],name))
      root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
    },names)
    const rejected=async message=>{
      await page.getByRole('alert').filter({hasText:message}).waitFor()
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),'样区.shp')
    }
    await fresh()
    await directory()
    await attached.first().waitFor()
    await input.fill('检查样区')
    await fresh()
    await page.locator('.navigation button').nth(1).click()
    await attached.first().waitFor()
    await single(['另一个.csv','样区.DBF'])
    await rejected('不同目录')
    await single(['样区.SHP'])
    await rejected('重名文件')
    await attached.first().click()
    await attached.waitFor({state:'hidden'})
    await single(['样区.shp'])
    await attached.first().waitFor()
    await single(['样区.DBF'])
    await attached.nth(1).waitFor()
    assert.equal(await attached.count(),2)
    await fresh()
    await single(['样区.DBF'])
    await attached.first().waitFor()
    await directory()
    await page.getByRole('alert').filter({hasText:'不同目录'}).waitFor()
    assert.equal(await attached.count(),1)
    assert.equal((await attached.first().innerText()).trim(),'样区.DBF')
    checks.push({folderAcrossDrops:true})
  }
  {
    const input=page.locator('textarea')
    const attached=page.locator('.attachments button')
    const add=async file=>page.locator('main').evaluate((root,file)=>{
      const transfer=new DataTransfer()
      transfer.items.add(new File([file.content],file.name))
      root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
    },file)
    await input.fill('切换前的草稿')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    await input.fill('留在原对话')
    await drag([files[0]])
    for(const outcome of ['failed','superseded','opened']){
      await page.evaluate(outcome=>{
        const fetch=window.fetch
        window.creating=false
        window.finishedOpening=false
        const hold=new Promise(resolve=>{window.finishOpening=resolve})
        window.fetch=async(path,opts)=>{
          if(!String(path).endsWith('/api/chats')||opts?.method!=='POST')return fetch(path,opts)
          window.fetch=fetch
          window.creating=true
          try{
            await hold
            return outcome==='failed'?new Response('',{status:503}):await fetch(path,opts)
          }finally{window.finishedOpening=true}
        }
      },outcome)
      await page.locator('[data-control=new_chat]').click()
      await page.waitForFunction(()=>window.creating)
      try{
        await add(files[1])
        assert(await input.evaluate(n=>n.readOnly))
        assert(await page.locator('[data-control=send_stop]').isDisabled())
        if(outcome==='superseded')await page.locator('[data-control=new_chat]').click()
      }finally{await page.evaluate(()=>window.finishOpening())}
      await page.waitForFunction(()=>window.finishedOpening)
      await page.waitForFunction(()=>!document.querySelector('textarea').readOnly)
      if(outcome!=='opened')await page.getByRole('alert').filter({hasText:'请重新添加'}).waitFor()
      if(outcome==='opened'){
        await attached.first().waitFor()
        assert.equal(await attached.count(),1)
        assert.equal((await attached.first().innerText()).trim(),files[1].name)
        assert.equal(await input.inputValue(),'')
      }
      if(outcome==='superseded')assert.equal(await attached.count(),0)
      if(outcome!=='failed'){
        await page.locator('.navigation button').nth(1).click()
        await page.waitForFunction(()=>document.querySelector('textarea').value==='留在原对话')
      }
      assert.equal(await input.inputValue(),'留在原对话')
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),files[0].name)
    }
    await page.evaluate(()=>{
      const original=window.fetch
      window.sendingDraft=false
      window.creating=false
      const waitSubmit=new Promise(resolve=>{window.rejectDraft=resolve})
      const waitChat=new Promise(resolve=>{window.finishOpening=resolve})
      window.fetch=async(path,opts)=>{
        if(String(path).endsWith('/say')){
          window.sendingDraft=true
          await waitSubmit
          throw new Error('offline')
        }
        if(String(path).endsWith('/api/chats')&&opts?.method==='POST'){
          window.creating=true
          await waitChat
          window.fetch=original
        }
        return original(path,opts)
      }
    })
    await input.press('Enter')
    await page.waitForFunction(()=>window.sendingDraft)
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>window.creating)
    try{
      await page.evaluate(()=>window.rejectDraft())
      await attached.first().waitFor()
      assert.equal(await input.inputValue(),'留在原对话')
    }finally{await page.evaluate(()=>window.finishOpening())}
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    await page.locator('.navigation button').nth(1).click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='留在原对话')
    assert.equal(await attached.count(),1)
    assert.equal((await attached.first().innerText()).trim(),files[0].name)
    checks.push({dropsDuringNavigation:3,draftDuringNavigation:true})
  }
  {
    const box=page.locator('textarea')
    await box.fill('保留前一条草稿')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    const note='复核文件来源'
    const warning=page.getByRole('alert').filter({hasText:'核对项目备份'})
    const back=page.locator('.navigation button').nth(1)
    await box.fill(note)
    await drag([files[1]])
    const unchanged=async()=>{
      assert.equal(await box.inputValue(),note)
      const attached=page.locator('.attachments button')
      assert.equal(await attached.count(),1)
      assert.equal((await attached.first().innerText()).trim(),files[1].name)
    }
    const unavailable=async submit=>page.evaluate(submit=>{
      const original=window.fetch
      window.declined=false
      window.fetch=async(path,opts)=>{
        if(!String(path).startsWith('/api/chats/')||String(path).endsWith('/say')!==submit)
          return original(path,opts)
        window.fetch=original
        window.declined=true
        return Response.json({},{status:409})
      }
    },submit)
    await unavailable(false)
    await back.click()
    await page.waitForFunction(()=>window.declined)
    await warning.waitFor()
    await unchanged()
    await unavailable(true)
    await box.press('Enter')
    await page.waitForFunction(()=>document.querySelector('textarea').value==='复核文件来源')
    await page.waitForFunction(()=>window.declined)
    await warning.waitFor()
    await unchanged()
    await back.click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='保留前一条草稿')
    await page.locator('.navigation button').nth(2).click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='复核文件来源')
    await unchanged()
    checks.push({unreadableChat:true})
  }
  {
    const compose=page.locator('textarea')
    await compose.fill('新建地图比较')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    await say('用示例数据试试')
    await ready(1)
    await say('改成800米')
    await ready(2)
    const slider=page.locator('.compare input')
    await slider.press('End')
    assert.equal(await slider.inputValue(),'100')
    const layers=page.locator('button[data-control=layers]')
    const boxes=page.locator('.layers input')
    await layers.click()
    await boxes.first().uncheck()
    await say('改成900米')
    await ready(3)
    await visibleText(page,'.mapname','900 米',contentBudget)
    assert.equal(await slider.inputValue(),'50')
    assert(!(await boxes.first().isChecked()))
    await drag(files)
    await say('离水源500米以内的地块有哪些')
    await ready(4)
    await visibleText(page,'.mapname','第 4 版',contentBudget)
    assert.equal(await slider.count(),0)
    assert.equal(await layers.getAttribute('aria-expanded'),'false')
    await layers.click()
    assert.equal(await boxes.count(),3)
    for(const box of await boxes.all())assert(await box.isChecked())
    await layers.click()
    await say('改成800米')
    await ready(5)
    assert.equal(await slider.inputValue(),'50')
    checks.push({newMapLayers:true,revisionSplit:true})
  }
  {
    const compose=page.locator('textarea')
    await compose.fill('检查抽样预览')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    await drag(desktopInputs.sparsePair)
    await say('比较两期影像，第1波段，阈值5')
    await ready(1)
    const legend=page.locator('.legend')
    await legend.filter({hasText:'预览未抽到变化像元'}).waitFor()
    assert.match(await page.locator('.response > p').last().innerText(),/增加 1 个像元/)
    await shot('sampled-change')
    await say('阈值改成25')
    await ready(2)
    await legend.filter({hasText:'抽样预览 1024 × 18'}).waitFor()
    assert.doesNotMatch(await legend.innerText(),/未抽到变化/)
    checks.push({sampledGrid:true})
  }
  {
    await page.locator('textarea').fill('切换到两期影像')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>document.querySelector('textarea').value==='')
    await drag(desktopInputs.regions)
    await say('比较两期影像，第１波段，按地块统计变化面积')
    await visibleSoon(page.getByText(/绝对差阈值取多少/))
    assert.equal(await page.locator('.card').count(),0)
    await shot('pair-ask-limit')
    await say('阈值５')
    await visibleSoon(page.getByText(/地块的源坐标系是什么/))
    await say('EPSG:4547')
    await ready(1)
    assert.match(await page.locator('.response > p').last().innerText(),/^地块内变化面积为/)
    checks.push({pairQuestions:true})
  }
  {
    const [fixture]=await preparedHistory
    if(fixture.status==='rejected')throw fixture.reason
    await finishWindow()
    await start(swapped)
    await ready(1)
    await visibleSoon(page.getByText('收到新附件，已停止之前的请求。'))
    assert.match(await page.locator('article .me').first().innerText(),/阈值改成6/)
    assert.doesNotMatch(await page.locator('article .me').last().innerText(),/阈值/)
    assert.equal(await page.locator('[data-control=edit_message]').count(),1)
    await page.locator('[data-control=edit_message]').click()
    assert.equal(await page.locator('textarea').inputValue(),'计算NDVI')
    await shot('interrupted-files')
    await page.locator('textarea').fill('')
    checks.push({interruptedFiles:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'比较两期影像'}).first().click()
    await responseText('此前版本')
    await ready(1)
    await say('核对本次对话')
    const report=page.locator('.response').filter({hasText:'部分旧版影像需复核'})
    await report.waitFor()
    const firstReview=await report.locator('.problems li').allTextContents()
    assert.equal(firstReview.length,2)
    assert.match(firstReview[0],/第 1 版.*前期影像.*无数据值/)
    assert.match(firstReview[1],/第 1 版.*后期影像.*定位/)
    assert.doesNotMatch(await report.innerText(),/隐私名称/)
    await shot('historical-raster')
    const [before,,,corrected]=desktopInputs.replacements
    await drag([before,corrected])
    await say('比较两期影像，第 1 波段，阈值 5')
    await ready(2)
    await say('核对本次对话')
    await report.nth(1).waitFor()
    assert.deepEqual(await report.nth(1).locator('.problems li').allTextContents(),firstReview)
    await ready(2)
    await shot('historical-corrected')
    checks.push({historicalLabels:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'大整数影像对照'}).click()
    await responseText('早期项目')
    await ready(1)
    await say('核对本次对话')
    const warning=page.locator('.response').filter({hasText:'部分旧版影像需复核'})
    await warning.first().waitFor()
    const details=await warning.first().locator('.problems li').allTextContents()
    assert.equal(details.length,1)
    assert.match(details[0],/第 1 版.*后期影像.*第 1 层.*整数.*精度/)
    assert.doesNotMatch(await warning.first().innerText(),/原件\.tif|720575940379/)
    await shot('integer-history')
    await say('比较两期影像，第 2 波段，阈值 5')
    await ready(2)
    assert.match(await page.locator('.response > p').last().innerText(),/变化面积为 100 平方米/)
    await say('核对本次对话')
    await warning.nth(1).waitFor()
    assert.deepEqual(await warning.nth(1).locator('.problems li').allTextContents(),details)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版.*第 2 层/s)
    const row=warning.nth(1)
    const answer=await row.locator('.answer').innerText()
    assert((answer.match(/。/g)??[]).length<=3)
    assert.match(answer,/需复核.*摘要一致.*早期版本/)
    assert.doesNotMatch(answer,/0 份地块/)
    const slider=page.locator('.compare input')
    assert.equal(await slider.inputValue(),'0')
    assert.equal(await slider.getAttribute('aria-valuetext'),'改前第 1 版显示 0%，改后第 2 版显示 100%')
    assert.equal(await page.locator('.preview .divider').count(),0)
    await shot('integer-history-selected')
    await assertRasterVisible()
    await slider.press('ArrowRight')
    assert.equal(await slider.inputValue(),'1')
    await page.locator('.preview .divider').waitFor()
    const title=page.locator('.mapname')
    assert.match(await title.innerText(),/改后\s*第 2 版.*第 2 层.*改前\s*第 1 版.*第 1 层/s)
    await slider.press('End')
    assert.equal(await slider.inputValue(),'100')
    assert.match(await title.innerText(),/第 1 版.*第 1 层/s)
    assert.doesNotMatch(await title.innerText(),/第 2 层/)
    await shot('integer-history-before')
    await slider.press('Home')
    assert.equal(await slider.inputValue(),'0')
    assert.match(await title.innerText(),/第 2 版.*第 2 层/s)
    checks.push({currentRasterVisible:true})
    await row.locator('details.step summary').click()
    assert.match(await row.locator('details.step').innerText(),/1 批共 2 份输入文件.*2 份影像/s)
    await shot('review-detail')
    await row.locator('details.step summary').click()
    await slider.press('End')
    assert.match(await title.innerText(),/修改将应用于第 2 版/)
    await say('阈值改成 9')
    await ready(3)
    assert.match(await title.innerText(),/第 3 版.*第 2 层.*阈值 9/s)
    assert.equal(await slider.inputValue(),'0')
    await slider.press('End')
    assert.match(await title.innerText(),/第 2 版.*阈值 5.*修改将应用于第 3 版/s)
    await say('撤销')
    await page.locator('.compare').filter({hasText:/改后\s*第 2 版/}).waitFor()
    assert.equal(await slider.inputValue(),'0')
    await slider.press('End')
    await say('重做')
    await visibleSoon(title.filter({hasText:'阈值 9'}))
    assert.equal(await slider.inputValue(),'0')
    await shot('integer-after-redo')
    checks.push({priorInteger:true,restoredImageComparison:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'差值复查样例'}).click()
    await responseText('早期项目')
    await ready(1)
    await say('核对本次对话')
    const report=page.locator('.response').filter({hasText:'部分旧版影像需复核'})
    await report.first().waitFor()
    const warnings=await report.first().locator('.problems li').allTextContents()
    assert.equal(warnings.length,1)
    assert.match(warnings[0],/第 1 版.*两期影像.*第 1 层.*精度.*第 1 行.*第 1 列.*差值/)
    assert.doesNotMatch(warnings[0],/\.tif|720575940379/)
    await shot('prior-difference')
    await say('比较两期影像，第 2 波段，阈值 1')
    await ready(2)
    assert.match(await page.locator('.response > p').last().innerText(),/减少 1 个/)
    await say('撤销')
    await page.locator('.compare').waitFor({state:'hidden'})
    await say('核对本次对话')
    await report.nth(1).waitFor()
    assert.deepEqual(await report.nth(1).locator('.problems li').allTextContents(),warnings)
    await say('重做')
    await visibleText(page,'.mapname',/第 2 版.*第 2 层/,contentBudget)
    assert.equal(await page.locator('.compare input').inputValue(),'0')
    await shot('prior-difference-current')
    checks.push({reviewDifference:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'标定复查样例'}).click()
    await responseText('旧项目')
    await ready(1)
    await say('核对本次对话')
    const report=page.locator('.response').filter({hasText:'部分旧版影像需复核'})
    await report.first().waitFor()
    const warnings=await report.first().locator('.problems li').allTextContents()
    assert.equal(warnings.length,1)
    assert.match(warnings[0],/第 1 版.*两期影像.*第 2 层.*原始偏移不同/)
    assert.doesNotMatch(warnings[0],/\.tif|900719925474099/)
    await shot('previous-calibration')
    await say('比较两期影像，第 1 波段，阈值 1')
    await ready(2)
    assert.match(await page.locator('.response > p').last().innerText(),/未变 6 个/)
    await say('撤销')
    await visibleText(page,'.mapname',/第 1 版.*第 2 层/,contentBudget)
    await say('核对本次对话')
    await report.nth(1).waitFor()
    assert.deepEqual(await report.nth(1).locator('.problems li').allTextContents(),warnings)
    await say('重做')
    await visibleText(page,'.mapname',/第 2 版.*第 1 层/,contentBudget)
    await shot('previous-calibration-current')
    checks.push({reviewCoefficients:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'比例阈值复查样例'}).click()
    await responseText('先前结果')
    await ready(1)
    await say('阈值改成 2')
    await ready(2)
    await say('撤销')
    await visibleText(page,'.mapname',/第 1 版.*阈值 1/,contentBudget)
    await say('核对本次对话')
    const entry=page.locator('.response').filter({hasText:'部分旧版影像需复核'})
    await entry.first().waitFor()
    const warnings=await entry.first().locator('.problems li').allTextContents()
    assert.equal(warnings.length,1)
    assert.match(warnings[0],/第 1 版.*两期影像.*第 1 层.*比例.*阈值.*第 2 行.*第 2 列/)
    assert.doesNotMatch(warnings[0],/\.tif|99999/)
    await shot('threshold-history')
    await say('重做')
    await visibleText(page,'.mapname',/第 2 版.*阈值 2/,contentBudget)
    await shot('threshold-current')
    checks.push({reviewThreshold:true})
  }
  {
    const [wide,tall,early,late]=desktopInputs.rectangular
    for(const [batch,aspect,name] of [
      [[wide],2,'thumb-wide'],[[tall],0.5,'thumb-tall'],[[early,late],3,'thumb-change']
    ]){
      await page.locator('textarea').fill('核对下一幅影像')
      await page.locator('[data-control=new_chat]').click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='')
      await drag(batch)
      await say(batch.length===2?'比较两期影像，第2波段，阈值5':'计算NDVI')
      await ready(1)
      const thumb=page.locator('canvas.thumb')
      await page.waitForFunction(()=>{
        const c=document.querySelector('canvas.thumb')
        return c?.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data[3]
      })
      const pixels=await thumb.evaluate(c=>{
        const {width:w,height:h}=c
        const image=c.getContext('2d').getImageData(0,0,w,h)
        let x0=w,x1=-1,y0=h,y1=-1
        const colors=new Set()
        for(let y=0;y<h;y++)for(let x=0;x<w;x++){
          const i=4*(y*w+x)
          if(!image.data[i+3])continue
          x0=Math.min(x,x0);x1=Math.max(x,x1);y0=Math.min(y,y0);y1=Math.max(y,y1)
          colors.add(image.data.slice(i,i+4).join(','))
        }
        return {width:x1-x0+1,height:y1-y0+1,colors:colors.size}
      })
      assert.equal(pixels.colors,batch.length===2?1:3)
      assert(Math.abs(pixels.width/aspect-pixels.height)<=1,JSON.stringify(pixels))
      await shot(name)
    }
    checks.push({projectedThumbnails:3})
  }
  {
    const west=[500000,3300000],east=[501000,3300000]
    const makeLayer=(name,type,coords)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},
      features:coords.map((coordinates,index)=>({id:String(index+1),type:'Feature',properties:{},
        geometry:{type,coordinates}}))
    })})
    const middle=makeLayer('地块','Polygon',[[[
      [500450,3299950],[500550,3299950],[500550,3300050],[500450,3300050],[500450,3299950]
    ]]])
    for(const [type,coords] of [['MultiPoint',[[west,east]]],['Point',[west,east]],['LineString',[[west,east]]]]){
      await page.locator('textarea').fill('更换点线')
      await page.locator('[data-control=new_chat]').click()
      await page.waitForFunction(()=>document.querySelector('textarea').value==='')
      await drag([makeLayer('水源',type,coords),middle])
      await say('离水源 100 米以内的地块有哪些')
      await ready(1)
      const marks=await page.locator('canvas.thumb').evaluate(c=>{
        const ctx=c.getContext('2d')
        return [28,112,196].map(x=>{
          const [r,g,b]=ctx.getImageData(x,82,1,1).data
          return b>r+60 && b>g+20
        })
      })
      assert.deepEqual(marks,[true,type==='LineString',true],type+' '+JSON.stringify(marks))
      await shot('thumb-'+type)
    }
    checks.push({sourceGeometry:true})
  }
  {
    const input=page.locator('textarea')
    const prompt=()=>input.getAttribute('placeholder')
    const startPair=async files=>{
      await newChat()
      await drag(files)
    }
    await startPair(desktopInputs.regions)
    assert.match(await prompt(),/按地块统计.*波段.*阈值/)
    assert.doesNotMatch(await prompt(),/\d/)
    await say('看看这两张图哪里变了，按地块统计变化面积')
    await visibleSoon(page.getByText(/可以分开回答/))
    assert.match(await prompt(),/波段.*阈值/)
    assert.doesNotMatch(await prompt(),/\d/)
    await say('阈值５')
    await visibleSoon(page.getByText(/要比较哪个波段/))
    assert.match(await prompt(),/波段/)
    assert.doesNotMatch(await prompt(),/阈值|\d/)
    await say('第１波段')
    await visibleSoon(page.getByText(/地块的源坐标系是什么/))
    assert.match(await prompt(),/地块.*EPSG/)
    assert.doesNotMatch(await prompt(),/\d/)
    await say('EPSG:4547')
    await ready(1)
    assert.match(await prompt(),/阈值改成/)
    await revisionHint(/阈值改成/)
    checks.push({revisionHints:true})
    await startPair(desktopInputs.pair)
    assert.match(await prompt(),/前期.*后期.*波段.*阈值/)
    assert.doesNotMatch(await prompt(),/\d/)
    await say('核对两期影像，第1波段')
    await responseText('未读取像元')
    assert.match(await prompt(),/阈值/)
    assert.doesNotMatch(await prompt(),/波段|\d/)
    await shot('pair-input-limit')
    await say('阈值５')
    await ready(1)
    await drag([desktopInputs.raster])
    assert.match(await prompt(),/已添加影像.*数据有什么问题/)
    assert.doesNotMatch(await prompt(),/阈值|\d/)
    await input.press('Escape')
    await page.locator('.attachments button').first().waitFor({state:'hidden'})
    assert.match(await prompt(),/阈值改成/)
    await say('查看来源')
    await page.locator('.lineage .origins').last().locator('summary').click()
    const thresholdOrigins=await page.locator('.lineage .origins').last().innerText()
    assert.match(thresholdOrigins,/阈值/)
    assert.match(thresholdOrigins,/第 2 条消息/)
    await shot('pair-input-origins')
    checks.push({pairHints:true,freshAttachmentHint:true})
  }
  {
    await newChat()
    await drag([desktopInputs.fineGrid])
    await say('算一下这张影像的植被指数，出张图')
    await ready(1)
    await page.locator('.table summary').click()
    const areas=await page.locator('.validity tbody tr td:nth-child(3)').allTextContents()
    assert.deepEqual(areas,['<0.000001','0','0','0','0','0'])
    await page.locator('details.step summary').last().click()
    await visibleSoon(page.getByText(/六位小数.*像元数/))
    const fineSpan=await page.locator('.scale').evaluate(el=>{
      const [label,unit]=el.querySelector('span').innerText.split(' ')
      const pixels=el.querySelector('div').getBoundingClientRect().width
      const frame=document.querySelector('.preview .canvas')
      return {size:0.0002*pixels/Number(label),unit,short:Math.min(frame.clientHeight,frame.clientWidth)}
    })
    assert.equal(fineSpan.unit,'米')
    assert(fineSpan.size>fineSpan.short/2&&fineSpan.size<=fineSpan.short,JSON.stringify(fineSpan))
    await page.waitForFunction(()=>{
      const canvas=document.querySelector('.preview .canvas canvas')
      const {width,height}=canvas
      const bytes=canvas.getContext('2d').getImageData(0,0,width,height).data
      let drawn=0
      for(let alpha=3;alpha<bytes.length;alpha+=4)if(bytes[alpha])drawn++
      return drawn>Math.min(width,height)**2/4
    })
    await shot('fine-raster')
    checks.push({fineGridFit:true})
    checks.push({fineGridArea:true})
  }
  {
    await newChat()
    await drag([desktopInputs.rareInvalid])
    await say('算一下这张影像的植被指数，出张图')
    await ready(1)
    await page.locator('.table summary').click()
    const shares=await page.locator('.validity tbody tr td:last-child').allTextContents()
    assert.deepEqual(shares,['>99.9999%','<0.0001%','0%','0%','0%','0%'])
    await page.locator('.canvas:not(.old) .raster-extent').waitFor()
    assert.equal(await page.locator('.legend .invalid-pixel').locator('..').innerText(),'无效像元')
    await page.emulateMedia({forcedColors:'active',colorScheme:'light'})
    const fills=await page.evaluate(()=>{
      const pattern=selector=>getComputedStyle(document.querySelector(selector)).backgroundImage
      return {
        scale:pattern('.legend .ndvi-scale i'),key:pattern('.legend .invalid-pixel'),
        map:pattern('.canvas:not(.old) .raster-extent'),card:pattern('.card .thumb.raster')
      }
    })
    assert.match(fills.scale,/^linear-gradient/)
    assert.match(fills.key,/^repeating-linear-gradient/)
    assert.equal(fills.map,fills.key)
    assert.equal(fills.card,fills.key)
    await page.emulateMedia({forcedColors:'none',colorScheme:'light'})
    assert.match(await page.locator('.legend').innerText(),/抽样预览/)
    checks.push({rareInvalidShare:true})
  }
  {
    await newChat()
    await drag([{name:'相邻测点.csv',content:'点号,经度,纬度,EPSG\n01,114,30,4490\n02,114.00001,30,4490'}])
    const spread=async unit=>{
      assert((await page.locator('.scale span').innerText()).endsWith(unit))
      await page.waitForFunction(()=>{
        const canvas=document.querySelector('.preview .canvas canvas')
        if(!canvas)return false
        const {width,height}=canvas
        const data=canvas.getContext('2d').getImageData(0,0,width,height).data
        let low=width,high=-1
        for(let i=0;i<data.length;i+=4){
          if(data[i]===36&&data[i+1]===125&&data[i+2]===180&&data[i+3]===255){
            const x=(i/4)%width
            low=Math.min(low,x)
            high=Math.max(high,x)
          }
        }
        return high-low>width/2
      })
    }
    await say('这批坐标转成 2000 三度带 114 度')
    await ready(1)
    await spread('米')
    await say('还原为经纬度')
    await ready(2)
    await spread('度')
    await shot('neighbour-points')
    checks.push({nearbyPoints:true})
  }
  {
    await newChat()
    const layer=(name,type,coordinates)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},
      features:[{id:'1',type:'Feature',properties:{},geometry:{type,coordinates}}]
    })})
    await drag([
      layer('水源','Point',[500000,3300000]),
      layer('地块','Polygon',[[[500000,3300000],[500000.08,3300000],[500000.08,3300000.04],
        [500000,3300000.04],[500000,3300000]]])
    ])
    await say('离水源 0.01 米以内的地块有哪些')
    await ready(1)
    await page.waitForFunction(()=>{
      const canvas=document.querySelector('.preview .canvas canvas')
      if(!canvas)return false
      const {width,height}=canvas
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data
      let hit=0
      for(let i=0;i<data.length;i+=4){
        if(data[i]===239&&data[i+1]===112&&data[i+2]===78&&data[i+3]===255)hit++
      }
      return hit>Math.min(width,height)**2/8
    },null,{timeout:4800})
    const thumbnailHits=await page.locator('canvas.thumb').evaluate(canvas=>{
      const {width,height}=canvas
      const data=canvas.getContext('2d').getImageData(0,0,width,height).data
      let total=0
      for(let i=0;i<data.length;i+=4){
        if(data[i]===239&&data[i+1]===112&&data[i+2]===78&&data[i+3]===255)total++
      }
      return total
    })
    assert(thumbnailHits>10000,String(thumbnailHits))
    await shot('fine-buffer')
    checks.push({fineBuffer:true})
  }
  {
    const input=page.locator('textarea')
    const attachments=page.locator('.attachments button')
    const send=page.locator('[data-control=send_stop]')
    for(const reject of [false,true]){
      const note=reject?'取消失败的读取':'取消附件，保留这句话'
      await input.fill(note)
      if(reject)await drag([files[1]])
      await page.locator('main').evaluate((root,{file,reject})=>{
        const original=File.prototype.arrayBuffer
        window.cancelStarted=false
        window.cancelFinished=false
        window.queuedRead=false
        const gate=new Promise(resolve=>{window.releaseCancelled=resolve})
        File.prototype.arrayBuffer=async function(){
          if(this.name==='排队.geojson')window.queuedRead=true
          if(this.name!=='已取消.geojson')return original.call(this)
          window.cancelStarted=true
          try{
            await gate
            if(reject)throw new Error('cancelled')
            return await original.call(this)
          }finally{window.cancelFinished=true}
        }
        window.restoreCancelReader=()=>{File.prototype.arrayBuffer=original}
        for(const name of ['已取消.geojson','排队.geojson']){
          const transfer=new DataTransfer()
          transfer.items.add(new File([file.content],name))
          root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
        }
      },{file:files[0],reject})
      try{
        await page.waitForFunction(()=>window.cancelStarted)
        assert(await send.isDisabled())
        await input.press('Escape')
        await page.locator('.attachments').waitFor({state:'hidden',timeout:1800})
        assert(await send.isEnabled())
        assert(await page.locator('.preview').isVisible())
        await drag([files[0]])
        await page.evaluate(()=>window.releaseCancelled())
        await page.waitForFunction(()=>window.cancelFinished)
        await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
        assert.equal(await page.evaluate(()=>window.queuedRead),false)
        assert.equal(await input.inputValue(),note)
        assert.deepEqual(await attachments.allInnerTexts(),[files[0].name])
        assert(await send.isEnabled())
        await input.press('Escape')
      }finally{
        await page.evaluate(()=>{window.releaseCancelled();window.restoreCancelReader()})
      }
    }
    checks.push({escapePendingFiles:true})
  }
  {
    const input=page.locator('textarea')
    const checkHint=async pattern=>{
      const hint=await input.getAttribute('placeholder')
      assert.match(hint,pattern)
      assert.doesNotMatch(hint,/\d/)
    }
    const water=[files[0],{name:'水渠.geojson',content:files[1].content}]
    await newChat()
    await drag(water)
    await say('水渠周边2，按地块统计覆盖面积，计算投影 EPSG:4548')
    await visibleSoon(page.getByText(/填写源 EPSG 编号/))
    await checkHint(/原始.*EPSG/)
    await say('源 EPSG:4547')
    await visibleSoon(page.getByText(/缓冲半径需要/))
    await checkHint(/半径.*单位/)
    await say('2米')
    await visibleSoon(page.getByText(/计算投影 EPSG:4548 的适用范围/))
    await checkHint(/源 EPSG.*计算投影 EPSG/)
    await shot('correct-buffer-grid')
    await say('改用计算投影 EPSG:4526')
    await ready(1)
    await responseText(/2 米缓冲区覆盖.*EPSG:4547.*EPSG:4526/)
    await newChat()
    await drag(desktopInputs.guideInput)
    await say('学校周边100米缓冲，源 EPSG:4490')
    await visibleSoon(page.locator('.options button').filter({hasText:'计算投影 EPSG:4547'}))
    await checkHint(/计算投影.*EPSG/)
    checks.push({bufferHints:true})
  }
  {
    const created=page.waitForResponse(r=>r.url().endsWith('/api/chats')&&r.request().method()==='POST')
    await newChat()
    const empty=await (await created).json()
    const path='/api/chats/'+empty.id
    const pending={...empty,busy:{words:['用示例数据试试'],steps:[],total:1}}
    let submissions=0
    const handleSend=async route=>{
      submissions++
      await route.continue()
    }
    await page.route('**'+path+'/say',handleSend)
    // Observe chosen delays instead of comparing noisy elapsed time on CI.
    await page.evaluate(({path,pending})=>{
      const timer=window.setTimeout,request=window.fetch
      let active
      window.readDelays=[]
      window.setTimeout=(fn,ms,...args)=>timer((...params)=>{
        active=ms
        try{return fn(...params)}finally{active=undefined}
      },ms,...args)
      window.fetch=(url,...args)=>{
        if(url===path){
          window.readDelays.push(active)
          if(window.readDelays.length===1)return Promise.resolve(Response.json(pending))
          if(window.readDelays.length===2)return Promise.resolve(new Response('',{status:503}))
        }
        const response=request.call(window,url,...args)
        if(url===path+'/say')return response.then(r=>r.ok?Response.json(pending):r)
        return response
      }
      window.restoreTiming=()=>{window.fetch=request;window.setTimeout=timer}
    },{path,pending})
    try{
      await say('用示例数据试试')
      await ready(1)
      const times=await page.evaluate(()=>window.readDelays.slice(0,3))
      assert.equal(submissions,1)
      assert.equal(times.length,3)
      assert(times[0]>0&&times[0]<times[1],JSON.stringify(times))
      assert(times[2]>=2*times[1],JSON.stringify(times))
      checks.push({firstRead:times[0],laterRead:times[1],retryRead:times[2]})
    }finally{
      await page.evaluate(()=>window.restoreTiming())
      await page.unroute('**'+path+'/say',handleSend)
    }
  }
  {
    const created=page.waitForResponse(r=>r.url().endsWith('/api/chats')&&r.request().method()==='POST')
    await newChat()
    const empty=await (await created).json()
    const path='/api/chats/'+empty.id
    const busy={...empty,busy:{words:['用示例数据试试'],steps:[],total:1}}
    // Exercise the first two busy replies deterministically. The third
    // read goes to the service that handled the one real submission.
    await page.evaluate(({path,busy})=>{
      const request=window.fetch
      window.progressTrace={reads:[],sends:0}
      window.fetch=async(url,options)=>{
        const trace=window.progressTrace
        if(url===path+'/say'){
          trace.sends++
          const sent=await request.call(window,url,options)
          return sent.ok?Response.json(busy):sent
        }
        if(url===path){
          trace.reads.push(new Headers(options?.headers).get('X-SmartApp-Wait'))
          if(trace.reads.length<=2)return Response.json(busy,{headers:{'X-SmartApp-Wait':'progress'}})
        }
        return request.call(window,url,options)
      }
      window.restoreTrace=()=>{window.fetch=request}
    },{path,busy})
    try{
      await say('用示例数据试试')
      await ready(1)
      const trace=await page.evaluate(()=>window.progressTrace)
      assert.equal(trace.sends,1)
      assert.deepEqual(trace.reads.slice(0,3),['turn','progress',null])
      assert(trace.reads.slice(2).every(read=>read===null))
      assert.equal(await page.locator('article').count(),1)
      checks.push({progressOffer:true})
    }finally{
      await page.evaluate(()=>window.restoreTrace())
    }
  }
  {
    const created=page.waitForResponse(r=>r.url().endsWith('/api/chats')&&r.request().method()==='POST')
    await newChat()
    const empty=await (await created).json()
    const path='/api/chats/'+empty.id
    const busy={...empty,busy:{words:['用示例数据试试'],steps:[],total:1}}
    // Hold the offered read across navigation, then let the real reply
    // arrive after a draft has been entered in the new conversation.
    await page.evaluate(({path,busy})=>{
      const request=window.fetch
      const held=new Promise(resolve=>{window.releaseRead=resolve})
      window.lateReads=[]
      window.fetch=async(url,options)=>{
        if(url===path){
          window.lateReads.push(new Headers(options?.headers).get('X-SmartApp-Wait'))
          if(window.lateReads.length===1)return Response.json(busy,{headers:{'X-SmartApp-Wait':'progress'}})
          await held
          return request.call(window,url,options)
        }
        const response=await request.call(window,url,options)
        return url===path+'/say'&&response.ok?Response.json(busy):response
      }
      window.restoreSubmission=()=>{window.releaseRead();window.fetch=request}
    },{path,busy})
    try{
      await say('用示例数据试试')
      await page.waitForFunction(()=>window.lateReads.length===2)
      assert.deepEqual(await page.evaluate(()=>window.lateReads),['turn','progress'])
      await newChat()
      await page.locator('textarea').fill('另一段对话的草稿')
      const delivered=page.waitForResponse(r=>r.url().endsWith(path)&&r.request().method()==='GET')
      await page.evaluate(()=>window.releaseRead())
      const response=await delivered
      assert(response.ok())
      await response.finished()
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
      assert.deepEqual(await page.evaluate(()=>window.lateReads),['turn','progress'])
      assert.equal(await page.locator('textarea').inputValue(),'另一段对话的草稿')
      assert.equal(await page.locator('.preview,article').count(),0)
      await shot('followup-new-chat')
    }finally{
      await page.evaluate(()=>window.restoreSubmission())
    }
    await page.locator('.navigation button').nth(1).click()
    await ready(1)
    assert.equal(await page.locator('article').count(),1)
    checks.push({lateFollowup:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const layerButton=page.locator('button[data-control=layers]')
    const toggles=page.locator('.layers input')
    const legend=page.locator('.legend')
    const expand=page.locator('[data-control=expand]')
    for(const full of [false,true]){
      if(full)await expand.click()
      await layerButton.click()
      await toggles.first().focus()
      await page.keyboard.press('Escape')
      assert.equal(await page.locator('.preview').count(),1)
      assert.equal(await page.locator('main.full').count(),Number(full))
      assert.equal(await layerButton.getAttribute('aria-expanded'),'false')
      assert(await layerButton.evaluate(el=>document.activeElement===el))
      await layerButton.press('Enter')
      await toggles.first().uncheck()
      assert.equal(await legend.locator('.orange').count(),0)
      assert.equal(await legend.locator('.blue').count(),1)
      await toggles.last().uncheck()
      assert.equal(await legend.locator('.blue').count(),0)
      assert.equal(await legend.locator('small').count(),1)
      await toggles.first().check()
      await toggles.last().check()
      assert.equal(await legend.locator('.orange,.blue').count(),2)
      await layerButton.press('Escape')
      assert.equal(await toggles.count(),0)
    }
    await layerButton.press('Escape')
    assert.equal(await page.locator('main.full').count(),0)
    await page.locator('.preview').waitFor()
    checks.push({layerFocus:true,activeLegend:true})
  }
  {
    await newChat()
    const surveyPoint={type:'Feature',id:'A',properties:{},geometry:{type:'Point',coordinates:[114,30]}}
    await drag([{name:'站址.geojson',content:JSON.stringify({type:'FeatureCollection',features:[surveyPoint]})}])
    await say('检查数据，源 EPSG:4490，计算投影 EPSG:4547')
    await responseText('计算投影 EPSG:4547')
    const inspection=page.locator('details.step')
    await inspection.locator('summary').click()
    const ranges=inspection.locator('.vectorExtents')
    assert.equal(await ranges.count(),1)
    assert.match(await ranges.innerText(),/站址.geojson/)
    const grids=ranges.locator('dl')
    assert.equal(await grids.count(),2)
    assert.match(await grids.first().innerText(),/EPSG:4490.*经度.*114.*纬度.*30/s)
    assert.match(await grids.last().innerText(),/EPSG:4547.*东坐标.*500000.*北坐标/s)
    assert.equal(await page.locator('.preview').count(),0)
    await shot('vector-extents')
    await page.setViewportSize({width:720,height:640})
    assert(await ranges.evaluate(el=>el.scrollWidth<=el.clientWidth+1))
    await page.setViewportSize({width:1366,height:768})
    await say('检查数据，源 EPSG:4490，计算投影 EPSG:4548')
    await responseText('计算投影 EPSG:4548')
    assert.equal(await page.locator('.vectorExtents').count(),1)
    checks.push({checkedVectorExtents:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const old=await page.locator('.preview .mapname').innerText()
    const east=6378137*Math.PI/6
    const vector=(name,type,coordinates)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:3832'}},
      features:[{type:'Feature',id:'0',properties:{},geometry:{type,coordinates}}]
    })})
    await drag([vector('学校','Point',[east-20,3300050]),vector('地块','Polygon',[[
      [east-50,3300000],[east+50,3300000],[east+50,3300100],[east-50,3300100],[east-50,3300000]
    ]])])
    await say('源 EPSG:3832，计算投影 EPSG:3395，学校周边做500米缓冲区')
    const issue=page.locator('.response > p').filter({hasText:'180° 经线'})
    await issue.waitFor()
    assert.match(await issue.innerText(),/地块.geojson.*EPSG:3832.*EPSG:3395.*拆分/s)
    assert.equal(await page.locator('.preview .mapname').innerText(),old)
    assert.equal(await page.locator('.card').count(),1)
    await shot('pacific-stop')
    await say('改用计算投影 EPSG:3832')
    await ready(2)
    const summary=page.locator('.response > p').last()
    assert.match(await summary.innerText(),/15\.00 亩.*投影变形/s)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await shot('pacific-map')
    // Exercise the history response separately from the live unavailable
    // view. The API tests open an actual early project with this condition.
    const title=await page.locator('.preview .mapname').innerText()
    await page.evaluate(()=>{
      const previous=window.fetch
      window.fetch=async(path,options)=>{
        const reply=await previous(path,options)
        if(!/^\/api\/chats\/[^/]+\/version\/1$/.test(String(path)))return reply
        window.fetch=previous
        if(!reply.ok)throw Error('Cannot load prior map')
        const history=await reply.json()
        if(history.current?.version!==1)throw Error('Unexpected prior map')
        return Response.json({...history,current:{version:1,parent:0,unavailable:true},
          before:null,viewWarning:'第 1 版在 180° 经线附近有错误连线，已隐藏地图和表格。请核对原件和投影后重算。'})
      }
    })
    await page.locator('.past').filter({hasText:'第 1 版'}).first().click()
    await page.getByRole('alert').filter({hasText:'180°'}).waitFor()
    assert.equal(await page.locator('.preview .mapname').innerText(),title)
    assert.equal(await page.locator('.card').count(),1)
    await shot('pacific-history-warning')
    await say('撤销')
    await responseText('已回到第 1 版')
    await ready(1)
    assert.equal(await page.locator('.preview .mapname').innerText(),old)
    checks.push({pacificEdges:true})
  }
  {
    await newChat()
    const p={type:'Feature',id:'A',properties:{},geometry:{type:'Point',coordinates:[114,30]}}
    const data=[{name:'检查点.geojson',content:JSON.stringify({type:'FeatureCollection',features:[p]})}]
    const hint=()=>page.locator('textarea').getAttribute('placeholder')
    await drag(data)
    await say('检查图层，源 EPSG:4490')
    await responseText('按源 EPSG:4490')
    assert.match(await hint(),/预检.*补充计算投影/)
    await say('计算投影 EPSG:4548')
    await responseText('计算投影 EPSG:4548 的适用范围')
    assert.match(await hint(),/预检.*源 EPSG.*计算投影 EPSG/)
    assert.doesNotMatch(await hint(),/\d/)
    await say('改用计算投影 EPSG:4547')
    await responseText('计算投影 EPSG:4547')
    assert.equal(await page.locator('.vectorExtents').count(),1)
    assert.equal(await page.locator('.preview').count(),0)
    await drag(data)
    assert.doesNotMatch(await hint(),/预检/)
    assert.match(await hint(),/新附件/)
    await page.locator('textarea').press('Escape')
    assert.match(await hint(),/预检.*源 EPSG/)
    checks.push({vectorPreflightHints:true})
  }
  {
    await newChat()
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    const box=(id,x)=>({id,type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[
      [x,3300000],[x+1,3300000],[x+1,3300001],[x,3300001],[x,3300000]
    ]]}})
    await drag([
      data('水源',[{type:'Feature',id:'A',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}]),
      data('地块',[box('有间隔',500000+1/256),box('相接',499999)])
    ])
    await say('半径1米缓冲区')
    await ready(1)
    const ledger=page.locator('details.table').last()
    await ledger.locator('summary').click()
    const rows=ledger.locator('.scroll tbody tr')
    assert.deepEqual(await rows.locator('td:first-child').allTextContents(),['有间隔','相接'])
    assert.deepEqual(await rows.locator('td:nth-child(2)').allTextContents(),['0.00390625','0.00'])
    assert.match(await ledger.locator('summary').innerText(),/按地块原顺序/)
    await shot('parcel-order')
    checks.push({parcelOrder:true})
  }
  {
    await newChat()
    await drag([desktopInputs.raster])
    await say('查看波段')
    const panel=page.locator('.bands').last()
    await panel.waitFor()
    const pair=panel.locator('.calibration li')
    assert.equal(await pair.count(),2)
    assert.match(await pair.first().textContent(),/红光.*第 2 层.*缩放 1.*偏移 0.*reflectance/)
    assert.match(await pair.last().textContent(),/近红外.*第 1 层.*缩放 1.*偏移 0.*reflectance/)
    assert.doesNotMatch(await panel.innerText(),/默认值|未声明单位/)
    await shot('band-calibration')
    await drag([desktopInputs.scenes[0]])
    await say('B04 和 B08 分别在第几层')
    await visibleSoon(page.getByText(/B04 在第 3 层，B08 在第 2 层/))
    assert.match(await pair.first().textContent(),/B04.*第 3 层.*未声明单位.*含默认值/)
    assert.match(await pair.last().textContent(),/B08.*第 2 层.*未声明单位.*含默认值/)
    await drag([desktopInputs.scenes[1]])
    await say('识别红光和近红外')
    await panel.locator('canvas').first().waitFor()
    assert.equal(await pair.count(),0)
    checks.push({bandFactors:true})
  }
  {
    await newChat()
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    const box=(id,x)=>({id,type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[
      [x,3300000],[x+1,3300000],[x+1,3300001],[x,3300001],[x,3300000]
    ]]}})
    const longId='地块-'+('0123456789'.repeat(7))
    await drag([
      data('水源',[{type:'Feature',id:'S',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}]),
      data('地块',Array.from({length:300},(_,i)=>box(i===299?longId:'P-'+String(i+1).padStart(10,'0'),500000+i*2)))
    ])
    await say('半径800米缓冲区')
    await ready(1)
    const ledger=page.locator('details.table').last()
    await ledger.locator('summary').click()
    const panel=ledger.locator('.scroll')
    await panel.locator('table.windowed').waitFor()
    await panel.evaluate(el=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))))
    const pin=await panel.evaluate(el=>{
      el.scrollLeft=el.scrollWidth
      const left=el.getBoundingClientRect().left
      const title=el.querySelector('th').getBoundingClientRect()
      const first=el.querySelector('td').getBoundingClientRect()
      return {distance:el.scrollLeft,row:first.left-left,heading:title.left-left}
    })
    assert.ok(pin.distance>0&&Math.abs(pin.row)<1&&Math.abs(pin.heading)<1,JSON.stringify(pin))
    await shot('parcel-columns')
    await panel.evaluate(el=>{el.scrollTop=el.scrollHeight})
    const longCell=panel.getByText(longId,{exact:true})
    await longCell.waitFor({state:'attached'})
    await page.waitForFunction(()=>getComputedStyle(document.querySelector('table.windowed tbody tr:last-child td')).position!=='sticky')
    const shifted=await panel.evaluate(el=>{
      el.scrollLeft=el.scrollWidth
      const cell=el.querySelector('tbody tr:last-child td')
      return cell.getBoundingClientRect().left<el.getBoundingClientRect().left && cell.clientWidth>=cell.scrollWidth-1
    })
    assert.ok(shifted)
    const inspectColumns=()=>panel.evaluate(el=>{
      const table=el.querySelector('table')
      const row=table.tBodies[0].rows[0]
      const start=el.getBoundingClientRect().left+el.clientLeft
      const end=start+el.clientWidth
      const left=Math.max(start,row.cells[0].getBoundingClientRect().right)
      const columns=Array.from(row.cells).slice(1).map(cell=>{
        const label=table.tHead.rows[0].cells[cell.cellIndex],box=cell.getBoundingClientRect()
        const whole=box.left>=left-1&&box.right<=end+1
        return {index:cell.cellIndex,whole,shown:getComputedStyle(cell).opacity==='1',
          title:getComputedStyle(label).opacity==='1',width:Math.round(box.width)}
      })
      return {width:el.clientWidth,id:row.cells[0].offsetWidth,pin:table.classList.contains('pinId'),
        x:el.scrollLeft,xMax:el.scrollWidth-el.clientWidth,columns}
    })
    const verifyPanel=async()=>{
      await panel.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
      const state=await inspectColumns()
      assert.deepEqual(state.columns.filter(c=>c.whole!==c.shown||c.whole!==c.title),[],JSON.stringify(state))
      return state
    }
    const endReadings=await verifyPanel()
    assert(!endReadings.pin&&endReadings.columns.at(-1).shown)
    await panel.evaluate(el=>{el.scrollTop=0})
    await page.waitForFunction(()=>document.querySelector('.parcelTable .pinId'))
    const firstReadings=await verifyPanel()
    assert(firstReadings.pin&&firstReadings.columns.at(-1).shown)
    await panel.evaluate(el=>{el.scrollLeft=0})
    assert((await verifyPanel()).columns[0].shown)
    checks.push({pinnedParcelId:true,wideIdScrollable:true})
  }
  {
    await newChat()
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    const box=(id,x)=>({id,type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[
      [x,3300000],[x+1,3300000],[x+1,3300001],[x,3300001],[x,3300000]
    ]]}})
    await drag([
      data('水源',[{type:'Feature',id:'A',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}]),
      data('地块',[box('地块A',500000.5),box('相接',499999)])
    ])
    await say('半径1米缓冲区')
    await ready(1)
    const ledger=page.locator('details.table').last()
    await ledger.locator('summary').click()
    const frame=ledger.locator('.scroll')
    await frame.waitFor()
    const sizes=await frame.evaluate(el=>({width:el.clientWidth,full:el.scrollWidth}))
    assert.ok(sizes.full<=sizes.width+1,JSON.stringify(sizes))
    assert.match(await frame.innerText(),/覆盖面积（平方米）/)
    await shot('parcel-headings')
    checks.push({compactParcelColumns:true})
  }
  {
    await newChat()
    const prompt=()=>page.locator('textarea').getAttribute('placeholder')
    await drag(desktopInputs.regions)
    await say('先看看这两张图和地块能不能一起算，第1层')
    await responseText('地块的源坐标系是什么')
    assert.match(await prompt(),/地块.*EPSG/)
    await say('EPSG:4547')
    await responseText('3 个地块')
    assert.match(await page.locator('.response > p').last().innerText(),/未读取像元/)
    assert.equal(await page.locator('.card').count(),0)
    assert.match(await prompt(),/阈值/)
    await shot('parcel-preflight')
    await say('阈值5')
    await ready(1)
    await page.locator('.legend .increase').waitFor()
    assert.match(await page.locator('.response > p').last().innerText(),/^地块内变化面积为.+全图变化面积为/s)
    await page.locator('.table summary').last().click()
    await page.locator('table.zonal').last().waitFor()
    assert.equal(await page.locator('table.zonal tbody tr').count(),3)
    await shot('parcel-after-preflight')
    checks.push({parcelPreflight:true})
  }
  {
    await newChat()
    const body=desktopInputs.survey.replace('x,y,z,ref_x,ref_y,ref_z','e,n,h,ref_e,ref_n,ref_h').replace(/^\uFEFF/,'')
    const content='\uFEFF'+body
    await drag([{name:'联测原表.csv',content}])
    await say('求四参数，EPSG:4547，椭球高')
    await ready(1)
    await say('查看来源')
    await page.locator('.lineage details:not(.origins) summary').click()
    const csvSource=page.locator('.lineage .file').filter({hasText:'联测原表.csv'})
    const {createHash}=await import('node:crypto')
    const sha=text=>createHash('sha256').update(text).digest('hex')
    assert.deepEqual(await csvSource.locator('code').allTextContents(),[content,body].map(sha))
    const description=await csvSource.innerText()
    assert(description.includes('UTF-8-SIG'))
    assert(description.includes('UTF-8 文本 · '+Buffer.byteLength(body).toLocaleString()+' 字节'))
    assert(!description.includes('点号、东、北三列'))
    assert(await csvSource.evaluate(el=>el.scrollWidth<=el.clientWidth))
    checks.push({pairDigest:true})
    await shot('pair-sources')
  }
  {
    await newChat()
    const [site]=desktopInputs.gpkgBatch
    await drag([site,desktopInputs.damagedLayer])
    await say('学校周边500米缓冲，面积按公顷显示')
    const option=text=>page.locator('.options button').filter({hasText:text})
    const placeholder=()=>page.locator('[data-control=input]').getAttribute('placeholder')
    await option('使用图层“uncovered”').waitFor()
    assert.match(await placeholder(),/图层名/)
    await option('使用图层“uncovered”').click()
    await option('使用编号“parcel_id”').waitFor()
    assert.match(await placeholder(),/编号字段名/)
    await option('使用编号“parcel_id”').click()
    await visibleSoon(page.locator('.problems li').filter({hasText:/第 2 行.*几何头/}))
    assert.equal(await page.locator('.card').count(),0)
    assert.equal(await option('使用图层“uncovered”').count(),0)
    assert.match(await placeholder(),/图层名/)
    await shot('gpkg-layer-retry')
    await option('使用图层“田块”').click()
    await option('使用编号“宗地号”').waitFor()
    assert.match(await placeholder(),/编号字段名/)
    await say('宗地号')
    await ready(1)
    await responseText(/覆盖 2 个地块.*2 公顷/)
    assert.match(await readCsv(),/"地-001"/)
    assert.doesNotMatch(await placeholder(),/图层名|编号字段名/)
    checks.push({layerRetry:true})
  }
  {
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    await say('改成550米')
    await ready(2)
    await newChat()
    await page.evaluate(()=>{
      const previous=window.fetch
      window.fetch=async(path,options)=>{
        const response=await previous(path,options)
        if(!/^\/api\/chats\/[^/]+$/.test(String(path)))return response
        window.fetch=previous
        const state=await response.json()
        return Response.json({...state,current:{version:2,parent:1,unavailable:true},
          before:null,viewWarning:'这版结果与保存记录不符，已隐藏。可以说“撤销”返回上一版，或核对项目备份。'})
      }
    })
    await page.locator('.navigation button').nth(1).click()
    const caution=page.getByRole('alert').filter({hasText:'已隐藏'})
    await caution.waitFor({timeout:5000})
    assert.equal(await page.locator('.preview').count(),0)
    await shot('unavailable-result')
    await say('撤销')
    await ready(1)
    await caution.waitFor({state:'hidden'})
    checks.push({hiddenInvalidResult:true})
  }
  {
    // The POST has been accepted. Only a later read sees the failed commit.
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const input=page.locator('textarea')
    const warning=page.locator('.dock [role=alert]')
    const single={name:'核对.csv',content:'编号,E,N\nA,500000,3000000'}
    await drag([single])
    await page.evaluate(()=>{
      const original=window.fetch
      const held=new Promise(resolve=>{window.releaseFailure=resolve})
      const receipt='f'.repeat(32)
      window.fetch=async(path,options)=>{
        if(String(path).endsWith('/say')){
          const previous=await (await original(path.slice(0,-4))).json()
          const body=JSON.parse(options.body)
          return Response.json({...previous,busy:{words:[body.text],steps:[],total:1},acceptedAt:1,receipt})
        }
        if(/^\/api\/chats\/[^/]+$/.test(String(path))){
          window.fetch=original
          window.readingFailure=true
          await held
          const previous=await (await original(path,options)).json()
          return Response.json({...previous,warning:'刚才的请求未保存。项目记录核对失败，请检查备份。',unsavedReceipt:receipt})
        }
        return original(path,options)
      }
    })
    try{
      await say('查看这份表格')
      await page.waitForFunction(()=>window.readingFailure===true)
      await input.fill('下一条还没发')
    }finally{await page.evaluate(()=>window.releaseFailure())}
    await warning.filter({hasText:'未保存'}).waitFor({timeout:4500})
    assert.equal(await input.inputValue(),'下一条还没发')
    assert.equal(await page.locator('.attachments button').count(),0)
    await input.press('Alt+ArrowUp')
    assert.equal(await input.inputValue(),'查看这份表格')
    const item=page.locator('.attachments button')
    assert.equal(await item.count(),1)
    assert.equal((await item.innerText()).trim(),single.name)
    await shot('rollback-draft')
    await item.click()
    await input.fill('')
    await input.press('Alt+ArrowUp')
    assert.equal(await input.inputValue(),'下一条还没发')
    assert.equal(await page.locator('.attachments button').count(),0)
    await say('改为650米')
    await ready(2)
    assert.equal(await warning.count(),0)
    checks.push({rollbackDraft:true})
  }
  {
    await newChat()
    const [before,bad,duplicate,corrected]=desktopInputs.replacements
    const compare='比较两期影像，第 1 波段，阈值 5'
    await drag([before,bad])
    await say(compare)
    const answer=page.locator('.response > p').last()
    await visibleSoon(answer.filter({hasText:/后期.tif.*无数据值/}))
    assert.equal(await page.locator('.card').count(),0)
    await shot('nodata-refused')
    await drag([before,duplicate])
    await say(compare)
    await visibleSoon(page.locator('.problems li').filter({hasText:/后期.*像元大小标签重复/}))
    assert.match(await answer.innerText(),/两期影像/)
    assert.equal(await page.locator('.card').count(),0)
    await shot('grid-refused')
    await drag([before,corrected])
    await say(compare)
    await ready(1)
    assert.match(await answer.innerText(),/变化面积为 100 平方米.*增加 1 个像元.*排除 0 个无效像元/)
    await shot('raster-replaced')
    checks.push({correctedTags:true})
  }
  {
    await newChat()
    const [a,b,control,changed]=desktopInputs.integerPairs
    const question='比较两期影像，第 1 波段，阈值 5'
    const response=page.locator('.response > p').last()
    await drag([a,b])
    await say(question)
    await visibleSoon(response.filter({hasText:/后期影像.*第 1 层.*整数.*精度/}))
    assert.equal(await page.locator('.card').count(),0)
    await shot('integer-warning')
    await drag([control,changed])
    await say(question)
    await ready(1)
    assert.match(await response.innerText(),/变化面积为 100 平方米.*增加 1 个像元/)
    await shot('integer-control')
    await drag([b,a])
    await say(question)
    await visibleSoon(response.filter({hasText:/前期影像.*第 1 层.*整数.*精度/}))
    assert.equal(await page.locator('.card').count(),1)
    assert.match(await page.locator('.mapname').innerText(),/第 1 版/)
    const prompt=()=>page.locator('textarea').getAttribute('placeholder')
    assert.match(await response.innerText(),/仍保留第 1 版/)
    assert.match(await prompt(),/核对.*影像.*重新添加/)
    assert.doesNotMatch(await prompt(),/阈值|波段/)
    await shot('integer-preserved')
    await drag([changed,control])
    assert.match(await prompt(),/前期.*后期.*波段.*阈值/)
    await say(question)
    await ready(2)
    assert.equal(await response.innerText(),'全图变化面积为 100 平方米。增加 0 个像元，减少 1 个，未变 3 个，排除 0 个无效像元。')
    assert.match(await prompt(),/阈值改成/)
    await shot('integer-resubmitted')
    checks.push({integerPrecision:true,retryHint:true})
  }
  {
    await newChat()
    const [a,b,c,d]=desktopInputs.differencePairs
    const question='比较两期影像，第 1 波段，阈值 1'
    const response=page.locator('.response > p').last()
    await drag([a,b])
    await say(question)
    await visibleSoon(response.filter({hasText:/整数差值.*精度.*第 1 行.*第 1 列/}))
    assert.equal(await page.locator('.card').count(),0)
    assert.equal(await page.locator('.preview').count(),0)
    await shot('difference-warning')
    await drag([c,d])
    await say(question)
    await ready(1)
    assert.match(await response.innerText(),/变化面积为 100 平方米.*增加 1 个像元/)
    assert.match(await page.locator('.mapname').innerText(),/第 1 版.*阈值 1/)
    await shot('difference-control')
    await drag([b,a])
    await say(question)
    await visibleSoon(response.filter({hasText:/整数差值.*精度.*第 1 行.*第 1 列/}))
    assert.equal(await page.locator('.card').count(),1)
    assert.match(await page.locator('.mapname').innerText(),/第 1 版/)
    await shot('difference-preserved')
    checks.push({differenceRecovery:true})
  }
  {
    await newChat()
    await drag(desktopInputs.corners)
    await say('比较两期影像，第 1 波段，阈值 11')
    await ready(1)
    await say('阈值改成 10')
    await ready(2)
    await shot('all-corners')
    await assertRasterVisible()
    const slider=page.locator('.compare input')
    await slider.fill('50')
    await shot('all-corners-compare')
    await assertRasterVisible()
    await slider.press('End')
    await shot('all-corners-before')
    await assertRasterVisible()
    await slider.press('Home')
    checks.push({rasterCorners:true})
    await say('标题改成沿江试验范围北区两期影像变化示例成果与四角像元对照记录')
    await ready(3)
    await slider.fill('50')
    for(const [width,height] of [[980,700],[840,620],[720,640]]){
      await page.setViewportSize({width,height})
      if(width===720)await page.emulateMedia({colorScheme:'dark'})
      await shot('raster-layout-'+width)
      if(width===720)await assertStackedResult(3)
      const backdrops=await page.locator('.preview .raster-extent').evaluateAll(nodes=>nodes.map(node=>{
        const bounds=node.getBoundingClientRect()
        return [bounds.x,bounds.y,bounds.width,bounds.height,getComputedStyle(node).backgroundImage]
      }))
      assert.equal(backdrops.length,2)
      assert.deepEqual(backdrops[0],backdrops[1])
      assert(backdrops[0][2]>0&&backdrops[0][3]>0)
      assert.equal(backdrops[0][4],await page.locator('.legend .invalid-pixel').evaluate(n=>getComputedStyle(n).backgroundImage))
      await assertRasterVisible()
      const boxes=await page.evaluate(()=>{
        const root=document.querySelector('.preview')
        const rect=node=>{const {left,top,right,bottom}=node.getBoundingClientRect()
          return {left,top,right,bottom}}
        return ['.legend','.compare','.scale'].map(s=>{
          const node=root.querySelector(s)
          const box=rect(node)
          const hit=document.elementFromPoint((box.left+box.right)/2,(box.top+box.bottom)/2)
          return {...box,visible:node.contains(hit)}
        })
      })
      for(let i=0;i<boxes.length;i++){
        const p=boxes[i]
        assert(p.visible,JSON.stringify(boxes))
        for(const q of boxes.slice(i+1))
          assert(p.right<=q.left||q.right<=p.left||p.bottom<=q.top||q.bottom<=p.top,JSON.stringify(boxes))
      }
      assert.equal(await slider.inputValue(),'50')
      assert.match(await page.locator('.mapname').innerText(),/像元对照记录.*改后.*第 3 版.*改前.*第 2 版/s)
    }
    const expand=page.locator('[data-control=expand]')
    await expand.click()
    await page.locator('main.full').waitFor()
    await shot('raster-compact-full')
    await assertRasterVisible()
    await expand.click()
    await page.locator('main.full').waitFor({state:'hidden'})
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    await shot('raster-restored')
    await assertRasterVisible()
    checks.push({rasterLayout:true})
    await page.emulateMedia({colorScheme:'light'})
    await shot('raster-fit-before-zoom')
    const target=await page.locator('.preview .canvas:not(.old)').boundingBox()
    const scale=page.locator('.scale span')
    const original=await scale.innerText()
    await page.mouse.move(target.x+target.width*.7,target.y+target.height*.4)
    await page.mouse.wheel(0,-440)
    await page.waitForFunction(initial=>document.querySelector('.scale span').innerText!==initial,original)
    await page.waitForFunction(async()=>{
      const map=document.querySelector('.preview .canvas:not(.old) canvas')
      const previous=map.style.transform
      const bar=document.querySelector('.scale div')
      const width=bar.style.width
      await new Promise(resolve=>setTimeout(resolve,150))
      return map.style.transform===previous&&width===bar.style.width
    })
    await shot('raster-manual-zoom')
    const manual=await scale.innerText()
    await page.emulateMedia({colorScheme:'dark'})
    await shot('raster-manual-dark')
    const theme=await scale.innerText()
    await expand.click()
    await page.locator('main.full').waitFor()
    await shot('raster-manual-full')
    const enlarged=await scale.innerText()
    await expand.click()
    await page.locator('main.full').waitFor({state:'hidden'})
    await page.emulateMedia({colorScheme:null})
    await shot('raster-manual-return')
    const restored=await scale.innerText()
    assert.notEqual(original,manual)
    assert.deepEqual([theme,enlarged,restored],[manual,manual,manual])
    await say('阈值改成 11')
    await ready(4)
    await shot('raster-refit')
    assert.equal(await slider.inputValue(),'0')
    assert.equal(await scale.innerText(),original)
    await assertRasterVisible()
    checks.push({keepRasterZoom:true})
  }
  {
    await newChat()
    await page.emulateMedia({reducedMotion:'no-preference'})
    await drag(desktopInputs.classes)
    await say('比较两期影像，第 1 波段，阈值 10')
    await ready(1)
    const ring=page.locator('.preview .revision-ring')
    assert.equal(await ring.count(),0)
    await say('比较两期影像，第 2 波段，阈值 10')
    await ready(2)
    const note=page.locator('.revision-note')
    await ring.waitFor()
    await note.filter({hasText:'金色轮廓标出类别改动'}).waitFor()
    await shot('revision-classes')
    const mask=await ring.evaluate(node=>{
      const bytes=node.getContext('2d').getImageData(0,0,node.width,node.height).data
      let paint=0,covered=0
      for(let i=3;i<bytes.length;i+=4)if(bytes[i])paint++
      for(const [x,y] of [[.5,.5],[.5,.28],[.5,.72]]){
        const offset=Math.floor(y*node.height)*node.width+Math.floor(x*node.width)
        if(bytes[offset*4+3])covered++
      }
      return {paint,covered}
    })
    assert(mask.paint>0&&!mask.covered)
    const edges=await ring.evaluate((node,grid)=>{
      const box=node.getBoundingClientRect()
      const d=node.getContext('2d').getImageData(0,0,node.width,node.height).data
      const span=grid.bottom-grid.top
      return [-1,0,1].map(column=>{
        const x=Math.round(node.width*(.5+column*span/(3*box.width)))
        const painted=new Set()
        for(let y=0;y<node.height;y++){
          if(!d[(y*node.width+x)*4+3])continue
          const screen=box.top+y*box.height/node.height
          painted.add(Math.round((screen-grid.top)*3/span)||0)
        }
        return [...painted]
      })
    },await rasterClearance())
    assert.deepEqual(edges,[[0,1],[1,2],[0,1]])
    await revisionGone(ring)
    assert.equal(await note.count(),0)
    await shot('revision-settled')
    checks.push({revisionClasses:true})
    const slider=page.locator('.compare input')
    await say('比较两期影像，第 1 波段，阈值 10')
    await ready(3)
    await ring.waitFor()
    await slider.fill('50')
    assert.equal(await ring.count(),0)
    assert.equal(await note.count(),0)
    await shot('revision-cleared')
    await say('比较两期影像，第 2 波段，阈值 10')
    await ready(4)
    await ring.waitFor()
    await page.emulateMedia({reducedMotion:'reduce'})
    await revisionGone(ring)
    await say('比较两期影像，第 1 波段，阈值 10')
    await ready(5)
    await shot('revision-reduced')
    assert.equal(await ring.count(),0)
    assert.equal(await note.count(),0)
    await page.emulateMedia({reducedMotion:'no-preference'})
    await say('比较两期影像，第 2 波段，阈值 10')
    await ready(6)
    await ring.waitFor()
    const point=await ring.boundingBox()
    await page.mouse.move(point.x+point.width/2,point.y+point.height/2)
    await page.mouse.wheel(0,-150)
    await page.waitForFunction(()=>!document.querySelector('.revision-ring'))
    assert.equal(await note.count(),0)
    await page.emulateMedia({reducedMotion:null})
    checks.push({revisionInteractions:true})
    await page.evaluate(()=>{
      window.observedRings=0
      window.ringObserver=new MutationObserver(list=>{
        for(const mutation of list)for(const node of mutation.addedNodes){
          if(node.nodeType===1&&node.classList.contains('revision-ring'))window.observedRings++
        }
      })
      window.ringObserver.observe(document.body,{subtree:true,childList:true})
    })
    await say('标题改成两版对照')
    await ready(7)
    await shot('revision-title')
    for(const [files,first,next,name] of [
      [desktopInputs.classValidity,10,'比较两期影像，第 2 波段，阈值 10','validity'],
      [desktopInputs.classSample,11,'阈值改成 10','sampled']
    ]){
      await newChat()
      await drag(files)
      await say('比较两期影像，第 1 波段，阈值 '+first)
      await ready(1)
      await say(next)
      await ready(2)
      await shot('revision-'+name)
      assert.equal(await ring.count(),0)
    }
    assert.equal(await page.evaluate(()=>{
      window.ringObserver.disconnect()
      return window.observedRings
    }),0)
    checks.push({revisionExceptions:true})
  }
  {
    await newChat()
    const [a,b,c,d,e,f]=desktopInputs.calibrationPairs
    const question='比较两期影像，第 1 波段，阈值 1'
    const answer=page.locator('.response > p').last()
    await drag([a,b])
    await say(question)
    await visibleSoon(answer.filter({hasText:/第 1 层.*偏移.*舍入.*重新/}))
    assert.equal(await page.locator('.preview').count(),0)
    await shot('calibration-refused')
    await drag([c,d])
    await say(question)
    await ready(1)
    assert.match(await answer.innerText(),/增加 1 个像元/)
    for(const [items,reason] of [[[a,b],/偏移.*舍入.*仍保留第 1 版/],[[e,f],/偏移.*变成零.*仍保留第 1 版/]]){
      await drag(items)
      await say(question)
      await visibleSoon(answer.filter({hasText:reason}))
      assert.equal(await page.locator('.card').count(),1)
      assert.match(await page.locator('.mapname').innerText(),/第 1 版/)
    }
    await shot('calibration-preserved')
    await drag([d,c])
    await say(question)
    await ready(2)
    assert.equal(await answer.innerText(),'全图变化面积为 100 平方米。增加 0 个像元，减少 1 个，未变 3 个，排除 0 个无效像元。')
    await say('阈值改成 2')
    await ready(3)
    assert.match(await page.locator('.mapname').innerText(),/第 3 版.*阈值 2/)
    await shot('calibration-retry')
    checks.push({calibrationRetry:true})
  }
  {
    await newChat()
    const editor=page.locator('textarea')
    const attachment=page.locator('.attachments button')
    const holdDrop=async()=>{
      await page.locator('main').evaluate((root,file)=>{
        const original=File.prototype.arrayBuffer
        const hold=new Promise(resolve=>{window.finishImport=resolve})
        File.prototype.arrayBuffer=async function(){
          File.prototype.arrayBuffer=original
          window.importWaiting=true
          await hold
          return original.call(this)
        }
        window.importWaiting=false
        const transfer=new DataTransfer()
        transfer.items.add(new File([file.content],file.name))
        root.dispatchEvent(new DragEvent('drop',{dataTransfer:transfer,bubbles:true,cancelable:true}))
      },files[0])
      await page.waitForFunction(()=>window.importWaiting)
    }
    await editor.fill('地块还没发')
    await holdDrop()
    await page.keyboard.press('Control+k')
    const search=page.locator('.search input')
    await search.fill('历史')
    await page.evaluate(()=>window.finishImport())
    await attachment.first().waitFor()
    assert(await search.evaluate(el=>el===document.activeElement),'import stole search focus')
    await page.keyboard.insertText('地图')
    assert.equal(await search.inputValue(),'历史地图')
    assert.equal(await editor.inputValue(),'地块还没发')
    await shot('import-search')
    await page.keyboard.press('Escape')
    await search.waitFor({state:'hidden'})
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.equal(await attachment.count(),1)
    await attachment.first().click()
    await holdDrop()
    await page.locator('.settingsFoot [data-control=settings]').first().click()
    const setting=page.locator('.preferences select').first()
    await setting.focus()
    await page.evaluate(()=>window.finishImport())
    await attachment.first().waitFor()
    assert(await setting.evaluate(el=>el===document.activeElement),'import stole settings focus')
    assert.equal(await editor.inputValue(),'地块还没发')
    await shot('import-settings')
    await page.keyboard.press('Escape')
    await setting.waitFor({state:'hidden'})
    await attachment.first().click()
    await drag([files[0]])
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.equal((await attachment.first().innerText()).trim(),files[0].name)
    checks.push({importFocus:true})
  }
  {
    await page.locator('[data-control=new_chat]').click()
    const editor=page.locator('textarea')
    await page.waitForFunction(()=>document.activeElement===document.querySelector('textarea')&&
      !document.querySelector('textarea').value&&!document.querySelector('.attachments'))
    const pending='  回到这一版\n保留附件  '
    await editor.fill(pending)
    await drag([files[1]])
    let release
    const gate=new Promise(done=>{release=done})
    const arrived=page.waitForRequest(req=>req.url().endsWith('/say'))
    await page.route('**/api/chats/*/say',async route=>{
      await gate
      await route.fulfill({status:200,contentType:'application/json',body:'{'})
    },{times:1})
    await editor.press('Enter')
    await arrived
    await page.keyboard.press('Control+k')
    const search=page.locator('.search input')
    await search.fill('河流')
    release()
    await page.locator('.dock [role=alert]').waitFor()
    assert(await search.evaluate(el=>el===document.activeElement),'recovery stole search focus')
    await page.keyboard.insertText('地块')
    assert.equal(await search.inputValue(),'河流地块')
    assert.equal(await editor.inputValue(),pending)
    assert.equal(await page.locator('.attachments button').count(),1)
    assert.equal((await page.locator('.attachments button').innerText()).trim(),files[1].name)
    await shot('recovery-search')
    await page.keyboard.press('Escape')
    await search.waitFor({state:'hidden'})
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.equal(await editor.inputValue(),pending)
    checks.push({recoveryFocus:true})
  }
  {
    const editor=page.locator('textarea')
    const search=page.locator('.search input')
    await editor.fill('切换前的草稿')
    await editor.evaluate(el=>el.setSelectionRange(1,5,'backward'))
    let release
    const gate=new Promise(done=>{release=done})
    const arrived=page.waitForRequest(req=>req.url().endsWith('/api/chats')&&req.method()==='POST')
    const slowOpen=async route=>{
      if(route.request().method()==='POST')await gate
      await route.continue()
    }
    await page.route('**/api/chats',slowOpen)
    try{
      await page.emulateMedia({colorScheme:'dark'})
      await page.keyboard.press('Control+n')
      await arrived
      assert(await editor.evaluate(el=>el.readOnly))
      await page.keyboard.press('Control+k')
      await search.fill('地块')
      release()
      await page.waitForFunction(()=>!document.querySelector('textarea').readOnly)
      assert(await search.isVisible(),'navigation cleared a newer search')
      assert(await search.evaluate(el=>el===document.activeElement))
      await page.keyboard.insertText('面积')
      assert.equal(await search.inputValue(),'地块面积')
      assert.equal(await editor.inputValue(),'')
      await shot('navigation-search')
      await page.keyboard.press('Escape')
      await search.waitFor({state:'hidden'})
      assert(await editor.evaluate(el=>el===document.activeElement))
      await page.keyboard.press('Alt+ArrowLeft')
      await page.waitForFunction(()=>document.querySelector('textarea').value==='切换前的草稿')
      assert.deepEqual(await editor.evaluate(el=>[el.selectionStart,el.selectionEnd,el.selectionDirection]),[1,5,'backward'])
      assert.equal(await search.count(),0)
      checks.push({navigationFocus:true})
    }finally{
      release()
      await page.unroute('**/api/chats',slowOpen)
      await page.emulateMedia({colorScheme:null})
    }
  }
  {
    const rows=Array.from({length:54},(_,i)=>({
      id:'search-'+i,head:1,label:'河道核查 '+(i+1),updated:Date.now()-i*60000
    }))
    const match=page.locator('.recent [aria-selected=true]')
    const search=page.locator('.search input')
    const menu=page.locator('.navigation .menu')
    const list=page.locator('.recent')
    const visible=()=>match.evaluate(el=>{
      const box=el.getBoundingClientRect(),parent=el.parentElement.getBoundingClientRect()
      return box.top>=parent.top-1&&box.bottom<=parent.bottom+1
    })
    if(await list.isVisible())await menu.click()
    await page.evaluate(rows=>{
      const original=window.fetch
      window.fetch=function(url,...args){
        if(url==='/api/chats'&&!args[0]?.method){
          window.fetch=original
          return Promise.resolve(Response.json(rows))
        }
        return original.call(this,url,...args)
      }
    },rows)
    await menu.click()
    await list.getByText('河道核查 54',{exact:true}).waitFor()
    await list.evaluate(el=>{el.scrollTop=el.scrollHeight})
    await page.keyboard.press('Control+k')
    await search.waitFor()
    assert.match(await match.innerText(),/河道核查 1\b/)
    assert(await visible(),'the first highlighted result is outside the visible list')
    await search.press('ArrowUp')
    assert.match(await match.innerText(),/河道核查 54/)
    assert(await visible())
    await search.fill('河道')
    assert.match(await match.innerText(),/河道核查 1\b/)
    assert(await visible(),'the query moved the selection but left its row hidden')
    await shot('search-first-result')
    await search.press('Escape')
    await menu.click()
    await menu.click()
    await list.getByText('河道核查 54',{exact:true}).waitFor({state:'detached'})
    checks.push({searchKeepsSelectionVisible:true})
  }
  {
    const menu=page.locator('.navigation .menu')
    const list=page.locator('.recent')
    const search=page.locator('.search input')
    const picked=page.locator('.recent [aria-selected=true]')
    if(await list.isVisible())await menu.click()
    const shared='比较两期影像，第 1 波段，按地块统计变化面积，地块的源坐标系为 EPS'
    await page.evaluate(shared=>{
      const rows=Array.from({length:30},(_,i)=>({id:'twin-'+i,head:1,label:shared,updated:Date.now()-i*60000}))
      const original=window.fetch
      window.fetch=function(url,...args){
        if(url==='/api/chats'&&!args[0]?.method)return Promise.resolve(Response.json(rows))
        if(url==='/api/chats/search'){
          window.fetch=original
          return new Promise(done=>{
            window.finishTitles=()=>done(Response.json({hits:rows.map(({id},i)=>({
              id,part:'user',turn:1,snippet:shared+'G:4547，阈值 '+(i+1)
            })),partial:false}))
          })
        }
        return original.call(this,url,...args)
      }
    },shared)
    await menu.click()
    await page.locator('#match-twin-0').waitFor()
    await page.keyboard.press('Control+k')
    await search.fill('比较两期影像')
    await list.getByText(shared,{exact:true}).first().waitFor()
    await page.waitForFunction(()=>!!window.finishTitles)
    const jump=Math.floor(await list.evaluate(el=>el.clientHeight/el.querySelector('button').offsetHeight))-2
    assert(jump>1)
    for(let i=0;i<jump;i++)await search.press('ArrowDown')
    const choice=await picked.getAttribute('id')
    await page.evaluate(()=>{window.finishTitles();delete window.finishTitles})
    await picked.locator('.titleTail').waitFor({timeout:2300})
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    assert.equal(await picked.getAttribute('id'),choice)
    assert.equal(await search.getAttribute('aria-activedescendant'),choice)
    assert(await picked.evaluate(el=>{
      const panel=el.closest('.recent').getBoundingClientRect(),row=el.getBoundingClientRect()
      return row.top>=panel.top-1&&row.bottom<=panel.bottom+1
    }),'标题后文到达时必须保留高亮的同名对话并使其完整可见')
    await search.press('Escape')
    await menu.click()
    await menu.click()
    await page.locator('#match-twin-0').waitFor({state:'detached'})
    checks.push({lateTitleSelection:true})
  }
  {
    const menu=page.locator('.navigation .menu')
    const list=page.locator('.recent')
    const search=page.locator('.search input')
    const marked=page.locator('.recent [aria-selected=true]')
    if(await list.isVisible())await menu.click()
    const rows=['上游','中游','下游'].map((place,i)=>({
      id:'river-slot-'+i,head:1,label:'流域核对 '+place,updated:Date.now()-i*60000
    }))
    const supply=async (items,late=false)=>{
      await page.evaluate(({items,late})=>{
        const original=window.fetch
        window.fetch=function(url,...args){
          if(url==='/api/chats'&&!args[0]?.method){
            window.fetch=original
            if(late)return new Promise(resolve=>{window.finishRoster=()=>resolve(Response.json(items))})
            return Promise.resolve(Response.json(items))
          }
          return original.call(this,url,...args)
        }
      },{items,late})
      await menu.click()
    }
    await supply(rows)
    await list.getByText('流域核对 下游',{exact:true}).waitFor()
    await menu.click()
    await supply([rows[2],rows[0],rows[1]],true)
    await page.waitForFunction(()=>typeof window.finishRoster==='function')
    await page.keyboard.press('Control+k')
    await search.fill('流域核对')
    await search.press('ArrowDown')
    assert.match(await marked.innerText(),/流域核对 中游/)
    await page.evaluate(()=>{window.finishRoster();delete window.finishRoster})
    await list.locator('button').first().filter({hasText:'流域核对 下游'}).waitFor()
    assert.match(await marked.innerText(),/流域核对 中游/,'a late sidebar refresh moved the keyboard selection')
    assert.equal(await search.getAttribute('aria-activedescendant'),'match-river-slot-1')
    assert(await search.evaluate(el=>el===document.activeElement))
    await shot('search-refresh')
    await search.press('ArrowUp')
    assert.match(await marked.innerText(),/流域核对 上游/)
    await search.fill('流域核')
    assert.match(await marked.innerText(),/流域核对 下游/)
    await search.press('Escape')
    // A second refresh removes the chosen conversation. Enter while its
    // body search is pending must not commit a later arrow-key selection.
    await menu.click()
    await supply([rows[2],rows[0]],true)
    await page.waitForFunction(()=>typeof window.finishRoster==='function')
    await page.evaluate(()=>{
      const original=window.fetch
      window.searchOpened=[]
      window.fetch=function(url,...args){
        if(url==='/api/chats/search'){
          return new Promise(resolve=>{
            window.endBodySearch=()=>resolve(Response.json({hits:[],partial:false}))
          })
        }
        if(String(url).startsWith('/api/chats/river-slot-')){
          window.searchOpened.push(url)
          return Promise.resolve(Response.json({},{status:404}))
        }
        return original.call(this,url,...args)
      }
      window.restoreSearch=()=>{window.fetch=original}
    })
    await page.keyboard.press('Control+k')
    await search.fill('流域核对')
    await search.press('ArrowUp')
    assert.match(await marked.innerText(),/流域核对 中游/)
    await page.evaluate(()=>{window.finishRoster();delete window.finishRoster})
    await list.getByText('流域核对 中游',{exact:true}).waitFor({state:'detached'})
    assert.equal(await marked.count(),0)
    assert.equal(await search.getAttribute('aria-activedescendant'),null)
    await page.waitForFunction(()=>typeof window.endBodySearch==='function')
    await search.press('Enter')
    await search.press('ArrowDown')
    assert.match(await marked.innerText(),/流域核对 下游/)
    await page.evaluate(()=>{window.endBodySearch();delete window.endBodySearch})
    await list.locator('[role=status]').waitFor({state:'hidden'})
    assert.deepEqual(await page.evaluate(()=>window.searchOpened),[],'Enter must not open a later choice')
    assert(await search.evaluate(el=>el===document.activeElement))
    await page.evaluate(()=>{
      window.restoreSearch()
      delete window.searchOpened
      delete window.restoreSearch
    })
    await search.press('Escape')
    await menu.click()
    await menu.click()
    await list.getByText('流域核对 下游',{exact:true}).waitFor({state:'detached'})
    checks.push({searchRefresh:true})
  }
  {
    const editor=page.locator('textarea')
    await page.locator('[data-control=new_chat]').click()
    await page.waitForFunction(()=>!document.querySelector('textarea').readOnly&&
      !document.querySelector('textarea').value&&!document.querySelector('.attachments'))
    await say('用示例数据试试')
    await ready(1)
    await page.keyboard.press('Control+k')
    const search=page.locator('.search input')
    await search.waitFor()
    const option=page.locator('.recent [role=option][aria-selected=true]')
    await option.waitFor()
    for(const colorScheme of ['light','dark']){
      await page.emulateMedia({colorScheme})
      await search.focus()
      assert(await search.evaluate(el=>{
        const box=getComputedStyle(el.parentElement)
        return box.outlineStyle!=='none'&&parseFloat(box.outlineWidth)>0&&box.outlineColor!=='transparent'
      }),'missing search focus outline')
      assert(await option.evaluate(el=>{
        const marker=getComputedStyle(el,'::before')
        const focus=getComputedStyle(el)
        return marker.content!=='none'&&parseFloat(marker.height)>0&&
          parseFloat(marker.borderLeftWidth)>0&&focus.position==='relative'
      }),'missing selection marker')
      await shot('search-focus-'+colorScheme)
      await page.keyboard.press('Tab')
      assert(await page.evaluate(()=>document.activeElement?.tagName==='BUTTON'))
      assert.equal(await search.evaluate(el=>getComputedStyle(el.parentElement).outlineStyle),'none')
    }
    await page.emulateMedia({colorScheme:null})
    await search.press('Escape')
    assert(await editor.evaluate(el=>el===document.activeElement))
    checks.push({searchKeyboardFocus:true})
  }
  {
    const editor=page.locator('textarea')
    await editor.fill('保留我的草稿')
    const settings=page.locator('.settingsFoot button[data-control=settings]').first()
    const choice=page.locator('.preferences select').first()
    await settings.click()
    await choice.focus()
    await page.keyboard.press('Escape')
    await choice.waitFor({state:'hidden'})
    assert(await editor.evaluate(el=>el===document.activeElement),'Escape left focus on the window')
    assert.equal(await editor.inputValue(),'保留我的草稿')
    await page.keyboard.press('Control+k')
    const search=page.locator('.search input')
    await search.fill('河道')
    await settings.click()
    await choice.focus()
    await page.keyboard.press('Escape')
    await choice.waitFor({state:'hidden'})
    assert(await search.evaluate(el=>el===document.activeElement))
    assert.equal(await search.inputValue(),'河道')
    await page.keyboard.press('Escape')
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.equal(await editor.inputValue(),'保留我的草稿')
    await page.setViewportSize({width:820,height:768})
    const drawer=page.locator('.drawer')
    await drawer.waitFor({state:'hidden'})
    await page.locator('.line .model').click()
    await choice.focus()
    await page.keyboard.press('Escape')
    await drawer.waitFor({state:'hidden'})
    assert(await editor.evaluate(el=>el===document.activeElement))
    await page.keyboard.press('Control+k')
    await search.fill('地块面积')
    await settings.click()
    await choice.focus()
    await page.keyboard.press('Escape')
    await choice.waitFor({state:'hidden'})
    assert(await search.evaluate(el=>el===document.activeElement))
    assert.equal(await search.inputValue(),'地块面积')
    await shot('search-return-narrow')
    await page.keyboard.press('Escape')
    await drawer.waitFor({state:'hidden'})
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.equal(await editor.inputValue(),'保留我的草稿')
    assert.match(await page.locator('.preview .mapname').innerText(),/第 1 版.*500 米/)
    await page.setViewportSize({width:1366,height:768})
    await drawer.waitFor()
    checks.push({settingsReturn:true})
  }
  {
    await newChat()
    const [before,ambiguous,after,control]=desktopInputs.scaledPairs
    const words='比较两期影像，第 1 波段，阈值 0.9'
    const answer=page.locator('.response > p').last()
    await drag([before,ambiguous])
    await say(words)
    await visibleSoon(answer.filter({hasText:/第 2 行.*第 2 列.*比例.*阈值/}))
    assert.equal(await page.locator('.preview').count(),0)
    await shot('scale-boundary')
    await drag([after,control])
    await say(words)
    await ready(1)
    assert.match(await answer.innerText(),/100 平方米.*增加 1 个像元/)
    await drag([ambiguous,before])
    await say(words)
    await visibleSoon(answer.filter({hasText:/比例.*阈值.*仍保留第 1 版/}))
    assert.equal(await page.locator('.card').count(),1)
    assert.match(await page.locator('.mapname').innerText(),/第 1 版.*阈值 0\.9/)
    await shot('scale-unchanged')
    await say('阈值改成 2')
    await ready(2)
    assert.match(await answer.innerText(),/变化面积为 0 平方米/)
    await shot('scale-edited')
    checks.push({scaleBoundary:true})
  }
  {
    const editor=page.locator('textarea')
    await editor.fill('草稿里的临时记录')
    await page.keyboard.press('Control+k')
    const field=page.locator('.search input')
    const list=page.locator('.recent')
    const selected=list.locator('[aria-selected=true]')
    // Fulfil a stale search after the next result. A response may already be
    // available when an abort reaches the transport.
    await page.evaluate(()=>{
      const fetch=window.fetch
      window.fetch=function(url,...args){
        if(url!=='/api/chats/search')return fetch.call(this,url,...args)
        window.fetch=fetch
        return new Promise(resolve=>{
          window.completeOld=()=>resolve(Response.json({partial:false,hits:[]}))
        })
      }
    })
    await field.fill('更早的搜索')
    await page.waitForFunction(()=>window.completeOld!==undefined)
    await field.fill('宗地坐标系是')
    await visibleSoon(selected.locator('.hitLine').filter({hasText:'ＥＰＳＧ：４５４７'}))
    await page.evaluate(async()=>{
      window.completeOld()
      await new Promise(requestAnimationFrame)
      await new Promise(requestAnimationFrame)
    })
    assert.equal(await list.locator('button').count(),1)
    assert.match(await selected.innerText(),/宗地坐标系是/)
    const answerId=await selected.getAttribute('id')
    await shot('history-content')
    await field.fill('地块内变化面积为 200 平方米')
    await visibleSoon(list.locator('.hitLine').filter({hasText:'地块内变化面积为 200 平方米'}).first())
    await list.locator('[id="'+answerId+'"] .hitLine').waitFor()
    assert(await list.locator('[id="'+answerId+'"]').evaluate(button=>{
      const {top,bottom}=button.getBoundingClientRect()
      return [...button.querySelectorAll('.chatMatch>span')].every(line=>{
        const box=line.getBoundingClientRect()
        return box.top>=top&&box.bottom<=bottom
      })
    }),'title or message is clipped by the search row')
    await shot('history-answer')
    await field.press('Escape')
    await field.waitFor({state:'hidden'})
    assert.equal(await editor.inputValue(),'草稿里的临时记录')
    await page.keyboard.press('Control+k')
    await field.fill('宗地坐标系是')
    await field.press('Enter')
    await field.waitFor({state:'hidden'})
    await ready(1)
    assert.equal(await list.locator('.selected').getAttribute('id'),answerId)
    await say('阈值改为4')
    await ready(2)
    await responseText('地块内变化面积为 300 平方米')
    await shot('history-resume')
    await page.keyboard.press('Control+k')
    await field.fill('地块的原始坐标系为')
    await visibleSoon(selected.locator('.hitLine').filter({hasText:'EPSG:4547'}))
    assert.notEqual(await selected.getAttribute('id'),answerId)
    await field.press('Enter')
    await field.waitFor({state:'hidden'})
    await ready(1)
    assert.equal(await page.locator('.card').count(),1)
    assert.match(await page.locator('.mapname').innerText(),/第 1 版.*阈值 5/)
    checks.push({messageSearch:true})
  }
  {
    const editor=page.locator('textarea')
    const field=page.locator('.search input')
    const open=async words=>{
      await page.keyboard.press('Control+k')
      await field.fill(words)
      await visibleSoon(page.locator('.recent [aria-selected=true] .hitLine'))
      await field.press('Enter')
      await field.waitFor({state:'hidden'})
    }
    await open('宗地坐标系是')
    await ready(2)
    for(let v=3;v<=8;v++){
      await say(v%2?'阈值改为10':'阈值改为4')
      await ready(v)
    }
    await visibleText(page,'.mapname',/第 8 版.*阈值 4/,contentBudget)
    const visible=selector=>page.evaluate(selector=>{
      const area=document.querySelector('.log').getBoundingClientRect()
      const box=document.querySelectorAll('article')[1].querySelector(selector).getBoundingClientRect()
      return box.top>=area.top-1&&box.bottom<=area.bottom+1
    },selector)
    assert(!await visible('.me div'),'fixture must place the original reply above the fold')
    await editor.fill('第八版的改图草稿')
    await open('宗地坐标系是')
    await ready(8)
    assert(await visible('.me div'),'the matching message was left off screen')
    assert.equal(await editor.inputValue(),'第八版的改图草稿')
    assert(await editor.evaluate(el=>el===document.activeElement))
    assert.match(await page.locator('.mapname').innerText(),/第 8 版.*阈值 4/)
    const marking=()=>page.evaluate(()=>{
      const ranges=CSS.highlights.get('chat-hit')
      return ranges&&[...ranges].map(range=>range.toString())
    })
    assert.deepEqual(await marking(),['宗地坐标系是'])
    await shot('search-message-position')
    await page.locator('.log').evaluate(el=>{el.scrollTop=el.scrollHeight})
    await open('地块内变化面积为 200 平方米')
    await ready(8)
    assert(await visible('.response .answer'),'the matching answer was left off screen')
    assert.match(await page.locator('.mapname').innerText(),/第 8 版.*阈值 4/)
    assert.deepEqual(await marking(),['地块内变化面积为 200 平方米'])
    await shot('search-answer-position')
    checks.push({searchPosition:true})
  }
  {
    const present=()=>page.evaluate(()=>CSS.highlights.has('chat-hit'))
    await say('阈值改为10')
    await ready(9)
    assert(!await present())
    await say('撤销')
    await visibleText(page,'.mapname',/第 8 版.*阈值 4/,contentBudget)
    await newChat()
    const note='外业资料📍'+'西侧待核对，'.repeat(210)+'深处的测点Ａ１０'+'，东侧待核对'.repeat(50)
    await say(note)
    await page.locator('article .response .answer').waitFor()
    assert.equal(await page.locator('article .promptText').textContent(),note)
    await page.setViewportSize({width:920,height:666})
    await page.locator('.drawer').waitFor({state:'hidden'})
    await page.emulateMedia({colorScheme:'dark'})
    await page.keyboard.press('Control+k')
    const field=page.locator('.search input')
    await field.fill('测点a10')
    const foundLine=page.locator('.recent button .hitLine').filter({hasText:'测点Ａ１０'})
    await foundLine.waitFor()
    assert.deepEqual(await foundLine.locator('mark').allTextContents(),['测点Ａ１０'])
    const original=await foundLine.textContent()
    assert.equal(await foundLine.evaluate(el=>el.closest('button').title),original)
    await shot('search-mark-dark')
    await foundLine.click()
    await field.waitFor({state:'hidden'})
    await page.waitForFunction(()=>CSS.highlights.has('chat-hit'))
    const match=await page.evaluate(()=>{
      const [range]=CSS.highlights.get('chat-hit')
      const box=range.getBoundingClientRect(),log=document.querySelector('.log')
      const area=log.getBoundingClientRect()
      return [range.toString(),box.top>=area.top&&box.bottom<=area.bottom,
        box.height>0&&box.width>0,log.scrollHeight>2*log.clientHeight]
    })
    assert.deepEqual(match,['测点Ａ１０',true,true,true])
    assert.equal(await page.locator('article .promptText').textContent(),note)
    await shot('search-long-message')
    const resizeTo=async width=>{
      await page.setViewportSize({width,height:666})
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
    }
    const found=()=>page.evaluate(()=>{
      const [range]=CSS.highlights.get('chat-hit')
      const box=range.getBoundingClientRect(),area=document.querySelector('.log').getBoundingClientRect()
      return [range.toString(),box.top>=area.top&&box.bottom<=area.bottom]
    })
    await resizeTo(640)
    assert.deepEqual(await found(),['测点Ａ１０',true])
    await shot('search-resized')
    await resizeTo(920)
    assert.deepEqual(await found(),['测点Ａ１０',true])
    const log=page.locator('.log')
    await log.evaluate(el=>{el.scrollTop=0})
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
    await resizeTo(640)
    assert.equal(await log.evaluate(el=>el.scrollTop),0)
    assert.deepEqual(await found(),['测点Ａ１０',false])
    await shot('search-resized-reading')
    await resizeTo(920)
    assert.equal(await log.evaluate(el=>el.scrollTop),0)
    checks.push({readingAfterSearch:true})
    await page.keyboard.press('Alt+ArrowLeft')
    await ready(8)
    assert(!await present())
    assert.match(await page.locator('.mapname').innerText(),/第 8 版.*阈值 4/)
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    checks.push({searchLongText:true})
  }
  {
    const editor=page.locator('textarea')
    await editor.fill('窗口切换时的地图草稿')
    const field=page.locator('.search input')
    const resizeSearch=async width=>{
      await resizeDuring(width,'search')
      assert(await field.isVisible(),'late breakpoint event dismissed a newer Ctrl+K')
      assert(await field.evaluate(el=>el===document.activeElement))
      await page.keyboard.insertText('地块')
      assert.equal(await field.inputValue(),'地块')
      assert.equal(await editor.inputValue(),'窗口切换时的地图草稿')
      await field.press('Escape')
      await field.waitFor({state:'hidden'})
    }
    await resizeSearch(912)
    await resizeSearch(1366)
    await page.setViewportSize({width:1366,height:768})
    assert(await editor.evaluate(el=>el===document.activeElement))
    checks.push({searchAfterResize:true})
  }
  {
    const drawer=page.locator('.drawer')
    const settings=page.locator('.preferences select').first()
    for(const action of ['toggle','settings']){
      await resizeDuring(880,action)
      assert(await drawer.isVisible(),'late layout closed '+action+' in a narrow window')
      if(action==='settings'){
        assert(await settings.isVisible())
        await settings.focus()
        await page.keyboard.press('Escape')
        assert(await page.locator('textarea').evaluate(el=>el===document.activeElement))
      }else await page.keyboard.press('Control+b')
      await drawer.waitFor({state:'hidden'})
      await resizeDuring(1366,action)
      if(action==='toggle')assert(!await drawer.isVisible(),'wide layout reopened a closed drawer')
      else{
        assert(await settings.isVisible(),'wide layout closed new settings')
        await settings.focus()
        await page.keyboard.press('Escape')
        await settings.waitFor({state:'hidden'})
        assert(await page.locator('textarea').evaluate(el=>el===document.activeElement))
      }
    }
    await page.setViewportSize({width:1366,height:768})
    checks.push({drawerAfterResize:true})
  }
  {
    const editor=page.locator('textarea')
    const field=page.locator('.search input')
    const attachments=page.locator('.attachments button')
    const activeMap=page.locator('.preview .mapname')
    const draft='附上两期影像，先保留第八版'
    await editor.fill(draft)
    await drag(desktopInputs.regions)
    const names=await attachments.allTextContents()
    assert.equal(names.length,desktopInputs.regions.length)
    const start=await activeMap.innerText()
    assert.match(start,/第 8 版.*阈值 4/)
    const texts=await page.locator('article .promptText').allTextContents()
    const drawer=page.locator('.drawer')
    for(const width of [940,1310,860,1366]){
      await resizeDuring(width,'search')
      assert(await field.evaluate(el=>el===document.activeElement))
      await field.fill('宗地坐标系是')
      await visibleSoon(page.locator('.recent .hitLine').filter({hasText:'宗地坐标系是'}).first())
      if(width===940)await shot('resize-map-search')
      await field.press('Escape')
      await field.waitFor({state:'hidden'})
      if(width<1081)await drawer.waitFor({state:'hidden'})
      else await drawer.waitFor()
      assert.equal(await editor.inputValue(),draft)
      assert(await editor.evaluate(el=>el===document.activeElement))
      assert.deepEqual(await attachments.allTextContents(),names)
      assert.equal(await activeMap.innerText(),start)
      assert.deepEqual(await page.locator('article .promptText').allTextContents(),texts)
    }
    await page.setViewportSize({width:1366,height:768})
    await shot('resize-map-draft')
    checks.push({resizeMapDraft:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'阈值5.0000000000000001'}).click()
    await ready(1)
    await say('核对本次对话')
    const finding=page.locator('.problems li').filter({hasText:/第 1 版.*阈值.*原话/})
    await finding.waitFor()
    assert.equal(await finding.count(),1)
    await shot('input-precision-history')
    await say('标题改成待核对')
    await ready(2)
    await visibleSoon(page.locator('.response .answer').filter({hasText:/待核对.*阈值.*原话/}))
    await say('阈值改为5.000000000000001')
    await ready(3)
    const answer=page.locator('.response .answer').last()
    assert.match(await answer.innerText(),/地块内变化面积为 0 平方米/)
    await shot('input-precision-corrected')
    await say('撤销')
    await visibleText(page,'.mapname',/第 2 版.*阈值 5/,contentBudget)
    await say('重做')
    await visibleText(page,'.mapname',/第 3 版.*阈值 5/,contentBudget)
    checks.push({inputThresholdReview:true})
  }
  {
    const images=desktopInputs.thresholdPair
    const ask='比较两期影像，第 1 波段，阈值 '
    await newChat()
    await drag(images)
    await say(ask+'5.0000000000000001')
    await visibleSoon(page.getByText(/当前精度无法完整保留这个阈值/).first())
    assert.equal(await page.locator('.card').count(),0)
    await shot('command-threshold-blocked')
    await newChat()
    await drag(images)
    {
      const editor=page.locator('textarea')
      const send=page.locator('[data-control=send_stop]')
      const warning=page.locator('#draftLimit')
      const actual=page.viewportSize(),attempts=[]
      const observe=req=>{if(req.url().endsWith('/say'))attempts.push(req.method())}
      page.on('request',observe)
      try{
        await page.setViewportSize({width:760,height:540})
        const full='比较两期影像'+'甲'.repeat(1990)+'保留原稿，只核对，不修改阈值'
        await editor.focus()
        await page.keyboard.insertText(full)
        await warning.waitFor()
        assert.equal(await editor.inputValue(),full)
        assert.equal(await editor.getAttribute('aria-describedby'),'draftLimit')
        assert(await send.isDisabled())
        await editor.press('Enter')
        assert.equal(await editor.inputValue(),full)
        await page.locator('.overview p').nth(1).waitFor()
        await shot('long-message')
        assert(await page.locator('.overview').evaluate(el=>{
          const box=el.getBoundingClientRect()
          return [...el.querySelectorAll('p')].every(row=>{
            const range=document.createRange()
            range.selectNodeContents(row)
            const bounds=range.getBoundingClientRect()
            return bounds.top>=box.top&&bounds.bottom<=box.bottom
          })
        }))
        const accepted='𠮷'.repeat(1998)+'\n东'
        await editor.fill('  '+accepted+'  ')
        assert.equal(await warning.count(),0)
        assert(await send.isEnabled())
        await editor.evaluate(node=>node.dispatchEvent(new KeyboardEvent('keydown',{
          key:'Enter',isComposing:true,bubbles:true,cancelable:true
        })))
        assert.equal(await editor.inputValue(),'  '+accepted+'  ')
        await editor.fill(accepted+'区')
        await warning.waitFor()
        assert(await send.isDisabled())
        assert.equal(await page.locator('.attachments button').count(),2)
        await editor.fill('')
        await warning.waitFor({state:'detached'})
        assert.deepEqual(attempts,[])
      }finally{
        page.off('request',observe)
        await page.setViewportSize(actual)
      }
      checks.push({completeDraft:true})
    }
    await say(ask+'5')
    await ready(1)
    const title=page.locator('.mapname')
    await visibleSoon(title.filter({hasText:/第 1 版.*阈值 5$/}))
    await visibleSoon(page.locator('.response .answer').filter({hasText:'200 平方米'}))
    await shot('command-threshold-boundary')
    {
      const key=page.locator('.legend .invalid-pixel')
      assert.equal(await key.count(),1)
      assert.equal(await key.locator('..').innerText(),'无效像元')
      const readMask=()=>page.evaluate(()=>{
        const pane=document.querySelector('.canvas:not(.old)')
        const node=pane.querySelector('.raster-extent')
        if(!node)throw Error('missing raster extent')
        const box=node.getBoundingClientRect(),p=pane.getBoundingClientRect()
        const c=pane.querySelector('canvas'),d=c.getBoundingClientRect()
        const style=getComputedStyle(node)
        const alpha=(dx,dy)=>c.getContext('2d').getImageData((box.left+box.width*dx-d.left)*c.width/d.width,(box.top+box.height*dy-d.top)*c.height/d.height,1,1).data[3]
        return {rect:[box.x-p.x,box.y-p.y,box.width,box.height],pane:[p.width,p.height],
          image:style.backgroundImage,swatch:getComputedStyle(document.querySelector('.legend .invalid-pixel')).backgroundImage,
          pointer:style.pointerEvents,mask:[alpha(.125,.25),alpha(.875,.25),alpha(.375,.75),alpha(.625,.75)]}
      })
      const first=await readMask()
      assert.equal(first.image,first.swatch)
      assert.match(first.image,/repeating-linear-gradient/)
      assert.equal(first.pointer,'none')
      assert.deepEqual(first.mask,[255,0,0,0])
      assert(first.rect[0]>0&&first.rect[1]>0)
      assert(first.rect[0]+first.rect[2]<first.pane[0]&&first.rect[1]+first.rect[3]<first.pane[1])
      const thumb=page.locator('canvas.thumb.raster')
      await page.waitForFunction(()=>document.querySelector('canvas.thumb.raster')?.style.backgroundSize)
      const footprint=await thumb.evaluate(c=>{
        const style=getComputedStyle(c),box=c.getBoundingClientRect()
        const scale=Math.min(box.width/c.width,box.height/c.height)
        const pixels=prop=>prop.split(' ').map(v=>parseFloat(v))
        const alpha=(x,y)=>c.getContext('2d').getImageData(x,y,1,1).data[3]
        return {pattern:style.backgroundImage,repeat:style.backgroundRepeat,
          size:pixels(style.backgroundSize),offset:pixels(style.backgroundPosition),
          expected:[c.width*scale,c.width*scale/2],margin:(box.height-c.width*scale/2)/2,
          values:[alpha(28,56),alpha(196,56),alpha(84,112),alpha(140,112),alpha(28,0)]}
      })
      assert.equal(footprint.pattern,first.swatch)
      assert.equal(footprint.repeat,'no-repeat')
      assert.deepEqual(footprint.values,[255,0,0,0,0])
      assert.deepEqual(footprint.size,footprint.expected)
      assert.equal(footprint.offset[1],footprint.margin)
      assert(footprint.margin>0)
      checks.push({invalidPixels:true})
      const original=page.viewportSize()
      await page.setViewportSize({width:720,height:620})
      await assertStackedResult(2)
      const raster=await rasterClearance()
      assert(raster.above>=0&&raster.below>=0)
      assert.match(await page.locator('.answer').last().innerText(),/200 平方米/)
      assert.match(await page.locator('.result .card small').innerText(),/2 个变化像元/)
      assert.match(await page.locator('.result .table summary').innerText(),/4 × 2/)
      await shot('answer-stack')
      await page.setViewportSize(original)
      await page.waitForFunction(()=>{
        const log=document.querySelector('.log').getBoundingClientRect()
        const map=document.querySelector('.preview').getBoundingClientRect()
        return log.right<=map.left
      })
      checks.push({stackedAnswer:true})
    }
    await say('阈值改为5.000000000000001')
    await ready(2)
    await visibleSoon(title.filter({hasText:'阈值 5.000000000000001'}))
    assert.match(await page.locator('.response .answer').last().innerText(),/\D0 平方米/)
    await shot('command-threshold-higher')
    await say('撤销')
    await visibleSoon(title.filter({hasText:/第 1 版.*阈值 5$/}))
    await say('重做')
    await visibleSoon(title.filter({hasText:/第 2 版.*阈值 5\.000000000000001/}))
    checks.push({commandThreshold:true})
  }
  {
    await newChat()
    await drag(desktopInputs.tangent)
    const search=radius=>'找出水源周边'+radius+'米内的地块'
    await say(search('499.99999999999999'))
    await visibleSoon(page.getByText(/当前精度无法完整保留这个距离/).first())
    assert.equal(await page.locator('.card').count(),0)
    await shot('radius-precision')
    await say(search('499.99999999999994'))
    await ready(1)
    const name=page.locator('.mapname')
    const below=/第 1 版.*499\.99999999999994 米/
    const exact=/第 2 版.*500 米/
    await visibleSoon(name.filter({hasText:below}))
    await visibleSoon(page.locator('.response .answer').filter({hasText:/499\.99999999999994 米以内.*0 个地块/}))
    await shot('radius-below')
    await say('改为500米')
    await ready(2)
    await visibleSoon(name.filter({hasText:exact}))
    await visibleSoon(page.locator('.response .answer').filter({hasText:/500 米以内.*1 个地块.*15\.00 亩/}))
    await shot('radius-tangent')
    await say('撤销')
    await visibleSoon(name.filter({hasText:below}))
    await say('重做')
    await visibleSoon(name.filter({hasText:exact}))
    checks.push({radiusBoundary:true})
  }
  {
    await page.locator('.recent button').filter({hasText:'499.99999999999998米'}).click()
    await ready(1)
    const title=page.locator('.mapname')
    const original=/第 1 版.*500 米/
    const revised=/第 2 版.*499\.99999999999994 米/
    await visibleSoon(title.filter({hasText:original}))
    await say('核对本次对话')
    const problems=page.locator('.problems li')
    await problems.filter({hasText:/第 1 版.*距离.*原话/}).waitFor()
    assert.equal(await problems.count(),1)
    await shot('radius-history')
    await say('只看东边')
    await visibleSoon(page.locator('.response .answer').filter({hasText:/计算距离与原话不一致/}))
    assert.match(await title.innerText(),original)
    await say('改为499.99999999999994米')
    await ready(2)
    await visibleSoon(title.filter({hasText:revised}))
    await visibleSoon(page.locator('.response .answer').filter({hasText:/499\.99999999999994 米以内.*0 个地块/}))
    await shot('radius-history-updated')
    await say('撤销')
    await visibleSoon(title.filter({hasText:original}))
    await say('重做')
    await visibleSoon(title.filter({hasText:revised}))
    checks.push({radiusHistory:true})
  }
  {
    await newChat()
    const locations=[['001',[114,30]],['1',[114.004,30.005]],['Ａ１０',[114.001,30.004]]]
    await drag([{name:'点号对照.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},
      features:locations.map(([id,coordinates])=>({type:'Feature',id,properties:{},geometry:{type:'Point',coordinates}}))
    })}])
    await say('请将点表投影至EPSG：4547')
    await ready(1)
    const pin=page.locator('.preview .locatedPoint')
    const answer=words=>page.locator('.response .answer').filter({hasText:words}).last()
    await say('这张图有几个测点')
    await answer('共有 3 个测点').waitFor()
    assert.equal(await pin.count(),0)
    await say('定位点号 001')
    await answer('测点“001”').waitFor()
    await pin.filter({hasText:'001'}).waitFor({timeout:4000})
    const centred=()=>page.waitForFunction(()=>{
      const marker=document.querySelector('.preview .locatedPoint')
      if(!marker)return false
      const p=marker.getBoundingClientRect()
      const m=document.querySelector('.preview .canvas').getBoundingClientRect()
      return Math.abs(p.left+p.right-m.left-m.right)<3&&Math.abs(p.top+p.bottom-m.top-m.bottom)<3
    })
    await centred()
    assert.equal(await pin.innerText(),'001')
    await shot('point-id-zeros')
    await say('测点1在哪里')
    await answer('测点“1”').waitFor()
    await centred()
    assert.equal(await pin.innerText(),'1')
    await shot('point-id-one')
    await say('测点A10在哪')
    await answer('完全相同的点号').waitFor()
    await pin.waitFor({state:'detached'})
    await say('测点Ａ１０在哪')
    await answer('测点“Ａ１０”').waitFor()
    await centred()
    assert.equal(await pin.innerText(),'Ａ１０')
    await page.locator('textarea').fill('还要复查前导零')
    const showTable=page.locator('.result .table summary')
    await showTable.click()
    const chosen=page.locator('.result .table tr[aria-current=true]')
    await chosen.waitFor()
    const locationCheck=()=>chosen.evaluate(el=>{
       const frame=el.closest('.log').getBoundingClientRect()
       const box=el.getBoundingClientRect()
       const head=el.closest('table').tHead.getBoundingClientRect()
       return {top:frame.top,bottom:frame.bottom,title:head.top,row:box.top,end:box.bottom,visible:head.top>=frame.top-1&&box.top>=head.bottom-1&&box.bottom<=frame.bottom+1}
    })
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert((await locationCheck()).visible)
    assert.equal(await chosen.locator('td').first().innerText(),'Ａ１０')
    assert.equal(await page.locator('textarea').inputValue(),'还要复查前导零')
    await shot('coordinate-reading')
    await page.locator('textarea').fill('')
    const compareCoordinates=async id=>{
      const reply=await page.locator('article .answer').last().innerText()
      const pair=reply.match(/位于东坐标 ([\d.eE+-]+) 米、北坐标 ([\d.eE+-]+) 米/)
      assert(pair)
      const [name,east,north]=await chosen.locator('td').allTextContents()
      assert.equal(name,id)
      assert.deepEqual([Number(east),Number(north)],[Number(pair[1]),Number(pair[2])])
    }
    await compareCoordinates('Ａ１０')
    await shot('coordinate-values')
    await say('测点1在哪里')
    await latestAnswer('测点“1”')
    await pin.filter({hasText:/^1$/}).waitFor()
    await compareCoordinates('1')
    const restoredPoint=page.locator('.result .table tbody tr').filter({hasText:'Ａ１０'})
    assert.match(await restoredPoint.locator('td').nth(1).innerText(),/^\d+\.\d{4}$/)
    checks.push({exactCoordinateRow:true})
    await say('测点001的东坐标是多少米')
    await latestAnswer('测点“001”的东坐标是')
    await pin.filter({hasText:/^001$/}).waitFor()
    assert.equal(await chosen.locator('td[aria-current=true]').getAttribute('data-field',{timeout:1500}),'east')
    assert.equal(await chosen.locator('td').first().innerText(),'001')
    await showTable.click()
    await page.locator('textarea').fill('继续查北坐标')
    await showTable.click()
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))
    assert((await locationCheck()).visible)
    assert.equal(await page.locator('textarea').inputValue(),'继续查北坐标')
    await shot('point-easting')
    await page.locator('textarea').fill('')
    await showTable.click()
    checks.push({coordinateReading:true})
    await page.locator('[data-control=close_preview]').click()
    await page.locator('.preview').waitFor({state:'detached'})
    await say('定位点号 001')
    await pin.filter({hasText:'001'}).waitFor()
    await centred()
    const panelSize=async width=>{
      await page.setViewportSize({width,height:768})
      await page.waitForFunction(w=>window.innerWidth===w,width)
      await centred()
    }
    await page.emulateMedia({colorScheme:'dark'})
    const editor=page.locator('textarea')
    const log=page.locator('.log')
    const draft='下一次修改\n不变的测点号\n001\n保留原始数据\n样式'
    const checkLatest=async()=>{
      await page.waitForFunction(()=>{
        const area=document.querySelector('.log')
        const last=Array.from(area.querySelectorAll('article .answer')).at(-1)
        const box=last.getBoundingClientRect(),bounds=area.getBoundingClientRect()
        return Math.abs(area.scrollHeight-area.clientHeight-area.scrollTop)<=1&&
          box.top>=bounds.top&&box.bottom<=bounds.bottom
      },null,{timeout:1800})
    }
    await checkLatest()
    const before=await log.evaluate(el=>el.clientHeight)
    await editor.fill(draft)
    await page.waitForFunction(h=>document.querySelector('.log').clientHeight<h,before)
    await checkLatest()
    await shot('follow-draft')
    await panelSize(720)
    await checkLatest()
    assert.equal(await editor.inputValue(),draft)
    await editor.fill('')
    await checkLatest()
    await log.evaluate(el=>{el.scrollTop=0})
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
    await panelSize(1366)
    await panelSize(720)
    assert.equal(await log.evaluate(el=>el.scrollTop),0)
    await log.evaluate(el=>{el.scrollTop=el.scrollHeight})
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))))
    await page.locator('[data-control=close_preview]').click()
    await page.locator('.preview').waitFor({state:'detached'})
    await checkLatest()
    await page.locator('header [data-control=result_open]').click()
    await centred()
    await checkLatest()
    checks.push({followAfterResize:true})
    await shot('point-id-narrow')
    await page.locator('[data-control=expand]').click()
    await page.locator('.full .preview').waitFor()
    await centred()
    await shot('point-id-dark')
    await page.locator('[data-control=expand]').click()
    await page.locator('.full .preview').waitFor({state:'hidden'})
    await page.emulateMedia({colorScheme:null})
    await panelSize(1366)
    checks.push({pointWindow:true})
    await say('加带号')
    await ready(2)
    await pin.waitFor({state:'detached'})
    await say('定位第1版的测点001')
    await visibleSoon(page.locator('.response .answer').filter({hasText:/第 1 版的测点“001”/}).nth(2))
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    assert.equal(await pin.count(),0)
    checks.push({locatePoint:true})
  }
  {
    const rows="id,role,e,n,h,ref_e,ref_n,ref_h\nC0,control,500000,3320000,10,500002,3319996,11\nC1,control,500064,3320000,10,500066,3319996,11\nC2,control,500064,3320064,10,500066,3320060,11\nC3,control,500000,3320064,10,500002,3320060,11\nJ0,check,500010,3320020,10,500012,3320016,11\nJ1,check,500030,3320060,10,500035,3320060,11\nJ2,check,500103,3320040,10,500105,3320036,18\nJ3,check,499997,3319996,10,499999,3319995,12\n"
    const fit=async content=>{
      await newChat()
      await drag([{name:'逐点对照.csv',content}])
      await say('求四参数，EPSG:4547，椭球高')
      await ready(1)
    }
    const pin=page.locator('.preview .locatedPoint')
    const answer=words=>latestAnswer(words)
    const selected=page.locator('.residuals tbody tr[aria-current=true] td:first-child')
    await fit(rows)
    await page.locator('.residuals summary').click()
    await say('哪个检查点的平面残差最大')
    await answer('检查点“J1”的平面残差最大，为 5 米')
    await pin.filter({hasText:'J1'}).waitFor()
    assert.equal(await selected.innerText(),'J1')
    assert(await peakVisible('horizontal'))
    assert.equal(await selectedResidual('horizontal'),'5')
    await shot('peak-horizontal')
    await say('高程残差绝对值最大的检查点是哪个')
    await answer('高程残差为 -7 米')
    await pin.filter({hasText:'J2'}).waitFor()
    assert.equal(await selected.innerText(),'J2')
    assert(await peakVisible('deltaH'))
    assert.equal(await selectedResidual('deltaH'),'-7')
    await shot('peak-height')
    await say('标题改为公共点对照')
    await ready(2)
    await pin.waitFor({state:'detached'})
    await say('第1版哪个检查点的平面残差最大')
    await answer('第 1 版逐点表中，检查点“J1”')
    await page.locator('.residuals summary').click()
    assert.equal(await selected.count(),0)
    await say('哪个检查点平面残差最大')
    await pin.filter({hasText:'J1'}).waitFor()
    assert.equal(await selected.innerText(),'J1')
    await shot('point-row-revision')
    await say('第1版哪个检查点的平面残差最大')
    await pin.waitFor({state:'detached'})
    assert.equal(await pin.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/公共点对照[\s\S]*第 2 版/)
    await say('撤销')
    await ready(1)
    await say('重做')
    await ready(2)
    await fit(rows.replace('3319995,12','3319995,4'))
    await say('哪个检查点的高程残差绝对值最大')
    await answer('2 个检查点的高程残差绝对值并列最大')
    await answer('“J2”、“J3”')
    assert.equal(await pin.count(),0)
    await page.locator('.residuals summary').click()
    assert.equal(await selected.count(),0)
    await shot('peak-tied')
    checks.push({checkPeak:true})
  }
  {
    await newChat()
    const locations=[['A  10',[114,30]],['A 10',[114.004,30.005]],['10  米',[114.001,30.004]]]
    await drag([{name:'点号对照.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},
      features:locations.map(([id,coordinates])=>({type:'Feature',id,properties:{},geometry:{type:'Point',coordinates}}))
    })}])
    await say('请将点表投影至EPSG：4547')
    await ready(1)
    const pin=page.locator('.preview .locatedPoint')
    await page.locator('.result .table summary').first().click()
    const names=()=>page.locator('.result .table tbody tr td:first-child').allInnerTexts()
    assert.deepEqual(await names(),locations.map(([id])=>id))
    const exact=async id=>{
      await say('定位点号“'+id+'”')
      await page.waitForFunction(value=>document.querySelector('.locatedPoint span')?.innerText===value,id)
      const answer=page.locator('article .answer').last()
      assert((await answer.innerText()).includes('“'+id+'”'))
      assert.equal(await pin.innerText(),id)
      assert.deepEqual(await names(),locations.map(([key])=>key))
      const cell=page.locator('.result .table tbody tr[aria-current=true] td:first-child')
      assert.equal(await cell.innerText(),id)
    }
    await exact('A  10')
    await shot('point-id-spaces')
    await exact('A 10')
    await exact('10  米')
    await page.keyboard.press('Control+k')
    const box=page.locator('input[data-control=search_chat]')
    await box.fill('A  10')
    const hit=page.locator('.recent .hitLine').first()
    await hit.waitFor()
    assert((await hit.innerText()).includes('A  10'))
    assert.deepEqual(await hit.locator('mark').allTextContents(),['A  10'])
    await shot('point-search-spaces')
    await box.press('Enter')
    await page.waitForFunction(()=>CSS.highlights.get('chat-hit')?.values().next().value?.toString()==='A  10')
    assert.equal(await pin.innerText(),'10  米')
    await say('定位点号“A   10”')
    await latestAnswer('完全相同的点号')
    assert.equal(await pin.count(),0)
    assert.equal(await page.locator('.result .table tr[aria-current=true]').count(),0)
    checks.push({literalPointId:true,locatedTableVersion:true})
  }
  {
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    const block=(id,x)=>({id,type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[
      [x,3300000],[x+100,3300000],[x+100,3300100],[x,3300100],[x,3300000]
    ]]}})
    const parcels=[
      data('水源',[{type:'Feature',id:'井',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}]),
      data('地块',[block('001',500500),block('1',500700),block('西  2',499000)])
    ]
    const loadQuery=async words=>{
      await newChat()
      await drag(parcels)
      await say(words)
      await ready(1)
    }
    const askParcel=async (words,reply)=>{
      await say(words)
      await latestAnswer(reply)
    }
    const caption=page.locator('.mapname .locatedParcel')
    const selection=page.locator('.parcelTable tr[aria-current=true] td:first-child')
    const outline=async visible=>{
      await page.waitForFunction(want=>{
        const canvases=document.querySelectorAll('.preview .canvas:not(.old) canvas')
        if(!canvases.length)return false
        return Array.from(canvases).some(canvas=>{
          const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
          let count=0
          for(let i=0;i<pixels.length;i+=4){
            if(pixels[i]===103&&pixels[i+1]===57&&pixels[i+2]===204&&pixels[i+3]===255)count++
          }
          return count>100
        })===want
      },visible)
    }
    await loadQuery('离水源500米以内的地块有哪些')
    await page.locator('.result .table summary').click()
    await askParcel('定位地块001','已入选')
    await caption.waitFor()
    assert.equal(await selection.innerText(),'001')
    await outline(true)
    await shot('parcel-hit')
    await askParcel('地块1在哪里','未入选')
    assert((await caption.innerText()).includes('“1”'))
    assert.equal(await selection.count(),0)
    assert.equal(await page.locator('.parcelTable tbody tr').count(),1)
    await outline(true)
    await shot('parcel-miss')
    await page.locator('button[data-control=layers]').click()
    const visible=page.locator('.layers label').first().locator('input')
    await visible.uncheck()
    await caption.waitFor({state:'hidden'})
    await outline(false)
    await visible.check()
    await page.locator('button[data-control=layers]').click()
    await caption.waitFor()
    await outline(true)
    await askParcel('定位地块01','完全相同的地块编号')
    assert.equal(await caption.count(),0)
    await outline(false)
    await say('改成800米')
    await ready(2)
    await askParcel('第1版的地块1入选了吗','未入选')
    assert.equal(await caption.count(),0)
    await outline(false)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await askParcel('地块1入选了吗','已入选')
    await caption.waitFor()
    await outline(true)
    const split=page.locator('input[data-control=compare]')
    assert.equal(await split.inputValue(),'0')
    await split.press('End')
    await caption.waitFor({state:'hidden'})
    await outline(false)
    await split.press('Home')
    await outline(true)
    await page.emulateMedia({colorScheme:'dark'})
    await page.setViewportSize({width:720,height:768})
    await page.waitForFunction(()=>window.innerWidth===720)
    await outline(true)
    await shot('parcel-revision-dark')
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    await page.locator('[data-control=close_preview]').click()
    await page.locator('.preview').waitFor({state:'detached'})
    await askParcel('定位地块001','已入选')
    await caption.filter({hasText:'001'}).waitFor()
    await outline(true)
    await say('撤销')
    await ready(1)
    await outline(false)
    assert.equal(await caption.count(),0)
    await say('重做')
    await ready(2)
    await outline(false)
    assert.equal(await caption.count(),0)
    await loadQuery('半径800米缓冲区')
    await askParcel('在图上标出地块“西  2”','覆盖面积为 0')
    await page.locator('.result .table summary').click()
    assert.equal(await selection.innerText(),'西  2')
    assert((await caption.innerText()).includes('“西  2”'))
    await outline(true)
    await shot('parcel-uncovered')
    checks.push({locatedParcel:true})
    const measureQuery=async words=>{
      await newChat()
      await drag([parcels[0],data('地块',[block('0',500500),block('1',500700),block('2',499000)])])
      await say(words)
      await ready(1)
    }
    await measureQuery('离水源500米以内的地块有哪些')
    await askParcel('地块0离水源多远','到水源的最近距离为 500')
    await caption.filter({hasText:'“0”'}).waitFor()
    await outline(true)
    await shot('parcel-distance')
    await measureQuery('半径800米缓冲区')
    await askParcel('地块2的覆盖面积是多少','覆盖面积为 0')
    await caption.filter({hasText:'“2”'}).waitFor()
    await outline(true)
    await askParcel('地块2的未覆盖面积是多少','未覆盖面积为 10000')
    await page.locator('.result .table summary').click()
    assert.equal(await selection.innerText(),'2')
    await outline(true)
    await shot('parcel-remaining')
    await say('改成400米')
    await ready(2)
    await askParcel('第1版的地块0的覆盖面积是多少','覆盖面积为 10000')
    await outline(false)
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await askParcel('地块0的覆盖面积是多少','覆盖面积为 0')
    await caption.filter({hasText:'“0”'}).waitFor()
    await outline(true)
    await shot('parcel-current')
    checks.push({parcelMeasurements:true})
    const sites=[data('学校',[{type:'Feature',id:'甲',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}]),parcels[1]]
    const confirmSite=async expected=>{
      const key=page.locator('.legend span').filter({hasText:expected})
      await key.waitFor()
      assert.doesNotMatch(await page.locator('.legend').innerText(),/水源/)
      await page.locator('button[data-control=layers]').click()
      const layer=page.locator('.layers label').filter({hasText:expected})
      await layer.waitFor()
      assert.equal(await layer.locator('input').isChecked(),true)
      await page.locator('button[data-control=layers]').click()
    }
    await newChat()
    await drag(sites)
    await say('离水源500米以内的地块有哪些')
    await ready(1)
    const warning=await page.locator('article .answer').last().innerText()
    assert.match(warning,/学校\.geojson.+核对/)
    assert.doesNotMatch(warning,/距水源/)
    await confirmSite('参照图层')
    await shot('near-reference')
    await newChat()
    await drag(sites)
    await say('离学校500米以内的地块有哪些')
    await ready(1)
    assert.match(await page.locator('article .answer').last().innerText(),/距学校.+1 个地块/)
    await confirmSite('学校')
    await shot('near-school')
    await say('改成800米')
    await ready(2)
    await askParcel('地块1离学校多远','到学校的最近距离为 700')
    await caption.filter({hasText:'“1”'}).waitFor()
    await outline(true)
    await confirmSite('学校')
    await shot('near-school-distance')
    checks.push({nearbySubject:true})
    const segmentVisible=async desired=>{
      await page.waitForFunction(desired=>{
        const list=document.querySelectorAll('.preview .canvas:not(.old) canvas')
        if(!list.length)return false
        let hits=0,wide=false
        for(const canvas of list){
          const image=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
          let left=canvas.width,right=-1
          for(let i=0;i<image.length;i+=4){
            if(image[i]===82&&image[i+1]===45&&image[i+2]===178&&image[i+3]===255){
              const x=i/4%canvas.width
              hits++
              left=Math.min(left,x)
              right=Math.max(right,x)
            }
          }
          if(desired==='point'&&(right-left+1)/window.devicePixelRatio>10)return false
          if(right-left>canvas.width*.4)wide=true
        }
        if(desired==='hidden')return hits===0
        return hits>0&&wide===(desired==='across')
      },desired)
    }
    await segmentVisible('across')
    assert.match(await caption.innerText(),/700 米/)
    await page.locator('button[data-control=layers]').click()
    const referenceLayer=page.locator('.layers label').filter({hasText:'学校'}).locator('input')
    await referenceLayer.uncheck()
    await segmentVisible('hidden')
    await outline(true)
    assert.doesNotMatch(await caption.innerText(),/700 米/)
    await referenceLayer.check()
    await segmentVisible('across')
    await page.locator('button[data-control=layers]').click()
    await split.press('End')
    await segmentVisible('hidden')
    await split.press('Home')
    await segmentVisible('across')
    await shot('distance-segment')
    await page.emulateMedia({colorScheme:'dark'})
    await page.setViewportSize({width:720,height:768})
    await page.waitForFunction(()=>window.innerWidth===720)
    await segmentVisible('across')
    await shot('distance-narrow')
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    await askParcel('第1版的地块1离学校多远','未入选')
    await segmentVisible('hidden')
    assert.equal(await caption.count(),0)
    await askParcel('地块1的整块面积是多少','整块面积为 10000')
    await segmentVisible('hidden')
    await outline(true)
    const distanceSample=async points=>{
      await newChat()
      await drag([data('水源',points.map((coordinates,index)=>({
        type:'Feature',id:'点'+index,properties:{},geometry:{type:'Point',coordinates}
      }))),data('地块',[block('0',500500)])])
      await say('离水源500米以内的地块有哪些')
      await ready(1)
    }
    await distanceSample([[500700,3300050],[500400,3300040]])
    await askParcel('地块0的距离是多少','2 个参照地物并列最近')
    await caption.filter({hasText:'100 米'}).waitFor()
    await segmentVisible('short')
    await shot('distance-tied')
    await distanceSample([[500530,3300040]])
    await askParcel('地块0离水源多远','最近距离为 0')
    await caption.filter({hasText:'最近距离 0 米'}).waitFor()
    await segmentVisible('point')
    await shot('distance-zero')
    checks.push({distanceTies:true,zeroLength:true})
    const measureSource=async(position,name,label)=>{
      const button=page.locator('button[data-control=layers]')
      await button.click()
      const panel=page.locator('.layers')
      await panel.waitFor()
      assert.equal(await panel.locator('.referenceSource').count(),1)
      const note=panel.locator('.referenceSource')
      assert.match(await note.innerText(),new RegExp('第 '+position+' 份'))
      assert.equal(await note.locator('span').textContent(),name)
      assert.equal(await note.locator('span').getAttribute('title'),name)
      assert.equal(await panel.locator('input').count(),3)
      assert.ok(await panel.evaluate(el=>{
        const bounds=el.getBoundingClientRect()
        const parent=el.closest('.preview').getBoundingClientRect()
        return bounds.left>=parent.left&&bounds.right<=parent.right&&bounds.bottom<=parent.bottom&&el.scrollWidth<=el.clientWidth
      }))
      await shot(label)
      await button.click()
      await panel.waitFor({state:'hidden'})
    }
    await measureSource(1,'水源.geojson','reference-file')
    const longName='村  东'+('参照点位数据'.repeat(7))+'.geojson'
    await newChat()
    await drag([parcels[1],{...sites[0],name:longName}])
    await say('500米以内的地块有哪些')
    await ready(1)
    await askParcel('地块1的距离是多少','未入选')
    await say('改成800米')
    await ready(2)
    await askParcel('地块1的距离是多少','最近距离为 700')
    assert.match(await page.locator('article .answer').last().innerText(),/第 2 份/)
    await page.emulateMedia({colorScheme:'dark'})
    await page.setViewportSize({width:720,height:768})
    await page.waitForFunction(()=>window.innerWidth===720)
    await measureSource(2,longName,'reference-file-narrow')
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    checks.push({referenceFile:true})
    const facility=data('学校',[block('甲',500000)])
    const outside=[block('0',500300),block('1',500500)]
    await newChat()
    await drag([facility,data('河东地块',outside)])
    await askParcel('离水源500米以内的地块有哪些','分不清哪份是地块')
    assert.equal(await page.locator('.mapname').count(),0)
    assert.doesNotMatch(await page.locator('article .answer').last().innerText(),/亩/)
    await shot('polygon-conflict')
    await newChat()
    await drag([data('地块',outside),facility])
    await say('离学校500米以内的地块有哪些')
    await ready(1)
    const polygonAnswer=await page.locator('article .answer').last().innerText()
    assert.match(polygonAnswer,/2 个地块/)
    assert.match(polygonAnswer,/地块\.geojson.+学校\.geojson/)
    await askParcel('地块1离学校多远','最近距离为 400')
    const edgeCaption=page.locator('.mapname .locatedParcel')
    await edgeCaption.filter({hasText:'400 米'}).waitFor()
    await shot('polygon-wide')
    await say('改成300米')
    await ready(2)
    assert.match(await page.locator('article .answer').last().innerText(),/1 个地块/)
    await askParcel('地块0离学校多远','最近距离为 200')
    await edgeCaption.filter({hasText:'200 米'}).waitFor()
    assert.match(await page.locator('article .answer').last().innerText(),/第 2 份文件“学校\.geojson”/)
    const bothOutlines=async(dark=false)=>{
      await page.waitForFunction(dark=>{
        const layers=document.querySelectorAll('.preview .canvas:not(.old) canvas')
        const facility=dark?0x72bdf0:0x247db4
        let seen=false,chosen=false
        for(const canvas of layers){
          const {width,height}=canvas
          const pixels=canvas.getContext('2d').getImageData(0,0,width,height).data
          for(let i=0;i<pixels.length;i+=4){
            if(pixels[i+3]!==255)continue
            const color=(pixels[i]<<16)|(pixels[i+1]<<8)|pixels[i+2]
            if(color!==facility&&color!==0x6739cc)continue
            const x=i/4%width,y=Math.floor(i/4/width)
            // In this fixture the two squares cross the middle row. The
            // curved buffer also has blue pixels away from that row.
            if(color===0x6739cc){
              chosen=true
              if(!x||!y||x===width-1||y===height-1)return false
            }else if(y===Math.floor(height/2)){
              seen=true
              if(!x||x===width-1)return false
            }
          }
        }
        return seen&&chosen
      },dark)
    }
    await bothOutlines()
    await shot('polygon-short')
    checks.push({polygonRoles:true})
    await askParcel('地块0的面积是多少','整块面积为 10000')
    await segmentVisible('hidden')
    await newChat()
    const threeSchools=data('学校',[
      block('远',502000),block('西',500000),block('东',500600)
    ])
    await drag([threeSchools,data('地块',[block('0',500300)])])
    await say('离学校500米以内的地块有哪些')
    await ready(1)
    await askParcel('地块0离学校多远','第 2 个地物')
    await edgeCaption.filter({hasText:'200 米'}).waitFor()
    assert.match(await page.locator('article .answer').last().innerText(),/2 个参照地物并列最近/)
    await page.emulateMedia({colorScheme:'dark'})
    await page.setViewportSize({width:720,height:768})
    await page.waitForFunction(()=>window.innerWidth===720)
    await bothOutlines(true)
    await shot('polygon-feature')
    await page.emulateMedia({colorScheme:null})
    await page.setViewportSize({width:1366,height:768})
    checks.push({wholeReference:true})
    await measureQuery('半径800米缓冲区')
    await askParcel('地块0有多少亩','整块面积约为 15 亩')
    await caption.filter({hasText:'“0”'}).waitFor()
    await outline(true)
    await shot('parcel-mu')
    await askParcel('地块2的未覆盖面积是多少公顷','未覆盖面积约为 1 公顷')
    await caption.filter({hasText:'“2”'}).waitFor()
    await say('改成400米')
    await ready(2)
    await askParcel('第1版的地块0的覆盖面积是多少平方公里','覆盖面积约为 0.01 平方公里')
    await outline(false)
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await askParcel('地块0的覆盖面积是多少平方公里','覆盖面积为 0 平方公里')
    await caption.filter({hasText:'“0”'}).waitFor()
    await outline(true)
    await shot('parcel-unit-history')
    checks.push({parcelAreaUnits:true})
    await newChat()
    const smallSite=data('学校',[{type:'Feature',id:'甲',properties:{},geometry:{type:'Point',coordinates:[500000,3300000]}}])
    const smallPlot=data('地块',[{type:'Feature',id:'0',properties:{},geometry:{type:'Polygon',coordinates:[[
      [500010,3300000],[500011.5,3300000],[500011.5,3300001],[500010,3300001],[500010,3300000]
    ]]}}])
    await drag([smallSite,smallPlot])
    await say('学校周边300米缓冲区，按平方公里显示')
    await ready(1)
    const smallTotal='0.0000015 平方公里'
    assert((await page.locator('article .answer').last().innerText()).includes(smallTotal))
    await say('把缓冲区的半径改到 80 米，并导出成果包')
    await ready(2)
    assert((await page.locator('article .answer').last().innerText()).includes(smallTotal))
    await askParcel('地块0的覆盖面积是多少平方公里','覆盖面积约为 '+smallTotal)
    await caption.filter({hasText:'“0”'}).waitFor()
    const smallDetails=page.locator('.result .table').last()
    await smallDetails.locator('summary').click()
    assert.equal(await smallDetails.locator('.balance dd').filter({hasText:smallTotal}).count(),2)
    assert.equal(await smallDetails.locator('.balance dd.raw').filter({hasText:'1.5 平方米'}).count(),2)
    assert.equal(await smallDetails.locator('tbody tr td').nth(3).innerText(),'0.0000015')
    await shot('small-coverage')
    checks.push({smallCoverage:true})
    const parcelColumn=async index=>page.locator('.parcelTable tr[aria-current=true]').evaluate((row,index)=>{
      const panel=row.closest('.scroll')
      const left=panel.getBoundingClientRect().left+panel.clientLeft
      const id=row.cells[0].getBoundingClientRect()
      const value=row.cells[index].getBoundingClientRect()
      const heading=row.closest('table').tHead.rows[0].cells[index].getBoundingClientRect()
      return id.left>=left-1&&id.right<=value.left+1&&value.right<=left+panel.clientWidth+1&&
        Math.abs(heading.left-value.left)<=1&&Math.abs(heading.right-value.right)<=1
    },index)
    await page.setViewportSize({width:1060,height:768})
    await page.waitForFunction(()=>window.innerWidth===1060)
    await smallDetails.locator('summary').click()
    await askParcel('地块0的未覆盖面积是多少平方公里','未覆盖面积为 0')
    await smallDetails.locator('summary').click()
    await page.waitForFunction(()=>document.querySelector('.parcelTable .pinId'))
    assert(await parcelColumn(4),'the requested remaining area and its label must fit')
    await shot('parcel-remaining-column')
    await askParcel('地块0的距离是多少','最近距离为 10')
    assert(await parcelColumn(1))
    await page.setViewportSize({width:1366,height:768})
    checks.push({parcelColumns:true})
    await askParcel('地块0的未覆盖面积是多少平方公里','未覆盖面积为 0')
    const resizeDetails=async width=>{
      await page.setViewportSize({width,height:768})
      await page.waitForFunction(w=>window.innerWidth===w,width)
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    }
    const parcelPanel=smallDetails.locator('.parcelTable')
    await page.emulateMedia({colorScheme:'dark'})
    await resizeDetails(720)
    assert(await parcelColumn(4))
    await resizeDetails(1060)
    assert(await parcelColumn(4),'selected column must stay in view after shrinking the table')
    await shot('parcel-column-resize')
    await parcelPanel.evaluate(el=>{el.scrollLeft=0})
    await resizeDetails(1260)
    assert.equal(await parcelPanel.evaluate(el=>el.scrollLeft),0)
    await smallDetails.locator('summary').click()
    await smallDetails.locator('summary').click()
    await page.waitForFunction(()=>document.querySelector('.parcelTable').scrollLeft>0)
    assert(await parcelColumn(4))
    await page.emulateMedia({colorScheme:null})
    await resizeDetails(1366)
    checks.push({parcelResize:true})
    await smallDetails.locator('summary').click()
    await askParcel('地块0的覆盖面积是多少平方公里','覆盖面积约为 0.0000015 平方公里')
    const noteBox=page.locator('textarea')
    await noteBox.fill('还要对照第 1 版')
    const tableInView=()=>parcelPanel.locator('tr[aria-current=true]').evaluate(row=>{
      const frame=row.closest('.log').getBoundingClientRect()
      const title=row.closest('table').querySelector('th').getBoundingClientRect()
      const line=row.getBoundingClientRect()
      return title.top>=frame.top-1&&line.top>=title.bottom-1&&line.bottom<=frame.bottom+1
    })
    await smallDetails.locator('summary').click()
    await parcelPanel.locator('tr[aria-current=true]').waitFor()
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    assert(await tableInView(),'the earlier detail row and title should be visible after opening')
    assert(await parcelColumn(3))
    assert.equal(await noteBox.inputValue(),'还要对照第 1 版')
    await shot('parcel-table-reopen')
    await askParcel('第1版的地块0的覆盖面积是多少平方公里','第 1 版的地块“0”覆盖面积约为 0.0000015 平方公里')
    await page.waitForFunction(()=>{
      const log=document.querySelector('.log')
      return Math.abs(log.scrollTop+log.clientHeight-log.scrollHeight)<=1
    })
    assert.equal(await parcelPanel.locator('tr[aria-current=true]').count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    checks.push({parcelReading:true})
    await newChat()
    const riverLine=data('河流',[{type:'Feature',id:'河流',properties:{},geometry:{type:'LineString',coordinates:[
      [500000,3299900],[500000,3301000]
    ]}}])
    const edgeEast=500009+1/262144
    const almostInside=data('地块',[{type:'Feature',id:'0',properties:{},geometry:{type:'Polygon',coordinates:[[
      [edgeEast,3300000],[edgeEast+1,3300000],[edgeEast+1,3300256],[edgeEast,3300256],[edgeEast,3300000]
    ]]}}])
    await drag([riverLine,almostInside])
    await say('半径10米缓冲区')
    await ready(1)
    const partialSheet=page.locator('.result .table')
    await partialSheet.locator('summary').click()
    const partialRow=partialSheet.locator('tbody tr td')
    await partialRow.nth(4).waitFor()
    assert.deepEqual((await partialRow.allTextContents()).slice(2),['256.00','255.9990234375','0.0009765625'])
    await shot('partial-row')
    checks.push({partialRow:true})
    const totals=partialSheet.locator('.balance dd')
    assert.equal(await totals.first().innerText(),'256.00 平方米')
    assert.equal(await totals.nth(2).innerText(),'255.9990234375 平方米')
    assert.equal(await totals.nth(3).innerText(),'0.0009765625 平方米')
    await shot('partial-balance')
    checks.push({partialBalance:true})
    const partialNote='覆盖率显示为 100%，实际仍有部分未覆盖'
    await askParcel('导出地块覆盖包',partialNote)
    await say('把缓冲区的半径改到 20 米，并导出成果包')
    await ready(2)
    assert.doesNotMatch(await page.locator('article .answer').last().innerText(),/舍入/)
    await partialSheet.locator('summary').click()
    assert.equal(await totals.first().innerText(),'256.00 平方米')
    assert.equal(await totals.nth(2).innerText(),'256.00 平方米')
    assert.equal(await totals.nth(3).innerText(),'0.00 平方米')
    await partialSheet.locator('summary').click()
    await askParcel('下载第1版的缓冲区成果包',partialNote)
    assert.match(await page.locator('article .answer').last().innerText(),/第 1 版/)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await shot('archive-rounding')
    checks.push({archiveRounding:true})
    await askParcel('第1版的地块0的覆盖比例是多少','覆盖率约为 99.9996%')
    assert.match(await page.locator('article .answer').last().innerText(),/仍有部分未覆盖/)
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await askParcel('地块0被覆盖了百分之多少','覆盖率为 100%')
    await caption.filter({hasText:'“0”'}).waitFor()
    assert.doesNotMatch(await page.locator('article .answer').last().innerText(),/部分未覆盖/)
    await shot('parcel-rate')
    checks.push({parcelRate:true})
    await loadQuery('离水源500米以内的地块有哪些')
    await askParcel('001号地块有多大','地块“001”整块面积为 10000')
    await caption.filter({hasText:'“001”'}).waitFor()
    await say('改成800米')
    await ready(2)
    await askParcel('第1版的001号地块面积按亩算','地块“001”整块面积约为 15 亩')
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await askParcel('1号地块离水源多远','到水源的最近距离为 700 米')
    await caption.filter({hasText:'“1”'}).waitFor()
    await page.locator('.result .table summary').click()
    assert.equal(await selection.innerText(),'1')
    assert(await parcelColumn(1))
    await shot('numbered-parcel')
    checks.push({numberedParcel:true})
    const mixedParcels=[block(' 001 ',500500),block(undefined,500700),block(undefined,499000)]
    mixedParcels[1].properties={'编号':'东区'}
    await newChat()
    await drag([parcels[0],data('地块',mixedParcels)])
    await say('离水源500米以内的地块有哪些')
    await ready(1)
    await askParcel('地块001的编号从哪来','去除了首尾空白')
    await caption.filter({hasText:'“001”'}).waitFor()
    await askParcel('地块东区的编号来源','字段 properties.编号')
    await caption.filter({hasText:'“东区”'}).waitFor()
    await askParcel('3号地块的编号是自动生成的吗','临时编号')
    await caption.filter({hasText:'“3”'}).waitFor()
    assert.match(await page.locator('article .answer').last().innerText(),/第 2 个文件“地块\.geojson”的第 3 个要素/)
    await shot('identifier-source')
    checks.push({identifierSources:true})
    await askParcel('编号为001的地块面积是多少','地块“001”整块面积为 10000')
    await caption.filter({hasText:'“001”'}).waitFor()
    await say('改成800米')
    await ready(2)
    await askParcel('地块东区的面积是多少','地块“东区”整块面积为 10000')
    await caption.filter({hasText:'“东区”'}).waitFor()
    await page.locator('.result .table summary').click()
    assert.equal(await selection.innerText(),'东区')
    await shot('chinese-id-row')
    await askParcel('第1版的编号为东区的地块入选了吗','第 1 版的地块“东区”在图上，未入选')
    assert.equal(await caption.count(),0)
    assert.equal(await selection.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    checks.push({declaredParcel:true})
  }
  {
    const boxes=[[30,-10,40,0],[1,-2,2,-1],[5,-18,9,-12],[1,-19,5,-11],[60,-10,70,0],[10,-10,30,0],[10,-20,30,-10]]
    const areas={name:'地块.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},
      features:boxes.map(([w,s,e,n],index)=>({
        type:'Feature',id:String(index),properties:{},geometry:{type:'Polygon',coordinates:[[
          [w,s],[e,s],[e,n],[w,n],[w,s]
        ].map(([x,y])=>[500000+x,3321000+y])]}
      })).reverse()
    })}
    await newChat()
    await drag([...desktopInputs.thresholdPair,areas])
    await say('比较两期影像，第1波段，阈值5，按地块统计变化面积，地块的源坐标系为 EPSG:4547')
    await ready(1)
    const caption=page.locator('.mapname .locatedParcel')
    const selected=page.locator('table.zonal tr[aria-current=true]')
    const summary=page.locator('.result .table summary')
    const ask=async(id,text)=>{
      await say('地块'+id+'的变化面积是多少')
      await latestAnswer(text)
    }
    const outline=async visible=>{
      await page.waitForFunction(want=>{
        const canvases=document.querySelectorAll('.preview .canvas:not(.old) canvas')
        if(!canvases.length)return false
        return Array.from(canvases).some(canvas=>{
          const pixels=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
          let count=0
          for(let i=0;i<pixels.length;i+=4){
            if(pixels[i]===103&&pixels[i+1]===57&&pixels[i+2]===204&&pixels[i+3]===255)count++
          }
          return count>100
        })===want
      },visible)
    }
    await ask(5,'变化面积为 100')
    await caption.filter({hasText:'“5”'}).waitFor()
    await summary.click()
    const selectedCell=selected.locator('td').first()
    assert.equal(await selectedCell.innerText(),'5')
    assert.equal(await selected.locator('td').last().innerText(),'100')
    await outline(true)
    const readableField=async area=>selected.evaluate((row,area)=>{
      const panel=row.closest('.scroll')
      const frame=panel.getBoundingClientRect()
      const id=row.cells[0].getBoundingClientRect()
      const value=row.cells[area?row.cells.length-1:1].getBoundingClientRect()
      const header=row.closest('table').tHead.rows[0]
      const label=header.cells[area?header.cells.length-1:1].getBoundingClientRect()
      const right=frame.left+panel.clientWidth
      return id.left>=frame.left-1&&id.right<=value.left+1&&value.right<=right+1&&
        Math.abs(label.left-value.left)<=1&&Math.abs(label.right-value.right)<=1
    },area)
    const checkVisible=()=>selected.evaluate(row=>{
      const box=row.closest('.scroll').getBoundingClientRect()
      const head=row.closest('table').querySelector('th').getBoundingClientRect()
      const rect=row.getBoundingClientRect()
      return rect.top>=head.bottom-1&&rect.bottom<=box.bottom+1
    })
    assert(await checkVisible(),'地块5超出分区表视口')
    assert(await readableField(true),'zone-selected 对照列不可见')
    await shot('zone-selected')
    await ask(0,'没有有效像元')
    assert.equal(await selectedCell.innerText(),'0')
    assert.equal(await selected.locator('td').last().innerText(),'—')
    await caption.filter({hasText:'“0”'}).waitFor()
    await outline(true)
    assert(await readableField(false),'zone-invalid 对照列不可见')
    await shot('zone-invalid')
    await ask(2,'变化面积为 0')
    assert.equal(await selectedCell.innerText(),'2')
    assert.equal(await selected.locator('td').last().innerText(),'0')
    const other=page.locator('table.zonal tbody tr').nth(1)
    await other.hover()
    assert(await other.evaluate(el=>el.classList.contains('focused')))
    assert.equal(await selectedCell.innerText(),'2')
    await outline(true)
    assert(await readableField(true),'zone-observed-zero 对照列不可见')
    await shot('zone-observed-zero')
    await ask(4,'影像范围外')
    assert.equal(await selectedCell.innerText(),'4')
    assert.equal(await caption.count(),0)
    await outline(false)
    assert(await checkVisible(),'地块4超出分区表视口')
    assert(await readableField(false),'zone-outside 对照列不可见')
    await shot('zone-outside')
    const log=page.locator('.log')
    const onScreen=()=>selected.evaluate(row=>{
      const scroll=row.closest('.scroll')
      const history=row.closest('.log').getBoundingClientRect()
      const header=row.closest('table').querySelector('th').getBoundingClientRect()
      const item=row.getBoundingClientRect()
      return header.top>=history.top-1&&item.top>=header.bottom-1&&
        item.bottom<=Math.min(history.bottom,scroll.getBoundingClientRect().top+scroll.clientHeight)+1
    })
    const settled=()=>page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    await settled()
    assert(await log.evaluate(el=>Math.abs(el.scrollHeight-el.clientHeight-el.scrollTop)<=1))
    const editor=page.locator('textarea')
    await editor.fill('保留这行复查记录')
    await summary.click()
    await selected.waitFor({state:'hidden'})
    await summary.click()
    await selected.waitFor()
    await settled()
    assert(await onScreen(),'展开后看不到地块4和列名')
    assert(await readableField(false))
    assert.equal(await editor.inputValue(),'保留这行复查记录')
    assert.equal(await caption.count(),0)
    await shot('zone-reopened')
    const selectedValue=selected.locator('td[aria-current=true]')
    const checkZoneValue=async(id,field,shown)=>{
      assert.equal(await selectedCell.innerText(),id)
      assert.equal(await selectedValue.count(),1)
      assert.equal(await selectedValue.innerText(),shown)
      assert(await selectedValue.evaluate((cell,field)=>{
        const scroll=cell.closest('.scroll'),left=scroll.getBoundingClientRect().left
        const label=cell.closest('table').tHead.rows[0].cells[cell.cellIndex]
        const rect=cell.getBoundingClientRect(),header=label.getBoundingClientRect()
        const id=cell.parentElement.cells[0].getBoundingClientRect()
        return label.innerText===field&&id.left>=left-1&&rect.left>=id.right-1&&
          rect.right<=left+scroll.clientWidth+1&&Math.abs(header.left-rect.left)<=1&&
          Math.abs(header.right-rect.right)<=1&&getComputedStyle(cell).fontWeight>=600
      },field),'地块编号、所问的数值和列名应当一起可见')
    }
    await say('地块5的变化率是多少')
    await latestAnswer('变化率为 50%')
    await checkZoneValue('5','有效像元变化率','50%')
    await caption.filter({hasText:'“5”'}).waitFor()
    await shot('zone-rate')
    await page.setViewportSize({width:720,height:768})
    await settled()
    await page.setViewportSize({width:1366,height:768})
    await settled()
    await checkZoneValue('5','有效像元变化率','50%')
    await say('地块0的有效像元占比是多少')
    await latestAnswer('有效像元占比为 0%')
    await checkZoneValue('0','有效像元占比','0%')
    await summary.click()
    await selected.waitFor({state:'hidden'})
    await page.setViewportSize({width:720,height:768})
    await summary.click()
    await selected.waitFor()
    await settled()
    await checkZoneValue('0','有效像元占比','0%')
    assert(await onScreen())
    await shot('zone-valid-narrow')
    await say('地块0的变化率是多少')
    await latestAnswer('无法计算变化率')
    await checkZoneValue('0','有效像元变化率','—')
    await page.setViewportSize({width:1366,height:768})
    checks.push({zonePercent:true})
    await say('地块5有几个变化像元')
    await latestAnswer('1 个变化像元')
    await checkZoneValue('5','变化像元','1')
    await caption.filter({hasText:'“5”'}).waitFor()
    const numericWidth=()=>selected.evaluate(row=>{
      const panel=row.closest('.scroll'),id=row.cells[0].getBoundingClientRect()
      const right=panel.getBoundingClientRect().left+panel.clientWidth
      const td=row.cells[row.cells.length-1]
      const range=document.createRange()
      range.selectNodeContents(td)
      const value=range.getBoundingClientRect()
      return {value:td.innerText.trim(),left:value.left-id.right,right:right-value.right,px:panel.clientWidth}
    })
    const observed=await numericWidth()
    assert.equal(observed.value,'100')
    assert(observed.right>=0&&observed.left>=0,'变化面积末位应当在可见范围内')
    assert(await selected.evaluate(tr=>getComputedStyle(tr).backgroundColor===getComputedStyle(tr.cells[0]).backgroundColor),'连续标记同一行')
    await shot('zone-count')
    const zoneScroll=page.locator('.scroll:has(table.zonal)')
    const readColumns=()=>selected.evaluate(row=>{
      const panel=row.closest('.scroll')
      const right=panel.getBoundingClientRect().left+panel.clientWidth
      const header=row.closest('table').tHead.rows[0]
      const id=row.cells[0].getBoundingClientRect()
      return Array.from(row.cells).slice(1).map(td=>{
        const title=header.cells[td.cellIndex],box=td.getBoundingClientRect()
        const fully=box.left>=id.right-1&&box.right<=right+1
        return {column:td.cellIndex,fully,cell:getComputedStyle(td).opacity==='1',
          label:getComputedStyle(title).opacity==='1',text:td.innerText}
      })
    })
    const verifyColumns=async()=>{
      const columns=await readColumns()
      assert(columns.some(c=>c.fully))
      assert.deepEqual(columns.filter(c=>c.cell!==c.fully||c.label!==c.fully),[])
    }
    await zoneScroll.evaluate(el=>{el.scrollLeft=el.scrollWidth-el.clientWidth-13})
    await settled()
    await verifyColumns()
    await zoneScroll.evaluate(el=>{el.scrollLeft=el.scrollWidth})
    await settled()
    await verifyColumns()
    const areaColumn=(await readColumns()).at(-1)
    assert(areaColumn.cell&&areaColumn.text==='100')
    await say('地块5的变化面积是多少')
    await latestAnswer('变化面积为 100')
    await page.setViewportSize({width:720,height:768})
    await settled()
    await page.setViewportSize({width:1366,height:768})
    await settled()
    await verifyColumns()
    const resizedArea=(await readColumns()).at(-1)
    assert(resizedArea.cell&&resizedArea.text==='100','从上下布局恢复双栏应仍能读出面积 100')
    await zoneScroll.evaluate(el=>{el.scrollLeft=0})
    await settled()
    await page.setViewportSize({width:1180,height:768})
    await settled()
    assert.equal(await zoneScroll.evaluate(el=>el.scrollLeft),0)
    await verifyColumns()
    await page.setViewportSize({width:1366,height:768})
    await settled()
    await say('地块0的有效像元数是多少')
    await latestAnswer('0 个有效像元')
    await checkZoneValue('0','有效像元','0')
    assert.equal(await selected.locator('td').nth(-2).innerText(),'—')
    await say('地块3有几个变化像元')
    await latestAnswer('已归入相邻地块')
    await checkZoneValue('3','变化像元','—')
    checks.push({zoneCounts:true})
    await say('地块5有几个减少像元')
    await latestAnswer('1 个减少像元')
    await checkZoneValue('5','减少像元','1')
    await settled()
    await verifyColumns()
    await shot('zone-decrease')
    await say('地块6有几个无效像元')
    await latestAnswer('2 个无效像元')
    await checkZoneValue('6','无效像元','2')
    await settled()
    await verifyColumns()
    await shot('zone-missing-count')
    await say('地块5有几个像元')
    await latestAnswer('分得 2 个像元，其中 2 个有效')
    await checkZoneValue('5','像元总数','2')
    await say('地块6的像元总数是多少')
    await latestAnswer('分得 2 个像元，其中 0 个有效')
    await checkZoneValue('6','像元总数','2')
    await settled()
    await verifyColumns()
    await shot('zone-assigned-count')
    await say('地块6有多少个仅前期无效的像元')
    await latestAnswer('1 个仅前期无效的像元')
    await checkZoneValue('6','仅前期无效','1')
    await say('地块5的增加像元数是多少')
    await latestAnswer('0 个增加像元')
    await checkZoneValue('5','增加像元','0')
    await say('地块0有多少个未变像元')
    await latestAnswer('没有有效像元')
    await checkZoneValue('0','未变像元','—')
    await page.setViewportSize({width:720,height:768})
    await settled()
    await checkZoneValue('0','未变像元','—')
    await verifyColumns()
    await page.setViewportSize({width:1366,height:768})
    await settled()
    await say('阈值改成4')
    await ready(2)
    await say('第1版地块6的像元总数是多少')
    await latestAnswer('分得 2 个像元，其中 0 个有效')
    assert.equal(await caption.count(),0)
    assert.equal(await selected.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await say('第1版地块0有几个两期都无效的像元')
    await latestAnswer('1 个两期都无效的像元')
    assert.equal(await caption.count(),0)
    assert.equal(await selected.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await say('第1版地块5的增加像元数是多少')
    await latestAnswer('0 个增加像元')
    assert.equal(await caption.count(),0)
    assert.equal(await selected.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await say('第1版的地块5变化了多少')
    await latestAnswer('变化面积为 100')
    await outline(false)
    assert.equal(await caption.count(),0)
    assert.equal(await selected.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await ask(5,'变化面积为 200')
    await caption.filter({hasText:'“5”'}).waitFor()
    await summary.click()
    assert.equal(await selected.locator('td').last().innerText(),'200')
    await outline(true)
    assert(await readableField(true),'zone-revised 对照列不可见')
    await shot('zone-revised')
    await page.emulateMedia({colorScheme:'dark'})
    const resizeTable=async width=>{
      await page.setViewportSize({width,height:768})
      await settled()
      assert(await readableField(true),'变化面积列超出表格 '+width)
      assert(await onScreen(),'地块或列名超出会话 '+width)
      assert.equal(await selectedCell.innerText(),'5')
      assert.equal(await selected.locator('td').last().innerText(),'200')
    }
    await resizeTable(720)
    await shot('zone-area-narrow')
    await resizeTable(1366)
    await resizeTable(780)
    await resizeTable(1366)
    await shot('zone-area-dark')
    // An intentional scroll to the start takes precedence over keeping
    // the previous choice in view when the viewport changes again.
    await log.evaluate(el=>{el.scrollTop=0})
    await settled()
    await page.setViewportSize({width:720,height:768})
    await settled()
    assert.equal(await log.evaluate(el=>el.scrollTop),0)
    await page.setViewportSize({width:1366,height:768})
    await settled()
    assert.equal(await log.evaluate(el=>el.scrollTop),0)
    await page.emulateMedia({colorScheme:'light'})
    await page.locator('input[data-control=compare]').press('End')
    await outline(false)
    assert.equal(await caption.count(),0)
    await page.locator('input[data-control=compare]').press('Home')
    await outline(true)
    await ask(1,'没有像元中心')
    assert.equal(await selectedCell.innerText(),'1')
    await ask(3,'边界')
    assert.equal(await selectedCell.innerText(),'3')
    assert.equal(await selected.locator('td').last().innerText(),'—')
    await ask('03','完全相同的地块编号')
    await outline(false)
    assert.equal(await selected.count(),0)
    checks.push({locatedZone:true,zoneLookupVersion:true})
    await say('第1版的地块5的编号从哪来')
    await latestAnswer('第 2 个要素')
    assert.equal(await selected.count(),0)
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await say('4号地块的编号取自哪一列')
    await latestAnswer('图上没有轮廓')
    assert.equal(await selectedCell.innerText(),'4')
    await outline(false)
    await say('地块5的编号来源')
    const zoneSource=page.locator('article .answer').last()
    await zoneSource.filter({hasText:'第 2 版的地块“5”'}).waitFor()
    assert.match(await zoneSource.innerText(),/GeoJSON 字段 id/)
    assert.match(await zoneSource.innerText(),/第 3 个文件“地块\.geojson”的第 2 个要素/)
    await caption.filter({hasText:'“5”'}).waitFor()
    assert.equal(await selectedCell.innerText(),'5')
    await outline(true)
    await shot('zone-identifier')
    checks.push({zoneIdentifier:true})
    // Two IDs differ only after the last line that used to fit under the header.
    const prefix='上游试验农场分区'.repeat(10).slice(0,79)
    const identifiers=[prefix+'南',prefix+'北']
    const zones=JSON.parse(areas.content)
    for(const area of zones.features){
      if(area.id==='5'||area.id==='6')area.id=identifiers[Number(area.id)-5]
    }
    await newChat()
    await drag([...desktopInputs.thresholdPair,{...areas,content:JSON.stringify(zones)}])
    await say('比较两期影像，第1波段，阈值5，按地块统计变化面积，地块的源坐标系为 EPSG:4547')
    await ready(1)
    for(const [id,value] of [[identifiers[0],'0'],[identifiers[1],'2']]){
      await say('地块“'+id+'”有几个无效像元')
      await latestAnswer(value+' 个无效像元')
      await summary.click()
      await settled()
      await checkZoneValue(id,'无效像元',value)
      assert(await onScreen(),'同前缀地块编号应从首字到末字同时可见')
      await verifyColumns()
      assert.equal(await caption.getAttribute('title'),'地块“'+id+'”')
      assert(await caption.evaluate((box,id)=>{
        if(box.textContent!==box.title)return false
        const selection=getSelection(),copy=new Range()
        copy.selectNodeContents(box)
        selection.removeAllRanges()
        selection.addRange(copy)
        const exact=selection.toString()===box.title
        selection.removeAllRanges()
        if(!exact)return false
        const nodes=document.createTreeWalker(box,NodeFilter.SHOW_TEXT)
        const last=id.at(-1)
        let node
        while((node=nodes.nextNode())){
          const at=node.data.indexOf(last)
          if(at<0)continue
          const range=new Range()
          range.setStart(node,at)
          range.setEnd(node,at+1)
          const mark=range.getBoundingClientRect(),limit=box.getBoundingClientRect()
          return mark.left>=limit.left&&mark.right<=limit.right+1&&mark.bottom<=limit.bottom+1&&
            box.contains(document.elementFromPoint(mark.left+mark.width/2,mark.top+mark.height/2))
        }
        return false
      },id),'地图标签末字可见并能悬停核对原编号')
      if(id===identifiers[0])await summary.click()
    }
    await shot('zone-long-identifier')
    await newChat()
    await page.locator('.navigation button').nth(1).click()
    await ready(1)
    await summary.click()
    await settled()
    await checkZoneValue(identifiers[1],'无效像元','2')
    assert(await onScreen(),'重开后完整显示长地块编号')
    await say('阈值改成4')
    await ready(2)
    await say('第1版地块“'+identifiers[1]+'”的变化面积是多少')
    await latestAnswer('没有有效像元')
    assert.equal(await selected.count(),0)
    assert.equal(await caption.count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    checks.push({longZoneIdentifiers:true})
  }
  {
    const menu=page.locator('.navigation .menu')
    const list=page.locator('.recent')
    const field=page.locator('.search input')
    const editor=page.locator('textarea')
    if(!await list.isVisible())await menu.click()
    for(const place of ['上游','下游']){
      await newChat()
      await say('用示例数据试试')
      await ready(1)
      await say('把标题改成汀湾复查'+place)
      await ready(2)
      await visibleText(page,'.mapname','汀湾复查'+place,contentBudget)
    }
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    await editor.fill('先保留当前图的修改')
    await menu.click()
    // Delay just the refresh and second search. Both responses use the real
    // saved project. Only the list order changes between the two responses.
    await page.evaluate(()=>{
      const original=window.fetch
      let hits=0
      window.fetch=async function(url,...args){
        if(url==='/api/chats'&&!args[0]?.method){
          const rows=await (await original.call(this,url,...args)).json()
          return new Promise(resolve=>{
            window.refreshOrder=()=>resolve(Response.json(rows.reverse()))
          })
        }
        if(url==='/api/chats/search'&&++hits===2){
          window.fetch=original
          await new Promise(resolve=>{window.continueResults=resolve})
        }
        return original.call(this,url,...args)
      }
    })
    await menu.click()
    await page.waitForFunction(()=>typeof window.refreshOrder==='function')
    await page.keyboard.press('Control+k')
    await field.fill('汀湾复查')
    await visibleSoon(list.locator('.hitLine').nth(1))
    await field.press('ArrowDown')
    const target=list.locator('[aria-selected=true]')
    const name=(await target.innerText()).match(/汀湾复查(?:上游|下游)/)?.[0]
    assert(name)
    await page.evaluate(()=>{window.refreshOrder();delete window.refreshOrder})
    await page.waitForFunction(()=>typeof window.continueResults==='function')
    assert.equal(await target.count(),0)
    await field.press('Enter')
    await page.evaluate(()=>{window.continueResults();delete window.continueResults})
    await field.waitFor({state:'hidden'})
    await ready(2)
    await visibleText(page,'.mapname',name,contentBudget)
    await page.waitForFunction(()=>CSS.highlights.get('chat-hit')?.values().next().value?.toString()==='汀湾复查')
    await shot('search-refresh-hit')
    await page.keyboard.press('Alt+ArrowLeft')
    await page.waitForFunction(()=>document.querySelector('textarea').value==='先保留当前图的修改')
    await ready(1)
    assert.match(await page.locator('.mapname').innerText(),/水源周边地块/)
    assert.equal(await editor.inputValue(),'先保留当前图的修改')
    await editor.fill('')
    checks.push({refreshedBodyHit:true})
  }
  {
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    const block=(id,x)=>({id,type:'Feature',properties:{},geometry:{type:'Polygon',coordinates:[[
      [x,3300000],[x+100,3300000],[x+100,3300100],[x,3300100],[x,3300000]
    ]]}})
    const offsets=[-1/256,0,1/256]
    const water=data('水源',offsets.map((_,i)=>({
      type:'Feature',id:String(i),properties:{},geometry:{type:'Point',coordinates:[500000,3300000+1100*i]}
    })))
    const plots=data('地块',offsets.map((offset,i)=>{
      const feature=block(String(i),500500+offset)
      for(const pair of feature.geometry.coordinates[0])pair[1]+=1100*i
      return feature
    }))
    await newChat()
    await drag([water,plots])
    await say('水源周围500米缓冲')
    await ready(1)
    const details=page.locator('.result .table')
    await details.locator('summary').click()
    const distances=details.locator('tbody td[data-field=distance]')
    await distances.nth(2).waitFor()
    assert.deepEqual(await distances.allTextContents(),['499.99609375','500.00','500.00390625'])
    await shot('radius-distance-rows')
    checks.push({radiusDistanceRows:true})
    await say('改成800米')
    await ready(2)
    assert.equal(await details.evaluate(el=>el.open),false)
    await say('地块2离水源多远')
    const distanceText='500.00390625 米'
    await latestAnswer(distanceText)
    await page.locator('.mapname .locatedParcel').filter({hasText:distanceText}).waitFor()
    assert.equal(await details.evaluate(el=>el.open),false)
    await details.locator('summary').click()
    const measured=details.locator('tr[aria-current=true]')
    assert.equal(await measured.locator('td').first().innerText(),'2')
    assert.equal(await measured.locator('td[data-field=distance]').innerText(),'500.00390625')
    await shot('measured-distance-row')
    checks.push({measuredDistanceRow:true})
    await say('第1版的地块0离水源多远')
    await latestAnswer('499.99609375 米')
    assert.equal(await measured.count(),0)
    assert.equal(await page.locator('.mapname .locatedParcel').count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    await newChat()
    await drag([water,plots])
    await say('离水源500米以内的地块有哪些')
    await ready(1)
    await details.locator('summary').click()
    await distances.nth(1).waitFor()
    assert.deepEqual(await distances.allTextContents(),['499.99609375','500.00'])
    await say('地块2入选了吗')
    await latestAnswer('未入选')
    assert.equal(await measured.count(),0)
    await shot('near-distance-rows')
    checks.push({nearDistanceRows:true})
  }
  {
    const data=(name,features)=>({name:name+'.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4547'}},features
    })})
    await newChat()
    const riverLine=data('河流',[{type:'Feature',id:'河流',properties:{},geometry:{type:'LineString',coordinates:[
      [500000,3299900],[500000,3301000]
    ]}}])
    const plot=data('地块',[{type:'Feature',id:'0',properties:{},geometry:{type:'Polygon',coordinates:[[
      [500009.25,3300000],[500010.5,3300000],[500010.5,3300001.25],[500009.25,3300001.25],[500009.25,3300000]
    ]]}}])
    await drag([riverLine,plot])
    await say('半径10米缓冲区')
    await ready(1)
    const panel=page.locator('.result .table')
    await panel.locator('summary').click()
    const reading=panel.locator('tr[aria-current=true]')
    const ask=async(words,reply)=>{
      await say(words)
      await latestAnswer(reply)
    }
    await ask('地块0的面积是多少','整块面积为 1.5625 平方米')
    await reading.waitFor()
    assert.equal(await reading.locator('[data-field=area]').innerText(),'1.5625')
    await ask('地块0的覆盖面积是多少','覆盖面积为 0.9375 平方米')
    assert.equal(await reading.locator('[data-field=area]').innerText(),'1.56')
    assert.equal(await reading.locator('[data-field=covered]').innerText(),'0.9375')
    await shot('measured-area-row')
    await ask('地块0的未覆盖面积是多少','未覆盖面积为 0.625 平方米')
    assert.equal(await reading.locator('[data-field=remaining]').innerText(),'0.625')
    await say('改成20米')
    await ready(2)
    await ask('第1版的地块0的未覆盖面积是多少','第 1 版的地块“0”未覆盖面积为 0.625 平方米')
    assert.equal(await reading.count(),0)
    assert.equal(await page.locator('.mapname .locatedParcel').count(),0)
    assert.match(await page.locator('.mapname').innerText(),/第 2 版/)
    checks.push({measuredAreaRow:true})
  }
  {
    await newChat()
    const prime='点号,经度,纬度,EPSG\nW,-0.0000000001,51,4326\nM,0,51,4326\nE,0.0000000001,51,4326'
    await drag([{name:'零度线两侧.csv',content:prime}])
    await say('转成 Web 墨卡托')
    await ready(1)
    const lines=page.locator('.result .table')
    await lines.locator('summary').click()
    const checkSides=async()=>{
      const [west,centre,east]=(await lines.locator('tbody tr td:nth-child(2)').allTextContents()).map(Number)
      assert(west<0&&centre===0&&east>0)
      assert.equal(west,-east)
    }
    await checkSides()
    await say('转回 WGS84 经纬度')
    await ready(2)
    await lines.locator('summary').click()
    await checkSides()
    await shot('prime-sides')
    checks.push({coordinateSides:true})
    const axisCell=lines.locator('td[aria-current=true]')
    const selectedAxis=async(id,field)=>{
      await page.locator('.preview .locatedPoint').filter({hasText:id}).waitFor()
      assert.equal(await axisCell.count(),1)
      assert.equal(await axisCell.getAttribute('data-field'),field)
      assert.equal(await lines.locator('tr[aria-current=true] td').first().innerText(),id)
    }
    await say('测点W的经度是多少度')
    await selectedAxis('W','east')
    assert.equal(Number(await axisCell.innerText()),-1e-10)
    await say('第1版的测点M的北坐标是多少')
    await latestAnswer('第 1 版测点“M”的北坐标是')
    assert.equal(await axisCell.count(),0)
    assert.equal(await page.locator('.preview .locatedPoint').count(),0)
    await say('测点E的纬度是多少')
    await selectedAxis('E','north')
    await newChat()
    await page.locator('.recent button').filter({hasText:'转成 Web 墨卡托'}).first().click()
    await ready(2)
    await lines.locator('summary').click()
    await selectedAxis('E','north')
    assert.equal(Number(await axisCell.innerText()),51)
    await shot('point-latitude')
    checks.push({coordinateField:true})
  }
  {
    const prefix='河道复测控制点'+'南岸堤段'.repeat(15)
    const ids=[prefix+'００１',prefix+'００２']
    const longPoint=async id=>{
      await newChat()
      await drag([{name:'长点号.csv',content:'点号,经度,纬度,EPSG\n'+id+',114,30,4490\n其他点,114.2,30.2,4490'}])
      await say('请将点表投影至EPSG：4547')
      await ready(1)
      await say('定位点号“'+id+'”')
      await latestAnswer(id)
    }
    await longPoint(ids[0])
    await page.locator('textarea').fill('下次核对北坐标')
    await longPoint(ids[1])
    await page.keyboard.press('Control+k')
    const q=page.locator('.search input')
    await q.fill(prefix+'001')
    const row=page.locator('.recent [aria-selected=true] .hitLine')
    await row.waitFor()
    assert.deepEqual(await row.locator('mark').allTextContents(),[ids[0]])
    await shot('search-long-id')
    assert(await row.evaluate(el=>{
      const line=el.getBoundingClientRect(),word=el.querySelector('mark').getBoundingClientRect()
      return word.top>=line.top-1&&word.bottom<=line.bottom+1&&line.bottom<=window.innerHeight
    }),'The last digits of the selected point must be visible')
    await q.press('Enter')
    await page.waitForFunction(id=>CSS.highlights.get('chat-hit')?.values().next().value?.toString()===id,ids[0])
    await ready(1)
    assert.equal(await page.locator('textarea').inputValue(),'下次核对北坐标')
    assert.equal(await page.locator('.preview .locatedPoint').textContent(),ids[0])
    const pointLabel=page.locator('.preview .locatedPoint span')
    const completeLabel=()=>pointLabel.evaluate(el=>{
      const box=el.getBoundingClientRect(),area=el.closest('.preview').getBoundingClientRect()
      const heading=el.closest('.preview').querySelector('.maphead').getBoundingClientRect()
      const ring=el.parentElement.getBoundingClientRect()
      return el.clientWidth===el.scrollWidth&&el.clientHeight===el.scrollHeight&&
        box.left>=area.left&&box.right<=area.right&&box.top>=heading.bottom&&box.bottom<=ring.top
    })
    assert(await completeLabel(),'Keep the full point label inside the map and above its marker')
    await shot('search-long-point')
    const resizePoint=async(width,height)=>{
      await page.setViewportSize({width,height})
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
      assert(await completeLabel(),'Keep the entire label clear of the title at '+width+'×'+height)
      assert.equal(await pointLabel.textContent(),ids[0])
      assert.equal(await page.locator('textarea').inputValue(),'下次核对北坐标')
    }
    await page.emulateMedia({colorScheme:'dark'})
    await resizePoint(760,540)
    await shot('point-label-compact')
    await resizePoint(640,600)
    await page.emulateMedia({colorScheme:'light'})
    await resizePoint(1366,768)
    checks.push({compactPointLabel:true})
    const map=await page.locator('.preview .canvas').first().boundingBox()
    const move=async x=>{
      await page.mouse.move(map.x+map.width*x,map.y+map.height*.5,{steps:5})
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
    }
    await move(.5)
    await page.mouse.down()
    try{
      await move(.51)
      const checkEdge=async side=>{
        await move(side==='right'?.90:.10)
        const part=await pointLabel.evaluate(el=>{
          const ring=el.parentElement.getBoundingClientRect(),box=el.closest('.preview').getBoundingClientRect()
          return (ring.left+ring.width/2-box.left)/box.width
        })
        assert(side==='right'?part>.8&&part<1:part>0&&part<.2)
        assert(await completeLabel(),'Only the label should move inward at the '+side+' edge')
        assert.equal(await pointLabel.textContent(),ids[0])
      }
      await checkEdge('right')
      await shot('point-label-right')
      const originalCanvas=await page.locator('.preview .canvas canvas').first().elementHandle()
      const beforePoint=await pointLabel.evaluate(el=>el.parentElement.getBoundingClientRect().x)
      const tagColor=()=>pointLabel.evaluate(el=>getComputedStyle(el).backgroundColor)
      const lightTag=await tagColor()
      await page.emulateMedia({colorScheme:'dark'})
      await page.waitForFunction(color=>getComputedStyle(document.querySelector('.locatedPoint span')).backgroundColor!==color,lightTag)
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
      assert.equal(await pointLabel.evaluate(el=>el.parentElement.getBoundingClientRect().x),beforePoint)
      assert(await originalCanvas.evaluate(el=>el.isConnected))
      assert(await completeLabel())
      await shot('point-label-theme')
      await page.emulateMedia({colorScheme:'light'})
      await page.waitForFunction(color=>getComputedStyle(document.querySelector('.locatedPoint span')).backgroundColor===color,lightTag)
      assert.equal(await pointLabel.evaluate(el=>el.parentElement.getBoundingClientRect().x),beforePoint)
      await checkEdge('left')
      await move(-.08)
      assert.equal(await pointLabel.count(),0)
      await move(.5)
      assert(await completeLabel())
      const moveUp=async y=>{
        await page.mouse.move(map.x+map.width*.5,map.y+map.height*y,{steps:5})
        await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
      }
      await moveUp(.12)
      assert(await pointLabel.evaluate(el=>{
        const label=el.getBoundingClientRect(),ring=el.parentElement.getBoundingClientRect()
        const area=el.closest('.preview').getBoundingClientRect()
        return ring.top<area.top+area.height/4&&label.top>=ring.bottom&&label.bottom<=area.bottom
      }),'At the upper edge the point label must remain visible below the marker')
      await shot('point-label-upper')
      const dragCorner=async (x,y)=>{
        await page.mouse.move(map.x+map.width*x,map.y+map.height*y,{steps:5})
        await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))))
        const info=await pointLabel.evaluate(el=>{
          const pane=el.closest('.preview')
          const area=pane.getBoundingClientRect(),box=el.getBoundingClientRect()
          const ring=el.parentElement.getBoundingClientRect()
          const heading=pane.querySelector('.maphead').getBoundingClientRect()
          const lower=Math.min(...Array.from(pane.querySelectorAll('.legend,.scale,.compare'),n=>n.getBoundingClientRect().top))
          return {left:box.left-area.left,right:area.right-box.right,top:box.top-heading.bottom,
            bottom:lower-box.bottom,side:(ring.left+ring.width/2-area.left)/area.width,
            above:box.bottom<=ring.top,below:box.top>=ring.bottom}
        })
        assert(info.left>=0&&info.right>=0&&info.top>=0&&info.bottom>=0,JSON.stringify(info))
        assert(x<.5?info.side<.25:info.side>.75)
        assert(y<.5?info.below:info.above)
        assert.equal(await pointLabel.textContent(),ids[0])
      }
      await dragCorner(.12,.21)
      await dragCorner(.10,.035)
      await shot('point-title-clear')
      await dragCorner(.11,.98)
      await dragCorner(.90,.97)
      await shot('point-legend-clear')
      await moveUp(.89)
      assert(await completeLabel())
      await moveUp(.5)
    }finally{await page.mouse.up()}
    assert.equal(await page.locator('textarea').inputValue(),'下次核对北坐标')
    checks.push({panPointLabel:true})
    checks.push({searchLongPoint:true})
  }
  {
    await page.emulateMedia({colorScheme:'light'})
    await newChat()
    await say('用示例数据试试')
    await ready(1)
    const panel=page.locator('.preview .canvas:not(.old)')
    const bar=page.locator('.preview .scale span')
    const previous=await bar.innerText()
    const box=await panel.boundingBox()
    await page.mouse.move(box.x+box.width*.55,box.y+box.height*.45)
    await page.mouse.wheel(0,-440)
    await page.waitForFunction(start=>document.querySelector('.scale span').innerText!==start,previous)
    await page.waitForFunction(async()=>{
      const rule=document.querySelector('.scale div'),width=rule.style.width
      await new Promise(done=>setTimeout(done,150))
      return width===rule.style.width
    })
    const zoomed=await bar.innerText()
    assert.notEqual(previous,zoomed)
    const canvas=await panel.locator('canvas').first().elementHandle()
    await page.emulateMedia({colorScheme:'dark'})
    await shot('parcel-zoom-dark')
    assert.equal(await bar.innerText(),zoomed)
    assert(await canvas.evaluate(el=>el.isConnected))
    await page.emulateMedia({colorScheme:'light'})
    await shot('parcel-zoom-light')
    assert.equal(await bar.innerText(),zoomed)
    assert(await canvas.evaluate(el=>el.isConnected))
    checks.push({parcelThemeZoom:true})
    await say('改成800米')
    await ready(2)
    const divider=page.locator('.compare input')
    await divider.press('ArrowRight')
    const position=await divider.inputValue()
    assert.notEqual(position,'50')
    const layerButton=page.locator('button[data-control=layers]')
    const waterToggle=page.locator('.layers input').last()
    await layerButton.click()
    await waterToggle.uncheck()
    await waterToggle.press('Escape')
    await page.locator('textarea').fill('继续看东侧地块')
    const parcelInk=()=>panel.evaluate(node=>{
      const ink={gold:0,selected:0,dark:0}
      for(const canvas of node.querySelectorAll('canvas')){
        const bytes=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
        for(let i=0;i<bytes.length;i+=4){
          if(bytes[i+3]!==255)continue
          if(bytes[i]===247&&bytes[i+1]===180&&bytes[i+2]===87)ink.gold++
          if(bytes[i]===239&&bytes[i+1]===112&&bytes[i+2]===78)ink.selected++
          if(bytes[i]===220&&bytes[i+1]===102&&bytes[i+2]===69)ink.dark++
        }
      }
      return ink
    })
    const versionColors=async rgb=>{
      await page.waitForFunction(([red,green,blue])=>{
        const layers=Array.from(document.querySelectorAll('.preview .canvas'))
        return layers.length===2&&layers.every(el=>Array.from(el.querySelectorAll('canvas')).some(canvas=>{
          const bytes=canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
          for(let i=0;i<bytes.length;i+=4){
            if(bytes[i]===red&&bytes[i+1]===green&&bytes[i+2]===blue&&bytes[i+3]===255)return true
          }
          return false
        }))
      },rgb)
      assert.equal(await divider.inputValue(),position)
      assert.equal(await page.locator('.legend .blue').count(),0)
      assert.equal(await page.locator('textarea').inputValue(),'继续看东侧地块')
    }
    await versionColors([239,112,78])
    const lightInk=await parcelInk()
    assert(lightInk.gold>0&&lightInk.selected>0,'改动轮廓显示时仍能辨认浅色入选地块')
    await page.emulateMedia({colorScheme:'dark'})
    await versionColors([220,102,69])
    const darkInk=await parcelInk()
    assert(darkInk.gold>0&&darkInk.dark>0,'深色主题的改动轮廓不盖住入选色')
    await shot('parcel-theme-compare')
    await page.emulateMedia({colorScheme:'light'})
    await versionColors([239,112,78])
    await layerButton.click()
    assert(!await waterToggle.isChecked())
    await waterToggle.check()
    await waterToggle.press('Escape')
    await page.locator('.legend .blue').waitFor()
    await say('只算东边那片')
    await ready(3)
    assert.match(await page.locator('.mapname').innerText(),/东侧/)
    checks.push({comparisonPalette:true})
  }
  assert.deepEqual(errors,[])
  const t02={
    vegetation:['ndvi','band-stats','missing-nir','ndvi-origins'],
    coordinates:['projection'],encoding:['encoding','shape-source'],
    inspection:['inspect','inspect-choice','inspect-again'],buffer:['question','buffer']
  }
  checks.push({verifiedCaptures:await verifyCaptures(resultDir,captures,checkPngChunks)})
  const screenshots={}
  for(const tag of Object.values(t02).flat()){
    assert(captures.has(tag),'Missing capture in this run: '+tag)
    const screenshot=await readFile(join(resultDir,tag+'.png'))
    assert.equal(screenshot.readUInt32BE(0),0x89504e47)
    assert.equal(checksum(screenshot),captures.get(tag),tag)
    screenshots[tag]=captures.get(tag)
  }
  await finishWindow()
  assert.deepEqual(errors,[])
  assert.equal(closedWindows,5)
  const startups=checks.filter(check=>check.startup).map(check=>check.startup)
  assert.equal(startups.length,closedWindows)
  assert(startups.every(row=>row.stage==='ready'&&row.readyMs>=row.windowMs))
  checks.push({closedWindows})
  await writeFile(join(resultDir,'desktop.json'),JSON.stringify({task,t02,screenshots,time:new Date(),checks,errors,passed:true}))
  console.log('Desktop + navigation + five dialogue scenarios OK',checks)
} catch(e){
  if(page&&!page.isClosed()){
    console.error((await page.locator('body').innerText({timeout:1200}).catch(()=>'' )).slice(-750),errors)
    await page.screenshot({path:join(resultDir,'failure.png')}).catch(()=>{})
  }
  throw e
} finally {
  editGate?.destroy()
  if(app)await app.close().catch(()=>{})
}

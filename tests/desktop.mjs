import assert from 'node:assert/strict'
import { _electron as electron } from 'playwright'
import { execFileSync } from 'node:child_process'
import { mkdir, mkdtemp, writeFile, readFile } from 'node:fs/promises'
import { resolve, join } from 'node:path'
if ((process.argv[2]||'T01')!=='T01')throw Error('No dialogue for this task')
const installed=process.env.SMARTAPP_TEST_EXE
const resultDir=resolve(installed?'out/installed':'out/T01')
await mkdir(resultDir,{recursive:true})
const root=await mkdtemp(join(resultDir,'试用 空间-'))
const env={...process.env,SMARTAPP_TEST_ROOT:root,PYTHONPATH:resolve('core'),PYTHONUTF8:'1'}
delete env.ELECTRON_RUN_AS_NODE
const files=JSON.parse(execFileSync(resolve('.venv/Scripts/python.exe'),['-c',
 'import json;from sa_tools.registry import sample_files;print(json.dumps([f.model_dump() for f in sample_files()]))'],{env,encoding:'utf8'}))
const whitelist=[...(await readFile('ui/controls.yaml','utf8')).matchAll(/\{id:\s*([a-z_]+)/g)].map(m=>m[1])
const errors=[],checks=[]
let app,page
const start=async()=>{
  const launch=installed?{executablePath:installed,args:['--user-data-dir='+root]}:{args:['.']}
  app=await electron.launch({...launch,env,timeout:20000})
  assert.equal(await app.evaluate(({app})=>app.getPath('userData')),root)
  app.process().stderr?.on('data',data=>{if(data.toString().includes('Error'))console.log(data.toString().slice(-600))})
  page=await app.firstWindow({timeout:18000})
  page.setDefaultTimeout(7500)
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',msg=>{if(msg.type()==='error')errors.push(msg.text())})
  await page.waitForSelector('textarea')
  await page.waitForFunction(()=>document.activeElement?.tagName==='TEXTAREA')
  await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].setContentSize(1366,768))
  await page.setViewportSize({width:1366,height:768})
  await page.locator('.drawer').waitFor()
}
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
async function shot(name){
  await wait(350)
  const tags=await page.locator('button:visible,textarea:visible,summary:visible,input:visible,select:visible,a:visible').evaluateAll(nodes=>nodes.map(n=>n.dataset.control))
  assert(tags.every(n=>whitelist.includes(n)),JSON.stringify(tags))
  if(name==='empty'){
    const conversationControls=await page.locator('.chat button:visible,.chat textarea:visible,.chat input:visible').count()
    checks.push({conversationControls,windowControls:tags.length,originalWindowLimitMet:tags.length<=6})
    assert(conversationControls<=6)
    assert.equal(await page.locator('.drawer:visible').count(),1)
  }
  await page.screenshot({path:join(resultDir,name+'.png')})
  console.log(name,tags.length)
}
async function say(text){
  const input=page.locator('textarea')
  await input.fill(text)
  await input.press('Enter')
}
async function ready(version){
  await page.locator('.card').filter({hasText:'第 '+version+' 版'}).waitFor()
  await page.locator('.preview .canvas canvas').first().waitFor()
  assert.equal(await page.locator('.preview').count(),1)
}
async function drag(items){
  await page.locator('main').evaluate((root,data)=>{
    const transfer=new DataTransfer()
    for(const file of data)transfer.items.add(new File([/\.(shp|dbf|shx|prj|cpg)$/i.test(file.name)?Uint8Array.from(atob(file.content),c=>c.charCodeAt(0)):file.content],file.name,{type:'application/geo+json'}))
    for(const type of ['dragover','drop'])root.dispatchEvent(new DragEvent(type,{dataTransfer:transfer,bubbles:true,cancelable:true}))
  },items)
  await page.locator('.attachments button').nth(items.length-1).waitFor()
}
try{
  await start()
  await shot('empty')
  await page.locator('.settingsFoot [data-control=settings]').first().click()
  await page.locator('.preferences select').first().waitFor()
  assert.equal(await page.locator('.preferences select').first().inputValue(),'local')
  await page.locator('.settingsFoot button').first().click()
  await page.locator('.menu').click()
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.locator('.menu').click()
  await drag(files)
  await say('离水源 500 米以内的地块有哪些')
  await ready(1)
  const first=await page.locator('tbody tr').count()
  assert(first>0)
  await shot('result')
  await say('改成 800 米')
  await ready(2)
  const second=await page.locator('tbody tr').count()
  assert(second>first)
  assert.equal(await page.locator('input[type=range]').count(),1)
  await shot('revision')
  checks.push({first,second})
  await say('改成 500 米')
  await say('等等，只算东边那片')
  await page.locator('.mapname').filter({hasText:'东侧'}).waitFor()
  assert.match(await page.locator('.mapname').innerText(),/500/)
  assert((await page.locator('tbody tr').count())<first)
  await shot('east')
  await app.close()
  await start()
  await page.locator('.card').waitFor()
  await say('把刚才那张图的标题改成水源保护区')
  await page.locator('.mapname').filter({hasText:'水源保护区'}).waitFor()
  await shot('resume')
  await say('用示例数据试试')
  await page.locator('.mapname').filter({hasText:'水源周边地块'}).waitFor()
  assert.equal(await page.locator('tbody tr').count(),first)
  await shot('sample')
  await page.locator('[data-control=new_chat]').click()
  await page.locator('main.blank').waitFor()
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
  await say('这份数据有什么问题')
  await page.getByText(/未发现常见/).waitFor()
  await page.getByText('检查记录').click()
  await shot('inspect')
  await say('查水源附近的地块')
  await page.locator('.options').waitFor()
  await shot('question')
  await say('500 米')
  await ready(1)
  await say('我要那个缓冲区分析')
  await ready(2)
  await page.locator('.preview').getByText('覆盖区域').waitFor()
  assert.equal(await page.locator('thead th').count(),5)
  await page.locator('.table summary').click()
  await shot('buffer')
  await say('改成800米')
  await ready(3)
  assert.equal(await page.locator('thead th').count(),5)
  await say('撤销')
  await ready(2)
  await say('重做')
  await ready(3)
  await page.locator('[data-control=layers]').first().click()
  await page.locator('.layers input').first().uncheck()
  await page.locator('[data-control=expand]').click()
  await page.locator('main.full').waitFor()
  await page.locator('[data-control=close_preview]').click()
  await page.locator('[data-control=new_chat]').click()
  await page.locator('main.blank').waitFor()
  const shapeFiles=JSON.parse(execFileSync(resolve('.venv/Scripts/python.exe'),['-c',
    "import sys,json;sys.path.insert(0,'tests');from test_shp import point;from test_gis import files;print(json.dumps([f.model_dump() for f in point()+[files()[1]]]))"],{env,encoding:'utf8'}))
  await drag(shapeFiles)
  await say('500米')
  await page.locator('.options').waitFor()
  await shot('encoding')
  await page.locator('.options button').filter({hasText:'GBK'}).click()
  await ready(1)
  assert.equal(await page.locator('tbody tr').count(),1)
  await page.locator('[data-control=new_chat]').click()
  await page.locator('main.blank').waitFor()
  const positions=[[114,30],[114.003,30.002],[114.006,30.0005],[114.004,30.005],[114.001,30.004]]
  await drag([{name:'测点.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4490'}},
      features:positions.map((coordinates,i)=>({type:'Feature',id:'P0'+(i+1),properties:{},geometry:{type:'Point',coordinates}}))
  })}])
  await say('这批坐标转成 2000 三度带 114 度')
  await ready(1)
  await page.locator('.mapname').filter({hasText:'EPSG:4547'}).waitFor()
  await page.locator('.table summary').click()
  assert.equal(await page.locator('tbody tr').count(),positions.length)
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).innerText(),'500000.0000')
  await shot('projection')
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
  const csv=await readCsv()
  assert.equal(csv.split('\r\n').length,positions.length+1)
  assert.match(csv,/"P01","500000","3320113\.3978\d+","EPSG:4490","EPSG:4547"/)
  checks.push({projectedPoints:positions.length,csvChecked:true})
  await say('加带号')
  await ready(2)
  assert.equal(await page.locator('input[type=range]').count(),0)
  assert.equal(await page.locator('tbody tr').first().locator('td').nth(1).textContent(),'38500000.0000')
  await page.locator('[data-control=new_chat]').click()
  await page.locator('main.blank').waitFor()
  const planePoints=[[38500000,3320113.3978450196],[38500289.453,3320335.1066],[38500578.9148,3320168.8392]]
  await drag([{name:'三度带点表.geojson',content:JSON.stringify({
      type:'FeatureCollection',crs:{type:'name',properties:{name:'EPSG:4526'}},
      features:planePoints.map((coordinates,i)=>({type:'Feature',id:'K0'+(i+1),properties:{},geometry:{type:'Point',coordinates}}))
  })}])
  await say('这批坐标转成2000坐标')
  await page.locator('.options button').filter({hasText:'经纬度'}).click()
  await ready(1)
  await page.locator('.mapname').filter({hasText:'EPSG:4490'}).waitFor()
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
  await page.locator('.mapname').filter({hasText:'EPSG:4547'}).waitFor()
  assert.equal(await page.locator('input[type=range]').count(),0)
  assert.match(await page.locator('.scale span').innerText(),/米$/)
  checks.push({geographicPoints:planePoints.length,geographicCsv:true,bandChoice:true})
  await page.locator('[data-control=new_chat]').click()
  await page.locator('main.blank').waitFor()
  const parcels=JSON.parse(files[0].content)
  parcels.features=Array.from({length:5500},(_,i)=>{
    const e=499500+i%100*10,n=3319700+Math.floor(i/100)*10
    return {type:'Feature',id:i,properties:{},geometry:{type:'Polygon',coordinates:[[[e,n],[e+9,n],[e+9,n+9],[e,n+9],[e,n]]]}}
  })
  await drag([{name:files[0].name,content:JSON.stringify(parcels)},files[1]])
  await say('离水源 500 米以内的地块有哪些')
  await page.locator('.processing').waitFor()
  await page.screenshot({path:join(resultDir,'working.png')})
  await say('等等，只算东边那片')
  await page.locator('.mapname').filter({hasText:'东侧'}).waitFor({timeout:25000})
  assert.equal(await page.locator('article').count(),1)
  await page.setViewportSize({width:840,height:680})
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.locator('.menu').click()
  await page.locator('.drawer').waitFor()
  await page.keyboard.press('Escape')
  await page.locator('.drawer').waitFor({state:'hidden'})
  await page.setViewportSize({width:1366,height:768})
  await page.locator('.drawer').waitFor()
  assert.deepEqual(errors,[])
  await writeFile(join(resultDir,'desktop.json'),JSON.stringify({time:new Date(),checks,errors,passed:true}))
  console.log('Desktop + navigation + five dialogue scenarios OK',checks)
} catch(e){
  if(page&&!page.isClosed()){
    console.error((await page.locator('body').innerText({timeout:1200}).catch(()=>'' )).slice(-750),errors)
    await page.screenshot({path:join(resultDir,'failure.png')}).catch(()=>{})
  }
  throw e
} finally {if(app)await app.close().catch(()=>{})}

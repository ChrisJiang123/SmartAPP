const { app, BrowserWindow, session, dialog, nativeTheme } = require('electron')
const { spawn } = require('node:child_process')
const { randomBytes } = require('node:crypto')
const { join,resolve } = require('node:path')
const { createInterface } = require('node:readline')
const { once } = require('node:events')

const {handleDownload}=require('./write-policy.cjs')

let backend
const packaged = app.isPackaged
const root = packaged ? process.resourcesPath : app.getAppPath()
if (!packaged && process.env.SMARTAPP_TEST_ROOT) app.setPath('userData',process.env.SMARTAPP_TEST_ROOT)
app.setName('SmartApp')
app.commandLine.appendSwitch('disable-background-networking')
app.commandLine.appendSwitch('disable-component-update')

function selectedProject(args){
  const projects=[]
  for(let i=0;i<args.length;i++){
    const value=args[i]
    if(value==='--project'){
      if(!args[i+1]||args[i+1].startsWith('-'))throw Error('project')
      projects.push(args[++i])
    }else if(value.startsWith('--project='))projects.push(value.slice('--project='.length))
    else if(!value.startsWith('-')&&/\.smartapp[\\/]?$/i.test(value))projects.push(value)
  }
  if(!projects.length)return
  if(projects.length!==1||!/\.smartapp[\\/]?$/i.test(projects[0]))throw Error('project')
  return resolve(projects[0])
}

async function launch(){
  const project=selectedProject(process.argv.slice(packaged?1:2))
  const token=randomBytes(32).toString('hex')
  const data=join(app.getPath('userData'),'projects')
  const executable=packaged ? join(root,'backend','smartappd.exe') : join(root,'.venv','Scripts','python.exe')
  const env={...process.env, PYTHONPATH:join(root,'core'),PYTHONUTF8:'1',
      SMARTAPP_DATA:data,SMARTAPP_UI:join(root,'dist')}
  delete env.PYTHONHOME
  delete env.SMARTAPP_PROJECT
  if(project)env.SMARTAPP_PROJECT=project
  backend=spawn(executable,packaged?[]:['-m','sa_server'],{
    env,cwd:root,windowsHide:true,stdio:['pipe','pipe','inherit']
  })
  backend.stdin.write(token+'\n')
  const lines=createInterface({input:backend.stdout})
  const [url]=await Promise.race([once(lines,'line'),once(backend,'exit').then(()=>{throw Error('startup')})])
  lines.close()
  if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw Error('address')
  const ses=session.defaultSession
  ses.setPermissionRequestHandler((_,__,reply)=>reply(false))
  ses.setPermissionCheckHandler(()=>false)
  ses.webRequest.onBeforeRequest((d,next)=>{
    const target=new URL(d.url)
    next({cancel: target.origin!==url && !['blob:','data:'].includes(target.protocol)})
  })
  ses.webRequest.onBeforeSendHeaders((d,next)=>{
    if(new URL(d.url).origin!==url) return next({cancel:true})
    d.requestHeaders.Authorization='Bearer '+token
    next({requestHeaders:d.requestHeaders})
  })
  const overlay=()=>({color:nativeTheme.shouldUseDarkColors?'#1b1b1b':'#ffffff',
    symbolColor:nativeTheme.shouldUseDarkColors?'#eeeeee':'#222222',height:40})
  const win=new BrowserWindow({width:1366,height:840,minWidth:760,minHeight:540,
    show:false,title:'SmartApp',backgroundColor:overlay().color,titleBarStyle:'hidden',titleBarOverlay:overlay(),
    webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false,webSecurity:true}})
  win.removeMenu()
  nativeTheme.on('updated',()=>{if(!win.isDestroyed())win.setTitleBarOverlay(overlay())})
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}))
  win.webContents.on('will-navigate',e=>e.preventDefault())
  ses.on('will-download',(event,item,owner)=>{
    handleDownload({project,data,downloads:app.getPath('downloads'),origin:url,
      trusted:owner===win.webContents,event,item,
      failed:()=>dialog.showErrorBox('SmartApp','文件导出未完成，请检查保存位置和写入权限。')})
  })
  win.once('ready-to-show',()=>win.show())
  await win.loadURL(url)
}
app.once('before-quit',()=>{
  // Signal through the existing private parent pipe before releasing its handle.
  if(backend?.stdin.writable&&backend.exitCode===null)backend.stdin.end('shutdown\n')
})
app.on('window-all-closed',()=>app.quit())
app.on('second-instance',(_,args)=>{
  if(args.some(a=>a.startsWith('--project')||/\.smartapp[\\/]?$/i.test(a))){
    dialog.showErrorBox('SmartApp','请先关闭当前项目窗口，再打开另一个项目。')
  }
})
if(!app.requestSingleInstanceLock()) app.quit()
else app.whenReady().then(launch).catch(()=>{
  dialog.showErrorBox('SmartApp','启动失败。若打开已有项目，请检查项目文件夹是否完整，并关闭占用它的程序。')
  app.quit()
})

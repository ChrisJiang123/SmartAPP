// Only the desktop main process can choose a save path. Never accept one from a message.
const fs=require('node:fs')
const path=require('node:path')
const {randomUUID}=require('node:crypto')

function modeAt(data){
  let text
  try{text=fs.readFileSync(path.join(data,'preferences.json'),'utf8')}
  catch(error){if(error.code==='ENOENT')return 'ask';throw error}
  const prefs=JSON.parse(text.replace(/^\uFEFF/,''))
  if(!prefs||typeof prefs!=='object'||Array.isArray(prefs))throw Error('preferences')
  const allowed={provider:['local','glm'],policy:['local','D0'],writeMode:['ask','project','full']}
  for(const [key,value] of Object.entries(prefs))
    if(!Object.hasOwn(allowed,key)||!allowed[key].includes(value))throw Error('preferences')
  // Only a flat map of strings is valid. Count original pairs before accepting
  // JSON.parse's last value for a key (including keys written with escapes).
  if((text.match(/"(?:[^"\\]|\\.)*"\s*:/g)||[]).length!==Object.keys(prefs).length)
    throw Error('preferences')
  return prefs.writeMode??'ask'
}

function audit(data,mode,state,kind,reason){
  const file=path.join(data,'write-events.jsonl')
  if(fs.existsSync(file)&&!fs.lstatSync(file).isFile())throw Error('log')
  fs.appendFileSync(file,JSON.stringify({time:new Date().toISOString(),mode,state,kind,reason})+'\n')
}

function destination(data,downloads,mode,name,project){
  const ext=path.extname(name).toLowerCase()
  if(!['.zip','.tif','.csv','.gpkg'].includes(ext)||
    /[\\/:*?"<>|\x00-\x1f]/.test(name)||name.startsWith('.')||
    /^(con|prn|aux|nul|com\d|lpt\d)\./i.test(name))throw Error('filename')
  if(mode==='ask')return {kind:ext,path:path.join(downloads,name)}
  const targetProject=project||path.join(data,'SmartApp.smartapp')
  const root=mode==='project'?path.dirname(targetProject):downloads
  const relative=mode==='project'?[path.basename(targetProject),'deliverables']:[]
  const folder=path.join(root,...relative)
  const base=fs.realpathSync.native(root)
  // Resolve links before handing Chromium the path. A missing or redirected project must fail closed.
  if(!fs.statSync(folder).isDirectory()||
    path.relative(path.join(base,...relative),fs.realpathSync.native(folder))!=='')throw Error('root')
  const stem=path.basename(name,path.extname(name))
  const target=path.join(folder,stem+'-'+randomUUID()+ext)
  if(path.dirname(target)!==folder||fs.existsSync(target))throw Error('target')
  return {kind:ext,path:target}
}

function handleDownload({project,data,downloads,origin,trusted,event,item,failed}){
  let mode='invalid',kind=''
  try{
    mode=modeAt(data)
    if(!trusted||!item.getURL().startsWith('blob:'+origin+'/'))throw Error('source')
    const output=destination(data,downloads,mode,item.getFilename(),project)
    kind=output.kind
    audit(data,mode,mode==='ask'?'prompt':'allowed',kind)
    if(mode==='ask')item.setSaveDialogOptions({defaultPath:output.path})
    else item.setSavePath(output.path)
    item.once('done',(_,state)=>{
      try{audit(data,mode,state,kind)}catch{failed();return}
      if(state==='interrupted')failed()
    })
  }catch(error){
    event.preventDefault()
    const known=['source','filename','root','target','preferences','mode','log']
    const reason=known.includes(error.message)?error.message:mode==='invalid'?'preferences':'io'
    try{audit(data,mode,'denied',kind,reason)}catch{}
    failed()
  }
}
module.exports={handleDownload}

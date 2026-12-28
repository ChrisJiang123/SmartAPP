import type {Upload} from './types'
import {t} from './zh'

// Keep the same item budget as the local Turn.files schema.
const maxFiles=10
const format=/\.(geojson|json|gpkg|zip|csv|tiff?|shp|shx|dbf|cpg|prj)$/i
const sidecar=/^(.*)\.(shp|shx|dbf|prj|cpg)$/i
const scene=/\.tiff?$/i

export class AttachmentError extends Error {}

type Item={file:File;folder?:string}
async function collect(source:FileList|DataTransfer,limit:number):Promise<Item[]>{
  // Chromium exposes dropped handles only during the event itself.
  if(!(source instanceof DataTransfer))return Array.from(source,file=>({file}))
  const top=Array.from(source.items).filter(i=>i.kind==='file').map(i=>({
    entry:i.webkitGetAsEntry(),file:i.getAsFile()
  }))
  if(!top.some(it=>it.entry?.isDirectory))return Array.from(source.files,file=>({file}))
  const items:Item[]=[]
  async function walk(entry:FileSystemEntry,folder:string):Promise<void>{
    if(entry.isFile){
      if(items.length>=limit)throw new AttachmentError(t.tooManyFiles)
      if(!format.test(entry.name))throw new AttachmentError(t.unknownFile(entry.name))
      const file=await new Promise<File>((resolve,reject)=>
        (entry as FileSystemFileEntry).file(resolve,reject))
      items.push({file,folder})
      return
    }
    if(!entry.isDirectory)throw new AttachmentError(t.fileError)
    const reader=(entry as FileSystemDirectoryEntry).createReader()
    for(;;){
      const batch=await new Promise<FileSystemEntry[]>((resolve,reject)=>reader.readEntries(resolve,reject))
      if(!batch.length)break
      for(const child of batch)await walk(child,folder+'/'+entry.name)
    }
  }
  for(const [i,{entry,file}] of top.entries()){
    if(entry?.isDirectory)await walk(entry,String(i))
    else if(file)items.push({file})
    else throw new AttachmentError(t.fileError)
  }
  if(!items.length)throw new AttachmentError(t.emptyFolder)
  return items
}

function checkFolder(items:Item[],attached:Upload[]){
  if(!items.some(i=>i.folder))return
  // Enumeration order in a directory conveys no information about acquisition time.
  if(items.some(i=>i.folder&&scene.test(i.file.name)) &&
    items.filter(i=>scene.test(i.file.name)).length+attached.filter(f=>scene.test(f.name)).length>1)
    throw new AttachmentError(t.sceneOrder)
  const names=new Set<string>()
  const groups=new Map<string,string>()
  for(const {file,folder} of [...items,...attached.map(file=>({file,folder:undefined}))]){
    const key=file.name.normalize('NFC').toLowerCase()
    if(names.has(key))throw new AttachmentError(t.nameCollision(file.name))
    names.add(key)
    const match=sidecar.exec(key)
    if(!match)continue
    const parent=folder??''
    if(groups.has(match[1])&&groups.get(match[1])!==parent)throw new AttachmentError(t.splitShape)
    groups.set(match[1],parent)
  }
}

export async function readAttachments(source:FileList|DataTransfer,attached:Upload[]):Promise<Upload[]>{
  const items=await collect(source,maxFiles-attached.length)
  if(items.length+attached.length>maxFiles)throw new AttachmentError(t.tooManyFiles)
  checkFolder(items,attached)
  for(const {file} of items){
    if(!format.test(file.name))throw new AttachmentError(t.unknownFile(file.name))
    if(!file.size)throw new AttachmentError(t.emptyFile(file.name))
  }
  const decoder=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true})
  return Promise.all(items.map(async({file})=>{
    const name=file.name
    if(/\.(geojson|json)$/i.test(name))return {name,content:decoder.decode(await file.arrayBuffer())}
    const content=await new Promise<string>((resolve,reject)=>{
      const reader=new FileReader()
      reader.onload=()=>resolve(String(reader.result).split(',')[1])
      reader.onerror=reject
      reader.readAsDataURL(file)
    })
    return {name,content}
  }))
}

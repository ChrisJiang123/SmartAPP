import type {Geometry} from 'geojson'
export type Row = {id:string; area:number; distance:number}
export type MapData = {
  query:{title:string; radius:number; side:'all'|'east'|'west'}
  count:number; crs:number; area:number; mu:number; version:number; parent:number
  rows: Row[]; demo:boolean; notices:string[]; dataset:string
  parcels: {id:string; hit:boolean; geometry:Geometry}[]
  water:Geometry[]; zone:Geometry
}
export type Entry = {user:string; files?:string[]; answer:string; options?:string[];
  steps?:string[]; notices?:string[]; version?:number}
export type Chat = {id:string; label:string; head:number; updated:number}
export type State = {id:string; current:MapData|null; before:MapData|null; entries:Entry[];
  pending:string|null; busy:{words:string[]; steps:string[]}|null}
export type Upload = {name:string; content:string}
export async function api<T>(path:string,data?:unknown):Promise<T>{
  const response=await fetch('/api/'+path,data===undefined?{}:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  if(!response.ok)throw new Error(String(response.status))
  return response.json()
}

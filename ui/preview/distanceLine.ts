import Feature from 'ol/Feature'
import LineString from 'ol/geom/LineString'
import Point from 'ol/geom/Point'
import VectorLayer from 'ol/layer/Vector'
import VectorSource from 'ol/source/Vector'
import {Style,Stroke,Fill,Circle as CircleStyle,Text} from 'ol/style'
import type {DistanceMark} from '../app/types'
import {t} from '../app/zh'

const accent='#522db2'
const white='#ffffff'

function marker(position:number[],fill:string){
  const feature=new Feature(new Point(position))
  feature.setStyle(new Style({
    zIndex:2,
    image:new CircleStyle({
      radius:5,fill:new Fill({color:fill}),stroke:new Stroke({color:white,width:2})
    })
  }))
  return feature
}

export function distanceLayer(mark:DistanceMark){
  const {parcel,reference,metres}=mark
  const from=[parcel.east,parcel.north],to=[reference.east,reference.north]
  // Intersection is a single position. Never draw an artificial length.
  const start=marker(from,accent)
  const source=new VectorSource()
  source.addFeature(start)
  if(metres>0){
    const line=new Feature(new LineString([from,to]))
    line.setStyle([
      new Style({stroke:new Stroke({color:white,width:5})}),
      new Style({stroke:new Stroke({color:accent,width:2.5,lineDash:[7,5]}),
        text:new Text({
          text:t.distanceMark(metres),font:'600 13px system-ui',offsetY:-15,
          fill:new Fill({color:accent}),stroke:new Stroke({color:white,width:4})
        })
      })
    ])
    source.addFeature(line)
    source.addFeature(marker(to,'#1675ac'))
  }
  return new VectorLayer({source,zIndex:4})
}

import type {PointMap,SurveyMap} from '../app/types'

type MapPoint=PointMap['rows'][number]|SurveyMap['rows'][number]

export const pointColors={control:'#247db4',check:'#278966',outside:'#de6735'}

export function pointRole(row:MapPoint):keyof typeof pointColors{
  if(!('position' in row)||row.role==='control')return 'control'
  return row.position==='outside'||row.spacePosition==='outside'?'outside':'check'
}

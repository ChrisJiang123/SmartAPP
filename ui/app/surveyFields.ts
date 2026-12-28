import type {SurveyMap} from './types'
import {t} from './zh'

export function fitLabels(data:SurveyMap):Record<string,string>{
  const model=data.query.variant
  if(!model)return t.fitLabels
  return model==='translation_scale'?t.spatialFit:{...t.spatialFit,...t.spatialAngles}
}
export function fitStats(data:SurveyMap):Record<string,string>{
  return data.query.variant?{...t.fitStats,...t.spatialStats}:t.fitStats
}

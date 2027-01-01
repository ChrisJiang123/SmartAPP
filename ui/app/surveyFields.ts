import type {SurveyMap} from './types'
import {t} from './zh'

// Early spatial fits have residual lengths but no hull classification.
// The header and every row use the same version-wide decision.
export function hasSpacePosition(data:SurveyMap){
  return data.stats.spaceOutside!==undefined
}
export function fitLabels(data:SurveyMap):Record<string,string>{
  const model=data.query.variant
  if(!model)return t.fitLabels
  return model==='translation_scale'?t.spatialFit:{...t.spatialFit,...t.spatialAngles}
}
export function fitStats(data:SurveyMap):Record<string,string>{
  return data.query.variant?{...t.fitStats,...t.spatialStats}:t.fitStats
}

export const messageLimit=2000
export function exceedsLimit(message:string){
  // The request sends trimmed Unicode code points. maxlength counts UTF-16
  // units and truncates a paste before we can warn about a missing ending.
  const value=message.trim()
  return value.length>messageLimit&&(
    value.length>2*messageLimit||Array.from(value).length>messageLimit
  )
}

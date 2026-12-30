import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {join} from 'node:path'

// Retain the process handle before the desktop closes. A later query by PID
// alone cannot distinguish a successful exit from a crash or a reused PID.
const watch=String.raw`
$ErrorActionPreference = 'Stop'
try {
  $shell = Get-Process -Id ([int]$env:SMARTAPP_OBSERVED_PARENT)
  # Playwright may launch an installed path with spaces through cmd.
  if ($shell.Path -eq (Join-Path $env:SystemRoot 'System32\cmd.exe')) {
    $wrapper = $shell
    $windows = @(Get-CimInstance -ClassName Win32_Process -Filter "ParentProcessId = $($wrapper.Id) AND Name = 'SmartApp.exe'")
    if ($windows.Count -ne 1) { throw 'wrapper' }
    $shell = Get-Process -Id $windows[0].ProcessId
    if ($shell.StartTime -lt $wrapper.StartTime) { throw 'parent' }
  }
  if ($shell.Path -ne $env:SMARTAPP_TEST_EXE) { throw 'shell' }
  $null = $shell.Handle
  $target = Join-Path (Split-Path -Parent $shell.Path) 'resources\backend\smartappd.exe'
  $filter = "ParentProcessId = $($shell.Id) AND Name = 'smartappd.exe'"
  $children = @(Get-CimInstance -ClassName Win32_Process -Filter $filter)
  if ($children.Count -ne 1) { throw 'children' }
  $service = Get-Process -Id $children[0].ProcessId
  if ($service.Path -ne $target -or $service.StartTime -lt $shell.StartTime) { throw 'service' }
  $null = $service.Handle
  if ($service.HasExited) { throw 'early' }
  [Console]::WriteLine('ready')
  if (-not $service.WaitForExit(120000)) { throw 'timeout' }
  if (-not $shell.WaitForExit(120000) -or $shell.ExitCode -ne 0) { throw 'desktop' }
  [Console]::WriteLine('done ' + $service.ExitCode)
  exit 0
} catch { exit 1 }
`

export function track(child){
  let start,finish,attached=false,ended=false,invalid=false,buffer=''
  const signal=new Promise(resolve=>{start=resolve})
  const closed=new Promise(resolve=>{finish=resolve})
  function stop(ok){
    ended=true
    start(false)
    finish(ok)
  }
  child.once('error',()=>stop(false))
  child.stdout.on('data',chunk=>{
    if(invalid)return
    buffer+=chunk.toString('ascii')
    if(buffer.length>128){invalid=true;return}
    const at=buffer.indexOf('\n')
    if(!attached&&at>=0){
      if(buffer.slice(0,at).replace(/\r$/,'')!=='ready'){
        invalid=true
        start(false)
        return
      }
      buffer=buffer.slice(at+1)
      attached=true
      start(true)
    }
  })
  child.once('close',(code,signal)=>{
    stop(!invalid&&attached&&code===0&&signal===null&&/^done 0\r?\n$/.test(buffer))
  })
  return signal.then(ok=>{
    if(!ok)throw Error('backend observer unavailable')
    return {async wait(){
      if(ended||buffer)throw Error('backend already stopped')
      if(!await closed)throw Error('backend exit not confirmed')
    }}
  })
}

export function observeBackend(app,executablePath){
  assert.equal(process.platform,'win32')
  const pid=app.process().pid
  assert(Number.isSafeInteger(pid)&&pid>0)
  return track(spawn(join(process.env.SystemRoot,'System32','WindowsPowerShell','v1.0','powershell.exe'),
    ['-NoProfile','-NonInteractive','-Command',watch],{
      windowsHide:true,stdio:['ignore','pipe','ignore'],
      env:{...process.env,SMARTAPP_OBSERVED_PARENT:String(pid),SMARTAPP_TEST_EXE:executablePath}
    }))
}

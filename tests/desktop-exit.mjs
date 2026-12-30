import assert from 'node:assert/strict'

// Keep diagnostics independent of the project, file paths and chat contents.
export async function closeWindow(app,page,number,write=console.log){
  const child=app.process()
  const note=value=>write('desktop '+number+' '+value)
  assert(!page.isClosed(),'The test window closed unexpectedly')
  assert.equal(child.exitCode,null)
  assert.equal(child.signalCode,null)
  let finished
  const exited=new Promise(resolve=>{finished=resolve})
  const onExit=(code,signal)=>{
    note('exited '+(signal??code))
    finished()
  }
  const onClose=()=>note('window closed')
  child.once('exit',onExit)
  page.once('close',onClose)
  try{
    note('closing')
    await app.close()
    await exited
    assert.equal(child.exitCode,0)
    assert.equal(child.signalCode,null)
    assert(page.isClosed())
    note('closed')
  }finally{
    child.off('exit',onExit)
    page.off('close',onClose)
  }
}

// A window event cannot tell us whether the Electron main process entered
// its quit handlers. Observe those handlers only in this test process.
export async function observeClosure(app,number,write=console.log){
  const child=app.process()
  const note=value=>write('desktop '+number+' '+value)
  const phases=new Set(['before-quit','will-quit','quit','window-all-closed','window-dismissed'])
  const prefix='SMARTAPP_CLOSE '
  function report(line){
    if(line.startsWith(prefix)&&phases.has(line.slice(prefix.length)))note(line.slice(prefix.length))
    else if(line.includes('ConnectionResetError'))note('connection reset')
    else if(line.includes('Error'))note('stderr error')
  }
  // Chromium and Python share stderr. Do not log full lines, arguments, or paths.
  let partial=''
  function read(bytes){
    const lines=(partial+bytes.toString()).split(/\r?\n/)
    partial=lines.pop().slice(0,512)
    lines.forEach(report)
  }
  function detach(){
    child.stderr?.off('data',read)
    child.off('close',detach)
    if(partial)report(partial)
    partial=''
  }
  child.stderr?.on('data',read)
  child.once('close',detach)
  try{
    await app.evaluate(({app,BrowserWindow})=>{
      const mark=phase=>process.stderr.write('SMARTAPP_CLOSE '+phase+'\n')
      for(const phase of ['before-quit','will-quit','quit','window-all-closed']){
        app.prependOnceListener(phase,()=>mark(phase))
      }
      BrowserWindow.getAllWindows()[0]?.once('closed',()=>mark('window-dismissed'))
    })
  }catch(error){
    detach()
    throw error
  }
}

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

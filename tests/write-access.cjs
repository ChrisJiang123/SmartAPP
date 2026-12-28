const fs=require('node:fs')
const path=require('node:path')
const assert=require('node:assert/strict')
const {handleDownload}=require('../ui/shell/write-policy.cjs')

const data=process.argv[2]
const prefs=path.join(data,'preferences.json')
const downloads=path.join(data,'下载')
const output=path.join(data,'SmartApp.smartapp','deliverables')
fs.mkdirSync(downloads)
fs.mkdirSync(output,{recursive:true})
const origin='http://127.0.0.1:10026'
function attempt({name='结果.csv',url='blob:'+origin+'/123',trusted=true}={}){
  const result={}
  handleDownload({data,downloads,origin,trusted,event:{preventDefault(){result.blocked=true}},
    failed(){result.failed=true},
    item:{
      getFilename:()=>name,getURL:()=>url,
      setSaveDialogOptions:o=>result.prompt=o.defaultPath,
      setSavePath:p=>result.target=p,
      once:(event,callback)=>{assert.equal(event,'done');callback(null,'completed')}
    }})
  return result
}
assert.equal(attempt().prompt,path.join(downloads,'结果.csv'))
const mode=writeMode=>fs.writeFileSync(prefs,JSON.stringify({writeMode}))
mode('project')
const first=attempt().target
assert.equal(path.dirname(first),output)
assert.notEqual(first,attempt().target)
assert.equal(path.extname(first),'.csv')
const denied={blocked:true,failed:true}
for(const test of [{name:'../outside.csv'},{name:'outside.exe'},{url:'blob:'+origin+'1/test'},{trusted:false}])
  assert.deepEqual(attempt(test),denied)
fs.renameSync(output,output+'-old')
assert.deepEqual(attempt(),denied)
fs.symlinkSync(downloads,output,'junction')
assert.deepEqual(attempt(),denied)
mode('full')
assert.equal(path.dirname(attempt().target),downloads)
assert.deepEqual(attempt({name:'D:\\other.csv'}),denied)
mode('invalid')
assert.deepEqual(attempt(),denied)
fs.writeFileSync(prefs,'{')
assert.deepEqual(attempt(),denied)
const audit=fs.readFileSync(path.join(data,'write-events.jsonl'),'utf8').trim().split('\n').map(JSON.parse)
assert.equal(audit.filter(r=>r.state==='denied').length,9)
assert.equal(audit.filter(r=>r.state==='completed').length,4)
assert(audit.filter(r=>r.state==='denied').every(r=>r.reason))
assert(audit.some(r=>r.reason==='root'))
assert(!JSON.stringify(audit).includes('结果'))
assert.deepEqual(fs.readdirSync(downloads),[])

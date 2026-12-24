// Check the running server directly. No browser-side fallbacks or writes.
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {resolve} from 'node:path'
import {HENAU, HUEL, withPreview} from '../../packages/huel.ts'

const root=resolve(import.meta.dirname,'../..')
const host='http://127.0.0.1:3000'
const data=async name=>JSON.parse(await readFile(resolve(root,'data/registry',name+'.json'),'utf8'))
async function get(path) {
  const res=await fetch(host+path,{headers:{'X-Demo-User':'emp_east'},redirect:'error',signal:AbortSignal.timeout(15000)})
  assert.equal(res.status,200,path)
  return res
}
const api=async path=>(await get('/api/'+path)).json()

// Compare the HTML that a fresh tab receives and every JS/CSS file linked from it.
const checked=new Set()
async function checkFile(path,local) {
  const body=Buffer.from(await (await get(path)).arrayBuffer())
  assert.ok(body.equals(await readFile(resolve(root,'packages',local))),path+' 与本次构建不同，请重新构建并核对端口')
  checked.add(path)
  return body
}
for(const [route,name,base] of [['/','index.html','/'],['/registry.html','registry.html','/'],['/m/','index.html','/m/']]){
  const target=(base==='/'?'desktop':'mobile')+'-shell/dist/'
  const html=await checkFile(route,target+name)
  const links=[...html.toString().matchAll(/(?:src|href)="(\/(?:m\/)?assets\/[\w.-]+\.(?:js|css))"/g)].map(m=>m[1])
  assert.ok(links.some(p=>p.endsWith('.js'))&&links.some(p=>p.endsWith('.css')),route)
  for(const file of links) {
    assert.ok(file.startsWith(base+'assets/'),file)
    if(!checked.has(file))await checkFile(file,target+file.slice(base.length))
  }
}
console.log('前端构建一致',checked.size,'个入口与静态资源')
const registry=await api('registry/index')
const {schools}=await data('schools')
assert.equal(registry.schools.length,schools.length)
const index=new Map(registry.schools.map(s=>[s.code,s]))
for(const s of schools){
  const live=index.get(s.code)
  assert.equal(live?.name,s.name)
  assert.deepEqual(live.notes,s.notes,s.name+' 公开资料与磁盘不一致，请重启服务')
}
console.log('公开资料一致',schools.length,'所学校')
for(const [id,key,code] of [[HENAU,'henau','4141010466'],[HUEL,'huel','4141010484']]){
  const refs=await data(key+'-public'), scenario=await data(key+'-scenario')
  assert.equal(scenario.kind,'simulation')
  assert.equal(scenario.campus,id)
  if (refs.notes) assert.deepEqual(index.get(code).notes,refs.notes)
  const base='v1/campuses/'+id
  let records=0
  for(const [month,example] of Object.entries(scenario.months)){
    for(const medium of ['wifi','wired','cellular_5g']){
      const query='?month='+month+'&medium='+medium
      const [ledger,{items}]=await Promise.all([api(base+query),api(base+'/buildings'+query)])
      assert.equal(ledger.campusId,id)
      assert.equal(ledger.month,month)
      assert.deepEqual(Object.fromEntries(items.filter(b=>b.reference).map(b=>[b.buildingId,b.reference])),
        refs.buildings,id+' 楼栋资料与磁盘不一致，请重启服务')
      assert.deepEqual(items.map(x=>x.buildingId).sort(),Object.keys(example.network[medium]).sort())
      assert.deepEqual(withPreview(ledger,items,month,medium,false),{campus:ledger,rows:items})
      const {campus,rows}=withPreview(ledger,items,month,medium,true)
      if(campus.simulatedLedger){
        assert.equal(campus.equipment.length,Object.keys(example.equipment).length)
        for(const r of campus.equipment){
          const [planned,installed]=example.equipment[r.key]
          assert.deepEqual([r.planned,r.installed,r.diff],[planned,installed,installed-planned])
        }
        for(const k of ['landline_count','wired_count','broadband_accounts'])assert.equal(campus[k],example[k])
      } else assert.deepEqual(campus.equipment,ledger.equipment)
      for(const [i,b] of rows.entries()){
        const actual=items[i]
        const eligible=actual.coverage==='unknown'&&!actual.sourceComplete&&!actual.acceptanceDate&&!actual.acceptanceId
        assert.equal(b.coverage,eligible?example.network[medium][b.buildingId]:actual.coverage)
      }
      records+=rows.length
    }
  }
  console.log(index.get(code).name,index.get(code).notes.length,'条公开资料',Object.keys(refs.buildings).length,'个关联对象',records,'条覆盖检查')
}
console.log('PASS 运行中的接口、前端构建及两校演示数据一致')

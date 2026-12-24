// After pnpm build, exercise the same read-only view as both shells without using the live database.
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { createServer } from '../../packages/api/dist/server.js'
import { HENAU, HUEL, withPreview, totals, referenceLinks, referenceText } from '../../packages/huel.ts'
import publicData from '../../data/registry/henau-public.json' with { type:'json' }
import scenario from '../../data/registry/henau-scenario.json' with { type:'json' }

const folder=mkdtempSync(join(tmpdir(),'ucan-henau-'))
process.env.REGISTRY_PATH=folder
const app=createServer(resolve('.'),join(folder,'test-state.json'))
const auth={'X-Demo-User':'emp_east'}
async function read(url){
  const res=await app.inject({url,headers:auth})
  assert.equal(res.statusCode,200,url)
  return res.json()
}
try {
  const before=await read('/api/registry/index')
  const school=before.schools.find(s=>s.code==='4141010466')
  assert.equal(school.notes.length,18)
  assert.deepEqual(school.notes,publicData.notes)
  assert.equal(publicData.groups.reduce((n,g)=>n+g.rooms,0),2901)
  const parts=publicData.groups.flatMap(g=>g.wings)
  assert.equal(parts.length,25)
  assert.equal(new Set(parts).size,25)
  assert.equal(scenario.kind,'simulation')
  assert.equal(scenario.campus,HENAU)
  assert.equal(publicData.campus,HENAU)
  const months=['2026-10','2026-11','2026-12']
  assert.deepEqual(Object.keys(scenario.months),months)
  let count=0
  for (const month of months) {
    const signatures=new Set()
    for (const medium of ['wifi','wired','cellular_5g']) {
      const path='/api/v1/campuses/'+HENAU
      const query='?month='+month+'&medium='+medium
      const ledger=await read(path+query)
      const {items,summary}=await read(path+'/buildings'+query)
      const snapshot=structuredClone([ledger,items])
      assert.equal(summary.total,0)
      assert.ok(items.every(b=>b.coverage==='unknown'&&!b.acceptanceId&&!b.acceptanceDate&&!b.sourceComplete))
      assert.ok(ledger.equipment.every(e=>e.planned==null&&e.installed==null))
      assert.equal(ledger.canEditFields,false)
      assert.equal(ledger.canPublishAcceptance,false)
      const {campus,rows}=withPreview(ledger,items,month,medium,true)
      const sample=scenario.months[month]
      assert.equal(rows.length,92)
      assert.equal(rows.filter(r=>r.reference).length,37)
      assert.equal(rows.filter(r=>r.simulatedName).length,3)
      assert.equal(rows.filter(r=>r.simulatedLevels).length,2)
      assert.equal(rows.filter(r=>r.reference?.levels===5 && r.modelLevels===4).length,3)
      assert.equal(rows.filter(r=>r.category==='dorm'&&parts.includes(r.buildingId)).length,25)
      assert.deepEqual(Object.keys(sample.network[medium]).sort(),items.map(b=>b.buildingId).sort())
      for(const b of rows){
        assert.ok(b.levels && !b.name.includes('待核') && b.simulatedCoverage)
        assert.ok(!b.acceptanceId&&!b.acceptanceDate&&!b.sourceComplete)
        assert.equal(b.coverage,sample.network[medium][b.buildingId])
        assert.ok(['full','partial','uncovered'].includes(b.coverage))
        if(b.reference){
          assert.ok(referenceText(b))
          const links=referenceLinks(b)
          assert.ok(links.length && links.every(l=>l.label&&new URL(l.url).hostname.endsWith('.henau.edu.cn')))
        }
      }
      const {full,partial,uncovered,unknown}=totals(rows)
      assert.equal(unknown,0)
      assert.equal(full+partial+uncovered,92)
      signatures.add(rows.map(r=>r.coverage).join(','))
      assert.ok(campus.simulatedView&&campus.simulatedLedger)
      assert.equal(campus.equipment.length,8)
      assert.ok(campus.equipment.every(e=>e.installed>0&&e.planned>0&&e.diff===e.installed-e.planned))
      for(const item of campus.equipment)assert.deepEqual([item.planned,item.installed],sample.equipment[item.key])
      for(const key of ['landline_count','wired_count','broadband_accounts'])assert.equal(campus[key],sample[key])
      assert.deepEqual(withPreview(ledger,items,month,medium,false),{campus:ledger,rows:items})
      const other={...ledger,campusId:HUEL}
      assert.deepEqual(withPreview(other,items,month,medium,true),{campus:other,rows:items})
      assert.deepEqual(withPreview(ledger,items,'2026-09',medium,true),{campus:ledger,rows:items})
      const real={...items.find(b=>b.name.includes('待核')),name:'核定楼名',coverage:'partial',sourceComplete:true}
      const accepted={...items[0],acceptanceId:'demo-acceptance'}
      const partialLedger={...ledger,wired_count:0}
      const result=withPreview(partialLedger,[real,accepted],month,medium,true)
      assert.deepEqual(result.rows,[real,accepted])
      assert.equal(result.campus.simulatedLedger,false)
      assert.equal(result.campus.wired_count,0)
      assert.ok(result.campus.equipment.every(r=>r.installed==null))
      assert.deepEqual(Object.fromEntries(items.filter(b=>b.reference).map(b=>[b.buildingId,b.reference])),publicData.buildings)
      assert.deepEqual(snapshot,[ledger,items])
      count+=rows.length
      console.log(month,medium,full,partial,uncovered,'AP',sample.equipment.ap.join('/'))
    }
    assert.equal(signatures.size,3)
  }
  const after=await read('/api/registry/index')
  for(const key of ['rev','ledger','acceptance','batches','labels'])assert.deepEqual(after[key],before[key])
  console.log('PASS', count, 'simulated states, 24 equipment rows, 9 counts, 37 annotated objects. No formal writes.')
}finally{
  await app.close()
  assert.equal(dirname(resolve(folder)),resolve(tmpdir()))
  assert.ok(basename(folder).startsWith('ucan-henau-'))
  rmSync(folder,{recursive:true,force:true,maxRetries:3})
}

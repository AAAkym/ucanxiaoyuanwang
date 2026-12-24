// Read-only smoke test against the local snapshot. Requires Node with TS stripping.
import assert from 'node:assert/strict'
import {HUEL, totals, withPreview, referenceText} from '../../packages/huel.ts'

async function read(path) {
  const r=await fetch('http://127.0.0.1:3000/api/'+path,{headers:{'X-Demo-User':'emp_east'}})
  assert.equal(r.status,200,path)
  return r.json()
}
const before=await read('registry/index')
const school=before.schools.find(s=>s.code==='4141010484')
assert.ok(school.notes.length>=9 && school.notes.every(s=>s.url.startsWith('https://')))
let count=0
for(const m of ['2026-10','2026-11','2026-12']) {
  const signatures=new Set()
  for(const medium of ['wifi','wired','cellular_5g']){
    const base='v1/campuses/'+HUEL
    const query='?month='+m+'&medium='+medium
    const ledger=await read(base+query)
    const {items}=await read(base+'/buildings'+query)
    const pristine=structuredClone([ledger,items])
    const {campus,rows}=withPreview(ledger,items,m,medium,true)
    assert.equal(rows.length,68)
    assert.equal(rows.filter(r=>r.reference).length,31)
    assert.equal(rows.filter(r=>r.reference?.label).length,21)
    assert.equal(rows.filter(r=>r.modelLevels===6 && r.levels===11 && r.name.startsWith('怡苑')).length,4)
    assert.equal(rows.filter(r=>r.simulatedName).length,3)
    assert.equal(rows.filter(r=>r.simulatedLevels).length,16)
    assert.ok(rows.every(r=>r.levels && !r.name.includes('待核')))
    assert.ok(rows.filter(r=>r.reference||r.simulatedName||r.simulatedLevels).every(r=>referenceText(r)))
    assert.equal(totals(rows).unknown,0)
    assert.equal(rows.filter(r=>r.simulatedCoverage).length,68)
    assert.ok(rows.every(r=>!r.sourceComplete && !r.acceptanceDate && !r.acceptanceId))
    count+=rows.length
    signatures.add(rows.map(r=>r.coverage).join(','))
    assert.equal(campus.equipment.length,8)
    assert.ok(campus.equipment.every(r=>r.installed>0 && r.planned>0 && r.diff===r.installed-r.planned))
    assert.ok(campus.broadband_accounts && campus.wired_count && campus.landline_count)
    assert.deepEqual([ledger,items],pristine)
    assert.deepEqual(withPreview(ledger,items,m,medium,false),{campus:ledger, rows:items})
    const other={...ledger,campusId:'campus-henau-longzihu'}
    assert.deepEqual(withPreview(other,items,m,medium,true),{campus:other,rows:items})
    const existing={...items.find(i=>i.name.includes('待核')),name:'核定楼名',levels:5,coverage:'partial',sourceComplete:true}
    const partial={...ledger,landline_count:0}
    const result=withPreview(partial,[existing],m,medium,true)
    assert.deepEqual(result.rows[0],existing)
    assert.equal(result.campus.landline_count,0)
    assert.equal(result.campus.simulatedLedger,false)
    const {full,partial:p,uncovered}=totals(rows)
    console.log(m,medium,full,p,uncovered)
  }
  assert.equal(signatures.size,3)
}
const after=await read('registry/index')
assert.equal(after.rev,before.rev)
assert.deepEqual(after.acceptance,before.acceptance)
assert.deepEqual(after.ledger,before.ledger)
console.log('PASS',count,'simulated states, raw source unchanged, other campuses excluded')

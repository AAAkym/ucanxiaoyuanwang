import assert from 'node:assert/strict'
import {resolve,join,dirname,basename} from 'node:path'
import {mkdirSync,mkdtempSync,readFileSync,writeFileSync,rmSync} from 'node:fs'
import {createHash,randomBytes} from 'node:crypto'
import {createRequire} from 'node:module'
import {createServer} from '../../packages/api/dist/server.js'

const root=resolve('.')
if(!process.argv[2])throw Error('请指定测试用台账路径，整个测试使用独立库')
const bytes=readFileSync(process.argv[2])
const ExcelJS=createRequire(resolve('packages/api/package.json'))('exceljs')
const parent=resolve('private')
mkdirSync(parent,{recursive:true})
const dir=mkdtempSync(join(parent,'registry-check-'))
process.env.REGISTRY_PATH=dir
const open=async()=>{
 const api=createServer(root,join(dir,'demo.json'))
 await api.ready()
 return api
}
let app=await open()
const auth={authorization:'Bearer '+readFileSync(join(dir,'资料管理员.key'),'utf8').trim()}
const demo={'x-demo-user':'admin_zz'}
const url='/api/registry/index'
let rev=0
const request=async(path,headers={},payload,status=200,method=payload?'POST':'GET',remoteAddress='127.0.0.1')=>{
 const r=await app.inject({method,url:path,headers:{host:'127.0.0.1:3000',...headers},remoteAddress,payload})
 assert.equal(r.statusCode,status,path+' '+(payload?.op||'')+' '+r.statusCode+' '+(r.statusCode>=400?r.json().error:''))
 return r.headers['content-type']?.includes('json')?r.json():r.statusCode
}
const act=async(op,v={},status=200,user=auth)=>{
 const obj=await request('/api/registry/action',user,{rev,op,reason:'独立测试库',...v},status)
 if(status===200&&obj.rev)rev=obj.rev
 return obj
}
const source={content:bytes.toString('base64'),name:'test.xlsx'}
const modified=async fn=>{
 const book=new ExcelJS.Workbook()
 await book.xlsx.load(bytes)
 fn(book.getWorksheet('高校台账'))
 return {...source,content:Buffer.from(await book.xlsx.writeBuffer()).toString('base64')}
}
try{
 const init=await request(url)
 assert.equal(init.rev,0)
 assert.equal(init.schools.length,80)
 assert.equal(new Set(init.schools.map(s=>s.code)).size,80)
 assert.ok(init.schools.every(s=>s.source.url&&s.places.length))
 assert.ok(init.geo.every(g=>g.boundary&&g.point.length===2))
 await request('/registry.html')
 await request('/m/')
 await request('/')
 await request('/private/registry/资料管理员.key',{},undefined,404)
 await act('import',source,401,{})
 const preview=await act('preview',source)
 const {hash,lines}=preview
 assert.deepEqual([lines.length,preview.columns.length,lines.filter(x=>x.place).length],[4,51,1])
 assert.deepEqual(lines.flatMap(l=>l.issues),[])
 const diff=lines.flatMap(l=>l.devices.map(x=>x.diff))
 assert.deepEqual([diff.length,diff.filter(n=>n<0).length,diff.filter(n=>n>0).length,diff.filter(n=>n===0).length],[32,8,2,22])
 await act('import',{...source,hash})
 assert.equal((await act('import',{...source,hash,name:'209912.xlsx'})).duplicate,true)
 assert.equal(rev,1)
 await app.close()
 app=await open()
 const ref=await request(url)
 assert.equal(ref.batches.length,1)
 assert.equal(ref.batches[0].lines.length,4)
 assert.equal(Object.keys(ref.ledger).length,0)
 assert.ok(ref.batches[0].lines.every(l=>l.values.slice(4,13).every(v=>v==null)&&l.values.slice(44).every(v=>v==null)))
 assert.equal((await request(url,demo)).batches.length,0)
 assert.equal((await request(url,{},undefined,200,'GET','192.0.2.5')).batches.length,0)
 await request(url,{...auth,...demo},undefined,401)
 await request(url,{origin:'https://example.org'},undefined,403)
 await request('/api/v1/campuses/campus-henau-longzihu/fields',demo,{},403,'PATCH')
 const model=await request('/api/v1/campuses/campus-henau-longzihu/buildings',demo)
 assert.ok(model.items.length>0&&model.items.every(b=>b.coverage==='unknown'))
 assert.equal(model.summary.total,0)
 assert.ok((await request('/api/v1/campuses?q='+encodeURIComponent('郑州工程技术学院'),demo)).items.some(x=>x.siteId==='archive'))
 console.log('PASS directory, source, permission, restart, idempotence, reference scope, devices')
 await act('preview',await modified(w=>{w.getCell('Z2').value=null}),422)
 await act('preview',await modified(w=>{w.getCell('Z3').value='其它'}),422)
 await act('preview',await modified(w=>{w.getCell('AZ3').value='AP维护数量（个）'}),422)
 await act('preview',await modified(w=>{w.getCell('Z5').value={formula:'2+1',result:3}}),422)
 const blank=await act('preview',await modified(w=>{w.getCell('Z5').value=null}))
 assert.equal(blank.lines.find(x=>x.row===5).devices[0].diff,null)
 const one=lines.find(x=>x.place),two=lines.find(x=>x.code!==one.code)
 const school=ref.schools.find(x=>x.code===two.code)
 const m={hash,rows:[one.row],month:'2026-11'}
 await act('month',{...m,confirmed:false},422)
 assert.equal((await act('monthPreview',{...m,rows:[two.row]})).blocked.length,1)
 await act('alias',{hash,row:two.row,place:one.place},422)
 await act('alias',{hash,row:two.row,place:school.places[0].id})
 assert.equal((await request(url,auth)).batches[0].lines.filter(l=>l.place).length,2)
 await act('restore',{target:rev-1})
 assert.equal((await request(url,auth)).batches[0].lines.filter(l=>l.place).length,1)
 const p=await act('monthPreview',m)
 assert.ok(Object.keys(p.apply).length>0)
 await act('month',{...m,confirmed:true})
 const other=await modified(w=>{w.getCell('Z5').value=456789})
 const preview2=await act('preview',other)
 await act('import',{...other,hash:preview2.hash})
 const second={...m,hash:preview2.hash}
 const p2=await act('monthPreview',second)
 const key=one.place+'/2026-11/25'
 assert.equal(p2.conflicts[key].length,2)
 await act('month',{...second,confirmed:true})
 await act('resolve',{key,choice:1,rev:rev-1},409)
 await act('resolve',{key,choice:1})
 assert.equal((await request(url,auth)).ledger[key].value,456789)
 await act('restore',{target:rev-1})
 assert.notEqual((await request(url,auth)).ledger[key].value,456789)
 console.log('PASS schema, zero vs empty, alias isolation, monthly conflict detection, version guard and undo')
 const token=randomBytes(32).toString('base64url')
 const who={authorization:'Bearer '+token}
 const path=join(dir,'credentials.json')
 const data=JSON.parse(readFileSync(path))
 data[createHash('sha256').update(token).digest('hex')]={name:'测试员工',codes:[one.code],admin:false}
 writeFileSync(path,JSON.stringify(data))
 assert.ok((await request(url,who)).batches.flatMap(b=>b.lines).every(l=>l.code===one.code))
 await act('preview',source,403,who)
 await act('propose',{code:two.code,subject:'跨校',note:'无权限'},403,who)
 await act('propose',{code:one.code,subject:'Wi-Fi',note:'仅测试'},200,who)
 await act('reply',{id:0,status:'待补证'},403,who)
 await act('reply',{id:0,status:'待补证'})
 const item={place:one.place,medium:'wired',scope:['a','b'],month:m.month,date:'2026-11-12',number:'TEST',basis:'仅用于独立回归',results:[{id:'a',state:'full'}]}
 await act('formalPreview',{item:{...item,scope:[]}},422)
 await act('formalPreview',{item:{...item,scope:['a','a']}},422)
 await act('formalPreview',{item:{...item,results:[{id:'c',state:'full'}]}},422)
 await act('formalPreview',{item})
 await act('formal',{item,confirmed:true})
 const snapshot=await request(url,who)
 assert.equal(snapshot.tasks[0].status,'待补证')
 await act('supplement',{id:0,note:'补充材料测试'},200,who)
 assert.equal((await request(url,who)).tasks[0].status,'待审核')
 data[createHash('sha256').update(token).digest('hex')]={name:'测试员工',codes:[],places:[one.place],admin:false}
 writeFileSync(path,JSON.stringify(data))
 const scoped=await request(url,who)
 assert.equal(scoped.batches[0].lines.length,1)
 assert.ok(scoped.batches.flatMap(b=>b.lines).every(l=>l.place===one.place))
 await act('propose',{code:one.code,subject:'未选校区',note:'测试'},403,who)
 await act('propose',{code:one.code,place:one.place,subject:'本校区',note:'测试'},200,who)
 await act('propose',{code:one.code,place:school.places[0].id,subject:'越界',note:'测试'},422,who)
 assert.equal(snapshot.acceptance.length,1)
 assert.equal(snapshot.acceptance[0].results.length,1)
 assert.equal((await request(url)).acceptance.length,0)
 const pending=ref.schools.find(x=>x.models.some(m=>m.pending.length))
 const id=pending.models.flatMap(m=>m.pending)[0].id
 await act('label',{code:pending.code,id,name:'测试核名'})
 assert.equal((await request(url)).labels[id],'测试核名')
 const campus=pending.models.find(m=>m.pending.some(v=>v.id===id)).campus
 const projected=await request('/api/v1/campuses/'+campus+'/buildings',demo)
 assert.equal(projected.items.find(b=>b.buildingId===id).name,'测试核名')
 await act('restore',{target:rev-1})
 assert.notEqual((await request('/api/v1/campuses/'+campus+'/buildings',demo)).items.find(b=>b.buildingId===id).name,'测试核名')
 assert.equal(ref.schools.filter(s=>s.profile.facts?.length).length,76)
 console.log('PASS staff permissions, feedback, acceptance scope, labels, no private records in public API')
}finally{
 await app.close()
 if(dirname(dir)===parent&&/^registry-check-[a-zA-Z0-9]+$/.test(basename(dir)))rmSync(dir,{recursive:true,force:true})
}

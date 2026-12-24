import {readFileSync,existsSync,mkdirSync,writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {DatabaseSync} from 'node:sqlite'
import {randomBytes,createHash} from 'node:crypto'
import type { FastifyInstance,FastifyRequest } from 'fastify'
import {ApiError} from './api.js'
import type {Catalog} from './catalog.js'
import {parseSheet,headers,equipment,numberAt,type Batch,type Line,type Cell} from './workbook.js'

type Place={id:string;name:string;address:string}
type School={name:string;code:string;places:Place[];models:{campus:string;site:string;name:string;pending:{id:string;name:string}[]}[]}
type User={name:string;codes:string[];places?:string[];admin:boolean}
type Entry={value:Cell;hash:string;row:number;column:string;reason:string}
type Task={code:string;place?:string;subject:string;note:string;status:string;actor:string;reply?:string}
type Formal={place:string;month:string;medium:string;basis:string;date:string;number:string;scope:string[];results:{id:string;state:string}[]}
type State={batches:Batch[]; aliases:Record<string,string>;tasks:Task[]; ledger:Record<string,Entry>;
 conflicts:Record<string,Entry[]>; acceptance:Record<string,Formal>;labels:Record<string,string>}
const empty=():State=>({batches:[],aliases:{},tasks:[],ledger:{},conflicts:{},acceptance:{},labels:{}})
const hash=(s:string)=>createHash('sha256').update(s).digest('hex')
const norm=(v:Cell)=>String(v??'').normalize('NFKC').replace(/\s/g,'')
const fail=(msg:string,status=422):never=>{throw new ApiError(status,msg)}
const required=(v:unknown,n=260)=>typeof v==='string'&&v.trim()&&v.length<=n?v.trim():fail('请填写有效内容，最长 '+n+' 字')
const monthOf=(value:any)=>/^20\d\d-(0[1-9]|1[0-2])$/.test(required(value,7))?String(value):fail('请输入有效统计月')
const allowed=(u:User,code?:string,place?:string)=>u.admin||!!code&&(u.codes.includes(code)||!!place&&place.startsWith(code+'-')&&!!u.places?.includes(place))
const admin=(u:User)=>{if(!u.admin)fail('需要资料管理员权限',403)}
const aliasKey=(l:Line)=>l.code+'/'+norm(l.values[2])
const exposed=(idx:number)=>[0,1,2,3,13,14,15,16,17,18,19,20,21].includes(idx)||(idx>=25&&idx<=43)
const equipmentOrCount=(i:number)=>(i>=13&&i<=21)||(i>=25&&i<=43)

export function registry(root:string,folder=join(root,'private','registry'),catalog?:Catalog){
 const json=(f:string)=>JSON.parse(readFileSync(join(root,'data','registry',f+'.json'),'utf8'))
 const source=json('schools'),schools=source.schools as School[]
 const geos=json('geo') as {id:string;code:string;label:string;area:unknown;point:[number,number];buildings:unknown[]}[]
 const geoSummary=geos.map(({id,code,label,point,buildings,area})=>({id,code,label,point,count:buildings.length,boundary:!!area}))
 mkdirSync(folder,{recursive:true})
 const credentials=join(folder,'credentials.json')
 if(!existsSync(credentials)){
    const token=randomBytes(32).toString('base64url')
    writeFileSync(join(folder,'资料管理员.key'),token,{mode:0o600,flag:'wx'})
    writeFileSync(credentials,JSON.stringify({[hash(token)]:{name:'本机资料管理员',admin:true,codes:[]}}),{mode:0o600,flag:'wx'})
 }
 const users=()=>JSON.parse(readFileSync(credentials,'utf8')) as Record<string,User>
 const db=new DatabaseSync(join(folder,'registry.sqlite'))
 db.exec('PRAGMA busy_timeout=4000; PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS history (rev INTEGER PRIMARY KEY, actor TEXT, reason TEXT, ts TEXT, data TEXT)')
 const last=()=>db.prepare('SELECT rev,data FROM history ORDER BY rev DESC LIMIT 1').get() as {rev:number;data:string}|undefined
 function now(){const r=last();return {state:r?JSON.parse(r.data) as State:empty(),rev:r?.rev??0}}
 const byCode=(code:string)=>schools.find(s=>s.code===code)??fail('学校标识码无效')
 function identify(line:Line,state:State){
    const s=schools.find(s=>norm(s.name)===norm(line.values[1]))
    line.code=s?.code
    if(!s){line.place=undefined;return}
    const label=norm(line.values[2]),short=label.startsWith(norm(s.name))?label.slice(norm(s.name).length):label
    const exact=s.places.filter(p=>/校区$|^校本部$/.test(p.name)&&norm(p.name)===short)
    const saved=state.aliases[aliasKey(line)]
    line.place=s.places.find(p=>p.id===saved)?.id??(exact.length===1?exact[0].id:undefined)
 }
 const buildings=[...(catalog?.campuses.values()??[])].filter(c=>!c.isIsolatedDemo).flatMap(c=>c.buildings.map(b=>({b,base:b.name})))
 const projectNames=(s:State)=>{for(const {b,base} of buildings)b.name=s.labels[b.building_id]||base}
 projectNames(now().state)
 function update(rev:number,u:User,reason:string,change:(s:State)=>void){
    db.exec('BEGIN IMMEDIATE')
    try{
      const current=now()
      if(current.rev!==rev)fail('资料已更新，请刷新后重试',409)
      change(current.state)
      db.prepare('INSERT INTO history(actor,reason,ts,data) VALUES (?,?,?,?)').run(u.name,reason,new Date().toISOString(),JSON.stringify(current.state))
      db.exec('COMMIT')
      projectNames(current.state)
      return {rev:rev+1}
    }catch(e){db.exec('ROLLBACK');throw e}
 }
 function audit(){return db.prepare('SELECT rev,actor,reason,ts FROM history ORDER BY rev DESC LIMIT 100').all()}
 function check(b:Batch,u:User,state:State){
    for(const l of b.lines){
       identify(l,state)
       if(!allowed(u,l.code,l.place))fail('批次超出责任范围，请由管理员处理',403)
    }
 }
 function ingest(b:Batch,u:User,rev:number){
   const {state}=now()
   check(b,u,state)
   const dup=state.batches.find(old=>old.hash===b.hash || JSON.stringify(old.lines.map(l=>l.values))===JSON.stringify(b.lines.map(l=>l.values)))
   if(dup)return {duplicate:true,rev:now().rev,hash:dup.hash}
   return update(rev,u,'导入参考批次 · '+b.name,s=>{s.batches.push(b)})
 }
 function view(s:State,u:User|undefined,local:boolean){
    const batches=local||u?s.batches.map(b=>({...b,lines:b.lines.filter(l=>{identify(l,s);return u?allowed(u,l.code,l.place):!!l.code}).map(l=>{
      return {...l,values:l.values.map((v,i)=>u?.admin||exposed(i)?v:null),devices:equipment(l)}
    })})).filter(b=>b.lines.length):[]
    const permitted=(o:Record<string,unknown>)=>Object.fromEntries(Object.entries(o).filter(([key])=>u&&allowed(u,key.slice(0,10),key.split('/')[0])&&(u.admin||exposed(Number(key.split('/').at(-1))))))
    return {batches,tasks:u?s.tasks.map((t,id)=>({...t,id})).filter(t=>allowed(u,t.code,t.place)):[],labels:s.labels,ledger:permitted(s.ledger),conflicts:permitted(s.conflicts),
       acceptance:u?Object.values(s.acceptance).filter(a=>allowed(u,a.place.slice(0,10),a.place)):[]}
 }
 function plan(s:State,b:Batch,month:string,reason:string,rows:number[]){
    const changes:Record<string,Entry[]>={}
    const blocked:number[]=[]
    for(const l of b.lines){
       if(!rows.includes(l.row))continue
       identify(l,s)
       if(!l.place||l.issues.length){blocked.push(l.row);continue}
       for(let i=3;i<headers.length;i++){
         const value=equipmentOrCount(i)?numberAt(l,i):l.values[i]
         if(value==null)continue
         const key=[l.place,month,i].join('/')
         const v={value,hash:b.hash,row:l.row,column:b.columns[i],reason}
         const values=changes[key]??=[]
         if(!values.some(e=>e.value===value))values.push(v)
       }
    }
    const apply:Record<string,Entry>={},conflicts:Record<string,Entry[]>={}
    let same=0
    for(const [key,values] of Object.entries(changes)){
       const old=s.ledger[key]
       const merged=[...(old?[old]:[]),...(s.conflicts[key]||[]),...values].filter((v,i,a)=>a.findIndex(w=>w.value===v.value)===i)
       if(merged.length>1)conflicts[key]=merged
       else if(old)same++
       else apply[key]=values[0]
    }
    return {apply,conflicts,same,blocked}
 }
 function formal(input:Formal){
    if(!input||typeof input!=='object')fail('验收文件格式无效')
    const place=required(input.place,100),school=byCode(place.slice(0,10))
    if(!school.places.some(p=>p.id===place&&!/合署|联系地址|注册|平台地址/.test(p.name))||!place.includes('-'))fail('请使用已登记的校区编号')
    const month=monthOf(input.month),medium=required(input.medium)
    if(!['wifi','wired','cellular_5g'].includes(medium))fail('网络类型无效')
    const date=required(input.date,10)
    if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||Number.isNaN(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date)fail('验收日期无效')
    if(!Array.isArray(input.scope)||!input.scope.length||!Array.isArray(input.results)||!input.results.length)fail('缺少应服务对象或实际验收记录')
    const scope=input.scope.map(v=>required(v,120))
    if(new Set(scope).size!==scope.length)fail('服务对象重复')
    const results=input.results.map(x=>{
      const id=required(x?.id,120),state=required(x?.state)
      if(!scope.includes(id)||!['full','partial','uncovered','unknown'].includes(state))fail('验收对象或结果无效')
      return {id,state}
    })
    if(new Set(results.map(x=>x.id)).size!==results.length)fail('同一楼栋验收结果重复')
    return {place,month,medium,scope,results,number:required(input.number),date,basis:required(input.basis)}
 }
 function previous(n:number):State{
   if(!n)return empty()
   const row=db.prepare('SELECT data FROM history WHERE rev=?').get(n)
   return row?JSON.parse(String(row.data)):fail('未找到历史版本')
 }
 return {now,previous,update,users,audit,view,plan,formal,identify,ingest,check,geos,source,geoSummary,byCode,close:()=>db.close()}
}
export function registerRegistry(app:FastifyInstance,root:string,folder?:string,catalog?:Catalog){
 const r=registry(root,folder,catalog)
 app.addHook('onClose',async()=>r.close())
 const local=(req:FastifyRequest)=>['127.0.0.1','::1','::ffff:127.0.0.1'].includes(req.ip)&&/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(req.headers.host||'')
 const session=(req:FastifyRequest)=>{
   const token=req.headers.authorization?.match(/^Bearer ([a-zA-Z0-9_-]{43})$/)?.[1]
   if(!token||!local(req)||req.headers['x-demo-user'])return undefined
   return r.users()[hash(token)]
 }
 app.addHook('onRequest',async(req,reply)=>{
   reply.header('Cache-Control','no-store')
   if(req.headers.origin&&req.headers.origin!=='http://'+req.headers.host&&req.headers.origin!=='https://'+req.headers.host)fail('禁止跨站读取',403)
 })
 app.get('/index',req=>{
   const u=session(req),{state,rev}=r.now()
   if(req.headers.authorization&&!u)fail('资料凭证无效，请重新登录',401)
   return {...r.source,geo:r.geoSummary,rev,headers,actor:u||null,history:u?.admin?r.audit():[],...r.view(state,u,local(req)&&!req.headers['x-demo-user'])}
 })
 app.get<{Params:{id:string}}>('/geo/:id',req=>r.geos.find(g=>g.id===req.params.id)??fail('没有该点位',404))
 app.post('/action',{bodyLimit:7_000_000},async req=>{
   const u=session(req)??fail('请先在本机登录资料账号',401)
   const b=req.body as Record<string,any>
   if(!b||typeof b!=='object')fail('请求无效')
   const {state:s,rev}=r.now()
   if(rev!==b.rev)fail('内容已变化，请刷新后重新预览',409)
   const save=(reason:string,update:(state:State)=>void)=>r.update(rev,u,reason,update)
   if(b.op==='preview'||b.op==='import'){
      const batch=await parseSheet(Buffer.from(required(b.content,6_800_000),'base64'),required(b.name))
      r.check(batch,u,s)
      if(b.op==='preview')return {...batch,duplicate:s.batches.some(x=>x.hash===batch.hash),lines:batch.lines.map(l=>({...l,values:l.values.map((v,i)=>u.admin||exposed(i)?v:null),devices:equipment(l)}))}
      if(b.hash!==batch.hash)fail('文件发生变化，请重新预览',409)
      return r.ingest(batch,u,rev)
   }
   if(b.op==='propose'){
     const code=r.byCode(b.code).code
     const place=b.place?required(b.place,80):undefined
     if(place&&!r.byCode(code).places.some(p=>p.id===place))fail('所选校区不在本校范围')
     if(!allowed(u,code,place))fail('不在责任范围',403)
     const t={code,place,subject:required(b.subject),note:required(b.note,1000),status:'待审核',actor:u.name}
     return save('提交核查 · '+t.subject,v=>{v.tasks.push(t)})
   }
   if(b.op==='supplement'){
     const task=s.tasks[b.id]
     if(!Number.isInteger(b.id)||!task||!allowed(u,task.code,task.place)||task.actor!==u.name)fail('只能追加本人负责的建议',403)
     if(task.status!=='待补证')fail('当前建议无补证要求')
     const note=required(b.note,1000)
     return save('现场补证 · '+task.subject,v=>{v.tasks[b.id]={...task,status:'待审核',note:task.note+'\n补充材料　'+note}})
   }
   admin(u)
   const reason=required(b.reason,500)
   if(b.op==='restore'){
     const prior=savedRevision(b.target)
     function savedRevision(n:number){if(!Number.isInteger(n)||n!==rev-1||rev<1)fail('仅允许撤销最新一次操作',409);return r.previous(n)}
     return save('撤销第 '+rev+' 次变更 · '+reason,v=>Object.assign(v,prior))
   }
   if(b.op==='reply'){
     const task=s.tasks[b.id]
     if(!task||!Number.isInteger(b.id)||!['审核中','待补证','已关闭'].includes(b.status))fail('任务或处理状态无效')
     return save('审核 · '+reason,v=>{v.tasks[b.id]={...task,status:b.status,reply:reason}})
   }
   if(b.op==='label'){
     const school=r.byCode(b.code),name=required(b.name,70)
     if(!school.models.some(m=>m.pending.some(x=>x.id===b.id)))fail('待核模型对象无效')
     return save('楼名确认 · '+name+' · '+reason,v=>{v.labels[b.id]=name})
   }
   if(b.op==='formalPreview'||b.op==='formal'){
      const item=r.formal(b.item),key=[item.place,item.month,item.medium].join('/')
      if(b.op==='formalPreview')return {item,previous:s.acceptance[key]}
      if(b.confirmed!==true)fail('需核验正式原件')
      if(s.acceptance[key]?.number===item.number)fail('验收单号已使用，请复核版本')
      return save('验收发布 · '+item.number+' · '+reason,v=>{v.acceptance[key]=item})
   }
   if(b.op==='resolve'){
     const key=required(b.key),choices=s.conflicts[key]
     if(!Array.isArray(choices)||!Number.isInteger(b.choice)||!choices[b.choice])fail('候选项无效')
     return save('月表裁决 · '+reason,v=>{v.ledger[key]={...choices[b.choice],reason};delete v.conflicts[key]})
   }
   const batch=s.batches.find(x=>x.hash===b.hash)??fail('批次不存在')
   if(b.op==='alias'){
      const line=batch.lines.find(x=>x.row===b.row)??fail('原行不存在')
      r.identify(line,s)
      const school=r.byCode(line.code||'')
      const p=school.places.find(x=>x.id===b.place)??fail('禁止跨校关联')
      if(!line.values[2]||line.place||!p.name.endsWith('校区')&&p.name!=='校本部')fail('缺少原名，已关联或目标不是明确校区')
      return save('别名确认 · '+school.name+' '+String(line.values[2])+' → '+p.name+' · '+reason,v=>{v.aliases[aliasKey(line)]=p.id})
   }
   if(b.op==='monthPreview'||b.op==='month'){
      const month=monthOf(b.month)
      if(!Array.isArray(b.rows)||!b.rows.length)fail('请选择原始行')
      const plan=r.plan(s,batch,month,reason,b.rows)
      if(b.op==='monthPreview')return plan
      if(b.confirmed!==true||!Object.keys(plan.apply).length&&!Object.keys(plan.conflicts).length)fail('没有可发布的新值或未确认统计依据')
      return save('月表 · '+month+' · '+reason,v=>{
        Object.assign(v.ledger,plan.apply)
        Object.assign(v.conflicts,plan.conflicts)
      })
   }
   return fail('未知操作')
 })
}

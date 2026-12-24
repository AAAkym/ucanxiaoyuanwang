// Run against the local dashboard. These assertions do not spend model tokens or write records.
import { createRequire } from 'node:module'
import assert from 'node:assert/strict'
const { build }=createRequire(import.meta.resolve('vite'))('esbuild')
const bundle=await build({entryPoints:['packages/assistant/query.ts'],bundle:true,platform:'node',format:'esm',write:false})
const {interpret,inspect}=await import('data:text/javascript;base64,'+Buffer.from(bundle.outputFiles[0].contents).toString('base64'))
const base='http://127.0.0.1:3000'
const native=globalThis.fetch
globalThis.fetch=(path,options)=>native(new URL(path,base),options)
const ctx={month:'2026-12',account:'emp_east',scope:'henau',page:'map',medium:'original',preview:true}
async function ask(q,c=ctx,prev,ai){
  const plan=interpret(q,c,ai,prev)
  const r=await inspect(q,plan,c,AbortSignal.timeout(8000))
  console.log(q, r.title, r.stats?.map(x=>x[1]).join('/')||'',r.targets?.length??'',r.context)
  return {r,plan}
}
try{
  const {r,plan}=await ask('河财郑东的 Wi-Fi 还有哪几栋宿舍没覆盖？')
  assert.equal(r.targets.length,4)
  assert.equal(r.actions[0].ids.length,4)
  assert.ok(r.note.includes('模拟'))
  const comparison=await ask('和上月比呢？',ctx,plan)
  assert.equal(comparison.plan.scope,'huel')
  assert.equal(comparison.r.title,'月度变化')
  const henau=await ask('河农 Wi-Fi 待核有几栋？')
  assert.equal(henau.r.targets.length,92)
  assert.ok(henau.r.lines[0].includes('无法确认'))
  const december=(await ask('河农龙子湖月度设备和宽带用户数')).r
  assert.equal(december.lines.length,8)
  assert.match(december.lines[0],/1860.*1824.*-36/)
  assert.deepEqual(december.stats.map(x=>x[1]),[282,6580,11040])
  assert.ok(december.note.includes('模拟'))
  assert.match((await ask('河农10月AP实装')).r.lines[0],/1728/)
  assert.match((await ask('河农龙子湖 11 月 AP 规划和实装各有多少？')).r.lines[0],/1860.*1784.*-76/)
  assert.match((await ask('河农校园网升级项目覆盖哪些校区？')).r.lines.join(''),/龙子湖、文化路/)
  assert.equal((await ask('河农龙子湖 12 月 Wi-Fi 正式验收有多少待核？')).r.targets.length,92)
  assert.match((await ask('河农正式设备台账')).r.lines[0],/没有本月/)
  assert.match((await ask('河农 Wi-Fi 环比')).r.lines.join(''),/1784.*1824/)
  assert.match((await ask('起草河农简报')).r.draft,/模拟演示稿/)
  assert.match((await ask('河农校园网升级中标公告')).r.lines.join(''),/河南翼东家/)
  assert.match((await ask('河农图书馆 Wi-Fi 覆盖')).r.lines[0],/HENAU-WiFi/)
  const tour=(await ask('带我演示河农龙子湖')).r.tour
  assert.ok(tour.slice(0,3).every(a=>a.scope==='henau'))
  assert.equal(tour[3].code,'4141010466')
  assert.equal((await ask('河财正式验收待核')).r.targets.length,68)
  assert.equal((await ask('带我演示这个大屏')).r.tour.length,4)
  assert.match((await ask('请起草河财这个月的简报')).r.draft,/模拟/)
  assert.equal((await ask('河财修改覆盖数据')).r.actions[0].kind,'proposal')
  assert.ok((await ask('查河财合同依据')).r.lines.length)
  assert.equal((await ask('查全市有多少所学校')).r.stats[0][1],80)
  assert.equal((await ask('河财设备差额')).r.stats.length,3)
  assert.equal((await ask('河财9月WiFi覆盖')).r.title,'所选月份暂无三维快照')
  assert.equal((await ask('对比两校WiFi')).r.lines.length,2)
  assert.ok((await ask('定位河财图书馆')).r.actions.some(x=>x.building))
  assert.equal((await ask('给这个应用提几个修改方向')).r.title,'大屏优化建议')
  assert.match((await ask('生成本月简报',ctx,plan)).r.draft,/河财郑东.*宿舍/)
  assert.equal((await ask('河财起草覆盖核查建议')).r.actions[0].code,'4141010484')
  const directory=await (await fetch('/api/registry/index')).json()
  const monthly={...ctx,page:'month',scope:'directory',preview:false}
  const report=interpret('起草本月简报',monthly)
  const checkMonth=d=>inspect('起草本月简报',report,monthly,AbortSignal.timeout(4000),d)
  assert.equal((await checkMonth(directory)).draft,undefined)
  // Synthetic in-memory fixture, no credentials or database mutations.
  const fake={...directory,actor:{admin:false},ledger:{'test/2026-12/ap':{},'test/2026-11/ap':{}},acceptance:[
    {month:'2026-12',place:'test',medium:'wifi',scope:['x','y'],results:[{id:'x',state:'partial'}]}]}
  const summary=await checkMonth(fake)
  assert.deepEqual(summary.stats.map(item=>item[1]),[1,1,1])
  assert.match(summary.draft,/部分覆盖 1.*待核 1/)
  assert.ok(!summary.draft.includes('模拟演示稿'))
  const headers={'Content-Type':'application/json','X-Demo-User':ctx.account,'X-UCAN-Assistant':'1'}
  const req={method:'POST',headers,body:JSON.stringify({question:'请列出联系方式'})}
  const api='/api/v1/assistant/plan'
  assert.equal((await (await fetch(api,req)).json()).mode,'local')
  assert.equal((await fetch(api,{...req,headers:{...headers,origin:'https://example.org'}})).status,403)
  assert.equal((await fetch(api,{...req,body:'{}'})).status,400)
  assert.equal((await fetch(api,{...req,headers:{...headers,'X-Demo-User':'invalid'}})).status,401)
  for(const path of ['/','/registry.html','/m/']){
    const html=await(await fetch(path)).text()
    assert.match(html,/id="ask-slot"/)
    assert.doesNotMatch(html,/sk-[A-Za-z0-9]{24,}/)
    for(const [,url] of html.matchAll(/(?:src|href)="([^"]+\.js)"/g)){
      const a=await fetch(url)
      assert.ok(a.ok)
      assert.ok(!/sk-[A-Za-z0-9]{24,}/.test(await a.text()))
    }
  }
  console.log('OK')
}catch(error){console.error(error.message);process.exitCode=1}

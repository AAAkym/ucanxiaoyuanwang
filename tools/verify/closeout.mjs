/** Run after pnpm build. No writes to the operator's state, no remote assets. */
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, writeFileSync, readFileSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir, homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { chromium } from 'playwright-core'
import { createServer } from '../../packages/api/dist/server.js'
import { loadCatalog } from '../../packages/api/dist/catalog.js'

const root = resolve(import.meta.dirname,'../..')
const out = join(root,'public/verification/closeout')
mkdirSync(out,{recursive:true})
const tmp = mkdtempSync(join(tmpdir(),'ucan-closeout-'))
const app = createServer(root,join(tmp,'state.json'))
const url = await app.listen({host:'127.0.0.1',port:0})
const executablePath = [process.env.CHROMIUM_EXEC,chromium.executablePath(),
  join(homedir(),'.cache/ms-playwright/chromium-1259/chrome-linux64/chrome'),'/opt/google/chrome/chrome']
  .find(f=>f && existsSync(f))
const audit = {consoleErrors:[],pageErrors:[],httpErrors:[],externalRequests:[],engineErrors:[],warnings:[]}
const report = {date:new Date().toISOString(),audit,desktop:{},mobile:{},t36:[]}
const save = () => writeFileSync(join(out,process.argv[2]?process.argv[2]+'.json':'results.json'),JSON.stringify(report,null,2)+'\n')
const campuses = {huel:'huel-zhengdong',henau:'henau-longzihu',demo:'demo-isolated'}
const focus = {huel:'huel-bldg-574058103',henau:'henau-bldg-574091420',demo:'d10'}
const manifest = JSON.parse(readFileSync(join(root,'public/assets/models/landmarks/manifest.json')))
function checkBudget(d) {
  assert(d.triangles > 0 && d.triangles <= 650000,`triangles: ${d.triangles}`)
  assert(d.drawCalls > 0 && d.drawCalls <= 55,`draw calls: ${d.drawCalls}`)
}
const wait = ms => new Promise(r=>setTimeout(r,ms))
const snap = (page,name) => page.screenshot({path:join(out,name+'.png'),scale:'css'})
const diag = page => page.evaluate(()=>window.subject.engine.getDiagnostics())
const catalog = loadCatalog(root)
let browser
async function open(mobile=false, debug=false) {
  const viewport = mobile ? {width:390,height:844} : {width:1440,height:900}
  const context = await browser.newContext({viewport,deviceScaleFactor:mobile?3:1,isMobile:mobile,
    hasTouch:mobile,serviceWorkers:'block',reducedMotion:'no-preference'})
  await context.route('**/*',route=>{
    const address = new URL(route.request().url())
    if (address.origin===url || ['data:','blob:'].includes(address.protocol)) return route.continue()
    audit.externalRequests.push(address.origin)
    return route.abort()
  })
  const page = await context.newPage()
  page.on('console',m=>{
    if(m.type()==='error') audit.consoleErrors.push(m.text().slice(0,400))
    if(m.type()==='warning') audit.warnings.push(m.text().slice(0,200))
  })
  page.on('pageerror',e=>audit.pageErrors.push(e.message))
  page.on('response',r=>{if(r.status()>=400) audit.httpErrors.push([r.status(),r.url()])})
  await page.goto(url+(mobile?'/m/':'/')+(debug?'?debug=1':''),{waitUntil:'networkidle'})
  await page.evaluate(async()=>{
    window.subject=window.__UCAN_APP__||window.__UCAN_MOBILE__
    window.failures=[]
    window.subject.engine.on('error',e=>window.failures.push(e.message))
    await window.subject.engine.ready
  })
  if(!mobile) assert.equal(await page.locator('#telemetry').isVisible(),debug)
  const gpu = await page.evaluate(()=>{
    const gl=window.subject.engine.map.getCanvas().getContext('webgl2')
    return gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)
  })
  console.log(mobile?'H5':'Desktop',gpu)
  if(mobile) report.h5Environment={viewport,gpu,dpr:3,touch:true,physicalPhone:false}
  else report.desktopGPU=gpu
  return page
}
async function close(page) {
  audit.engineErrors.push(...await page.evaluate(()=>window.failures))
  await page.context().close()
}
async function settle(p) {
  await p.waitForFunction(()=>{
    const e=window.subject.engine, d=e.getDiagnostics()
    return !e.site?.sandbox?.active && !e.site?.buildings?.isAnimating && d.idle && (d.mode==='city'||d.renderCount>0) &&
      (d.mode==='isolated_sandbox' || (!e.map.isMoving() && e.map.loaded()))
  },null,{timeout:20000})
  await wait(230)
}
async function enter(p,key) {
  await p.evaluate(async ({name,key})=>{
    const a=window.subject
    if (key==='city') await a.enterCity()
    else if (key==='demo') await a.enterDemo('east-demo')
    else await a.enterSite('site-'+name,'campus-'+name)
  },{name:campuses[key],key})
  await settle(p)
  const d=await diag(p)
  assert.equal(d.activeSiteId,key==='city'?null:'site-'+campuses[key])
  assert.equal(d.buildingCount,({city:0,huel:68,henau:92,demo:24})[key])
  const status = await p.evaluate(()=>{
    const e=window.subject.engine,s=e.site
    const pins=['campus-pins','campus-groups','campus-count'].map(id=>e.map.getLayoutProperty(id,'visibility')??'visible')
    const heroes = s?[...s.buildings.all.values()].filter(b=>b.sculpted).map(b=>b.buildingId):[]
    const trees = s?.assets.scene.children.filter(o=>o.isInstancedMesh || (o.isBatchedMesh && !o.material.name))??[]
    return {pins,heroes,treeShadows:trees.some(o=>o.castShadow||o.receiveShadow),
      shadowMap:s?.sun.shadow.map?.width??0,shadowEnabled:s?.renderer.shadowMap.enabled}
  })
  assert(status.pins.every(v=>v===(key==='city'?'visible':'none')))
  assert.deepEqual(status.heroes.sort(),[...(manifest[d.activeSiteId]??[])].sort())
  if(key!=='city') {
    const mobile=d.deviceTier.startsWith('mobile')
    if(key!=='demo') checkBudget(d)
    assert.equal(status.treeShadows,!mobile)
    assert.equal(status.shadowEnabled,d.deviceTier!=='mobile-low')
    assert.equal(status.shadowMap,d.deviceTier==='desktop-high'?4096:d.deviceTier==='desktop-medium'?2048:d.deviceTier==='mobile-medium'?1024:0)
    assert.equal(d.treeCount,(key==='demo'?420:1200)*(mobile?.4:1))
  }
  return {...d,...status}
}
async function select(p,id,angle='front') {
  await p.evaluate(async ({id,angle})=>{
    const a=window.subject
    await a.selectBuilding(id,angle,false)
    if(window.__UCAN_MOBILE__)await a.engine.focusBuilding(id,{angle})
  },{id,angle})
  await settle(p)
}
async function orbit(p,id,duration=3000) {
  await p.evaluate(id=>window.subject.engine.focusBuilding(id,{angle:'auto',orbit:true}),id)
  await wait(1350)
  // Measure completed engine renders, not requestAnimationFrame ticks or the debug text.
  const result = await p.evaluate(async ms=>{
    const e=window.subject.engine, d=e.getDiagnostics(), start=performance.now()
    let maxCalls=0,maxTriangles=0,prev=d.renderCount
    const timestamps=[]
    do{
      await new Promise(requestAnimationFrame)
      const now=e.getDiagnostics()
      if(now.renderCount!==prev){
        timestamps.push(performance.now())
        prev=now.renderCount
        maxCalls=Math.max(maxCalls,now.drawCalls)
        maxTriangles=Math.max(maxTriangles,now.triangles)
      }
    }while(performance.now()-start<ms)
    const elapsedMs=performance.now()-start, end=e.getDiagnostics(), frames=end.renderCount-d.renderCount
    const intervals=timestamps.slice(1).map((t,i)=>t-timestamps[i]).sort((a,b)=>a-b)
    return {elapsedMs:Math.round(elapsedMs),frames,fps:+(1000*frames/elapsedMs).toFixed(2),
      medianFps:+(1000/intervals[Math.floor(intervals.length/2)]).toFixed(2),maxCalls,maxTriangles,
      reportedFps:end.fps,buffer:[e.site.renderer.domElement.width,e.site.renderer.domElement.height]}
  },duration)
  console.log(id,result)
  return result
}
async function mobile() {
  const p=await open(true)
  for(const key of ['huel','henau','demo']){
    const overview=await enter(p,key)
    assert.equal(overview.deviceTier,'mobile-medium')
    const id=focus[key]
    await select(p,id,key==='demo'?'auto':'front')
    if(key!=='demo') await snap(p,'mobile-'+key)
    const run=await orbit(p,id,30000)
    if(key!=='demo') checkBudget({triangles:run.maxTriangles,drawCalls:run.maxCalls})
    report.mobile[key]={overview,run}
    save()
    assert(run.fps>=24)
  }
  await close(p)
}
async function stability() {
  const p=await open()
  const cdp=await p.context().newCDPSession(p)
  await cdp.send('Network.setCacheDisabled',{cacheDisabled:true})
  const take=async key=>{
    const d=await enter(p,key)
    await cdp.send('HeapProfiler.collectGarbage')
    const {usedSize,embedderHeapUsedSize}=await cdp.send('Runtime.getHeapUsage')
    return {geometries:d.geometries,textures:d.textures,heapBytes:usedSize,embedderBytes:embedderHeapUsedSize,
      canvas:await p.locator('.ucan-engine canvas').count()}
  }
  for(let i=0;i<10;i++){
    const row={}
    for(const key of ['henau','huel','demo','city']) row[key]=await take(key)
    for(const [key,item] of Object.entries(row)){
      const baseline=report.t36[0]?.[key]??item
      assert.deepEqual([item.geometries,item.textures,item.canvas],
        [baseline.geometries,baseline.textures,baseline.canvas])
    }
    report.t36.push(row)
    console.log('T36',i+1,JSON.stringify(row))
    save()
  }
  await close(p)
}
// Independent ownership check. Don't hold the objects alive through DevTools handles.
async function retention() {
  const p=await open()
  const cdp=await p.context().newCDPSession(p)
  await p.evaluate(()=>{window.oldScenes=[]})
  report.released=[]
  for(let i=0;i<3;i++) {
    for(const key of ['henau','huel','demo','city']) {
      await enter(p,key)
      if(key!=='city') await p.evaluate(()=>{
        const s=window.subject.engine.site
        window.oldScenes.push([s,s.renderer,s.assets.scene,s.buildings,s.trees].map(o=>new WeakRef(o)))
      })
    }
    await cdp.send('HeapProfiler.collectGarbage')
    await wait(180)
    await cdp.send('HeapProfiler.collectGarbage')
    const check=await p.evaluate(()=>({
      sites:window.oldScenes.length,
      retained:window.oldScenes.map(list=>list.map(ref=>Number(!!ref.deref())))
    }))
    report.released.push(check)
    console.log('Disposed site ownership:',JSON.stringify(check))
    save()
  }
  await close(p)
  assert(report.released.at(-1).retained.flat().every(count=>count===0))
}
async function desktop(){
  const p=await open()
  for(const key of ['huel','henau','demo']){
    const overview=await enter(p,key)
    await snap(p,key+'-overview')
    const row=report.desktop[key]={overview,views:{}}
    await wait(1050)
    row.idleFrames=(await diag(p)).renderCount-overview.renderCount
    assert.equal(row.idleFrames,0)
    console.log(key,overview.triangles,overview.drawCalls,overview.textures)
    if(key==='huel'){
      await p.evaluate(()=>window.subject.engine.map.jumpTo({
        center:[113.8134,34.78065],pitch:68,bearing:0,zoom:18.05
      }))
      await settle(p)
      await snap(p,'axis')
    }
    if(key==='henau'){
      await p.locator('[data-tab=ledger]').click()
      await p.locator('#fields tbody tr').last().waitFor()
      const expected=catalog.campuses.get('campus-henau-longzihu').referenceCounts
      const cells=await p.locator('#fields tbody tr').evaluateAll(rows=>rows.map(r=>[...r.cells].map(c=>c.innerText)))
      const sample=await p.evaluate(()=>window.subject.getState().ledger.equipmentSample)
      assert.equal(catalog.sampleCount,14)
      assert.equal(cells.length,8)
      for(const [i,[label,plan,installed,diff]] of cells.entries()){
        assert.equal(label,sample[i].label)
        assert.equal(+plan,expected[i])
        assert.equal(+installed,expected[i+8])
        assert.equal(+diff.replace('−','-'),expected[i+8]-expected[i])
      }
      const matched=[...catalog.campuses.values()].filter(c=>c.referenceCounts)
      assert(!matched.some(c=>c.isIsolatedDemo))
      report.ledger={rows:catalog.sampleCount,matchedCampuses:matched.length,
        matchedAtLongzihu:matched.filter(c=>c.campusId===overview.activeCampusId).length,
        verifiedEquipmentPairs:cells.length}
      await p.locator('[data-action=collapse]').click()
    }
    for(const id of manifest[overview.activeSiteId]??[]){
      const angle=id.endsWith('central-ne')?'back':id.endsWith('574058101')?'auto':'front'
      await select(p,id,angle)
      const state=await p.evaluate(id=>{
        const a=window.subject, b=a.engine.site.buildings.selected, r=a.getState().rows.find(r=>r.buildingId===id)
        return {name:r.name,role:r.category,levels:r.levels,height:r.heightM,modelHeight:+b.bounds.max.y.toFixed(2),
          title:b.name.innerText,card:document.querySelector('#drawer .scroll').innerText.split('正式验收')[0].slice(0,120)}
      },id)
      assert(Math.abs(state.height-state.modelHeight)<.11)
      assert(state.card.includes(state.name))
      assert.equal(state.title,state.name)
      const d=await diag(p)
      checkBudget(d)
      row.views[id]={...state,drawCalls:d.drawCalls,triangles:d.triangles}
      console.log(id,d.drawCalls,d.triangles,state.name)
      if(/south-w|1079770665/.test(id))await snap(p,key+'-gate')
      if(id.endsWith('central-ne')){
        await p.evaluate(()=>window.subject.engine.map.jumpTo({center:[113.81434,34.78556],bearing:135,pitch:64,zoom:17.55}))
        await settle(p)
        await snap(p,'clock')
      }
    }
    if(key==='huel'){
      await select(p,'huel-bldg-574058101','auto')
      await p.evaluate(()=>window.subject.setLayer('wifi'))
      await settle(p)
      await snap(p,'wifi')
      await p.evaluate(()=>window.subject.setLayer('original'))
    }
    if(key==='demo'){
      assert(!(await p.locator('.ucan-sandbox-tag').count()))
      await p.evaluate(()=>window.subject.setLayer('wifi'))
      await settle(p)
      const {full,total}=await p.evaluate(()=>window.subject.getState().overview)
      assert.deepEqual([full,total],[20,24])
      report.demo={full,total}
      await snap(p,'wifi-demo')
      await p.evaluate(()=>window.subject.setLayer('original'))
      await select(p,'d10')
      await p.evaluate(()=>window.subject.setOcclusion('xray_occluders'))
      await settle(p)
      row.occluded=await p.evaluate(()=>[...window.subject.engine.site.buildings.all.values()].filter(b=>b.faded).map(b=>b.buildingId))
      assert(row.occluded.length>0)
      await snap(p,'xray')
      await p.evaluate(async()=>{const a=window.subject;a.setOcclusion('none');await a.setFloorSlice('d10',true,'d10-F4')})
      await settle(p)
      row.slice=await p.evaluate(()=>{
        const b=window.subject.engine.site.buildings.selected
        return {floors:b.floors.filter(f=>!f.label.hidden&&!f.id.endsWith('ROOF')).map(f=>f.id),
          active:b.slice.active,lift:b.lift,hex:b.wire.children.find(o=>o.isMesh&&o.visible).material.color.getHexString()}
      })
      assert.equal(row.slice.floors.length,6)
      assert.equal(row.slice.lift,4.2)
      assert.equal(row.slice.hex,'e8f6ff')
      await snap(p,'g07')
      await p.evaluate(()=>window.subject.setFloorSlice('d10',false))
      await settle(p)
    }
    row.run=await orbit(p,focus[key])
    save()
  }
  await close(p)
  const debug=await open(false,true)
  await enter(debug,'demo')
  report.idleText=await debug.locator('#telemetry').innerText()
  assert(report.idleText.startsWith('Idle (0% GPU)'))
  await debug.evaluate(()=>window.subject.selectBuilding('d10','auto',true))
  await wait(1600)
  report.movingText=await debug.locator('#telemetry').innerText()
  assert(/^FPS [1-9]/.test(report.movingText))
  await close(debug)
}
try{
  browser=await chromium.launch({executablePath,headless:true,args:['--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=gl-egl']})
  for(const test of [desktop,mobile,stability,retention]) if(!process.argv[2]||process.argv.includes(test.name))await test()
  for(const [type,list] of Object.entries(audit)) if(type!=='warnings') assert.equal(list.length,0,type)
} finally {
  console.log(JSON.stringify(audit).slice(0,1000))
  save()
  await browser?.close()
  await app.close()
  rmSync(tmp,{recursive:true,force:true})
}

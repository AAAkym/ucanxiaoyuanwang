// Run after pnpm build. Verify the real UI and rendered geometry with temporary state.
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readdirSync, rmSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { homedir, tmpdir } from 'node:os'
import { chromium } from 'playwright-core'
import { createServer } from '../../packages/api/dist/server.js'

const root = resolve(import.meta.dirname,'../..')
const tmp = mkdtempSync(join(tmpdir(),'ucan-floors-'))
const app = createServer(root,join(tmp,'state.json'))
const url = await app.listen({host:'127.0.0.1',port:0})
const cache = join(homedir(),'.cache/ms-playwright')
const installed = existsSync(cache) ? readdirSync(cache).filter(k=>k.startsWith('chromium-'))
  .sort().reverse().map(k=>join(cache,k,'chrome-linux64/chrome')) : []
const executablePath = [process.env.CHROMIUM_EXEC,chromium.executablePath(),...installed,'/opt/google/chrome/chrome']
  .find(f=>f && existsSync(f))
const errors = []
let browser
try {
  browser=await chromium.launch({executablePath,args:['--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=gl-egl']})
  for (const mobile of [false,true]) {
    const page=await browser.newPage({viewport:mobile?{width:390,height:844}:{width:1440,height:900},
      isMobile:mobile,hasTouch:mobile,deviceScaleFactor:mobile?3:1,reducedMotion:'reduce'})
    page.on('pageerror',e=>errors.push(e.message))
    page.on('console',m=>{if (m.type()==='error') errors.push(m.text().slice(0,400))})
    page.on('response',r=>{if(r.status()>=400) errors.push([r.status(),r.url()])})
    await page.route('**/*',route=>{
      const u=new URL(route.request().url())
      if (u.origin===url || ['data:','blob:'].includes(u.protocol)) return route.continue()
      errors.push(u.origin)
      return route.abort()
    })
    await page.goto(url+(mobile?'/m/':'/'),{waitUntil:'networkidle'})
    assert.equal(await page.locator('[data-mode=isolated_sandbox],[data-action=demo]').count(),0)
    await page.evaluate(async()=>{
      window.app=window.__UCAN_APP__??window.__UCAN_MOBILE__
      await window.app.engine.ready
    })
    for (const key of ['huel-zhengdong','henau-longzihu']) {
      const report=await page.evaluate(async ({key,mobile})=>{
        const a=window.app, e=a.engine
        const ensure=(condition,message)=>{if (!condition) throw new Error(message)}
        const next=()=>new Promise(requestAnimationFrame)
        const wait=async condition=>{
          for (let i=0;i<150;++i) {
            if(condition()) return
            await next()
          }
          throw new Error('Timeout '+condition.toString())
        }
        await a.enterSite('site-'+key,'campus-'+key)
        await wait(()=>e.getDiagnostics().renderCount>0 && e.map.loaded())
        const bs=e.site.buildings
        const result={campus:key,device:e.getDiagnostics().deviceTier,buildings:0,estimated:0,gate:0,
          maxFloors:0,peakCalls:0,peakTriangles:0,peakBuildMs:0}
        const control=mobile?'[data-action=floors]':'[data-action=slice]'
        const levels=mobile?'[data-action=floor]':'[data-floor]'
        for(const [id,b] of bs.all){
          await a.selectBuilding(id)
          const btn=document.querySelector(control)
          ensure(btn && !btn.disabled,'Missing control '+id)
          const t=performance.now()
          btn.click()
          await wait(()=>!!b.sections)
          result.peakBuildMs=Math.max(result.peakBuildMs,Math.round(performance.now()-t))
          await wait(()=>b.lift===b.plan.gap)
          const floors=Array.from(document.querySelectorAll(levels))
          const count=b.meta.levels??(b.meta.category==='gate'?1:Math.max(2,Math.round(b.meta.height_m/3.6)))
          ensure(floors.length===count+1 && b.floors.length===count+1,'Count '+id)
          const mid=Math.floor(count/2)
          floors[mid].click()
          await wait(()=>b.sections.active.value===mid)
          ensure(document.querySelectorAll(levels+'[aria-pressed=true]').length===1,'Highlight '+id)
          const tag=b.floors.find(f=>f.label.style.visibility==='visible' && f.index!==mid && f.index!==count)
          if (tag) {
            tag.label.click()
            await wait(()=>b.sections.active.value===tag.index)
          }
          const bounds=Array.from({length:count+1},()=>[Infinity,-Infinity])
          // Measure the moving envelope in ENU. A slab in front of these
          // walls means a plaza, porch, stair or clock got projected again.
          let fixedTop=-Infinity,west=Infinity,south=Infinity
          let fixedTriangles=0
          for(const {mesh,rest} of b.sections.pieces) {
            const {position,storey}=mesh.geometry.attributes
            for (let j=0;j<position.count;j+=3) {
              const k=storey.getX(j)
              if(k===-1) fixedTriangles++
              ensure(k===storey.getX(j+1)&&k===storey.getX(j+2),'Crossing triangle '+id)
              for(let m=j;m<j+3;m++){
                const y=position.getY(m)
                if(k===-1) {
                  ensure(y===rest[m],'Moved fixed structure '+id)
                  fixedTop=Math.max(fixedTop,y)
                  continue
                }
                if(k>0 && b.sculpted) {
                  west=Math.min(west,position.getX(m))
                  south=Math.min(south,-position.getZ(m))
                }
                bounds[k][0]=Math.min(bounds[k][0],y)
                bounds[k][1]=Math.max(bounds[k][1],y)
              }
            }
          }
          if(id==='huel-bldg-central-ne') {
            ensure(fixedTop>=39.99 && west>=101.16 && bounds[count][1]<fixedTop,'Clock/plaza '+id)
          } else if(id==='huel-bldg-574058103') {
            ensure(fixedTop>=13.46 && south>=-40.1,'Stair or portal '+id)
          } else if(id==='henau-bldg-574091420') {
            ensure(fixedTop>=24 && fixedTriangles>8500 && south>=243,'Library colonnade '+id)
            ensure(bounds[count][0]-count*b.lift<=17.26,'Sliced hipped roofs '+id)
          } else if(id==='henau-bldg-574392449') {
            ensure(fixedTop>=20.25 && fixedTriangles>6300 && south>=494,'Portico or pediment '+id)
          } else ensure(fixedTriangles===0,'Unexpected fixed part '+id)
          for(const [i,[lo,hi]] of bounds.entries()){
            ensure(hi-lo>.1,'Empty floor '+id+' '+i+' '+JSON.stringify(bounds))
            if(i) ensure(lo-bounds[i-1][1]>=b.plan.gap-.01,'Overlapping floor '+id)
          }
          const d=e.getDiagnostics()
          result.peakCalls=Math.max(result.peakCalls,d.drawCalls)
          result.peakTriangles=Math.max(result.peakTriangles,d.triangles)
          result.maxFloors=Math.max(result.maxFloors,count)
          if (!b.meta.levels) result.estimated++
          if (count===1) result.gate++
          document.querySelector(levels+':last-child').click()
          await wait(()=>b.sections.active.value===count)
          document.querySelector(control).click()
          await wait(()=>!b.sections && b.lift===0)
          ensure(!b.floors.length && !document.querySelector(levels),'Stale floors '+id)
          ensure([...bs.all.values()].every(o=>!o.obscuring),'Occluder left hidden '+id)
          ensure(b.parts.every(p=>p.batch?p.batch.getVisibleAt(p.instance):p.mesh.visible),'Original not restored '+id)
          result.buildings++
        }
        e.resetView()
        await next()
        return result
      },{key,mobile})
      console.log(JSON.stringify(report))
      assert.equal(report.buildings,key.startsWith('huel')?68:92)
      assert(report.peakTriangles<=650000)
      assert(report.peakCalls<=55)
    }
    await page.close()
  }
  assert.deepEqual(errors,[])
} finally {
  console.log('Errors:',JSON.stringify(errors.slice(0,4)))
  await browser?.close()
  await app.close()
  rmSync(tmp,{recursive:true,force:true})
}

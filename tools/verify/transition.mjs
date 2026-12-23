// Run after pnpm build. Measure actual requestAnimationFrame gaps during city entry.
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readdirSync, rmSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { homedir, tmpdir } from 'node:os'
import { chromium } from 'playwright-core'
import { createServer } from '../../packages/api/dist/server.js'

const root = resolve(import.meta.dirname,'../..')
const tmp = mkdtempSync(join(tmpdir(),'ucan-transition-'))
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
    const page=await browser.newPage({
      viewport:mobile?{width:390,height:844}:{width:1440,height:900},
      isMobile:mobile,hasTouch:mobile,deviceScaleFactor:mobile?3:1,reducedMotion:'no-preference',
    })
    page.on('pageerror',e=>errors.push(e.message))
    page.on('console',m=>{if (m.type()==='error') errors.push(m.text().slice(0,300))})
    page.on('response',r=>{if(r.status()>=400) errors.push([r.status(),r.url()])})
    page.on('request',r=>{
      const u=new URL(r.url())
      if (u.origin!==url && !['data:','blob:'].includes(u.protocol)) errors.push(u.origin)
    })
    await page.goto(url+(mobile?'/m/':'/'),{waitUntil:'networkidle'})
    await page.evaluate(async()=>{
      const app=window.__UCAN_APP__??window.__UCAN_MOBILE__
      const e=window.engine=app.engine
      await e.ready
      window.loads=0
      window.sites=[]
      const enter=e.enterSite.bind(e)
      e.enterSite=(...args)=>{window.loads++;return enter(...args)}
      e.on('siteReady',s=>window.sites.push(s.siteId))
    })
    const settle=()=>page.waitForFunction(()=>{
      const e=window.engine
      return !e.map.isMoving() && e.map.loaded() && e.getDiagnostics().idle &&
        (!e.site || (e.site.renderCount>0 && e.site.fade.value===1))
    })
    await settle()
    for (const key of ['huel-zhengdong','henau-longzihu','huel-zhengdong']) {
      const sample=await page.evaluate(async key=>{
        const app=window.__UCAN_APP__??window.__UCAN_MOBILE__, e=app.engine
        const gaps=[],renders=[]
        const start=performance.now()
        let previous=start,first3D,previousRender=start
        const rendered=()=>{
          const now=performance.now()
          renders.push(now-previousRender)
          previousRender=now
        }
        e.map.on('render',rendered)
        const observed=new Promise((resolve,reject)=>{
          function sampleFrame() {
            const now=performance.now()
            gaps.push(now-previous)
            previous=now
            if (e.site?.renderCount && !first3D) first3D=now-start
            if (first3D && e.site.fade.value===1 && !e.map.isMoving()) resolve()
            else if (now-start>12000) reject(Error('Campus did not appear'))
            else requestAnimationFrame(sampleFrame)
          }
          requestAnimationFrame(sampleFrame)
        })
        await Promise.all([observed,app.enterSite('site-'+key,'campus-'+key)])
        e.map.off('render',rendered)
        gaps.sort((a,b)=>a-b)
        renders.sort((a,b)=>a-b)
        return {key,tier:e.getDiagnostics().deviceTier,frames:gaps.length,
          first3D:Math.round(first3D),complete:Math.round(previous-start),
          p95:Math.round(gaps[Math.ceil(gaps.length*.95)-1]),maxGap:Math.round(gaps.at(-1)),
          renders:renders.length,renderP95:Math.round(renders[Math.ceil(renders.length*.95)-1]),
          maxRenderGap:Math.round(renders.at(-1)),over50ms:renders.filter(t=>t>50).length}
      },key)
      console.log(JSON.stringify(sample))
      assert(sample.maxGap<250 && sample.maxRenderGap<250,'Long stall during entry '+key)
      await settle()
      await page.evaluate(()=>(window.__UCAN_APP__??window.__UCAN_MOBILE__).enterCity())
      await settle()
    }
    // At city zoom a group may obscure the pin. Zoom to its known anchor
    // before triggering a real pointer/touch event on the calibrated pin.
    await page.evaluate(()=>{
      const e=window.engine
      window.loads=0
      e.map.jumpTo({center:e.data.sites['site-huel-zhengdong'].wgs84_origin,zoom:13.8})
    })
    await settle()
    const [x,y]=await page.evaluate(()=>[innerWidth/2,innerHeight/2-10])
    if(mobile) await page.touchscreen.tap(x,y)
    else await page.mouse.click(x,y)
    await page.waitForFunction(()=>window.engine.site?.renderCount>0)
    await settle()
    assert.equal(await page.evaluate(()=>window.loads),1)
    // Cancel at different stages of transfer, Draco decoding and GPU
    // preparation. The final campus must own all visible labels and events.
    const state=await page.evaluate(async()=>{
      const e=window.engine
      const wait=t=>new Promise(resolve=>setTimeout(resolve,t))
      const enter=k=>e.enterSite('site-'+k,'campus-'+k,'2026-12')
      window.sites=[]
      await e.flyToCity()
      const tasks=[]
      for(const delay of [60,180,355,610,230]) {
        tasks.push(enter('huel-zhengdong'))
        await wait(delay)
        await e.flyToCity()
      }
      await enter('henau-longzihu')
      await Promise.all(tasks)
      return {sites:window.sites,active:e.getDiagnostics().activeSiteId,
        labels:document.querySelectorAll('.ucan-engine [data-building-id]').length}
    })
    assert.deepEqual(state,{sites:['site-henau-longzihu'],active:'site-henau-longzihu',labels:92})
    await settle()
    await page.close()
  }
  assert.deepEqual(errors,[])
} finally {
  console.log('Errors:',JSON.stringify(errors.slice(0,4)))
  await browser?.close()
  await app.close()
  rmSync(tmp,{recursive:true,force:true})
}

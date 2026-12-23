// Run after pnpm build. The private test state and overlays never enter public/.
import assert from 'node:assert/strict'
import {readFileSync,writeFileSync,mkdirSync,mkdtempSync,rmSync,existsSync} from 'node:fs'
import {join,resolve} from 'node:path'
import {tmpdir,homedir} from 'node:os'
import {chromium} from 'playwright-core'
import {createServer} from '../../packages/api/dist/server.js'

const root=resolve(import.meta.dirname,'../..')
const henau=process.argv.includes('--henau')
const school=henau?'henau':'huel'
const campusKey=henau?'henau-longzihu':'huel-zhengdong'
const qa=join(root,'tools/blender-pipeline/.qa/t1')
const out=henau?join(qa,'henau'):process.argv.includes('--regression')?join(qa,'henau','huel'):qa
mkdirSync(out,{recursive:true})
const json=file=>JSON.parse(readFileSync(file))
const manifest=json(join(root,'public/assets/models/landmarks/manifest.json'))['site-'+campusKey]
const campus=json(join(root,'data/spatial/campuses/'+campusKey+'.json'))
const ids=henau?{
  fanta_a:'545129412',fanta_b:'545129413',fanta_c:'545129414',fanta_d:'1079770663',fanta_e:'1079770664',
  lab1:'574091419',lab2_s:'1079679067',lab2_m:'1079679065',lab2_n:'1079679066',admin:'574091418',gym:'574091417',
}:{wentao:'574058098',wenjin:'574058100',jianshu:'east-s',office:'574058097',canteen2:'574058125',canteen3:'574058136'}
const rows=Object.entries(ids).map(([name,suffix])=>{
  const dir=join(qa,school+'_'+name)
  const id=school+'-bldg-'+suffix
  assert(manifest.includes(id))
  const row=campus.buildings.find(b=>b.building_id===id)
  const buf=readFileSync(join(root,'public/assets/models/landmarks',id+'.glb'))
  const length=buf.readUInt32LE(12),doc=JSON.parse(buf.subarray(20,20+length))
  assert.equal(doc.nodes.length,1)
  assert.equal(doc.nodes[0].name,'BLDG__'+id)
  assert.equal(doc.nodes[0].extras.campusAO,true)
  assert.equal(doc.nodes[0].extras.siteId,'site-'+campusKey)
  if(henau) {
    assert.equal(doc.nodes[0].extras.frontNormalENU.length,2)
    assert(doc.nodes[0].extras.sectionPlateM>0)
  }
  assert(buf.length<=1500000)
  const indices=new Set()
  for(const material of doc.materials) {
    assert.equal(material.occlusionTexture.texCoord,1)
    indices.add(doc.textures[material.occlusionTexture.index].extensions.EXT_texture_webp.source)
  }
  assert.equal(indices.size,1)
  const view=doc.bufferViews[doc.images[[...indices][0]].bufferView]
  const start=28+length+(view.byteOffset??0)
  const ao=buf.subarray(start,start+view.byteLength)
  assert.equal(ao.toString('ascii',8,12),'WEBP')
  assert(ao.length<=180000)
  if(existsSync(join(dir,'ao_1024.webp')))assert(ao.equals(readFileSync(join(dir,'ao_1024.webp'))))
  let triangles=0
  for(const p of doc.meshes[0].primitives){
    triangles+=doc.accessors[p.indices].count/3
    assert(p.extensions.KHR_draco_mesh_compression)
    assert(p.attributes.TEXCOORD_1!==undefined && p.attributes.TEXCOORD_0!==undefined)
  }
  return {id,name,bytes:buf.length,aoBytes:ao.length,triangles,
    corners:[row.footprint_enu,...row.holes_enu??[]].flatMap(r=>r.slice(0,-1))}
})
const base=readFileSync(join(root,'public/assets/models',campusKey+'.glb'))
const roots=JSON.parse(base.subarray(20,20+base.readUInt32LE(12))).nodes
  .filter(n=>n.name.startsWith('BLDG__')).map(n=>n.extras.buildingId)
assert.deepEqual([...roots,...rows.map(r=>r.id)].sort(),campus.buildings.map(b=>b.building_id).sort())
const tmp=mkdtempSync(join(tmpdir(),'ucan-photos-'))
const app=createServer(root,join(tmp,'state.json'))
const url=await app.listen({host:'127.0.0.1',port:0})
const executablePath=[process.env.CHROMIUM_EXEC,chromium.executablePath(),
  join(homedir(),'.cache/ms-playwright/chromium-1259/chrome-linux64/chrome')].find(p=>p&&existsSync(p))
const result={errors:[],external:[],warnings:[]}
const smoke=process.argv.includes('--smoke')
const h5Only=process.argv.includes('--h5-only')
const save=()=>writeFileSync(join(out,h5Only?'webgl-h5.json':smoke?'smoke.json':'webgl.json'),JSON.stringify(result,null,2)+'\n')
let browser
try {
  browser=await chromium.launch({executablePath,args:['--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=gl-egl']})
  for(const mobile of h5Only?[true]:[false,true]) {
    const viewport=mobile?{width:390,height:844}:{width:1440,height:900}
    const page=await browser.newPage({viewport,deviceScaleFactor:mobile?3:1,isMobile:mobile,hasTouch:mobile,serviceWorkers:'block'})
    page.on('console',m=>{
      if(m.type()==='error') result.errors.push(m.text().slice(0,600))
      if(m.type()==='warning') result.warnings.push(m.text().slice(0,200))
    })
    page.on('pageerror',e=>result.errors.push(e.message))
    page.on('response',r=>{if(r.status()>=400)result.errors.push([r.status(),r.url()])})
    await page.route('**/*',route=>{
      const u=new URL(route.request().url())
      if(u.origin===url || ['blob:','data:'].includes(u.protocol))return route.continue()
      result.external.push(u.origin)
      return route.abort()
    })
    await page.goto(url+(mobile?'/m/':'/'),{waitUntil:'networkidle'})
    const gpu=await page.evaluate(async()=>{
      const a=window.app=window.__UCAN_APP__??window.__UCAN_MOBILE__
      const e=window.engine=a.engine
      window.failures=[]
      e.on('error',e=>window.failures.push(e.message))
      await e.ready
      const gl=e.map.getCanvas().getContext('webgl2')
      return gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)
    })
    console.log(viewport,gpu)
    assert.match(gpu,/RTX 4060/)
    const settle=async()=>{
      await page.waitForFunction(()=>{
        const e=window.engine
        return e.site?.renderCount && e.site.fade.value===1 && e.getDiagnostics().idle &&
          !e.site.buildings.isAnimating && !e.map.isMoving() && e.map.loaded()
      },null,{timeout:25000})
    }
    const start=performance.now()
    await page.evaluate(key=>window.app.enterSite('site-'+key,'campus-'+key),campusKey)
    await settle()
    const data=result[mobile?'h5':'desktop']={viewport,gpu,physicalPhone:false,entryMs:Math.round(performance.now()-start)}
    data.overview=await page.evaluate(()=>window.engine.getDiagnostics())
    console.log(data.overview)
    await page.screenshot({path:join(out,mobile?'mobile.png':'overview.png'),scale:'css'})
    assert.equal(data.overview.buildingCount,campus.buildings.length)
    assert.equal(data.overview.treeCount,mobile?480:1200)
    data.decoded=await page.evaluate(({rows,manifest})=>{
      const site=window.engine.site, all=site.buildings.all
      const ensure=(valid,why)=>{if(!valid)throw Error(why)}
      for(const id of manifest)ensure(all.get(id)?.sculpted,id)
      return rows.map(({corners,...row})=>{
        const b=all.get(row.id)
        let roots=0,tris=0,ground=Infinity
        site.assets.scene.traverse(o=>{if(o.name==='BLDG__'+row.id)roots++})
        ensure(roots===1,'duplicate '+row.id)
        const residuals=corners.map(()=>Infinity)
        for(const {mesh,batch} of b.parts){
          const {position,uv1}=mesh.geometry.attributes,mat=mesh.material
          tris+=mesh.geometry.index.count/3
          ensure(uv1?.count===position.count && mat.aoMap?.channel===1 && mat.aoMap.image.width===1024 &&
                 mat.aoMap.image.height===1024,'AO '+row.id)
          if(!mat.map)ensure(batch?.material.aoMap?.channel===1 && batch.geometry.attributes.uv1,'atlas '+row.id)
          const v=mesh.position.clone()
          for(let i=0;i<position.count;i++) {
            v.fromBufferAttribute(position,i).applyMatrix4(mesh.matrixWorld)
            ground=Math.min(ground,v.y)
            if(Math.abs(v.y)>.0005)continue
            corners.forEach(([x,y],j)=>{
              residuals[j]=Math.min(residuals[j],1000*Math.hypot(v.x-x,v.z+y,v.y))
            })
          }
        }
        const maxErrorMM=Math.max(...residuals)
        ensure(tris===row.triangles && tris<=25000 && maxErrorMM<1 && Math.abs(ground)<.0005,
               JSON.stringify({row,tris,ground,residuals}))
        return {...row,roots,ground,maxErrorMM,residuals}
      })
    },{rows,manifest})
    const diag=()=>page.evaluate(()=>window.engine.getDiagnostics())
    await page.waitForTimeout(750)
    const before=await diag()
    await page.waitForTimeout(smoke?500:3000)
    data.idleDelta=(await diag()).renderCount-before.renderCount
    console.log('idleDelta',data.idleDelta)
    if(!mobile) {
      await page.evaluate(henau=>window.engine.map.jumpTo(henau
        ? {center:[113.81682,34.7984],pitch:62,bearing:0,zoom:17.35}
        : {center:[113.8134,34.78006],pitch:59,bearing:0,zoom:16.94}),henau)
      await settle()
      await page.screenshot({path:join(out,'axis.png')})
      await page.evaluate(()=>window.engine.resetView())
      await settle()
    }
    // The two lobbies open to the northern road, at opposite outer corners.
    // Verify the decoded glazing, the front/back controls and UI clearances.
    data.entrances={}
    for(const [name,x0,y0,expected] of henau?[]:[
      ['wentao',-109.87,-130.66,141.81],
      ['wenjin',122.54,-132.53,-141.83],
    ]){
      const id=rows.find(b=>b.name===name).id
      await page.evaluate(id=>window.app.selectBuilding(id),id)
      await settle()
      await page.evaluate(id=>window.engine.focusBuilding(id,{angle:'front'}),id)
      await settle()
      const entry=data.entrances[name]=await page.evaluate(id=>{
        const e=window.engine,b=e.site.buildings.all.get(id)
        const [east,north,nx,ny]=b.root.userData.entranceENU
        const jambs=[]
        for(const {mesh} of b.parts) {
          if(mesh.material.name!=='MAT_GLASS_CURTAIN')continue
          const p=mesh.geometry.attributes.position,v=mesh.position.clone()
          for(let i=0;i<p.count;i++){
            v.fromBufferAttribute(p,i).applyMatrix4(mesh.matrixWorld)
            if(Math.abs(v.y-.75)<.001)jambs.push([v.x,-v.z])
          }
        }
        const {x,z}=e.site.camera.position
        const alignment=((x-east)*nx+(-z-north)*ny)/Math.hypot(x-east,-z-north)
        const imageY=h=>(1-e.site.camera.position.clone().set(east,h,-north).project(e.site.camera).y)*.5
        return {east,north,nx,ny,jambs,bearing:e.map.getBearing(),alignment,
          crownY:imageY(b.bounds.max.y),sillY:imageY(.75)}
      },id)
      const {east,north,nx,ny,jambs,bearing,alignment}=entry
      assert(Math.hypot(east-x0,north-y0)<.05&&Math.sign(nx)===Math.sign(x0)&&ny>.7)
      assert(Math.abs(bearing-expected)<.1&&alignment>.99,JSON.stringify(entry))
      assert(entry.crownY>(mobile ? .12 : .09)&&entry.sillY<(mobile ? .72 : .83))
      assert(jambs.length>=2 && jambs.every(([x,y])=>Math.abs((x-east)*nx+(y-north)*ny)<.001))
      for(const side of [-1,1])assert(jambs.some(([x,y])=>side*((x-east)*ny-(y-north)*nx)>4))
      await page.screenshot({path:join(out,name+(mobile?'-h5.png':'-front.png')),scale:'css'})
      await page.evaluate(id=>window.engine.focusBuilding(id,{angle:'back'}),id)
      await settle()
      entry.backBearing=await page.evaluate(()=>window.engine.map.getBearing())
      assert(Math.abs(Math.abs(entry.backBearing-bearing)-180)<.01)
    }
    save()
    data.slices={}
    for(const {id,name} of rows) {
      await page.evaluate(id=>window.app.selectBuilding(id,'front',false),id)
      if(henau && (!mobile||name==='fanta_c')){
        mkdirSync(join(qa,'henau_'+name),{recursive:true})
        await settle()
        if(!mobile) {
          await page.evaluate(name=>{
            const e=window.engine,m=e.map
            const angle=['lab2_n','lab2_s','lab2_m'].includes(name)?49:66
            const turn={fanta_a:10,fanta_b:-23,fanta_c:-12,fanta_d:18,fanta_e:-12,lab1:27,
              lab2_m:24,lab2_n:-18,lab2_s:21,admin:16,gym:-9}[name]
            m.jumpTo({bearing:m.getBearing()+turn,pitch:angle,padding:{right:192,left:0,top:0,bottom:37}})
          },name)
          await settle()
        }
        await page.screenshot({path:join(qa,'henau_'+name,mobile?'webgl-h5.png':'webgl.png'),scale:'css'})
      }
      await page.evaluate(async id=>{
        await window.app.setFloorSlice(id,{exploded:true,activeFloorId:id+'-F2'})
      },id)
      await settle()
      const check=data.slices[id]=await page.evaluate(id=>{
        const e=window.engine,b=e.site.buildings.all.get(id)
        const counts=b.floors.map(()=>0)
        for(const piece of b.sections.pieces) {
          const storey=piece.mesh.geometry.attributes.storey
          for(let i=0;i<storey.count;i+=3)counts[storey.getX(i)]++
        }
        return {deck:b.sections.pieces.some(p=>!p.mesh.material.aoMap && p.mesh.geometry.attributes.position.count>0),
          active:b.sections.active.value,lift:b.lift,counts,drawCalls:e.getDiagnostics().drawCalls,
          triangles:e.getDiagnostics().triangles,clippedAO:b.sections.pieces.some(p=>p.mesh.material.aoMap?.channel===1 && p.mesh.geometry.hasAttribute('finish')),
          originalHidden:b.parts.every(p=>p.batch?!p.batch.getVisibleAt(p.instance):!p.mesh.visible)}
      },id)
      assert(check.clippedAO && check.originalHidden && check.active===1 && check.lift>0 && check.counts.every(n=>n>0),JSON.stringify(check))
      if(henau)assert(check.deck,'missing slab '+id)
      if(name===(henau?'admin':'wentao')&&!mobile)await page.screenshot({path:join(out,'floor.png'),scale:'css'})
      await page.evaluate(id=>window.app.setFloorSlice(id,{exploded:false}),id)
      await settle()
      assert(await page.evaluate(id=>{
        const e=window.engine,b=e.site.buildings.all.get(id)
        return b.wire?.visible && !b.sections && b.parts.every(p=>p.batch?p.batch.getVisibleAt(p.instance):p.mesh.visible)
      },id))
    }
    data.semantic=await page.evaluate(ids=>{
      const e=window.engine
      const sample=()=>ids.map(id=>{
        const b=e.site.buildings.all.get(id)
        const p=b.parts.find(p=>p.mesh.material.name==='MAT_WALL_REDBRICK')??b.parts.find(p=>p.mesh.material.name.startsWith('MAT_WALL_'))
        const c=p.base.clone()
        p.batch.getColorAt(p.instance,c)
        return c.toArray()
      })
      const orig=sample()
      e.setSemanticLayer('wifi')
      const wifi=sample()
      e.setSemanticLayer('wired')
      const wired=sample()
      e.setSemanticLayer('original')
      return {orig,wifi,wired,restored:sample()}
    },rows.map(b=>b.id))
    assert.deepEqual(data.semantic.orig,data.semantic.restored)
    for(const mode of ['wifi','wired']) for(const [r,g,b] of data.semantic[mode])assert(b>g&&g>r)
    save()
    const orbit=()=>page.evaluate(async duration=>{
      const e=window.engine, t0=performance.now(), initial=e.getDiagnostics().renderCount
      let maxCalls=0,maxTriangles=0
      do {
        await new Promise(requestAnimationFrame)
        const d=e.getDiagnostics()
        maxCalls=Math.max(maxCalls,d.drawCalls)
        maxTriangles=Math.max(maxTriangles,d.triangles)
      }while(performance.now()-t0<duration)
      const elapsed=performance.now()-t0,frames=e.getDiagnostics().renderCount-initial
      return {elapsed,frames,fps:1000*frames/elapsed,maxCalls,maxTriangles}
    },smoke?2500:36500)
    await page.evaluate(()=>window.engine.resetView())
    await settle()
    await page.evaluate(()=>window.app.setLayer('wifi'))
    await settle()
    await page.screenshot({path:join(out,mobile?'wifi-h5.png':'wifi.png'),scale:'css'})
    await page.evaluate(()=>window.app.setLayer('original'))
    await settle()
    await page.evaluate(()=>{window.engine.site.orbit=true;window.engine.map.triggerRepaint()})
    data.campusOrbit=await orbit()
    console.log('campusOrbit',data.campusOrbit)
    save()
    await page.evaluate(id=>window.engine.focusBuilding(id,{angle:'auto',orbit:true}),henau?'henau-bldg-545129414':'huel-bldg-574058098')
    await page.waitForTimeout(1400)
    data.orbit=await orbit()
    console.log('orbit',data.orbit)
    result.errors.push(...await page.evaluate(()=>window.failures))
    save()
    await page.close()
  }
  for(const d of h5Only?[result.h5]:[result.desktop,result.h5]){
    assert.equal(d.idleDelta,0)
    const loops=[d.orbit,d.campusOrbit]
    for(const l of loops)assert(l.fps>=(d===result.desktop?55:24))
    for(const m of [d.overview,...Object.values(d.slices),...loops.map(l=>({drawCalls:l.maxCalls,triangles:l.maxTriangles}))])
      assert(m.drawCalls<=60&&m.triangles<=750000,JSON.stringify(m))
  }
  assert.deepEqual(result.external,[])
  assert.deepEqual(result.errors,[])
} finally {
  save()
  await browser?.close()
  await app.close()
  rmSync(tmp,{recursive:true,force:true})
}

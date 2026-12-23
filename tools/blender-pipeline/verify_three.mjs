// Run the actual offline GLTFLoader + DRACOLoader worker with no HTTP server.
import { chromium } from 'playwright-core'
import { existsSync, readdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { resolve } from 'node:path'

const root = resolve(import.meta.dirname, '../..')
const cache = resolve(homedir(), '.cache/ms-playwright')
const installed = existsSync(cache) ? readdirSync(cache)
  .filter(x => x.startsWith('chromium_headless_shell-')).sort().reverse()
  .map(x => resolve(cache, x, 'chrome-headless-shell-linux64/chrome-headless-shell')) : []
const executablePath = [process.env.CHROME_PATH, chromium.executablePath(), ...installed]
  .find(p => p && existsSync(p))
const browser = await chromium.launch({ executablePath, args: ['--enable-unsafe-swiftshader'] })
try {
  const page = await browser.newPage()
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', e => { if (e.type() === 'error') errors.push(e.text()) })
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin !== 'http://localhost') return route.abort()
    if (url.pathname === '/') return route.fulfill({contentType:'text/html',body:
      '<script type="importmap">{"imports":{"three":"/three/build/three.module.js"}}</script>'})
    const path = url.pathname.startsWith('/three/') ?
      root + '/packages/engine/node_modules' + url.pathname : root + '/public' + url.pathname
    return route.fulfill({path})
  })
  await page.goto('http://localhost/')
  const result = {}
  for (const site of process.argv.slice(2)) {
    result[site] = await page.evaluate(async site => {
      const T = await import('three')
      const { GLTFLoader } = await import('/three/examples/jsm/loaders/GLTFLoader.js')
      const { DRACOLoader } = await import('/three/examples/jsm/loaders/DRACOLoader.js')
      const draco = new DRACOLoader().setDecoderPath('/assets/decoders/draco/')
      const { scene } = await new GLTFLoader().setDRACOLoader(draco).loadAsync('/assets/models/'+site+'.glb')
      draco.dispose()
      scene.updateMatrixWorld()
      let triangles = 0, primitives = 0
      const bounds = {}, bases = {}, water = []
      scene.traverse(obj => {
        if (obj.name.startsWith('FLOOR__') || obj.name.startsWith('BLDG__') || (obj.name.startsWith('ENV__') && obj.parent===scene)) {
          const box = new T.Box3().setFromObject(obj,true)
          bounds[obj.name] = [...box.min.toArray(), ...box.max.toArray()]
        }
        if (!obj.isMesh) return
        if (obj.name.startsWith('ENV__') && obj.userData.pickable !== false)
          throw Error('Pickable environment mesh '+obj.name)
        const geo = obj.geometry, {position,normal,uv} = geo.attributes
        for (const attr of [position,normal,uv]) {
          if (attr.count !== position.count || !attr.array.every(Number.isFinite))
            throw Error('Invalid decoded attribute '+obj.name)
        }
        if (!geo.index.array.every(i => i < position.count)) throw Error('Invalid index')
        if (obj.material.name === 'MAT_WATER_LAKE') {
          for (let i=0; i<geo.index.count; i+=3) {
            water.push([0,1,2].map(k => {
              const p=new T.Vector3().fromBufferAttribute(position,geo.index.getX(i+k))
                .applyMatrix4(obj.matrixWorld)
              if (Math.abs(p.y+.02)>.002) throw Error('Invalid lake height')
              return [p.x,-p.z]
            }))
          }
        }
        triangles += geo.index.count / 3
        primitives++
        const point = new T.Vector3()
        let parent = obj
        while (parent && !(parent.userData.buildingId && parent.name.startsWith('BLDG__'))) parent = parent.parent
        if (parent) {
          const base = bases[parent.name] ??= []
          for (let i=0; i<position.count; i++) {
            point.fromBufferAttribute(position,i).applyMatrix4(obj.matrixWorld)
            if (point.y < -.295) base.push([point.x,-point.z])
          }
        }
      })
      const g07 = scene.getObjectByName('BLDG__d10')
      if (g07) {
        for (const floor of g07.children) floor.position.y += floor.userData.floorIndex * 4.2
        scene.updateMatrixWorld()
        const decks = g07.children.map(f => new T.Box3().setFromObject(f,true)).sort((a,b)=>a.min.y-b.min.y)
        for (let i=1; i<decks.length; i++) {
          if (Math.abs(decks[i].min.y-decks[i-1].max.y-4.2)>.002) throw Error('G07 clearance')
        }
        for (const floor of g07.children) floor.position.y -= floor.userData.floorIndex * 4.2
      }
      window.model = {scene,T}
      return {revision:T.REVISION, triangles, primitives, bounds, bases, water}
    }, site)
    if (process.env.STAGE1_CONTACT_SHEET) {
      const png = await page.evaluate(() => {
        const {scene,T}=window.model
        const renderer = new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
        renderer.setSize(720,440)
        renderer.shadowMap.enabled=true
        const image=document.createElement('canvas')
        image.width=1440
        const ids=scene.getObjectByName('BLDG__d10') ? ['d10','d10','bc01','d01'] :
          ['574091418','574091420','545129414','1079679064','1079770665','574392449','1079679066','574091421','574091419','taoli-n']
        image.height=440*ids.length/2
        for (const [i,id] of ids.entries()) {
          const obj=scene.getObjectByName('BLDG__'+id) || scene.getObjectByName('BLDG__henau-bldg-'+id) || scene.getObjectByName('BLDG__henau-dorm-'+id)
          const stage=new T.Scene()
          stage.background=new T.Color(0xd6ebf8)
          const copy=obj.clone()
          stage.add(copy)
          if (id==='d10' && i===1) for (const f of copy.children) f.position.y+=4.2*f.userData.floorIndex
          copy.traverse(o=>o.castShadow=o.receiveShadow=true)
          const box=new T.Box3().setFromObject(copy), target=box.getCenter(new T.Vector3())
          const sz=box.getSize(new T.Vector3())
          const span=Math.max(sz.x*.74,sz.y,sz.z*.83)*1.55
          const camera=new T.OrthographicCamera(-span*.82,span*.82,span*.5,-span*.5,.1,1800)
          const v=new T.Vector3(i===2?-1:.46,id==='d10'&&i===0?.2:.64,1)
          camera.position.copy(target).addScaledVector(v,400)
          camera.lookAt(target)
          const sun = new T.DirectionalLight(0xfff8ec,2.65)
          sun.castShadow=true
          sun.shadow.mapSize.set(2048,2048)
          sun.shadow.normalBias=.042
          Object.assign(sun.shadow.camera,{left:-span,right:span,bottom:-span,top:span,far:1200})
          sun.position.copy(target).add(new T.Vector3(-140,260,210))
          sun.target.position.copy(target)
          stage.add(sun,sun.target,new T.HemisphereLight(0xedf5ff,0xf3e3d4,1.75))
          renderer.render(stage,camera)
          image.getContext('2d').drawImage(renderer.domElement,(i%2)*720,440*Math.floor(i/2))
        }
        renderer.dispose()
        return image.toDataURL().split(',')[1]
      })
      const { writeFileSync } = await import('node:fs')
      writeFileSync(resolve(process.env.STAGE1_CONTACT_SHEET,site+'.png'),Buffer.from(png,'base64'))
    }
  }
  if (errors.length) throw Error(errors.join('\n'))
  console.log(JSON.stringify(result))
} finally {
  await browser.close()
}

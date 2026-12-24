import * as T from 'three'
import type { DeviceTier } from './types.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js'
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'

export function local(path: string) {
  const url = new URL(path, window.location.origin)
  if (url.origin !== window.location.origin) throw new Error('需要同源资源 ' + path)
  return url.href
}

export async function json<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(local(path), {signal, mode: 'same-origin'})
  if (!response.ok) throw new Error(path + ' HTTP ' + response.status)
  return response.json()
}

const textureBase = '/assets/textures/'

export function nextFrame() {
  return new Promise<void>(resolve=>{
    // A hidden or throttled WebView can pause rAF between two decode batches.
    // Still yield the main thread, but keep loading independently of presentation.
    if(document.hidden){setTimeout(resolve,0);return}
    const frame=requestAnimationFrame(()=>{clearTimeout(timer);resolve()})
    const timer=setTimeout(()=>{cancelAnimationFrame(frame);resolve()},32)
  })
}

/** One owner per site, including materials replaced before the first render. */
export class Resources {
  private textures = new Map<string, T.Texture>()
  private materials = new Set<T.Material>()
  private geometries = new Set<T.BufferGeometry>()
  private pending: Promise<void>[] = []
  private manager = new T.LoadingManager()
  private draco?: DRACOLoader
  private parsing=0
  private disposed = false
  private abort = new AbortController()
  private decoding=0
  private waiting:(()=>void)[]=[]
  private renderer?: T.WebGLRenderer
  private detailMaps = new Map<string,T.Texture>()
  private refining = false
  private uploads = new Set<T.Texture>()
  private uploadTask?: Promise<void>
  private environment?: T.WebGLRenderTarget
  readonly scene = new T.Scene()

  constructor() {
    this.manager.setURLModifier(path => path.startsWith('blob:') || path.startsWith('data:') ? path : local(path))
  }

  private getDraco() {
    return (this.draco ??= new DRACOLoader(this.manager).setWorkerLimit(2).setDecoderPath('/assets/decoders/draco/'))
  }

  disposeDecoders() {
    // Terminating a worker with active jobs leaves its decode promises
    // pending forever. Let in-flight glTF parses retire their own workers.
    if (this.parsing) return
    this.draco?.dispose()
    this.draco = undefined
  }

  async model(path: string, attach = true) {
    const url=local(path)
    const response=await fetch(url,{signal:this.abort.signal})
    if (!response.ok) throw new Error(path+' HTTP '+response.status)
    const data=await response.arrayBuffer()
    this.abort.signal.throwIfAborted()
    const loader=new GLTFLoader(this.manager).setDRACOLoader(this.getDraco()).setMeshoptDecoder(MeshoptDecoder)
    // The main campuses contain about 900 Draco primitives each. GLTFLoader
    // otherwise posts all decoder jobs from one chain of microtasks.
    if (attach && this.renderer) loader.register(parser=>{
      let frame=Promise.resolve()
      let primitives=0
      return {
        name:'campus-mesh-scheduling',
        loadMesh:index=>{
          if (primitives>=90) {
            frame=frame.then(()=>this.disposed ? undefined : nextFrame())
            primitives=0
          }
          primitives+=parser.json.meshes[index].primitives.length
          return frame.then(()=>parser.loadMesh(index))
        },
      }
    })
    this.parsing++
    try {
      const {scene}=await loader.parseAsync(data,new URL('.',url).href)
      if (this.disposed) {
        this.collect(scene)
        this.release()
        throw new DOMException('已切换校区', 'AbortError')
      }
      if (attach) this.scene.add(scene)
      this.collect(scene, false)
      // Landmark colour maps survive material batching. Start their uploads
      // as each GLB arrives, instead of waiting for the last campus mesh.
      if (this.renderer && !attach) scene.traverse(object=>{
        if (object instanceof T.Mesh && object.material instanceof T.MeshStandardMaterial && object.material.map)
          this.queueUpload(object.material.map)
      })
      return scene
    } finally {
      this.parsing--
      if (this.disposed) this.disposeDecoders()
    }
  }

  texture(name: string, color = false) {
    const cached = this.textures.get(name)
    if (cached) return cached
    const texture = new T.Texture()
    const load = this.decode(texture,name)
    // Prefetch may finish before ready() attaches its rejection handler.
    load.catch(()=>{})
    this.pending.push(load)
    texture.colorSpace = color ? T.SRGBColorSpace : T.NoColorSpace
    texture.wrapS = texture.wrapT = T.RepeatWrapping
    texture.anisotropy = 4
    texture.flipY = false
    this.textures.set(name, texture)
    return texture
  }

  private async decode(texture:T.Texture, name:string) {
    // Bound CPU pressure during the camera flight, especially on phones.
    if (this.decoding>=3) await new Promise<void>(resume=>this.waiting.push(resume))
    this.decoding++
    try {
      if (!this.disposed) await this.decodeImage(texture,name)
    } finally {
      this.decoding--
      this.waiting.shift()?.()
    }
  }

  private async image(texture:T.Texture, name:string) {
    const {signal}=this.abort
    const url=local(textureBase+name)
    if (typeof createImageBitmap==='function') {
      const response=await fetch(url,{signal})
      if (!response.ok) throw new Error('纹理加载失败 '+name)
      // HTMLImageElement otherwise defers WebP decoding to the first GL
      // upload. ImageBitmap also requires the UV flip at decode time.
      return createImageBitmap(await response.blob(),{
        imageOrientation:texture.flipY?'flipY':'none',premultiplyAlpha:'none',colorSpaceConversion:'none',
      })
    }
    const image=new Image()
    image.src=url
    await image.decode()
    return image
  }

  private async decodeImage(texture:T.Texture, name:string) {
    // At city and campus scale only low mips of the tiling materials
    // are sampled. Keep signage, landmark AO and foliage at native resolution.
    const overview=this.renderer && !name.startsWith('foliage_')
    const image=await this.image(texture,overview?'overview/'+name:name)
    if (this.disposed) { if ('close' in image) image.close(); return }
    texture.image=image
    if (overview) this.detailMaps.set(name,texture)
    texture.needsUpdate=true
    this.queueUpload(texture)
  }

  // Upgrade in-place: material clones, including building sections, retain
  // the same Texture. Never upload a full-size finish during camera motion.
  async refine(still:()=>boolean, repaint:()=>void) {
    if (this.refining || !this.detailMaps.size) return
    this.refining=true
    try {
      for (const [name,texture] of this.detailMaps) {
        if (this.disposed || !still()) return
        const image=await this.image(texture,name)
        await nextFrame()
        if (this.disposed || !still()) {
          if ('close' in image) image.close()
          return
        }
        texture.dispose() // Dimensions changed. Release the old GL storage first.
        texture.image.close?.()
        texture.image=image
        texture.needsUpdate=true
        this.detailMaps.delete(name)
        const renderer=this.renderer!
        renderer.resetState()
        try { renderer.initTexture(texture) }
        finally { renderer.resetState() }
        repaint()
      }
    } finally { this.refining=false }
  }

  // Same 512 px faces, half-float radiance and mip packing as the live
  // PMREMGenerator pass. See tools/bake-daylight.mjs for regeneration.
  private async probe() {
    if (typeof DecompressionStream==='undefined') return null
    const worker=new Worker(new URL('./daylight.worker.js',import.meta.url),{type:'module'})
    const {signal}=this.abort
    const data=await new Promise<ArrayBuffer|null>(resolve=>{
      const done=(buffer:ArrayBuffer|null)=>{
        signal.removeEventListener('abort',stop)
        resolve(buffer)
      }
      const stop=()=>done(null)
      signal.addEventListener('abort',stop,{once:true})
      worker.onmessage=({data})=>done(data)
      worker.onerror=stop
      worker.postMessage(local(textureBase+'jiangnan_daylight.cubeuv.gz'))
    }).finally(()=>worker.terminate())
    if (this.disposed || data?.byteLength!==1536*2048*8) return null
    const map=new T.DataTexture(new Uint16Array(data),1536,2048,T.RGBAFormat,T.HalfFloatType)
    map.mapping=T.CubeUVReflectionMapping
    map.minFilter=map.magFilter=T.LinearFilter
    map.colorSpace=T.LinearSRGBColorSpace
    map.needsUpdate=true
    this.textures.set('daylight',map)
    const renderer=this.renderer
    if (!renderer) return map
    // Allocate once, then transfer four MiB or less per frame. Preserve the
    // full half-float source for context restoration and sharp reflections.
    const {width,height}=map.image
    const pixels=new Uint16Array(data)
    const rows=256
    map.source.dataReady=false
    try {
      for (let y=0; y<height; y+=rows) {
        await nextFrame()
        if (this.disposed) return null
        const slice=pixels.subarray(y*width*4,(y+rows)*width*4)
        const strip=new T.DataTexture(slice,width,rows,T.RGBAFormat,T.HalfFloatType)
        renderer.resetState()
        try {
          renderer.copyTextureToTexture(strip,map,null,new T.Vector2(0,y))
        } finally { renderer.resetState() }
      }
    } finally { map.source.dataReady=true }
    return map
  }

  async daylight(renderer: T.WebGLRenderer, sandbox: boolean, tier: DeviceTier) {
    if (sandbox) {
      const sky = this.texture('jiangnan_sky_day_4k.webp', true)
      sky.flipY = true
      // Map the sky hemisphere down to the horizon and blend its lower edge
      // into the same light-blue exponential haze used by the sandbox terrain.
      const geometry = new T.SphereGeometry(4000,64,40)
      const uv = geometry.getAttribute('uv')
      for (let i=0; i<uv.count; ++i) uv.setY(i,Math.max(.505,uv.getY(i)))
      const dome = new T.Mesh(geometry,new T.MeshBasicMaterial({
        map:sky, side:T.BackSide, depthWrite:false, toneMapped:false
      }))
      dome.renderOrder = -10
      dome.userData.pickable = false
      const lawnTex = this.texture('jiangnan_lawn_albedo.webp', true)
      lawnTex.repeat.set(160, 160)
      const surroundMat = new T.MeshStandardMaterial({color:'#5B7A43', map:lawnTex, roughness:.95, metalness:0})
      surroundMat.customProgramCacheKey = () => 'sandbox/surround-lawn'
      surroundMat.onBeforeCompile = shader => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          vec4 texel = texture2D(map, vMapUv);
          vec3 normTex = clamp(texel.rgb / vec3(0.072, 0.173, 0.034), 0.55, 1.50);
          diffuseColor.rgb *= mix(vec3(1.0), normTex, 0.42);
        `)
      }
      const surround = new T.Mesh(new T.PlaneGeometry(5200,5200,24,24).rotateX(-Math.PI/2), surroundMat)
      // Stay well below the -1.20m sunken lake basin so water surfaces are never occluded.
      surround.position.y = -1.45
      surround.receiveShadow = true
      surround.userData.pickable = false
      this.scene.fog = new T.FogExp2('#d4e7f7', 0.00062)
      dome.material.fog = false
      dome.material.onBeforeCompile = shader => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          #include <map_fragment>
          diffuseColor.rgb = mix(vec3(.831,.906,.969), diffuseColor.rgb, smoothstep(.505,.61,vMapUv.y));
        `)
      }
      this.scene.add(dome, surround, ...this.sandboxEnclosure(tier === 'mobile-low' ? 147 : tier === 'mobile-medium' ? 168 : 420))
    } else {
      // Delicate sky-blue aerial haze starting beyond overview midground so foreground stays vivid.
      this.scene.fog = new T.FogExp2('#d8eaf8', 0.00022)
      // Keep true geometry and baked AO. The compact path uses diffuse sky light
      // instead of uploading the half-float environment and its reflection shaders.
      if(this.compact){
        this.scene.add(new T.HemisphereLight('#e6f2ff','#d4c9b8',1.35))
        return
      }
      const probe=await this.probe().catch(()=>null)
      if (this.disposed) return
      if (probe) {
        this.scene.environment=probe
        this.scene.environmentIntensity=.56
        return
      }
    }
    const hdr = await new RGBELoader(this.manager).loadAsync(textureBase + 'jiangnan_sky_day_2k.hdr')
    if (this.disposed) { hdr.dispose(); return }
    renderer.resetState()
    const pmrem = new T.PMREMGenerator(renderer)
    try {
      this.environment = pmrem.fromEquirectangular(hdr)
      this.scene.environment = this.environment.texture
      // Balanced daylight IBL so sky fills shadowed faces cleanly while sun shadows stay crisp.
      this.scene.environmentIntensity = 0.56
    } finally {
      pmrem.dispose()
      hdr.dispose()
      renderer.resetState()
    }
  }

  /** Peripheral lush treeline (alpha-cutout leaf cards) and distant atmospheric skyline blocks. */
  private sandboxEnclosure(treeCount:number): T.Object3D[] {
    let seed = 48271
    const rand = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646 }
    // Build a 3-card crossed canopy geometry reusing the 1024px botanical foliage_camphor sprite.
    // Match glTF flipY=false UV convention (v = 1 - v) so it never conflicts with sculpted foliage_species.glb.
    const leafTex = this.texture('foliage_camphor_albedo.webp', true)
    leafTex.flipY = false
    leafTex.wrapS = leafTex.wrapT = T.ClampToEdgeWrapping
    const cardA = new T.PlaneGeometry(1, 1)
    const cardB = new T.PlaneGeometry(1, 1).rotateY(Math.PI / 3)
    const cardC = new T.PlaneGeometry(1, 1).rotateY(-Math.PI / 3)
    const pos: number[] = [], norm: number[] = [], uv: number[] = [], idx: number[] = []
    let offset = 0
    for (const g of [cardA, cardB, cardC]) {
      pos.push(...g.getAttribute('position').array)
      norm.push(...g.getAttribute('normal').array)
      const gUv = g.getAttribute('uv')
      for (let k = 0; k < gUv.count; k++) uv.push(gUv.getX(k), 1 - gUv.getY(k))
      for (const v of g.getIndex()!.array) idx.push(v + offset)
      offset += g.getAttribute('position').count
      g.dispose()
    }
    const treeGeo = new T.BufferGeometry()
    treeGeo.setAttribute('position', new T.Float32BufferAttribute(pos, 3))
    treeGeo.setAttribute('normal', new T.Float32BufferAttribute(norm, 3))
    treeGeo.setAttribute('uv', new T.Float32BufferAttribute(uv, 2))
    treeGeo.setIndex(idx)
    const treeMat = new T.MeshStandardMaterial({
      map: leafTex, alphaTest: .42, side: T.DoubleSide, roughness: .88, metalness: 0,
    })
    const placements: {x:number; y:number; z:number; sx:number; sy:number; sz:number; c:T.Color}[] = []
    const palette = ['#9BB77F', '#A9C28B', '#8AA670', '#B3C691', '#91AC78']
    for (let i = 0; i < treeCount; i++) {
      const side = i % 4
      const margin = 38 + rand() * 260
      let x = 0, z = 0
      if (side === 0) { x = -580 + rand() * 1240; z = -182 - margin }
      else if (side === 1) { x = -580 + rand() * 1240; z = 160 + margin }
      else if (side === 2) { x = -465 - margin; z = -300 + rand() * 600 }
      else { x = 525 + margin; z = -300 + rand() * 600 }
      const w = 9 + rand() * 10
      const h = 8 + rand() * 8
      placements.push({x, y: h * 0.48 - 0.35, z, sx: w, sy: h, sz: w,
        c: new T.Color(palette[Math.floor(rand() * palette.length)])})
    }
    const trees = new T.InstancedMesh(treeGeo, treeMat, placements.length)
    const dummy = new T.Object3D()
    placements.forEach((p, i) => {
      dummy.position.set(p.x, p.y, p.z)
      dummy.rotation.set(0, rand() * Math.PI * 2, 0)
      dummy.scale.set(p.sx, p.sy, p.sz)
      dummy.updateMatrix()
      trees.setMatrixAt(i, dummy.matrix)
      trees.setColorAt(i, p.c)
    })
    trees.userData.pickable = false
    trees.receiveShadow = false
    trees.castShadow = false

    // Far-distance hazy horizon city blocks dissolving softly into the blue mist
    const blockGeo = new T.BoxGeometry(1, 1, 1)
    const blockMat = new T.MeshStandardMaterial({color:'#CDDCE8', roughness:.95, metalness:0})
    const blockCount = 72
    const blocks = new T.InstancedMesh(blockGeo, blockMat, blockCount)
    for (let i = 0; i < blockCount; i++) {
      const a = (i / blockCount) * Math.PI * 2 + (rand() - 0.5) * 0.08
      const dist = 880 + rand() * 480
      const w = 26 + rand() * 46
      const d = 22 + rand() * 38
      const h = 22 + rand() * 52
      dummy.position.set(Math.cos(a) * dist + 30, h * 0.5 - 0.45, Math.sin(a) * dist * 0.72)
      dummy.rotation.set(0, rand() * Math.PI, 0)
      dummy.scale.set(w, h, d)
      dummy.updateMatrix()
      blocks.setMatrixAt(i, dummy.matrix)
    }
    blocks.userData.pickable = false
    blocks.receiveShadow = false
    blocks.castShadow = false
    this.geometries.add(treeGeo)
    this.geometries.add(blockGeo)
    this.materials.add(treeMat)
    this.materials.add(blockMat)
    return [trees, blocks]
  }

  // The map and the campus share a context. Commit only a few uploads
  // per frame, and never hold Three's GL state across an await.
  compact=false
  stream(renderer:T.WebGLRenderer, compact=false) {
    this.compact=compact
    this.renderer=renderer
  }

  private queueUpload(texture:T.Texture) {
    if (!this.renderer || this.disposed) return
    this.uploads.add(texture)
    if (!this.uploadTask) {
      this.uploadTask=this.upload(this.renderer)
      this.uploadTask.catch(()=>{})
    }
  }

  private async upload(renderer:T.WebGLRenderer) {
    while (this.uploads.size) {
      await nextFrame()
      if (this.disposed) return
      const start=performance.now()
      renderer.resetState()
      try {
        for (const tex of this.uploads) {
          renderer.initTexture(tex)
          this.uploads.delete(tex)
          if (performance.now()-start>=6) break
        }
      } finally { renderer.resetState() }
    }
    this.uploadTask=undefined
  }

  // A shadow pass uses different variants (linear render target, no fog)
  // from the normal scene. Queue one of each before polling the compiler.
  private compileShadows(renderer:T.WebGLRenderer, meshes:T.Mesh[], camera:T.Camera) {
    const variants=new Map<string,T.Mesh>()
    const originals=new Map<T.Mesh,T.Material>()
    for (const mesh of meshes) {
      if (!mesh.castShadow || !(mesh.material instanceof T.MeshStandardMaterial)) continue
      const {map,side,alphaTest}=mesh.material
      const key=[mesh.type,mesh instanceof T.BatchedMesh,mesh instanceof T.InstancedMesh,!!map,side,alphaTest].join('/')
      if (variants.has(key)) continue
      variants.set(key,mesh)
      originals.set(mesh,mesh.material)
      const depth=new T.MeshDepthMaterial({depthPacking:T.RGBADepthPacking,map,alphaTest,
        side:side===T.DoubleSide?side:side===T.FrontSide?T.BackSide:T.FrontSide})
      this.materials.add(depth)
      mesh.material=depth
    }
    const group=new T.Group()
    group.children=[...variants.values()]
    const target=new T.WebGLRenderTarget(1,1)
    const fog=this.scene.fog
    renderer.resetState()
    try {
      this.scene.fog=null
      renderer.setRenderTarget(target)
      renderer.compile(group,camera,this.scene)
    } finally {
      for (const [mesh,material] of originals) mesh.material=material
      this.scene.fog=fog
      renderer.setRenderTarget(null)
      target.dispose()
      renderer.resetState()
    }
  }

  async prepare(camera:T.Camera) {
    const renderer=this.renderer
    if (!renderer) return this.ready()
    // The campus root retains hidden source meshes for picking. Compile
    // only the meshes actually drawn, including the instanced tree variants.
    const meshes:T.Mesh[]=[]
    const external=new Set(this.textures.values())
    this.scene.traverseVisible(o=>{
      if (!(o instanceof T.Mesh)) return
      meshes.push(o)
      for (const value of Object.values(o.material)) {
        if (value instanceof T.Texture && value.image && !external.has(value))
          this.queueUpload(value)
      }
    })
    await this.ready()
    if (this.disposed) return
    const visible=new T.Group()
    if (renderer.shadowMap.enabled) {
      await nextFrame()
      if (this.disposed) return
      this.compileShadows(renderer,meshes,camera)
    }
    const gl=renderer.getContext()
    const ext=gl.getExtension('KHR_parallel_shader_compile')
    const programs=renderer.info.programs ?? []
    const compileDeadline = performance.now()+(this.compact?3000:10000)
    // A mesh reusing a program is cheap. Budget by new GPU programs so
    // several unique T1 finishes cannot occupy one camera frame together.
    for (let i=0; i<meshes.length;) {
      await nextFrame()
      if (this.disposed) return
      const base=programs.length
      // Let the map submit its own shaders between campus batches.
      if (ext && performance.now()<compileDeadline && base>=3 && !gl.getProgramParameter(programs[base-3].program,ext.COMPLETION_STATUS_KHR)
        && !gl.isContextLost()) continue
      const start=performance.now()
      renderer.resetState()
      try {
        do {
          visible.children=[meshes[i++]]
          renderer.compile(visible,camera,this.scene)
        } while (i<meshes.length && programs.length<base+2 && performance.now()-start<4)
      } finally { renderer.resetState() }
    }
    // Three's compileAsync keeps polling material properties after disposal.
    // Stop as soon as a rapid switch releases this renderer.
    // A single synchronous reflection query drains the GL command queue,
    // including programs queued after it. Wait for the *whole* batch.
    if (ext) {
      gl.flush()
      while (!this.disposed && performance.now()<compileDeadline && !gl.isContextLost() &&
        programs.some(p=>!gl.getProgramParameter(p.program,ext.COMPLETION_STATUS_KHR))) await nextFrame()
    }
    let start=performance.now()
    for (const p of programs) {
      if (this.disposed || gl.isContextLost()) return
      p.getUniforms()
      p.getAttributes()
      if (performance.now()-start>5) {
        await nextFrame()
        start=performance.now()
      }
    }
  }

  private async ready() {
    await Promise.all(this.pending)
    await this.uploadTask
  }

  private collect(root: T.Object3D, dispose = true) {
    root.traverse(object => {
      if (dispose && object instanceof T.DirectionalLight) object.shadow.dispose()
      if (dispose && object instanceof T.BatchedMesh) object.dispose()
      else if (object instanceof T.Mesh || object instanceof T.Line) {
        this.geometries.add(object.geometry)
        if (dispose && object instanceof T.InstancedMesh) object.dispose()
      }
      if (object instanceof T.Mesh || object instanceof T.Line) {
        for (const material of [object.material].flat()) this.materials.add(material)
      }
    })
  }

  private release() {
    const textures = new Set(this.textures.values())
    for (const material of this.materials) {
      for (const value of Object.values(material)) if (value instanceof T.Texture) textures.add(value)
      material.dispose()
    }
    for (const texture of textures) {
      texture.dispose()
      if (typeof ImageBitmap !== 'undefined' && texture.image instanceof ImageBitmap) texture.image.close()
    }
    for (const geometry of this.geometries) geometry.dispose()
    this.materials.clear()
    this.geometries.clear()
    this.textures.clear()
  }

  dispose() {
    if (this.disposed) return
    this.disposed = true
    this.abort.abort()
    this.uploads.clear()
    this.detailMaps.clear()
    this.renderer=undefined
    this.disposeDecoders()
    this.collect(this.scene)
    this.release()
    this.environment?.dispose()
    this.scene.environment = this.scene.background = null
    this.scene.clear()
  }
}

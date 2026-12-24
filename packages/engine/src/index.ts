import * as T from 'three'
import type { Map as LibreMap, StyleSpecification, CustomLayerInterface } from 'maplibre-gl'
import type { Campus3DEngineOptions, DeviceTier, EngineMode, EngineDiagnostics, EngineEvents, EngineEvent,
  FocusOptions, BuildingStates, SemanticLayerMode, CoverageState, OcclusionMode, FloorSliceState,
  SpatialBlueprint, SiteBlueprint } from './types.js'
import { cityView, createMap, GeoFrame, maskBuildings, showCampusPins, styleFor, view } from './map.js'
import { approachCampus, detectTier, fitFocusShadowFrustum, fitShadowFrustum, focusMap, illuminate, MapDragRig, pickInput, Sandbox } from './camera.js'
import { Buildings } from './buildings.js'
import { foliage, type TreePlacement } from './foliage.js'
import { enableRadialFog, Materials } from './materials.js'
import { json, nextFrame, Resources } from './resources.js'

export { floorPlan } from './floor-plan.js'
export type * from './types.js'
export type { BuildingHandle } from './buildings.js'
export type { TreePlacement } from './foliage.js'

const layerId = 'ucan-campus'
const demo = 'site-demo-isolated'
const full = 'position:absolute;inset:0;width:100%;height:100%;overflow:hidden;'
function panel(parent: HTMLElement, css = full) {
  const div = document.createElement('div')
  div.style.cssText = css
  parent.append(div)
  return div
}

class Site {
  assets = new Resources()
  materials = new Materials(this.assets)
  abort = new AbortController()
  renderer!: T.WebGLRenderer
  sun!: T.DirectionalLight
  camera = new T.Camera()
  sandbox?: Sandbox
  geo?: GeoFrame
  buildings?: Buildings
  campusRoot?: T.Object3D
  trees?: ReturnType<typeof foliage>
  masked = false
  orbit = false
  previous = 0
  renderCount = 0
  frameShown = false
  constructor(readonly data: SiteBlueprint, public campus: string) {}
}

export class Campus3DEngine {
  readonly ready: Promise<void>
  private readonly options: Campus3DEngineOptions
  private readonly tier: DeviceTier
  private readonly reduced: boolean
  private readonly root: HTMLElement
  private readonly mapDiv: HTMLElement
  private readonly overlay: HTMLElement
  private readonly observer: ResizeObserver
  private readonly lifetime = new AbortController()
  private readonly blueprint: Promise<SpatialBlueprint>
  private readonly listeners = new Map<EngineEvent,Set<(payload:never)=>void>>()
  private data!: SpatialBlueprint
  private map?: LibreMap
  private mapRig?: MapDragRig
  private style?: StyleSpecification
  private mapReady?: Promise<LibreMap>
  private site?: Site
  private mode: EngineMode = 'city'
  private generation = 0
  private month = ''
  private semantic: SemanticLayerMode = 'original'
  private legend: CoverageState[] | null = null
  private occlusion: OcclusionMode = 'none'
  private states: BuildingStates = {}
  private stateLayer: SemanticLayerMode = 'original'
  private fps = 0
  private idleTimer?: number
  private sampled = 0
  private animation = 0
  private renderScheduled = false
  private rendering = false

  constructor(options: Campus3DEngineOptions)
  constructor(container: HTMLElement, options?: Omit<Campus3DEngineOptions,'container'>)
  constructor(input: HTMLElement | Campus3DEngineOptions, options: Omit<Campus3DEngineOptions,'container'> = {}) {
    this.options = 'container' in input ? input : {...options,container:input}
    const {container,deviceTier,reducedMotion,initialMode,blueprintUrl} = this.options
    this.tier = deviceTier && deviceTier !== 'auto' ? deviceTier : detectTier(container)
    this.reduced = reducedMotion ?? matchMedia('(prefers-reduced-motion: reduce)').matches
    this.root = panel(container,full+'position:relative;isolation:isolate;background:#d8ecfa;')
    this.root.className = 'ucan-engine'
    this.mapDiv = panel(this.root)
    this.overlay = panel(this.root,full+'pointer-events:none;z-index:2;font:600 13px/1.4 system-ui,sans-serif;')
    const css = document.createElement('style')
    css.textContent = `
      .ucan-engine canvas {display:block;touch-action:none;outline:0}
      .ucan-engine .maplibregl-canvas-container {touch-action:none}
      .ucan-engine .maplibregl-canvas {position:absolute;top:0;left:0}
      .ucan-engine .maplibregl-ctrl-bottom-right {position:absolute;right:0;bottom:0;z-index:1}
      .ucan-engine .maplibregl-ctrl-attrib {background:#ffffffd9;padding:2px 6px;font:11px/16px sans-serif}
      .ucan-engine .maplibregl-ctrl-attrib:not(.maplibregl-compact) summary {display:none}
      .ucan-engine .maplibregl-ctrl-attrib-inner {display:block}
      .ucan-engine [hidden] {display:none!important}`
    this.root.prepend(css)
    this.observer = new ResizeObserver(() => this.resize())
    this.observer.observe(this.root)
    const {signal} = this.lifetime
    window.addEventListener('keydown',e => {
      if (e.key !== 'Escape' || !this.site || e.defaultPrevented) return
      if (this.occlusion === 'isolate_selected') this.setOcclusionMode('none')
      else this.resetView()
    },{signal})
    this.blueprint = json<SpatialBlueprint>(blueprintUrl ?? '/data/spatial/spatial_blueprint.json',signal)
      .then(data => this.data = data)
    this.ready = initialMode === 'isolated_sandbox' ? this.enterIsolatedDemo() : this.flyToCity()
    this.ready.catch(this.error)
  }

  on<K extends EngineEvent>(event: K, callback: (payload:EngineEvents[K])=>void): () => void {
    const list = this.listeners.get(event) ?? new Set()
    this.listeners.set(event,list)
    list.add(callback)
    return () => { list.delete(callback) }
  }
  private emit<K extends EngineEvent>(name: K, payload: EngineEvents[K]) {
    this.listeners.get(name)?.forEach(cb => cb(payload as never))
  }
  private error = (reason: unknown) => {
    if (this.lifetime.signal.aborted) return
    const error = reason instanceof Error ? reason : new Error(String(reason))
    if (this.listeners.get('error')?.size) this.emit('error',error)
    else console.error(error)
  }
  private get ratio() {
    if (!this.options.compact) return Math.min(devicePixelRatio || 1,1.5)
    const pixels = Math.max(1,this.options.container.clientWidth*this.options.container.clientHeight)
    return Math.min(devicePixelRatio || 1,1.1,Math.sqrt(1900000/pixels))
  }
  private duration(value: number) { return this.reduced ? 0 : value }
  private isAnimating(site: Site) {
    return (site.sandbox ? site.sandbox.active : site.orbit) || !!site.buildings?.isAnimating || !!site.buildings?.shadowDirty
  }
  private invalidate() {
    const site = this.site
    if (!site?.buildings) return
    if (site.sandbox) {
      if (this.renderScheduled || this.rendering) return
      this.renderScheduled = true
      this.animation = requestAnimationFrame(now => {
        this.renderScheduled = false
        if (site !== this.site) return
        this.rendering = true
        try { this.render(site, now) } finally { this.rendering = false }
        if (this.isAnimating(site)) this.invalidate()
        else site.previous = 0
      })
    } else {
      this.map?.triggerRepaint()
    }
  }

  private async initMap() {
    const {signal} = this.lifetime
    this.style = await styleFor(this.options,signal)
    signal.throwIfAborted()
    const map = this.map = createMap(this.mapDiv,this.style,this.data,this.ratio,this.reduced,pin => {
      this.emit('campusClick',pin)
      if (this.options.autoEnterOnPin !== false && pin.available && pin.campusId) this.enterSite(pin.siteId,pin.campusId,this.month).catch(this.error)
    },this.error,hovered => this.mapRig?.setHover(hovered),this.options.compact)
    this.mapRig = new MapDragRig(map,this.reduced,signal,() => {
      if (this.site) this.site.orbit = false
    })
    map.on('move',() => {
      if (this.mode === 'isolated_sandbox') return
      const {lng,lat} = map.getCenter()
      this.emit('cameraChange',{mode:this.mode,center:[lng,lat,map.getCameraTargetElevation()],
        bearing:map.getBearing(),pitch:map.getPitch()})
    })
    map.on('render',() => { if (this.mode === 'city') this.sample(performance.now()) })
    await new Promise<void>((resolve,reject) => {
      const cancel = () => reject(signal.reason)
      signal.addEventListener('abort',cancel,{once:true})
      map.once('load',() => { signal.removeEventListener('abort',cancel); resolve() })
    })
    return map
  }
  private async showMap() {
    this.mapDiv.style.visibility = 'visible'
    const map = await (this.mapReady ??= this.initMap().catch(e => {
      this.mapReady = undefined
      throw e
    }))
    map.resize()
    return map
  }
  private obsolete(id: number) { return this.lifetime.signal.aborted || id !== this.generation }

  async flyToCity() {
    const id = ++this.generation
    await this.blueprint
    if (this.obsolete(id)) return
    const initial = !this.mapReady
    this.clearSite()
    const map = await this.showMap()
    if (this.obsolete(id)) return
    if (!initial) {
      this.mapRig?.stop()
      map.flyTo({...cityView(this.data,this.mapDiv),duration:this.duration(1350)})
    }
  }

  async enterSite(siteId: string, campusId: string, month: string) {
    if (siteId === demo) return this.enterIsolatedDemo(campusId,month)
    return this.load(siteId,campusId,month)
  }
  async enterIsolatedDemo(zoneCampusId = 'east-demo', month = this.month) {
    return this.load(demo,zoneCampusId,month)
  }

  private async load(siteId: string, campus: string, month: string) {
    const id = ++this.generation
    const data = await this.blueprint
    if (this.obsolete(id)) return
    const meta = data.sites[siteId]
    if (!meta || !data.campuses.some(c => c.campus_id === campus && c.site_id === siteId)) {
      if (this.site && !this.site.buildings) this.clearSite()
      throw new Error('校区与校址不匹配 ' + campus)
    }
    if (this.site?.data === meta && this.site.buildings) {
      await this.switchColocatedCampus(campus,month)
      return
    }
    this.clearSite()
    const sandbox = meta.is_isolated_demo
    if (!sandbox) await this.showMap()
    if (this.obsolete(id)) return
    const site = this.site = new Site(meta,campus)
    this.resetSample()
    this.mode = sandbox ? 'isolated_sandbox' : 'site'
    this.month = month
    try {
      if (this.map) showCampusPins(this.map,false)
      if (sandbox) this.startSandbox(site)
      else this.startGeo(site)
      const renderTier = this.options.compact && !sandbox ? 'mobile-medium' : this.tier
      // Keep the campus meshes and medium foliage in compact mode without baking a shadow atlas.
      site.sun = illuminate(site.renderer,site.assets.scene,this.options.compact && !sandbox ? 'mobile-low' : this.tier,sandbox)
      this.resize()
      const siteModels: Record<string, string> = {
        'site-henau-longzihu': 'henau-longzihu',
        'site-huel-zhengdong': 'huel-zhengdong',
      }
      const filename = this.options.modelNames?.[siteId] ??
        (sandbox ? 'demo-isolated' : siteModels[siteId] ?? siteId)
      const path = '/assets/models/' + encodeURIComponent(filename)
      let nextLandmark=Promise.resolve()
      const landmarks = json<Record<string,string[]>>('/assets/models/landmarks/manifest.json',site.abort.signal)
        .then(manifest=>Promise.all((manifest[siteId] ?? []).map(async buildingId=>{
          try {
            if (!sandbox) {
              nextLandmark=nextLandmark.then(nextFrame)
              await nextLandmark
              site.abort.signal.throwIfAborted()
            }
            const scene=await site.assets.model('/assets/models/landmarks/'+encodeURIComponent(buildingId)+'.glb',false)
            return {buildingId,scene}
          } catch { return null }
        })),()=>[])
      if (!sandbox) {
        site.assets.stream(site.renderer,this.options.compact)
        site.materials.preloadCampus()
      }
      const progress=(phase:string)=>{if(!this.obsolete(id)&&!sandbox)this.emit('siteLoading',{siteId,phase})}
      progress('读取楼栋与地标')
      const [root, trees, loaded, speciesRoot] = await Promise.all([
        site.assets.model(path+'.glb'),
        json<TreePlacement[] | {trees:TreePlacement[]}>(path+'.trees.json',site.abort.signal),
        landmarks,
        site.assets.model('/assets/models/foliage_species.glb', false).catch(() => null),
        site.assets.daylight(site.renderer,sandbox,this.tier)
      ])
      if (this.obsolete(id)) return
      progress('组装三维楼栋')
      if (loaded.length) {
        for (const item of loaded) {
          if (!item) continue
          const targetName = 'BLDG__' + item.buildingId
          const placeholder = root.getObjectByName(targetName)
          if (placeholder) placeholder.removeFromParent()
          const heroNode = item.scene.getObjectByName(targetName) ?? item.scene.children[0]
          if (heroNode) { heroNode.userData.sculpted = true; root.add(heroNode) }
        }
      }
      site.assets.disposeDecoders()
      if (site.geo) {
        await nextFrame()
        if (this.obsolete(id)) return
      }
      const buildings = new Buildings(site.assets.scene,root,meta,site.materials,this.overlay,
        buildingId => this.pickBuilding(site,buildingId),this.reduced,this.tier.startsWith('mobile'),
        (buildingId,floorId) => this.emit('floorSelect',{buildingId,floorId}))
      if (site.geo) {
        await nextFrame()
        if (this.obsolete(id)) return
      }
      await buildings.assemble(root,site.abort.signal)
      site.campusRoot = root
      site.trees = foliage(site.assets,Array.isArray(trees) ? trees : trees.trees, meta, renderTier, speciesRoot)
      enableRadialFog(site.assets.scene, sandbox ? 180 : 620)
      progress('准备材质与图层')
      await site.assets.prepare(site.camera)
      if (this.obsolete(id)) return
      if (site.renderer.shadowMap.enabled) fitShadowFrustum(site.sun,root,sandbox)
      // Bake static shadows before the first visible frame, after leaf alpha
      // maps and depth shaders are ready. The isolated renderer owns its pass.
      if (site.geo && site.renderer.shadowMap.enabled) {
        await nextFrame()
        if (this.obsolete(id)) return
        site.assets.scene.updateMatrixWorld()
        site.renderer.resetState()
        try { site.renderer.shadowMap.render([site.sun],site.assets.scene,site.camera) }
        finally { site.renderer.resetState() }
        await nextFrame()
        if (this.obsolete(id)) return
      }
      site.buildings = buildings
      if (site.geo) buildings.resize(this.root.clientWidth,this.root.clientHeight)
      else this.resize()
      site.renderer.shadowMap.needsUpdate = sandbox
      buildings.shadowDirty = sandbox
      buildings.setScope(this.zone(site)?.service_buildings)
      buildings.semantic(this.semantic)
      buildings.legend(this.legend)
      buildings.occlusion(this.occlusion)
      buildings.apply(this.states)
      this.input(site)
      if (site.sandbox) {
        this.overview(site,0)
        this.invalidate()
      } else this.map!.triggerRepaint()
      this.notifyReady(site)
    } catch (e) {
      if (this.obsolete(id)) return
      this.clearSite()
      throw e
    }
  }
  private startSandbox(site: Site) {
    this.map?.stop()
    this.mapDiv.style.visibility = 'hidden'
    const renderer = site.renderer = new T.WebGLRenderer({antialias:this.tier !== 'mobile-low'})
    renderer.domElement.style.cssText = full
    this.root.insertBefore(renderer.domElement,this.overlay)
    const sandbox = site.sandbox = new Sandbox(renderer.domElement,() => {
      const c = site.sandbox?.controls
      if (c) this.emit('cameraChange',{mode:this.mode,center:c.target.toArray(),
        pitch:T.MathUtils.radToDeg(c.getPolarAngle()),bearing:-T.MathUtils.radToDeg(c.getAzimuthalAngle())})
      this.invalidate()
    },this.reduced)
    site.camera = sandbox.camera
    if (new URLSearchParams(location.search).get('debug') !== '1') return
    const tag = panel(this.overlay,'position:absolute;bottom:8px;left:8px;padding:4px 9px;border-radius:6px;color:white;background:#143047c9;')
    tag.className = 'ucan-sandbox-tag'
    tag.textContent = '隔离测试库 · 虚构业务沙盘'
  }
  private startGeo(site: Site) {
    const map = this.map!
    this.overlay.hidden = true
    const frame = site.geo = new GeoFrame(site.data)
    const campusLayer: CustomLayerInterface = {
      id:layerId,type:'custom',renderingMode:'3d',
      onAdd:(_,gl) => {
        if (site.renderer) return
        site.renderer = new T.WebGLRenderer({canvas:map.getCanvas(),context:gl as WebGL2RenderingContext,alpha:true})
      },
      render:(_,args) => {
        if (site !== this.site || !site.buildings) return
        const visible = map.getZoom() >= 14.5
        if (visible !== site.masked) {
          const leftCampus = !visible && site.masked
          maskBuildings(map,this.style!,visible ? site.data : undefined)
          site.masked = visible
          if (leftCampus && site.buildings.selected) {
            this.resetMapControls(false)
            this.clearSelection(site)
          }
        }
        this.overlay.hidden = !visible
        if (!visible) return
        // MapLibre may idle immediately after a render. Show a complete first
        // frame without making readiness depend on an extra animation frame.
        frame.project(args,site.camera)
        site.renderer.resetState()
        try {
          site.renderer.setViewport(0,0,map.getCanvas().width,map.getCanvas().height)
          this.render(site,performance.now())
        } finally {
          site.renderer.resetState()
        }
        if (this.isAnimating(site)) map.triggerRepaint()
        else site.previous = 0
      }
    }
    map.addLayer(campusLayer)
    // MapLibre serializes the style on context loss but drops custom layers.
    // Three restores its own renderer. Keep the original scene and camera.
    const interrupted=()=>{
      if (site!==this.site) return
      site.frameShown=false
      this.emit('siteInterrupted',{siteId:site.data.site_id})
    }
    const reconnect=()=>{
      if (site!==this.site || site.abort.signal.aborted) return
      if (!map.getLayer(layerId)) map.addLayer(campusLayer)
      site.renderer.shadowMap.needsUpdate = true
      if (site.buildings) site.buildings.shadowDirty = true
      site.masked = map.getZoom()>=14.5
      maskBuildings(map,this.style!,site.masked ? site.data : undefined)
      showCampusPins(map,false)
      if (!site.masked) this.overview(site,0)
      map.triggerRepaint()
    }
    const restored=()=>{
      if (map.isStyleLoaded()) requestAnimationFrame(reconnect)
      else map.once('style.load', reconnect)
    }
    map.on('webglcontextlost',interrupted)
    map.on('webglcontextrestored',restored)
    site.abort.signal.addEventListener('abort',()=>{
      map.off('style.load',reconnect)
      map.off('webglcontextlost',interrupted)
      map.off('webglcontextrestored',restored)
    },{once:true})
    const overviewZoom=site.data.camera_presets?.campus_overview.zoom ?? 16
    const closeUp=()=>site === this.site && !!site.buildings && !map.isMoving()
      && !this.mapRig?.active && !this.isAnimating(site) && map.getZoom()>overviewZoom+.25
    // Keep native GLB signs, AO and geometry. Opt into the full detail
    // maps explicitly as they add up to 320 MiB before GPU upload.
    const onIdle=()=>{
      if (this.options.compact) return
      if (closeUp()) void site.assets.refine(closeUp,()=>map.triggerRepaint()).catch(reason=>{
        if (site === this.site) this.error(reason)
      })
    }
    map.on('idle',onIdle)
    site.abort.signal.addEventListener('abort',()=>map.off('idle',onIdle),{once:true})
    this.overview(site,this.options.compact?620:1500,true)
  }

  private render(site: Site, now: number) {
    const delta = site.previous ? Math.min(.1,(now-site.previous)/1000) : 0
    site.previous = now
    if (site.sandbox) site.sandbox.update(now,delta)
    if (site.orbit && this.map && !this.map.isMoving()) this.map.setBearing(this.map.getBearing()+delta*10)
    const active = site.sandbox ? site.sandbox.orbiting : site.orbit
    site.materials.animate(this.reduced ? 0 : now/1000)
    site.trees?.update(site.camera.position)
    site.buildings!.update(site.camera,now,active)
    if (site.buildings!.shadowDirty) {
      site.renderer.shadowMap.needsUpdate = true
      site.buildings!.shadowDirty = false
    }
    site.renderer.render(site.assets.scene,site.camera)
    // The scene graph can be ready while the basemap is still visible.
    if (!site.frameShown && !site.renderer.getContext().isContextLost()) {
      site.frameShown = true
      if (site === this.site) this.emit('siteVisible',{siteId:site.data.site_id})
    }
    site.renderCount++
    this.sample(now)
  }

  private input(site: Site) {
    const buildings = site.buildings!
    const canvas = site.renderer.domElement
    let picked = false
    // Touch browsers can retarget a synthetic click to a toolbar or drawer
    // that moved under the finger when pointerup changed the selection.
    canvas.addEventListener('touchend',event => {
      if (picked && event.cancelable) event.preventDefault()
    },{signal:site.abort.signal,passive:false})
    const hover = (buildingId:string|null) => {
      if (buildings.hover(buildingId)) {
        if (site.sandbox) site.sandbox.setHover(!!buildingId)
        else this.mapRig?.setHover(!!buildingId)
        this.emit('buildingHover',{buildingId})
        this.invalidate()
      }
    }
    pickInput(canvas,site.abort.signal,(x,y,tap) => {
      if (site.geo && !site.masked) return
      if (!tap && this.tier.startsWith('mobile')) return
      const {ids,floorId} = buildings.pick(x,y,site.camera)
      if (!tap) return hover(ids[0] ?? null)
      if (!ids.length) return
      picked = true
      // A fast second tap belongs to the model, not MapLibre's double-tap zoom.
      const zoom = site.geo && this.map?.doubleClickZoom
      if (zoom?.isEnabled()) {
        zoom.disable()
        requestAnimationFrame(() => zoom.enable())
      }
      if (floorId) {
        this.emit('floorSelect',{buildingId:ids[0],floorId})
        return
      }
      // The clock and porticos are part of the selected site, but they
      // have no floor of their own. A tap must not pick a building behind.
      if (buildings.selected?.sections && ids[0]===buildings.selected.buildingId) return
      if (ids.length > 1 && ids[0] !== buildings.selected?.buildingId)
        this.emit('candidatePick',{buildingIds:ids,x,y})
      this.pickBuilding(site,ids[0])
    },() => hover(null),() => site.sandbox ? site.sandbox.busy : !!this.mapRig?.moving,() => {
      picked = false
      site.orbit = false
    })
  }

  private zone(site: Site) { return site.data.zones?.find(z => z.campus_id === site.campus) }
  private notifyReady(site: Site) {
    this.emit('siteReady',{siteId:site.data.site_id,campusId:site.campus,month:this.month,mode:this.mode})
  }
  async switchColocatedCampus(campusId: string, month: string) {
    const site = this.site
    if (!site?.buildings || !this.data.campuses.some(c => c.site_id === site.data.site_id && c.campus_id === campusId))
      throw new Error('当前校址无此业务档案 ' + campusId)
    const old = this.zone(site)
    site.campus = campusId
    this.month = month
    this.states = {}
    const zone = this.zone(site)
    site.buildings.setScope(zone?.service_buildings)
    if ((old?.colocated_with ?? old?.campus_id) !== (zone?.colocated_with ?? zone?.campus_id)) this.resetView()
    this.invalidate()
    this.notifyReady(site)
  }

  // Only direct picks toggle selection. Camera presets and list navigation
  // can refocus the current building without closing its detail panel.
  private pickBuilding(site: Site, buildingId: string) {
    if (site.buildings?.selected?.buildingId !== buildingId) {
      void this.focusBuilding(buildingId)
      return
    }
    if (site.geo) {
      this.mapRig?.stop()
      this.map?.stop()
      this.resetMapControls(true)
    }
    site.sandbox?.release()
    this.clearSelection(site)
  }

  async focusBuilding(buildingId: string, opts: FocusOptions = {}) {
    const site = this.site
    const b = site?.buildings?.all.get(buildingId)
    if (!b || !site?.buildings) return
    const changed = site.buildings.selected !== b
    site.buildings.select(b)
    if (changed && site.renderer.shadowMap.enabled && site.campusRoot) {
      fitFocusShadowFrustum(site.sun, b.bounds, site.campusRoot, !!site.sandbox)
      site.buildings.shadowDirty = true
    }
    const angle = opts.angle ?? 'auto'
    const orbit = !!opts.orbit && !this.reduced
    if (site.sandbox) site.sandbox.building(b,angle,this.duration(760),orbit)
    else if (site.geo && this.map) {
      this.mapRig?.stop()
      this.mapRig?.setBuildingFocused(true)
      focusMap(this.map,site.geo,b,angle,this.duration(800),!!b.slice?.to)
      site.orbit = orbit
    }
    this.invalidate()
    if (changed) this.emit('buildingSelect',{buildingId})
  }

  private overview(site: Site, duration: number, entering=false) {
    if (site.sandbox) {
      const zone = this.zone(site)
      const preset = (zone?.camera_presets ?? site.data.zones?.find(z => z.campus_id === zone?.colocated_with)?.camera_presets)?.overview
      if (preset) site.sandbox.overview(preset,this.duration(duration))
    } else if (this.map && site.data.camera_presets) {
      this.mapRig?.stop()
      this.resetMapControls(false)
      const target=view(site.data.camera_presets.campus_overview)
      if (entering && this.options.compact) this.map.jumpTo(target)
      else if (entering && !this.reduced) approachCampus(this.map,target,duration,()=>!!site.buildings)
      else this.map.flyTo({...target,duration:this.duration(duration)})
    }
  }
  private resetMapControls(smoothPadding = false) {
    this.mapRig?.setBuildingFocused(false)
    this.map?.setMaxZoom(23)
    this.map?.setCenterClampedToGround(true)
    if (!this.map) return
    const p = this.map.getPadding()
    const padded = !!(p.top || p.bottom || p.left || p.right)
    if (smoothPadding && padded && !this.reduced) {
      this.map.easeTo({padding:{top:0,bottom:0,left:0,right:0},duration:this.duration(260)})
    } else if (padded) {
      this.map.setPadding({top:0,bottom:0,left:0,right:0})
    }
  }
  private clearSelection(site: Site) {
    site.orbit = false
    this.setOcclusionMode('none')
    const selected = site.buildings?.selected
    site.buildings?.select(null)
    if (selected && site.renderer.shadowMap.enabled && site.campusRoot && site.buildings) {
      fitShadowFrustum(site.sun, site.campusRoot, !!site.sandbox)
      site.buildings.shadowDirty = true
    }
    if (site.buildings?.hover(null)) {
      if (site.sandbox) site.sandbox.setHover(false)
      else this.mapRig?.setHover(false)
      this.emit('buildingHover',{buildingId:null})
    }
    this.invalidate()
    if (selected) this.emit('buildingSelect',{buildingId:null})
  }
  resetView() {
    const site = this.site
    if (!site) { void this.flyToCity(); return }
    this.clearSelection(site)
    this.overview(site,780)
  }
  setTopDownView() { this.orient(true) }
  setNorthUp() { this.orient(false) }
  private orient(top:boolean) {
    if (this.site) this.site.orbit = false
    this.mapRig?.stop()
    if (this.site?.sandbox) this.site.sandbox.orient(top,this.duration(550))
    else this.map?.easeTo({...(top ? {pitch:0} : {bearing:0}),duration:this.duration(550)})
    this.invalidate()
  }
  setSemanticLayer(mode: SemanticLayerMode) {
    if (this.stateLayer !== mode && this.stateLayer !== 'original' && mode !== 'original') this.applyBuildingStates({})
    if (mode !== 'original') this.stateLayer = mode
    this.semantic = mode
    this.site?.buildings?.semantic(mode)
    this.invalidate()
  }
  applyBuildingStates(states: BuildingStates) {
    this.states = states
    this.stateLayer = this.semantic
    this.site?.buildings?.apply(states)
    this.invalidate()
  }
  setLegendFilter(allowedStates: CoverageState[] | null, ids?: string[]) {
    this.legend = allowedStates
    this.site?.buildings?.legend(allowedStates,ids)
    this.invalidate()
  }
  setOcclusionMode(mode: OcclusionMode) {
    this.occlusion = mode
    this.site?.buildings?.occlusion(mode)
    this.invalidate()
  }
  setFloorSlice(buildingId: string, state: FloorSliceState) {
    const site = this.site
    const b = site?.buildings?.all.get(buildingId)
    if (!site?.buildings || !b || (!b.plan && !b.meta?.g07_slice_authorized)) return
    if (state.exploded && site.buildings.selected !== b) void this.focusBuilding(buildingId)
    if (site.buildings.selected !== b) return
    if (state.exploded !== !!b.slice?.to) {
      site.orbit = false
      if (site.geo && this.map) focusMap(this.map,site.geo,b,'auto',this.duration(700),state.exploded)
      if (site.sandbox) {
        if (state.exploded) site.sandbox.slice(b,this.duration(700))
        else site.sandbox.building(b,'auto',this.duration(700),false)
      }
    }
    site.buildings.slice(buildingId,state)
    this.invalidate()
  }
  setTimelineMonth(month: string) {
    if (month !== this.month) { this.month = month; this.applyBuildingStates({}) }
  }

  private resetSample() {
    clearTimeout(this.idleTimer)
    this.fps = this.sampled = 0
  }
  private sample(now: number) {
    const dt = now - this.sampled
    this.fps = this.sampled && dt > 0 ? Math.round(1000/dt) : 0
    this.sampled = now
    clearTimeout(this.idleTimer)
    this.idleTimer = window.setTimeout(() => {
      this.resetSample()
      this.emit('metrics',this.getDiagnostics())
    },150)
    if (this.fps) this.emit('metrics',this.getDiagnostics())
  }
  getDiagnostics(): EngineDiagnostics {
    const site = this.site
    const info = site?.renderer?.info
    return {mode:this.mode,activeSiteId:site?.data.site_id ?? null,activeCampusId:site?.campus ?? null,
      fps:this.fps, idle:!this.sampled,drawCalls:info?.render.calls ?? 0,triangles:info?.render.triangles ?? 0,
      geometries:info?.memory.geometries ?? 0,textures:info?.memory.textures ?? 0,
      buildingCount:site?.buildings?.all.size ?? 0,treeCount:site?.trees?.count ?? 0,deviceTier:this.tier,
      renderCount:site?.renderCount ?? 0}
  }
  resize() {
    const w = Math.max(1,this.root.clientWidth), h = Math.max(1,this.root.clientHeight)
    this.site?.buildings?.resize(w,h)
    if (this.site?.sandbox) {
      const {renderer,sandbox} = this.site
      renderer.setPixelRatio(this.ratio)
      renderer.setSize(w,h,false)
      sandbox.camera.aspect = w/h
      sandbox.camera.updateProjectionMatrix()
      this.invalidate()
    } else if (this.map) {
      if (this.map.getPixelRatio() !== this.ratio) this.map.setPixelRatio(this.ratio)
      this.map.resize()
    }
  }
  private clearSite() {
    const site = this.site
    if (!site) return
    this.site = undefined
    cancelAnimationFrame(this.animation)
    this.renderScheduled = false
    site.abort.abort()
    site.sandbox?.controls.dispose()
    if (site.geo && this.map && this.map.style) {
      if (this.map.getLayer(layerId)) this.map.removeLayer(layerId)
      if (site.masked) maskBuildings(this.map,this.style!)
      this.mapRig?.stop()
      this.mapRig?.setHover(false)
      this.resetMapControls(false)
    }
    if (this.map?.style) showCampusPins(this.map,true)
    site.assets.dispose()
    site.renderer?.dispose()
    if (site.sandbox) {
      site.renderer.forceContextLoss()
      site.renderer.domElement.remove()
    }
    this.overlay.replaceChildren()
    this.overlay.hidden = false
    this.overlay.style.opacity = ''
    this.mapDiv.style.visibility = 'visible'
    this.mode = 'city'
    this.states = {}
    this.occlusion = 'none'
    this.resetSample()
  }
  disposeSite() {
    ++this.generation
    this.clearSite()
  }
  dispose() {
    if (this.lifetime.signal.aborted) return
    this.lifetime.abort()
    this.resetSample()
    this.observer.disconnect()
    this.disposeSite()
    this.map?.remove()
    this.map = undefined
    this.mapRig = undefined
    this.mapReady = undefined
    this.listeners.clear()
    this.root.remove()
  }
}

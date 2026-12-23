import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import maplibre, { type FlyToOptions, type Map as LibreMap } from 'maplibre-gl'
import type { CameraAngle, DeviceTier, SandboxPreset } from './types.js'
import type { BuildingHandle } from './buildings.js'
import { PAN_INERTIA, type GeoFrame } from './map.js'

export function detectTier(container: HTMLElement): DeviceTier {
  const mobile = matchMedia('(pointer: coarse)').matches || (container.clientWidth || innerWidth) < 740
  const gl = document.createElement('canvas').getContext('webgl2')
  const ext = gl?.getExtension('WEBGL_debug_renderer_info')
  const gpu = gl && ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : ''
  const low = !gl || gl.getParameter(gl.MAX_TEXTURE_SIZE) < 8192 || /SwiftShader|llvmpipe|Mali-G5|Adreno.*5\d\d/i.test(gpu)
    || navigator.hardwareConcurrency <= 4 || (devicePixelRatio >= 3 && navigator.hardwareConcurrency <= 6)
  gl?.getExtension('WEBGL_lose_context')?.loseContext()
  return mobile ? low ? 'mobile-low' : 'mobile-medium' : low ? 'desktop-medium' : 'desktop-high'
}

// Crisp golden late-morning sunlight: 33.5° elevation (polar 56.5°), SSE azimuth 140° (theta 40°).
export const SUN_DIR = new T.Vector3()
  .setFromSphericalCoords(1, T.MathUtils.degToRad(56.5), T.MathUtils.degToRad(40))
  .normalize()

export function shadowResolution(tier: DeviceTier) {
  return tier === 'desktop-high' ? 4096 : tier === 'desktop-medium' ? 2048 : tier === 'mobile-medium' ? 1024 : 0
}

export function illuminate(renderer: T.WebGLRenderer, scene: T.Scene, tier: DeviceTier, sandbox: boolean) {
  renderer.toneMapping = T.AgXToneMapping
  renderer.toneMappingExposure = 1.05
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.autoClear = sandbox
  const mapSize = shadowResolution(tier)
  renderer.shadowMap.enabled = mapSize > 0
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.shadowMap.autoUpdate = false
  renderer.shadowMap.needsUpdate = true
  // Align HDRI sun spot (azimuth 73.8° in equirect) with SUN_DIR (50.0° in XZ).
  scene.environmentRotation.set(0, T.MathUtils.degToRad(23.8), 0)
  const sun = new T.DirectionalLight('#FFF1D8', 3.65)
  sun.position.copy(SUN_DIR).multiplyScalar(1450)
  sun.castShadow = renderer.shadowMap.enabled
  if (mapSize > 0) sun.shadow.mapSize.setScalar(mapSize)
  sun.shadow.normalBias = mapSize >= 4096 ? 0.05 : 0.075
  sun.shadow.bias = -0.00018
  const r = sandbox ? 460 : 720
  Object.assign(sun.shadow.camera, {left:-r,right:r,top:r,bottom:-r,near:50,far:2800})
  sun.shadow.camera.updateProjectionMatrix()
  // Crisp cool-blue sky fill + warm stone bounce with ~4.8:1 sunlit contrast ratio.
  scene.add(new T.HemisphereLight('#A8D4FF', '#B8AA92', 0.38), sun, sun.target)
  return sun
}

export function fitShadowFrustum(sun: T.DirectionalLight, root: T.Object3D, sandbox: boolean) {
  const box = new T.Box3().setFromObject(root)
  if (box.isEmpty()) return
  const center = box.getCenter(new T.Vector3())
  sun.target.position.copy(center)
  sun.position.copy(center).addScaledVector(SUN_DIR, sandbox ? 1000 : 1600)
  // Fit each axis in light space. A square based on the ground diagonal
  // wastes much of the map along the foreshortened direction.
  const lightView = new T.Matrix4().lookAt(sun.position, center, sun.up)
    .setPosition(sun.position).invert()
  const {min, max} = box.applyMatrix4(lightView)
  const pad = 12
  Object.assign(sun.shadow.camera, {
    left: min.x-pad, right: max.x+pad, top: max.y+pad, bottom: min.y-pad,
    near: Math.max(1,-max.z-pad), far: -min.z+pad,
  })
  sun.shadow.normalBias = sun.shadow.mapSize.x >= 4096 ? 0.05 : 0.075
  sun.shadow.bias = -0.00018
  sun.shadow.camera.updateProjectionMatrix()
  sun.target.updateMatrixWorld()
  sun.updateMatrixWorld()
}

/** Tighten shadow frustum around a focused building for crisp ~5-20 cm close-up shadows
 * while retaining full-campus depth (near/far) so upwind towers never clip out. */
export function fitFocusShadowFrustum(sun: T.DirectionalLight, targetBounds: T.Box3, root: T.Object3D, sandbox: boolean) {
  const fullBox = new T.Box3().setFromObject(root)
  if (fullBox.isEmpty() || targetBounds.isEmpty()) return
  const center = targetBounds.getCenter(new T.Vector3())
  const radius = targetBounds.getBoundingSphere(new T.Sphere()).radius
  const margin = Math.max(115, radius * 4.2)
  const focusBox = targetBounds.clone().expandByScalar(margin).intersect(fullBox)
  if (focusBox.isEmpty()) return
  sun.target.position.copy(center)
  sun.position.copy(center).addScaledVector(SUN_DIR, sandbox ? 1000 : 1600)
  const lightView = new T.Matrix4().lookAt(sun.position, center, sun.up)
    .setPosition(sun.position).invert()
  const fullLight = fullBox.clone().applyMatrix4(lightView)
  const focusLight = focusBox.applyMatrix4(lightView)
  const pad = 8
  Object.assign(sun.shadow.camera, {
    left: focusLight.min.x-pad, right: focusLight.max.x+pad,
    top: focusLight.max.y+pad, bottom: focusLight.min.y-pad,
    near: Math.max(1, -fullLight.max.z-pad), far: -fullLight.min.z+pad,
  })
  sun.shadow.normalBias = sun.shadow.mapSize.x >= 4096 ? 0.018 : 0.032
  sun.shadow.bias = -0.00009
  sun.shadow.camera.updateProjectionMatrix()
  sun.target.updateMatrixWorld()
  sun.updateMatrixWorld()
}

const headings = {front:0,back:180,left:90,right:-90,top:0,auto:-20}
const enu = ([x,y,z]: number[]) => new T.Vector3(x,z,-y)

// Stay on MapLibre's geographic flight path. If geometry is late, ease
// into the approach instead of parking on the flat map until it appears.
// Times here are fractions of one normal flight, including the final fade.
export function approachCampus(map:LibreMap, target:FlyToOptions, duration:number, ready:()=>boolean) {
  const limit=2, approach=.7, coast=.26, reveal=.22
  let landing:{time:number; position:number; speed:number; span:number}|undefined
  let progress=0
  map.flyTo({...target,duration:duration*limit,easing:t=>{
    const time=t*limit
    const speed=Math.exp(-Math.max(0,time-approach)/coast)
    let position=Math.min(time,approach)+coast*(1-speed)
    if (!landing && (ready() || time>=limit-reveal)) {
      landing={time,position,speed,span:Math.max(reveal,1-position)}
    }
    if (landing) {
      // Match the incoming velocity when resuming normal speed. Never
      // prolong a fast entry or wait indefinitely on a broken connection.
      const u=Math.min(1,(time-landing.time)/landing.span)
      position=landing.position+(1-landing.position)*u*u+landing.speed*landing.span*u*(1-u)
      if (u===1 && t<1) {
        // MapLibre applies this exact last frame before firing move.
        map.once('move',()=>map.stop())
        return 1
      }
    }
    if (t===1) return 1
    const weight=1-.62*Math.sin(Math.PI*position)
    progress+=(position-progress)*weight
    const s=progress*progress*(3-2*progress)
    return s*(.78+.22*s)
  }})
}

export function focusMap(map: LibreMap, frame: GeoFrame, b: BuildingHandle, angle: CameraAngle, duration: number, exploded=false) {
  const radius = b.bounds.getBoundingSphere(new T.Sphere()).radius
  const {clientWidth:w,clientHeight:h} = map.getContainer()
  // The GLB stores the ENU jamb midpoint and its outward normal. MapLibre
  // bearings point in the opposite direction, from the viewer into the door.
  const entry = b.root.userData.entranceENU as number[] | undefined
  // A surveyed elevation can be identified even when the door is obscured.
  // In that case orient the whole volume without inventing a door target.
  const normal = entry?.slice(2) ?? b.root.userData.frontNormalENU as number[] | undefined
  const inward = normal ? T.MathUtils.radToDeg(Math.atan2(-normal[0],-normal[1])) : 0
  const bearing = normal && angle!=='top'
    ? inward + (angle==='auto' && entry ? -11*Math.sign(entry[2]) : headings[angle])
    : headings[angle]
  if (exploded && b.plan) {
    const size=b.bounds.getSize(new T.Vector3())
    const height=Math.max(b.bounds.max.y,(b.plan.roofTop ?? b.bounds.max.y)+b.plan.gap*b.plan.cuts.length)
    const portrait=w<740
    const pitch=angle==='top' ? 0 : b.plan.gate ? 72 : 73
    const angleRad=T.MathUtils.degToRad(pitch)
    const sin=Math.sin(angleRad), cos=Math.cos(angleRad)
    const span=Math.hypot(size.x,size.z)
    const width=Math.max(180,portrait ? w-95 : w-625)
    const available=Math.max(175,portrait ? h*.425 : h-325)
    const scale=map.transform.cameraToCenterDistance
    // MapLibre anchors the target at ground level. Fit the top and bottom
    // projected edges, including perspective, then shift the principal point.
    const distance=Math.max(38, scale*Math.max(span/width,(height*sin+span*cos)/available)
      +height*cos+span*.32)
    const upper=Math.max(...[-span/2,span/2].map(z=>scale*(height*sin-z*cos)/(distance-height*cos-z*sin)))
    const lower=scale*span*.5*cos/(distance-span*.5*sin)
    const dy=(upper-lower)*.5-(portrait ? .13*h : 47)
    map.setMaxZoom(23)
    map.setCenterClampedToGround(false)
    map.easeTo({center:frame.geographic(b.center),zoom:Math.log2(scale/(512*frame.scale*distance)), pitch,
      bearing:angle==='auto' && b.plan.gate ? 0 : angle==='auto' && b.buildingId==='huel-bldg-central-ne' ? 151 : bearing,
      padding:{top:Math.max(0,2*dy),bottom:Math.max(0,-2*dy),left:0,right:portrait ? 62 : 198},duration})
    return
  }
  const front = angle === 'front'
  if (front && entry) {
    // Mercator easeTo anchors the centre at ground level. Frame the full
    // tower above its threshold and leave the steps clear of both toolbars.
    const portrait = w<740
    const distance = Math.max(portrait ? 103 : 76, 40*h/w)
    const scale = map.transform.cameraToCenterDistance / (512*frame.scale)
    map.setMaxZoom(23)
    map.setCenterClampedToGround(false)
    map.easeTo({center:frame.geographic(new T.Vector3(entry[0],0,-entry[1])),
      zoom:Math.log2(scale/distance),pitch:76,bearing,duration,
      padding:{top:h*(portrait ? .22 : .54),left:0,right:w>=960 ? 190 : 0,bottom:0}})
    return
  }
  const huelGate = front && b.buildingId === 'huel-bldg-south-w'
  const henauGate = front && b.buildingId === 'henau-bldg-1079770665'
  // Leave room for the open desktop card and keep the name stone on screen,
  // using padding rather than offset so 360° orbiting stays centred on the gate.
  const shiftX = w >= 960 && (huelGate || henauGate) ? Math.min(120,w*.085) : 0
  const shiftY = w >= 960 && huelGate ? h*.088 : 0
  const distance = Math.max(45,radius*(henauGate ? 4.1 : 3.5))*Math.max(1,h/w)
  const scale = map.transform.cameraToCenterDistance / (512*frame.scale)
  map.setMaxZoom(Math.min(23,Math.log2(scale/(radius+2))))
  map.setCenterClampedToGround(false)
  map.easeTo({center:frame.geographic(b.center),elevation:b.center.y,zoom:Math.log2(scale/distance),
    padding:{top:2*shiftY,bottom:0,left:0,right:2*shiftX},
    pitch:angle === 'top' ? 0 : angle === 'auto' ? 59 : huelGate ? 74 : 76,bearing,duration})
}

const DRAG_THRESHOLD = 6
const MAX_PAN_RAY_DEG = 68

/** Screen Y above which Mercator ground unprojection foreshortens severely or flips past the horizon. */
export function safeHorizonY(map: LibreMap): number {
  const pitch = map.getPitch()
  if (pitch <= 48) return 0
  const tr = map.transform
  const cy = tr.centerPoint.y
  const margin = Math.max(0, MAX_PAN_RAY_DEG - pitch)
  const top = cy - tr.cameraToCenterDistance * Math.tan(T.MathUtils.degToRad(margin))
  return Math.max(0, Math.min(cy, top))
}

function groundDelta(map: LibreMap, prevX: number, prevY: number, currX: number, currY: number): [number, number] | null {
  const dx = currX - prevX
  const dy = currY - prevY
  if (!dx && !dy) return null
  const h = map.getCanvas().clientHeight
  const safeTop = Math.min(safeHorizonY(map), Math.max(0, h - 4))
  if (prevY >= safeTop && currY >= safeTop) {
    const a = maplibre.MercatorCoordinate.fromLngLat(map.unproject([prevX, prevY]))
    const b = maplibre.MercatorCoordinate.fromLngLat(map.unproject([currX, currY]))
    const dMx = a.x - b.x
    const dMy = a.y - b.y
    if (Number.isFinite(dMx) && Number.isFinite(dMy)) return [dMx, dMy]
  }
  // Above the safe horizon band, evaluate the local ground Jacobian at the clamped
  // boundary so panning glides continuously in both axes without teleporting or flipping.
  const ry = Math.min(Math.max(currY, safeTop), Math.max(1, h - 2))
  const rx = currY < safeTop ? map.transform.centerPoint.x : currX
  const stepY = ry + 1 < h ? 1 : -1
  const m0 = maplibre.MercatorCoordinate.fromLngLat(map.unproject([rx, ry]))
  const mx = maplibre.MercatorCoordinate.fromLngLat(map.unproject([rx + 1, ry]))
  const my = maplibre.MercatorCoordinate.fromLngLat(map.unproject([rx, ry + stepY]))
  const dMx = -((mx.x - m0.x) * dx + (my.x - m0.x) * stepY * dy)
  const dMy = -((mx.y - m0.y) * dx + (my.y - m0.y) * stepY * dy)
  return Number.isFinite(dMx) && Number.isFinite(dMy) ? [dMx, dMy] : null
}

function applyMercatorPan(map: LibreMap, dMx: number, dMy: number): boolean {
  const before = map.getCenter()
  const c = maplibre.MercatorCoordinate.fromLngLat(before)
  const nx = T.MathUtils.clamp(c.x + dMx, 1e-4, 1 - 1e-4)
  const ny = T.MathUtils.clamp(c.y + dMy, 1e-4, 1 - 1e-4)
  map.jumpTo({ center: new maplibre.MercatorCoordinate(nx, ny, 0).toLngLat() })
  const after = map.getCenter()
  return Math.hypot(after.lng - before.lng, after.lat - before.lat) > 1e-9
}

interface ActiveGesture {
  id: number
  kind: 'rotate' | 'pan'
  startX: number
  startY: number
  lastX: number
  lastY: number
  pendingX: number
  pendingY: number
  hasPending: boolean
  moved: boolean
  tookOverPan: boolean
  lastFlush: number
}

interface VelocitySample {
  t: number
  dt: number
  d1: number
  d2: number
}

/** Unified 2D/3D MapLibre pointer rig: turntable rotation, horizon-safe panning,
 * velocity inertia, context-menu suppression and clean cursor arbitration. */
export class MapDragRig {
  private readonly pointers = new Map<number, { x: number; y: number }>()
  private readonly samples: VelocitySample[] = []
  private gesture?: ActiveGesture
  private coast?: { kind: 'rotate' | 'pan'; v1: number; v2: number; lastTime: number }
  private raf = 0
  private focused = false
  private nativeDragging = false
  private hovered = false
  private wheelAroundCenter = false

  constructor(
    private readonly map: LibreMap,
    private readonly reduced: boolean,
    signal: AbortSignal,
    private readonly onInteract: () => void,
  ) {
    const canvas = map.getCanvas()
    const container = map.getCanvasContainer()
    const onDragStart = () => { this.nativeDragging = true; this.stopCoast(); this.syncCursor() }
    const onDragEnd = () => { this.nativeDragging = false; this.syncCursor() }
    map.on('dragstart', onDragStart)
    map.on('dragend', onDragEnd)
    signal.addEventListener('abort', () => {
      this.stop()
      map.off('dragstart', onDragStart)
      map.off('dragend', onDragEnd)
    }, { once: true })

    container.addEventListener('contextmenu', e => e.preventDefault(), { signal })
    container.addEventListener('wheel', e => {
      this.stopCoast()
      onInteract()
      if (this.focused) return
      const localY = e.clientY - canvas.getBoundingClientRect().top
      const safeTop = safeHorizonY(map)
      const aroundCenter = safeTop > 0 && localY < safeTop
      if (aroundCenter !== this.wheelAroundCenter) {
        this.wheelAroundCenter = aroundCenter
        map.scrollZoom.disable()
        map.scrollZoom.enable(aroundCenter ? { around: 'center' } : undefined)
      }
    }, { capture: true, passive: true, signal })

    canvas.addEventListener('pointerdown', e => {
      this.pointers.set(e.pointerId, { x: e.clientX, y: e.clientY })
      this.stopCoast()
      onInteract()
      if (this.pointers.size > 1) {
        if (this.gesture) {
          this.releaseCapture(e.pointerId)
          this.releaseCapture(this.gesture.id)
          this.gesture = undefined
          this.syncCursor()
        }
        return
      }
      const isTouch = e.pointerType === 'touch'
      const mod = !isTouch && (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)
      const left = e.button === 0
      const rightOrMid = e.button === 2 || e.button === 1
      if (!isTouch && !left && !rightOrMid) return

      let kind: 'rotate' | 'pan' | undefined
      let tookOverPan = false
      if (this.focused) {
        kind = (!isTouch && (rightOrMid || mod)) ? 'pan' : 'rotate'
      } else if (!isTouch && (rightOrMid || mod)) {
        kind = 'rotate'
        if (left && mod && map.dragPan.isEnabled()) {
          map.dragPan.disable()
          tookOverPan = true
        }
      } else if (safeHorizonY(map) > 0) {
        kind = 'pan'
        if (map.dragPan.isEnabled()) {
          map.dragPan.disable()
          tookOverPan = true
        }
      }
      if (!kind) return
      if (rightOrMid) e.preventDefault()
      if (!isTouch) {
        try { canvas.setPointerCapture(e.pointerId) } catch {}
      }
      this.samples.length = 0
      this.gesture = {
        id: e.pointerId, kind,
        startX: e.clientX, startY: e.clientY,
        lastX: e.clientX, lastY: e.clientY,
        pendingX: e.clientX, pendingY: e.clientY,
        hasPending: false, moved: false, tookOverPan,
        lastFlush: performance.now(),
      }
    }, { signal })

    canvas.addEventListener('pointermove', e => {
      const tracked = this.pointers.get(e.pointerId)
      if (tracked) { tracked.x = e.clientX; tracked.y = e.clientY }
      const g = this.gesture
      if (!g || g.id !== e.pointerId) return
      if (!g.moved) {
        if (Math.hypot(e.clientX - g.startX, e.clientY - g.startY) < DRAG_THRESHOLD) return
        g.moved = true
        g.lastFlush = performance.now()
        map.stop()
        this.syncCursor()
      }
      g.pendingX = e.clientX
      g.pendingY = e.clientY
      g.hasPending = true
      this.schedule()
    }, { signal })

    const finish = (e: PointerEvent, allowCoast: boolean) => {
      this.pointers.delete(e.pointerId)
      const g = this.gesture
      if (g && g.id === e.pointerId) {
        if (g.hasPending && g.moved) this.flushMove(performance.now())
        this.releaseCapture(e.pointerId)
        const { moved, kind, tookOverPan } = g
        this.gesture = undefined
        if (tookOverPan && !this.focused && this.pointers.size === 0) this.enableNativePan()
        if (moved && allowCoast && !this.reduced) this.startCoast(kind)
        this.syncCursor()
      }
      // Seamlessly resume single-finger orbiting or steep-pitch panning when lifting one finger after a pinch.
      if (e.pointerType === 'touch' && this.pointers.size === 1 && !this.gesture && (this.focused || safeHorizonY(map) > 0)) {
        const [[id, pos]] = this.pointers.entries()
        const tookOver = !this.focused && map.dragPan.isEnabled()
        if (tookOver) map.dragPan.disable()
        this.samples.length = 0
        this.gesture = {
          id, kind: this.focused ? 'rotate' : 'pan',
          startX: pos.x, startY: pos.y,
          lastX: pos.x, lastY: pos.y,
          pendingX: pos.x, pendingY: pos.y,
          hasPending: false, moved: true, tookOverPan: tookOver || (!this.focused && !map.dragPan.isEnabled()),
          lastFlush: performance.now(),
        }
      }
      if (this.pointers.size === 0 && !this.focused && !map.dragPan.isEnabled()) this.enableNativePan()
    }
    canvas.addEventListener('pointerup', e => finish(e, true), { signal })
    canvas.addEventListener('pointercancel', e => finish(e, false), { signal })
  }

  get dragging() { return this.nativeDragging || !!this.gesture?.moved }
  get active() { return this.dragging || !!this.coast }
  get moving() { return this.active || this.map.isMoving() }

  setHover(active: boolean) {
    if (this.hovered === active) return
    this.hovered = active
    this.syncCursor()
  }

  setBuildingFocused(focused: boolean) {
    this.focused = focused
    this.stopCoast()
    if (focused) {
      this.map.dragPan.disable()
      this.map.scrollZoom.disable()
      this.map.scrollZoom.enable({ around: 'center' })
      this.map.touchZoomRotate.disable()
      this.map.touchZoomRotate.enable({ around: 'center' })
      this.wheelAroundCenter = true
    } else {
      this.enableNativePan()
      this.map.scrollZoom.disable()
      this.map.scrollZoom.enable()
      this.map.touchZoomRotate.disable()
      this.map.touchZoomRotate.enable()
      this.wheelAroundCenter = false
    }
    this.syncCursor()
  }

  stop() {
    this.stopCoast()
    if (this.gesture) {
      this.releaseCapture(this.gesture.id)
      const restore = this.gesture.tookOverPan && !this.focused
      this.gesture = undefined
      if (restore) this.enableNativePan()
      this.syncCursor()
    }
  }

  private enableNativePan() {
    this.map.dragPan.enable(this.reduced ? true : PAN_INERTIA)
  }

  private releaseCapture(id: number) {
    const canvas = this.map.getCanvas()
    try { if (canvas.hasPointerCapture(id)) canvas.releasePointerCapture(id) } catch {}
  }

  private syncCursor() {
    const canvas = this.map.getCanvas()
    canvas.style.cursor = this.dragging ? 'grabbing' : this.hovered ? 'pointer' : ''
  }

  private stopCoast() {
    this.coast = undefined
    if (this.raf && !this.gesture?.hasPending) {
      cancelAnimationFrame(this.raf)
      this.raf = 0
    }
  }

  private schedule() {
    if (this.raf) return
    this.raf = requestAnimationFrame(now => {
      this.raf = 0
      if (this.gesture?.hasPending && this.gesture.moved) this.flushMove(now)
      if (this.coast) this.stepCoast(now)
      if (this.coast || (this.gesture?.hasPending && this.gesture.moved)) this.schedule()
    })
  }

  private pushSample(now: number, dt: number, d1: number, d2: number) {
    this.samples.push({ t: now, dt, d1, d2 })
    const cutoff = now - 95
    while (this.samples.length > 1 && this.samples[0].t < cutoff) this.samples.shift()
  }

  private flushMove(now: number) {
    const g = this.gesture
    if (!g || !g.hasPending) return
    const prevX = g.lastX, prevY = g.lastY
    const currX = g.pendingX, currY = g.pendingY
    g.lastX = currX
    g.lastY = currY
    g.hasPending = false
    const dx = currX - prevX
    const dy = currY - prevY
    if (!dx && !dy) return
    const dt = T.MathUtils.clamp(now - g.lastFlush, 8, 50)
    g.lastFlush = now
    const canvas = this.map.getCanvas()
    if (g.kind === 'rotate') {
      const w = Math.max(1, canvas.clientWidth)
      const h = Math.max(1, canvas.clientHeight)
      const rotSens = T.MathUtils.clamp(290 / Math.min(w, h), 0.24, 0.40)
      const pitchSens = T.MathUtils.clamp(200 / h, 0.18, 0.30)
      const dBearing = -dx * rotSens
      const prevPitch = this.map.getPitch()
      const nextPitch = T.MathUtils.clamp(prevPitch - dy * pitchSens, 0, 82)
      this.map.jumpTo({ bearing: this.map.getBearing() + dBearing, pitch: nextPitch })
      this.pushSample(now, dt, dBearing, nextPitch - prevPitch)
    } else {
      const rect = canvas.getBoundingClientRect()
      const delta = groundDelta(this.map, prevX - rect.left, prevY - rect.top, currX - rect.left, currY - rect.top)
      if (delta) {
        applyMercatorPan(this.map, delta[0], delta[1])
        this.pushSample(now, dt, delta[0], delta[1])
      }
    }
  }

  private startCoast(kind: 'rotate' | 'pan') {
    const now = performance.now()
    const cutoff = now - 95
    while (this.samples.length > 0 && this.samples[0].t < cutoff) this.samples.shift()
    if (!this.samples.length || now - this.samples[this.samples.length - 1].t > 65) return
    let sumDt = 0, sum1 = 0, sum2 = 0
    for (const s of this.samples) { sumDt += s.dt; sum1 += s.d1; sum2 += s.d2 }
    const sec = Math.max(0.024, sumDt / 1000)
    let v1 = (sum1 / sec) * 0.82
    let v2 = (sum2 / sec) * 0.82
    if (kind === 'rotate') {
      v1 = T.MathUtils.clamp(v1, -260, 260)
      v2 = T.MathUtils.clamp(v2, -140, 140)
      if (Math.hypot(v1, v2) < 10) return
    } else {
      const pxScale = 1 / (512 * Math.pow(2, this.map.getZoom()))
      const speed = Math.hypot(v1, v2)
      const maxSpeed = 2200 * pxScale
      if (speed < 25 * pxScale) return
      if (speed > maxSpeed) {
        const k = maxSpeed / speed
        v1 *= k
        v2 *= k
      }
    }
    this.coast = { kind, v1, v2, lastTime: now }
    this.schedule()
  }

  private stepCoast(now: number) {
    const c = this.coast
    if (!c) return
    const dt = T.MathUtils.clamp((now - c.lastTime) / 1000, 0.001, 0.05)
    c.lastTime = now
    const friction = c.kind === 'rotate' ? 6.8 : 7.2
    const decay = Math.exp(-friction * dt)
    const step = (1 - decay) / friction
    if (c.kind === 'rotate') {
      const prevPitch = this.map.getPitch()
      const nextPitch = T.MathUtils.clamp(prevPitch + c.v2 * step, 0, 82)
      this.map.jumpTo({ bearing: this.map.getBearing() + c.v1 * step, pitch: nextPitch })
      c.v1 *= decay
      c.v2 = (nextPitch === 0 || nextPitch === 82) ? 0 : c.v2 * decay
      if (Math.abs(c.v1) < 1.2 && Math.abs(c.v2) < 0.8) this.coast = undefined
    } else {
      const moved = applyMercatorPan(this.map, c.v1 * step, c.v2 * step)
      c.v1 *= decay
      c.v2 *= decay
      const minSpeed = 8 / (512 * Math.pow(2, this.map.getZoom()))
      if (!moved || Math.hypot(c.v1, c.v2) < minSpeed) this.coast = undefined
    }
  }
}

export class Sandbox {
  readonly camera = new T.PerspectiveCamera(48,1,.4,5500)
  readonly controls: OrbitControls
  private tween?: {time:number; duration:number; start:T.Spherical; end:T.Spherical; from:T.Vector3; to:T.Vector3}
  private focus?: {center:T.Vector3; radius:number}
  private orbit = false
  private dragging = false
  private settling = false
  private hovered = false
  private readonly reduced: boolean
  private readonly canvas: HTMLCanvasElement
  private readonly notify: () => void

  constructor(canvas: HTMLCanvasElement, change: () => void, reduced = false) {
    this.canvas = canvas
    this.notify = change
    this.reduced = reduced
    this.camera.position.set(25,138,185)
    this.controls = new OrbitControls(this.camera,canvas)
    this.controls.enableDamping = !reduced
    this.controls.dampingFactor = 0.12
    this.controls.screenSpacePanning = false
    this.controls.rotateSpeed = 0.72
    this.controls.panSpeed = 0.95
    this.controls.zoomSpeed = 0.95
    this.controls.maxPolarAngle = Math.PI/2-.04
    this.controls.minDistance = 8
    this.controls.maxDistance = 1200
    this.controls.maxTargetRadius = 620
    this.setMode(false)
    this.syncCursor()
    this.controls.addEventListener('change', change)
    this.controls.addEventListener('start',() => {
      this.dragging = true
      this.settling = false
      this.tween = undefined
      this.orbit = false
      this.syncCursor()
      this.notify()
    })
    this.controls.addEventListener('end',() => {
      this.dragging = false
      this.syncCursor()
      if (this.controls.enableDamping) {
        this.settling = true
        this.notify()
      }
    })
  }
  get active() { return !!this.tween || this.orbit || this.dragging || this.settling }
  get orbiting() { return this.orbit }
  get busy() { return this.dragging || !!this.tween }

  setHover(active: boolean) {
    if (this.hovered === active) return
    this.hovered = active
    this.syncCursor()
  }

  private syncCursor() {
    this.canvas.style.cursor = this.dragging ? 'grabbing' : this.hovered ? 'pointer' : 'grab'
  }

  private setMode(focused: boolean) {
    this.controls.mouseButtons = focused
      ? { LEFT: T.MOUSE.ROTATE, MIDDLE: T.MOUSE.PAN, RIGHT: T.MOUSE.PAN }
      : { LEFT: T.MOUSE.PAN, MIDDLE: T.MOUSE.ROTATE, RIGHT: T.MOUSE.ROTATE }
    this.controls.touches = focused
      ? { ONE: T.TOUCH.ROTATE, TWO: T.TOUCH.DOLLY_ROTATE }
      : { ONE: T.TOUCH.PAN, TWO: T.TOUCH.DOLLY_ROTATE }
    this.controls.zoomToCursor = !focused
  }

  private flushDamping() {
    this.settling = false
    if (!this.controls.enableDamping) return
    this.controls.enableDamping = false
    this.controls.update()
    this.controls.enableDamping = !this.reduced
  }

  private go(to: T.Vector3, end: T.Spherical, duration: number, orbit = false) {
    this.flushDamping()
    this.orbit = orbit
    const from = this.controls.target.clone()
    const start = new T.Spherical().setFromVector3(this.camera.position.clone().sub(from))
    end.theta = start.theta + Math.atan2(Math.sin(end.theta-start.theta), Math.cos(end.theta-start.theta))
    this.tween = {time:performance.now(),duration,start,end,from,to}
    if (!duration) this.update(performance.now(),0)
    this.notify()
  }
  release() {
    this.flushDamping()
    this.tween = undefined
    this.orbit = false
    this.controls.autoRotate = false
    this.focus = undefined
    this.controls.minDistance = 8
    this.setMode(false)
  }
  overview(preset: SandboxPreset, duration: number) {
    this.release()
    const target = enu(preset.target_enu)
    const offset = enu(preset.camera_enu).sub(target)
    if (this.camera.aspect < .85) {
      // Tighten portrait framing with lower camera pitch so buildings fill the
      // frame above the bottom drawer instead of exposing empty green turf.
      offset.set(-.62,.42,.58).normalize().multiplyScalar(Math.max(235,124/Math.max(.46,this.camera.aspect)))
    } else offset.multiplyScalar(Math.max(1.05,1.82/this.camera.aspect))
    this.go(target,new T.Spherical().setFromVector3(offset),duration)
  }
  building(b: BuildingHandle, angle: CameraAngle, duration: number, orbit: boolean) {
    const radius = b.bounds.getBoundingSphere(new T.Sphere()).radius+2
    this.focus = {center:b.center,radius}
    this.controls.minDistance = radius
    this.setMode(true)
    const size = b.bounds.getSize(new T.Vector3())
    const portrait = this.camera.aspect < .85
    const distance = portrait
      ? Math.max(radius*2.75, size.x*1.25/Math.max(.50,this.camera.aspect), 58)
      : Math.max(radius*2.45, size.x*1.55/this.camera.aspect, 48)
    const pitch = angle === 'top' ? 0 : angle === 'auto' ? (portrait ? 67 : 63) : 81
    const target = b.center.clone()
    if (portrait && angle !== 'top') target.y = Math.max(1.5, b.center.y - size.y * 0.22)
    this.go(target,new T.Spherical(distance,T.MathUtils.degToRad(pitch),
      -T.MathUtils.degToRad(headings[angle])),duration,orbit)
  }
  slice(b: BuildingHandle, duration: number) {
    this.setMode(true)
    const center = b.center.clone()
    center.y += 12.6
    if (this.camera.aspect > 1.3) center.x += 8
    const distance = Math.max(118,112/this.camera.aspect)
    this.go(center,new T.Spherical(distance,T.MathUtils.degToRad(69),.58),duration)
  }
  orient(top: boolean, duration: number) {
    const target = this.controls.target.clone()
    const end = new T.Spherical().setFromVector3(this.camera.position.clone().sub(target))
    if (top) end.phi = .0001
    else end.theta = 0
    this.go(target,end,duration)
  }
  update(now: number, delta: number) {
    const {camera,controls,tween,focus} = this
    const wasTween = !!tween
    if (tween) {
      const p = tween.duration ? T.MathUtils.clamp((now-tween.time)/tween.duration,0,1) : 1
      const t = p*p*(3-2*p)
      const {start,end} = tween
      controls.target.lerpVectors(tween.from,tween.to,t)
      camera.position.setFromSphericalCoords(T.MathUtils.lerp(start.radius,end.radius,t),
        T.MathUtils.lerp(start.phi,end.phi,t),T.MathUtils.lerp(start.theta,end.theta,t)).add(controls.target)
      if (p === 1) this.tween = undefined
    }
    controls.autoRotate = this.orbit && !this.tween
    controls.target.y = Math.max(1.5,controls.target.y)
    const moved = controls.update(delta)
    if (!this.dragging && !wasTween && !this.orbit) this.settling = moved
    if (focus && camera.position.distanceTo(focus.center)<focus.radius) {
      camera.position.sub(focus.center).normalize().multiplyScalar(focus.radius).add(focus.center)
    }
    camera.position.y = Math.max(1.5,camera.position.y)
    camera.lookAt(controls.target)
    camera.updateMatrixWorld()
  }
}

/** Bind hover & tap picking to the actual render surface without interfering with map/orbit dragging. */
export function pickInput(
  canvas: HTMLCanvasElement,
  signal: AbortSignal,
  pick: (x: number, y: number, tap: boolean) => void,
  leave: () => void,
  isBusy: () => boolean,
  onDown: () => void,
) {
  const pointers = new Set<number>()
  let multi = false
  let press: { id: number; x: number; y: number; moved: boolean } | undefined
  let hoverRaf = 0
  let hoverPos: { x: number; y: number } | undefined

  function local(clientX: number, clientY: number, tap: boolean) {
    const rect = canvas.getBoundingClientRect()
    pick(clientX - rect.left, clientY - rect.top, tap)
  }

  signal.addEventListener('abort', () => {
    if (hoverRaf) { cancelAnimationFrame(hoverRaf); hoverRaf = 0 }
  }, { once: true })

  canvas.addEventListener('pointerdown', e => {
    pointers.add(e.pointerId)
    onDown()
    if (pointers.size > 1) {
      multi = true
      press = undefined
      return
    }
    const candidate = e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey
    press = candidate ? { id: e.pointerId, x: e.clientX, y: e.clientY, moved: false } : undefined
  }, { signal })

  canvas.addEventListener('pointermove', e => {
    if (press && press.id === e.pointerId) {
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) >= DRAG_THRESHOLD) press.moved = true
      return
    }
    if (!e.buttons && e.pointerType === 'mouse' && !isBusy()) {
      hoverPos = { x: e.clientX, y: e.clientY }
      if (!hoverRaf) {
        hoverRaf = requestAnimationFrame(() => {
          hoverRaf = 0
          if (hoverPos && !isBusy()) local(hoverPos.x, hoverPos.y, false)
        })
      }
    }
  }, { signal })

  canvas.addEventListener('pointerup', e => {
    pointers.delete(e.pointerId)
    const tap = !multi && press?.id === e.pointerId && !press.moved
      && Math.hypot(e.clientX - press.x, e.clientY - press.y) < DRAG_THRESHOLD
    press = undefined
    if (pointers.size === 0) multi = false
    if (tap) local(e.clientX, e.clientY, true)
  }, { signal })

  canvas.addEventListener('pointercancel', e => {
    pointers.delete(e.pointerId)
    press = undefined
    if (pointers.size === 0) multi = false
  }, { signal })

  canvas.addEventListener('pointerleave', () => {
    hoverPos = undefined
    if (hoverRaf) { cancelAnimationFrame(hoverRaf); hoverRaf = 0 }
    leave()
  }, { signal })
}

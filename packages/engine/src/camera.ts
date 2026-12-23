import * as T from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import type { FlyToOptions, Map as LibreMap } from 'maplibre-gl'
import type { CameraAngle, DeviceTier, SandboxPreset } from './types.js'
import type { BuildingHandle } from './buildings.js'
import type { GeoFrame } from './map.js'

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

export function illuminate(renderer: T.WebGLRenderer, scene: T.Scene, tier: DeviceTier, sandbox: boolean) {
  renderer.toneMapping = T.AgXToneMapping
  renderer.toneMappingExposure = 1.04
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.autoClear = sandbox
  renderer.shadowMap.enabled = tier.startsWith('desktop')
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.shadowMap.autoUpdate = false
  renderer.shadowMap.needsUpdate = true
  const sun = new T.DirectionalLight('#FFF1D6', 3.25)
  // Golden oblique sunlight at 26.5° elevation (polar angle 63.5°) from SSE
  sun.position.setFromSphericalCoords(1450, T.MathUtils.degToRad(63.5), T.MathUtils.degToRad(44))
  sun.castShadow = renderer.shadowMap.enabled
  sun.shadow.mapSize.setScalar(2048)
  sun.shadow.normalBias = 0.08
  sun.shadow.bias = -0.0002
  sun.shadow.radius = 2
  const r = sandbox ? 460 : 720
  Object.assign(sun.shadow.camera, {left:-r,right:r,top:r,bottom:-r,near:50,far:2800})
  sun.shadow.camera.updateProjectionMatrix()
  scene.add(new T.HemisphereLight('#C6E2FF', '#7B7466', 0.22), sun, sun.target)
  return sun
}

export function fitShadowFrustum(sun: T.DirectionalLight, root: T.Object3D, sandbox: boolean) {
  const box = new T.Box3().setFromObject(root)
  if (box.isEmpty()) return
  const center = box.getCenter(new T.Vector3())
  const dir = sun.position.clone().sub(sun.target.position).normalize()
  sun.target.position.copy(center)
  sun.position.copy(center).addScaledVector(dir, sandbox ? 1000 : 1600)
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
  const inward = entry ? T.MathUtils.radToDeg(Math.atan2(-entry[2],-entry[3])) : 0
  const bearing = entry && angle!=='top'
    ? inward + (angle==='auto' ? -11*Math.sign(entry[2]) : headings[angle])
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
  // Leave room for the open desktop card and keep the name stone on screen.
  const offset: [number,number] = w >= 960 && (huelGate || henauGate)
    ? [-Math.min(120,w*.085),huelGate ? h*.088 : 0] : [0,0]
  const distance = Math.max(45,radius*(henauGate ? 4.1 : 3.5))*Math.max(1,h/w)
  const scale = map.transform.cameraToCenterDistance / (512*frame.scale)
  map.setMaxZoom(Math.min(23,Math.log2(scale/(radius+2))))
  map.setCenterClampedToGround(false)
  map.easeTo({center:frame.geographic(b.center),elevation:b.center.y,zoom:Math.log2(scale/distance),
    padding:{top:0,bottom:0,left:0,right:0},
    pitch:angle === 'top' ? 0 : angle === 'auto' ? 59 : huelGate ? 74 : 76,bearing,offset,duration})
}

export class Sandbox {
  readonly camera = new T.PerspectiveCamera(48,1,.4,5500)
  readonly controls: OrbitControls
  private tween?: {time:number; duration:number; start:T.Spherical; end:T.Spherical; from:T.Vector3; to:T.Vector3}
  private focus?: {center:T.Vector3; radius:number}
  private orbit = false
  private dragging = false
  private readonly notify: () => void

  constructor(canvas: HTMLCanvasElement, change: () => void) {
    this.notify = change
    this.camera.position.set(25,138,185)
    this.controls = new OrbitControls(this.camera,canvas)
    this.controls.maxPolarAngle = Math.PI/2-.04
    this.controls.minDistance = 8
    this.controls.maxDistance = 1700
    this.controls.touches.TWO = T.TOUCH.DOLLY_ROTATE
    this.controls.addEventListener('change',change)
    this.controls.addEventListener('start',() => { this.dragging = true; this.tween = undefined; this.orbit = false; this.notify() })
    this.controls.addEventListener('end',() => { this.dragging = false })
  }
  get active() { return !!this.tween || this.orbit || this.dragging }
  get orbiting() { return this.orbit }
  private go(to: T.Vector3, end: T.Spherical, duration: number, orbit = false) {
    this.orbit = orbit
    const from = this.controls.target.clone()
    const start = new T.Spherical().setFromVector3(this.camera.position.clone().sub(from))
    end.theta = start.theta + Math.atan2(Math.sin(end.theta-start.theta), Math.cos(end.theta-start.theta))
    this.tween = {time:performance.now(),duration,start,end,from,to}
    if (!duration) this.update(performance.now(),0)
    this.notify()
  }
  overview(preset: SandboxPreset, duration: number) {
    this.focus = undefined
    this.controls.minDistance = 8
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
    controls.update(delta)
    if (focus && camera.position.distanceTo(focus.center)<focus.radius) {
      camera.position.sub(focus.center).normalize().multiplyScalar(focus.radius).add(focus.center)
    }
    camera.position.y = Math.max(1.5,camera.position.y)
    camera.lookAt(controls.target)
    camera.updateMatrixWorld()
  }
}

/** Bind to the actual render surface, never the host or its drawers. */
export function pointerInput(canvas: HTMLCanvasElement, signal: AbortSignal, pick: (x:number,y:number,tap:boolean)=>void,
    leave: ()=>void, orbit: (dx:number,dy:number,pan:boolean)=>void, stop: ()=>void) {
  const pointers = new Set<number>()
  let start: {x:number;y:number;lastX:number;lastY:number;drag:boolean;id:number;pan:boolean} | undefined
  function local(e: PointerEvent, tap: boolean) {
    const rect = canvas.getBoundingClientRect()
    pick(e.clientX-rect.left,e.clientY-rect.top,tap)
  }
  canvas.addEventListener('pointerdown',e => {
    pointers.add(e.pointerId)
    stop()
    start = pointers.size === 1 && (e.button === 0 || e.button === 2) ?
      {x:e.clientX,y:e.clientY,lastX:e.clientX,lastY:e.clientY,drag:false,id:e.pointerId,pan:e.button === 2} : undefined
    canvas.setPointerCapture(e.pointerId)
  },{signal})
  canvas.addEventListener('pointermove',e => {
    if (start && start.id === e.pointerId) {
      if (Math.hypot(e.clientX-start.x,e.clientY-start.y)>=6) start.drag = true
      if (start.drag) orbit(e.clientX-start.lastX,e.clientY-start.lastY,start.pan)
      start.lastX = e.clientX
      start.lastY = e.clientY
    } else if (!e.buttons && e.pointerType === 'mouse') local(e,false)
  },{signal})
  canvas.addEventListener('pointerup',e => {
    pointers.delete(e.pointerId)
    const tap = start?.id === e.pointerId && !start.drag && !start.pan && Math.hypot(e.clientX-start.x,e.clientY-start.y)<6
    start = undefined
    if (tap) local(e,true)
  },{signal})
  canvas.addEventListener('pointercancel', e => { pointers.delete(e.pointerId); start = undefined },{signal})
  canvas.addEventListener('pointerleave',leave,{signal})
}

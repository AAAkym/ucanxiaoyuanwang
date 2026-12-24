import * as T from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { BuildingBlueprint, SiteBlueprint, BuildingStates, CoverageState, SemanticLayerMode,
  OcclusionMode, FloorSliceState } from './types.js'
import { floorPlan, type FloorPlan } from './floor-plan.js'
import { LandmarkAtlas } from './landmark-atlas.js'
import { Sections } from './sections.js'
import { nextFrame } from './resources.js'
import { coverage, Materials, surfaces } from './materials.js'

type Surface = T.Mesh<T.BufferGeometry, T.MeshStandardMaterial>
interface Part {
  mesh: Surface
  base: T.Color
  floor?: Floor
  batch?: T.BatchedMesh
  instance?: number
}
interface Floor {
  root?: T.Object3D
  id: string
  index: number
  restY: number
  label: HTMLElement
}
export interface BuildingHandle {
  buildingId: string
  root: T.Object3D
  meshes: Surface[]
  bounds: T.Box3
  center: T.Vector3
  floors: Floor[]
  plan?: FloorPlan
  sections?: Sections
}
interface Building extends BuildingHandle {
  sculpted: boolean
  meta?: BuildingBlueprint
  parts: Part[]
  obscuring: boolean
  faded: boolean
  label: HTMLElement
  wire?: T.Group
  badge: HTMLButtonElement
  name: HTMLElement
  suggestion: HTMLElement
  slice?: {start: number; from: number; to: number; active?: string | null}
  lift: number
  distant: boolean
}

function element(parent: HTMLElement, tag: 'span' | 'div' | 'button', style: string, text = '') {
  const node = document.createElement(tag)
  node.style.cssText = style
  node.textContent = text
  parent.append(node)
  return node
}
const pill = 'padding:4px 9px;background:#fff;color:#193348;border-radius:16px;box-shadow:0 2px 8px #12274633;'
const anchor = 'position:absolute;left:0;top:0;white-space:nowrap;pointer-events:none;'
const red = '#E60012'
const detail = (m: T.Material, mobile: boolean) => m.name.startsWith('MAT_SIGN_') ||
  (mobile && /^(MAT_TRIM_STONE|MAT_METAL_DARK|MAT_ROOF_EQUIP)$/.test(m.name))

function index(root: T.Object3D, data: SiteBlueprint, overlay: HTMLElement, click: (id: string) => void) {
  const result = new Map<string, Building>()
  const meta = new Map(data.buildings.map(b => [b.building_id,b]))
  root.updateMatrixWorld(true)
  root.traverse(node => {
    if (node.name.startsWith('ENV__') || node.parent?.userData.pickable === false) node.userData.pickable = false
  })
  root.traverse(node => {
    if (node.userData.pickable === false) return
    if (node.name.startsWith('ENV__') || node.name.startsWith('FLOOR__')) return
    const id = node.userData.buildingId ?? node.name.match(/^BLDG__(.+)$/)?.[1]
    if (!id || result.has(id)) return
    const bounds = new T.Box3().setFromObject(node)
    if (bounds.isEmpty()) return
    const label = element(overlay,'div',anchor+'display:flex;align-items:center;flex-direction:column;gap:4px;')
    label.dataset.buildingId = id
    const name = element(label,'span',pill)
    const suggestion = element(label,'span',pill+'background:#F97316;color:white;', '待验收建议')
    const badge = element(label,'button','pointer-events:auto;cursor:pointer;border:2px solid white;border-radius:50%;width:25px;height:25px;color:white;font:bold 16px/20px sans-serif;padding:0;box-shadow:0 2px 6px #12274644;') as HTMLButtonElement
    badge.type = 'button'
    let press: [number,number] | null = null
    badge.onpointerdown = e => { press = [e.clientX,e.clientY] }
    badge.onpointermove = e => {
      if (press && Math.hypot(e.clientX-press[0],e.clientY-press[1]) >= 6) press = null
    }
    badge.onclick = e => {
      if (!e.detail || (press && Math.hypot(e.clientX-press[0],e.clientY-press[1]) < 6)) click(id)
      press = null
    }
    const floors: Floor[] = []
    const meshes: Surface[] = []
    node.traverse(child => {
      if (child.name.startsWith('FLOOR__')) {
        const floorId: string = child.userData.floorId ?? child.name.slice(7)
        const index = child.userData.floorIndex ?? (floorId.endsWith('-ROOF') ? 6 : Number(floorId.split('-F')[1])-1)
        const label = element(overlay,'span', anchor+pill, floorId.endsWith('-ROOF') ? '屋顶' : (index+1)+'F')
        label.hidden = true
        floors.push({id:floorId,index,root:child,restY:child.position.y,label})
      }
      if (child instanceof T.Mesh && !child.name.startsWith('ENV__') && child.userData.pickable !== false) {
        child.userData.buildingId = id
        meshes.push(child)
      }
    })
    const row=meta.get(id)
    const plan = row && !data.is_isolated_demo && floorPlan({buildingId:id,levels:row.levels,heightM:row.height_m})
    result.set(id,{plan:plan || undefined,obscuring:false,buildingId:id, root:node, meshes, bounds, center:bounds.getCenter(new T.Vector3()), floors,
      sculpted:!!node.userData.sculpted, meta:meta.get(id), parts:[], faded:false, label, name, badge, suggestion, lift:0, distant:false})
  })
  return result
}

const sharedHeroMats = new Set([
  'MAT_GLASS_CURTAIN', 'MAT_GLASS_WINDOW', 'MAT_METAL_DARK', 'MAT_ROOF_CONCRETE',
  'MAT_PLINTH_DARK', 'MAT_TRIM_STONE', 'MAT_WALL_CREAM_PLASTER',
])

/** Keep CPU originals for accurate per-building raycasting, but issue one
 * multi-draw per finish, with separate transform, visibility and color slots. */
function* batch(scene: T.Scene, buildings: Map<string,Building>, materials: Materials) {
  // Map shared campus material names so T1 glass/dark-metal/generic plinth frames merge into campus BatchedMeshes.
  const sharedByName = new Map<string, T.Material>()
  for (const building of buildings.values()) for (const mesh of building.meshes) {
    const m = mesh.material as T.MeshStandardMaterial
    const name = m.name.replace(/\.\d+$/, '')
    if (!m.aoMap && !m.map && !sharedByName.has(name)) sharedByName.set(name, m)
  }
  const sources=new Map<string,T.Texture>()
  for (const b of buildings.values()) {
    if (!b.sculpted || !b.root.userData.campusAO) continue
    const map=b.meshes.find(m=>m.material.aoMap)?.material.aoMap
    if (map) sources.set(b.buildingId,map)
  }
  const atlas=sources.size ? new LandmarkAtlas(sources) : undefined
  const sharedFinish=atlas && materials.landmarkFinish(atlas.texture)
  const groups = new Map<T.Material, {building: Building; mesh: Surface; swatch: T.Color; stripUv1?: boolean}[]>()
  for (const building of buildings.values()) for (const mesh of building.meshes) {
    const m = mesh.material as T.MeshStandardMaterial
    const name = m.name.replace(/\.\d+$/, '')
    let source: T.Material = m
    let stripUv1 = false
    // Never merge a T1 material that brings its own custom diffuse map (e.g. South Gate ashlar / signage).
    if (!m.map && sharedHeroMats.has(name) && sharedByName.has(name) && (m.aoMap || m !== sharedByName.get(name))) {
      source = sharedByName.get(name)!
      stripUv1 = true
    }
    const mapped=sharedFinish && sources.has(building.buildingId) && !m.map
    const swatch = (mapped ? m : source as T.MeshStandardMaterial).color.clone()
    if (mapped) source=sharedFinish!
    // The generic stone finishes share all maps and PBR settings. Their
    // per-instance swatches and semantic roles must remain independent.
    if (surfaces[name] === 'granite_relief' && !m.map && !m.aoMap && name !== 'MAT_PLINTH_DARK')
      source = sharedByName.get('MAT_WALL_LIMESTONE') ?? source
    const group = groups.get(source) ?? []
    group.push({building, mesh, swatch, stripUv1})
    groups.set(source, group)
  }
  for (const [source, group] of groups) {
    yield
    const mapped=source===sharedFinish
    const finish = mapped ? sharedFinish! : materials.hydrate(source as T.MeshStandardMaterial)
    const base = finish.color.clone()
    // Render unique single-mesh hero materials directly (preserves UV1 baked AO & custom sign maps with 0 batch attribute risk).
    if (group.length === 1) {
      const {building, mesh} = group[0]
      mesh.visible = true
      mesh.castShadow = mesh.receiveShadow = true
      mesh.material = finish
      const floor = building.floors.find(f => f.root === mesh || !!f.root?.getObjectById(mesh.id))
      building.parts.push({mesh, base, floor})
      continue
    }
    finish.color.set(0xffffff)
    const geometries = group.map(p => {
      let g = p.mesh.geometry
      if (mapped) return atlas!.geometry(p.building.buildingId,g,p.mesh.material)
      if (p.stripUv1 && (g.attributes.uv1 || g.attributes.color)) {
        g = g.clone()
        g.deleteAttribute('uv1')
        g.deleteAttribute('color')
      }
      // Ensure uniform indexed/non-indexed format inside a BatchedMesh
      return g
    })
    const anyNonIndexed = geometries.some(g => !g.index)
    const normalized = geometries.map(g => {
      if (anyNonIndexed && g.index) return g.toNonIndexed()
      return g
    })
    // Normalize attribute set to intersection across group (position, normal, uv)
    const commonAttrs = ['position', 'normal', 'uv', ...(mapped ? ['uv1','finish'] : [])].filter(a => normalized.every(g => g.attributes[a]))
    const prepared = normalized.map(g => {
      const extra = Object.keys(g.attributes).filter(a => !commonAttrs.includes(a))
      if (!extra.length) return g
      const c = g.clone()
      for (const a of extra) c.deleteAttribute(a)
      return c
    })
    const vertices = prepared.reduce((n, g) => n + g.attributes.position.count, 0)
    const indices = anyNonIndexed ? 0 : prepared.reduce((n, g) => n + (g.index?.count ?? 0), 0)
    const batch = new T.BatchedMesh(group.length, vertices, indices, finish)
    batch.frustumCulled = false // individual instances are culled after floor motion
    // Three tests each part against the light camera during the shadow pass
    // and the map camera during the main pass. Keep offscreen casters.
    batch.perObjectFrustumCulled = true
    batch.sortObjects = false
    batch.castShadow = batch.receiveShadow = true
    batch.userData.pickable = false
    scene.add(batch)
    const clones = new Map<Building,Map<string,T.MeshStandardMaterial>>()
    group.forEach(({building, mesh, swatch:base}, idx) => {
      const roles = clones.get(building) ?? new Map<string,T.MeshStandardMaterial>()
      const role = mesh.material.name
      let clone = roles.get(role)
      if (!clone) {
        clone = mapped ? mesh.material.clone() : finish.clone()
        clone.color.copy(base)
        clone.name = role
        roles.set(role,clone)
        clones.set(building,roles)
      }
      mesh.visible = false
      mesh.material = clone
      const geom = prepared[idx]
      const instance = batch.addInstance(batch.addGeometry(geom))
      if (geom !== mesh.geometry) geom.dispose()
      batch.setMatrixAt(instance, mesh.matrixWorld)
      batch.setColorAt(instance, base)
      const floor = building.floors.find(f => f.root === mesh || !!f.root?.getObjectById(mesh.id))
      building.parts.push({mesh, base, floor, batch, instance})
    })
  }
}

/** Merge static ENV__* sub-meshes sharing the same material + shadow mode to keep DrawCalls <= 60. */
function* mergeEnv(root: T.Object3D, materials: Materials) {
  const buckets = new Map<string, {material: T.MeshStandardMaterial; castShadow: boolean; meshes: T.Mesh[]}>()
  root.updateMatrixWorld(true)
  root.traverse(node => {
    if (!(node instanceof T.Mesh) || !node.visible || node.userData.buildingId) return
    node.userData.pickable = false
    const mat = node.material as T.MeshStandardMaterial
    const name = mat.name.replace(/\.\d+$/, '')
    const castShadow = /_(wall|fence|props|embankment|rail|flagpole)/i.test(node.name) ||
      /^(MAT_PLINTH_DARK|MAT_EMBANKMENT_STONE|MAT_METAL_DARK|MAT_FLAG_RED)$/.test(name)
    const key = (surfaces[name] ?? name) + '|' + (castShadow ? '1' : '0')
    let b = buckets.get(key)
    if (!b) {
      b = {material: materials.hydrate(mat), castShadow, meshes: []}
      buckets.set(key, b)
    }
    b.meshes.push(node)
  })
  for (const [key, {material, castShadow, meshes}] of buckets) {
    yield
    if (meshes.length === 1) {
      const m = meshes[0]
      m.receiveShadow = true
      m.castShadow = castShadow
      m.material = material
      continue
    }
    // Bake material swatches into vertex colours for shared texture families.
    // Preserve pre-existing terrain vertex variation (including RGBA exports).
    const keepColor = meshes.some(m => m.material !== meshes[0].material || !!m.geometry.attributes.color)
    if (keepColor) {
      material.vertexColors = true
      material.color.set(0xffffff)
    }
    const keepAttrs = keepColor ? ['position', 'normal', 'uv', 'color'] : ['position', 'normal', 'uv']
    const geos = meshes.map(m => {
      const g = m.geometry.index ? m.geometry.toNonIndexed() : m.geometry.clone()
      for (const a of Object.keys(g.attributes)) if (!keepAttrs.includes(a)) g.deleteAttribute(a)
      if (keepColor) {
        const base = (m.material as T.MeshStandardMaterial).color
        const src = g.attributes.color
        const colors = new T.BufferAttribute(new Float32Array(g.attributes.position.count*3),3)
        for (let i=0; i<colors.count; ++i) colors.setXYZ(i,
          base.r*(src?.getX(i) ?? 1), base.g*(src?.getY(i) ?? 1), base.b*(src?.getZ(i) ?? 1))
        g.setAttribute('color',colors)
      }
      g.applyMatrix4(m.matrixWorld)
      m.visible = false
      return g
    })
    const merged = mergeGeometries(geos, false)
    geos.forEach(g => g.dispose())
    if (!merged) {
      meshes.forEach(m => { m.visible = true; m.receiveShadow = true; m.castShadow = castShadow; m.material = material })
      continue
    }
    const mesh = new T.Mesh(merged, material)
    mesh.name = 'ENV__merged_' + key
    mesh.userData.pickable = false
    mesh.receiveShadow = true
    mesh.castShadow = castShadow
    root.add(mesh)
  }
}

function makeRing() {
  // Single-draw-call 3-band crimson orbit halo (saves 2 DrawCalls vs 3 nested RingMeshes).
  const geo = new T.RingGeometry(.90, 1.08, 128).rotateX(-Math.PI/2)
  const mat = new T.ShaderMaterial({
    transparent: true, depthWrite: false, side: T.DoubleSide, toneMapped: false,
    uniforms: { uColor: { value: new T.Color(red) } },
    vertexShader: 'varying vec2 vPos; void main(){ vPos = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `
      uniform vec3 uColor; varying vec2 vPos;
      void main(){
        float r = length(vPos);
        float a = 0.16;
        if (r >= 0.98 && r <= 1.00) a = 0.94;
        else if (r >= 1.068 && r <= 1.08) a = 0.52;
        gl_FragColor = vec4(uColor, a);
      }`
  })
  mat.forceSinglePass = true
  const ring = new T.Mesh(geo, mat)
  ring.userData.pickable = false
  ring.visible = false
  return ring
}

// Keep architectural contours. Showing every baluster, window divider and
// bevel through both sides of a faded building would obscure the target.
function contours(shell: T.BufferGeometry, sculpted = false) {
  const edges = new T.EdgesGeometry(shell, sculpted ? 84 : 38)
  const pos = edges.getAttribute('position')
  shell.computeBoundingBox()
  const size = shell.boundingBox!.getSize(new T.Vector3())
  const center = shell.boundingBox!.getCenter(new T.Vector3())
  const spans = new Map<string, {index:number; length:number}>()
  const a = new T.Vector3(), b = new T.Vector3()
  for (let i = 0; i < pos.count; i+=2) {
    a.fromBufferAttribute(pos,i)
    b.fromBufferAttribute(pos,i+1)
    const length = a.distanceTo(b)
    const axis = Math.abs(a.y-b.y) > .7*length ? 'y' :
      Math.abs(a.x-b.x) > Math.abs(a.z-b.z) ? 'x' : 'z'
    if (length < Math.max(2.8, .38*size[axis])) continue
    // Repeated cornices have several nearly coincident edges. Keep just the
    // longest per facade bay, otherwise alpha accumulates into opaque bars.
    const mid = a.add(b).multiplyScalar(.5).sub(center)
    if (sculpted && Math.abs(mid.x) < .46*size.x && Math.abs(mid.z) < .46*size.z
        && mid.y < .42*size.y) continue
    const key = [axis,Math.round(mid.x/4),Math.round(mid.y/3),Math.round(mid.z/4)].join(',')
    if ((spans.get(key)?.length ?? 0) < length) spans.set(key,{index:i,length})
  }
  edges.setIndex(Array.from(spans.values()).flatMap(({index}) => [index,index+1]))
  return edges
}

function wireframe(building: Building) {
  const group = new T.Group()
  const lines = new T.LineBasicMaterial({color:red,transparent:true, toneMapped:false,depthWrite:false})
  const frost = new T.MeshStandardMaterial({color:'#EAF4FF',opacity:.16,transparent:true,roughness:.65,
    depthWrite:false,side:T.FrontSide})
  frost.forceSinglePass = true
  // One compact shell per independently moving storey.
  for (const floor of [undefined,...building.floors]) {
    const parts = building.parts.filter(p => p.floor === floor && !/^MAT_(INTERIOR|METAL|ROOF_EQUIP)/.test(p.mesh.material.name))
    if (!parts.length) continue
    // Normalize to position-only non-indexed geometries so mixed UV0/UV1 hero meshes merge cleanly.
    const geometry = parts.map(({mesh}) => {
      const g = mesh.geometry.index ? mesh.geometry.toNonIndexed() : mesh.geometry.clone()
      for (const attr of Object.keys(g.attributes)) if (attr !== 'position') g.deleteAttribute(attr)
      return g.applyMatrix4(mesh.matrixWorld)
    })
    const shell = mergeGeometries(geometry)
    geometry.forEach(g => g.dispose())
    if (!shell) continue
    const edges = new T.LineSegments(contours(shell,building.sculpted), lines)
    const body = new T.Mesh(shell, frost)
    edges.renderOrder = 3
    body.renderOrder = 2
    edges.userData.floor = body.userData.floor = floor?.index ?? 0
    group.add(edges, body)
    if (floor) {
      // G07 compliance: neutral ice-blue / bright white outline highlight (zero clash with #10B981 coverage green)
      const highlight = new T.Mesh(shell,new T.MeshBasicMaterial({
        color:'#E8F6FF',opacity:.22,transparent:true,depthWrite:false,toneMapped:false,
        polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1
      }))
      highlight.renderOrder = 3
      highlight.userData.floor = floor.index
      highlight.userData.floorId = floor.id
      const outline = new T.LineSegments(contours(shell),new T.LineBasicMaterial({
        color:'#F0F9FF',opacity:.98,transparent:true,toneMapped:false,depthWrite:false
      }))
      outline.renderOrder = 4
      outline.userData.floor = floor.index
      outline.userData.floorId = floor.id
      group.add(highlight, outline)
    }
  }
  group.userData.pickable = false
  return group
}

export class Buildings {
  readonly all: Map<string,Building>
  private ring = makeRing()
  private notice: HTMLElement
  private caster = new T.Raycaster()
  private scope?: Set<string>
  private states: BuildingStates = {}
  private filter: CoverageState[] | null = null
  private layer: SemanticLayerMode = 'original'
  private mode: OcclusionMode = 'none'
  private hovered: Building | null = null
  selected: Building | null = null
  private currentFloor?: Building
  shadowDirty = true
  private width = 1
  private height = 1

  constructor(private scene: T.Scene, root: T.Object3D, data: SiteBlueprint, private materials: Materials,
      private overlay: HTMLElement, click: (id:string) => void, private reduced: boolean, private mobile: boolean,
      private pickFloor: (id:string,floorId:string) => void) {
    this.all = index(root,data,overlay,click)
    this.notice = element(overlay,'div',anchor+pill+'top:auto;bottom:40px;left:50%;transform:translateX(-50%);',
      '仅有整栋口径，严禁自动推算单层信号')
    this.notice.hidden = true
    scene.add(this.ring)
  }

  async assemble(root:T.Object3D, signal:AbortSignal) {
    // Yield between completed material groups. No partial batches are
    // drawn or attached to a subsequent site when navigation changes.
    let start=performance.now()
    for (const groups of [batch(this.scene,this.all,this.materials),mergeEnv(root,this.materials)]) {
      for (const _ of groups) {
        if (performance.now()-start<6) continue
        await nextFrame()
        signal.throwIfAborted()
        start=performance.now()
      }
    }
  }

  get isAnimating() { return !!this.currentFloor }
  resize(w: number, h: number) { this.width = w; this.height = h }
  setScope(ids?: string[]) { this.scope = ids && new Set(ids); this.apply({}) }
  apply(states: BuildingStates) { this.states = states; this.refresh() }
  semantic(mode: SemanticLayerMode) { this.materials.semantic.value = mode !== 'original'; this.layer = mode; this.refresh() }
  private matchedIds: Set<string> | null = null
  legend(filter: CoverageState[] | null, ids?: string[]) {
    this.filter = filter
    this.matchedIds = ids ? new Set(ids) : null
    this.refresh()
  }
  occlusion(mode: OcclusionMode) { this.mode = mode }
  hover(id: string | null) {
    const next = id ? this.all.get(id) ?? null : null
    if (this.hovered === next) return false
    const old = this.hovered
    this.hovered = next
    if (old) this.paint(old)
    if (next) this.paint(next)
    return true
  }

  select(target: Building | null) {
    const old = this.selected
    if (old && old !== target && old.slice) {
      // A second selection may arrive in the middle of a transition.
      this.slice(old.buildingId,{exploded:false})
      this.animateSlice(Infinity)
    }
    this.selected = target
    this.ring.visible = !!target
    if (target) this.ring.position.set(target.center.x,Math.max(.32,target.bounds.min.y+.1),target.center.z)
    if (old) this.paint(old)
    if (target) this.paint(target)
  }

  private refresh() { for (const b of this.all.values()) this.paint(b) }
  private paint(b: Building) {
    const selected = b === this.selected
    const state = this.states[b.buildingId]
    const outside = this.scope && !this.scope.has(b.buildingId)
    const status = outside ? 'out_of_scope' : state?.coverage ?? 'unknown'
    const [color,symbol,description] = coverage[status]
    const match = (!this.filter || this.filter.includes(status)) && (!this.matchedIds || this.matchedIds.has(b.buildingId))
    const semantic = this.layer !== 'original'
    const tint = new T.Color(color)
    for (const {mesh,base,batch,instance,floor} of b.parts) {
      const m = mesh.material
      m.color.copy(base)
      if (semantic && /^MAT_(WALL_|ROOF_(CONCRETE|TERRACOTTA))/.test(m.name)) {
        // Desaturate base wall/roof color before semantic tinting to prevent brick-red + blue turning purple.
        const lum = m.color.r * 0.2126 + m.color.g * 0.7152 + m.color.b * 0.0722
        m.color.setRGB(
          T.MathUtils.lerp(m.color.r, lum, 0.90),
          T.MathUtils.lerp(m.color.g, lum, 0.90),
          T.MathUtils.lerp(m.color.b, lum, 0.90),
        )
        m.color.lerp(tint,.45)
      }
      if (!match) m.color.multiplyScalar(.29)
      if (b === this.hovered) m.color.lerp(new T.Color('#ffffec'),.18)
      if (floor && floor.id === b.slice?.active) m.color.lerp(new T.Color('#E8F6FF'),.34)
      const showPart = !b.sections && !b.obscuring && !b.faded && !(b.distant && detail(m,this.mobile))
      if (batch && instance !== undefined) {
        batch.setColorAt(instance, m.color)
        batch.setVisibleAt(instance, showPart)
      } else {
        mesh.visible = showPart
      }
    }
    b.sections?.paint(b.slice?.active)
    const label = state?.label ?? b.meta?.name ?? b.buildingId
    b.name.textContent = label
    b.name.hidden = !selected && this.hovered !== b
    b.suggestion.hidden = !state?.hasSuggestion || !match
    b.badge.hidden = !semantic || !match
    b.badge.title = label + ' · ' + description
    b.badge.setAttribute('aria-label',b.badge.title)
    b.badge.textContent = symbol
    b.badge.style.backgroundColor = color
    if ((selected || b.faded) && !b.wire) {
      b.wire = wireframe(b)
      this.scene.add(b.wire)
    }
    if (b.wire) {
      b.wire.visible = !b.sections && (selected || b.faded)
      for (const object of b.wire.children) {
        if (object instanceof T.Mesh) object.visible = object.userData.floorId ?
          selected && object.userData.floorId === b.slice?.active : b.faded
        if (object instanceof T.LineSegments) {
          if (object.userData.floorId) {
            object.visible = selected && object.userData.floorId === b.slice?.active
          } else {
            object.visible = selected || b.faded
            object.material.opacity = selected ? .95 : .72
            object.material.color.set(selected ? red : '#FFFFFF')
          }
        }
      }
    }
  }

  pick(x: number, y: number, camera: T.Camera) {
    const world = (z: number) => new T.Vector3(2*x/this.width-1,1-2*y/this.height,z).unproject(camera)
    const origin = world(-1)
    this.caster.set(origin,world(.5).sub(origin).normalize())
    const candidates: Surface[] = []
    for (const b of this.all.values()) {
      if (b.obscuring) continue
      if (b.sections) candidates.push(...b.sections.group.children as Surface[])
      else if (!b.faded && (b.lift || this.caster.ray.intersectsBox(b.bounds))) candidates.push(...b.meshes)
    }
    const hits = this.caster.intersectObjects(candidates,false)
    const ids = [...new Set<string>(hits.map(hit => hit.object.userData.buildingId))]
    const hit=hits[0]
    const sections=this.selected?.sections
    let floorId: string | undefined
    if (hit && sections && hit.object.parent===sections.group && hit.face && hit.object instanceof T.Mesh) {
      floorId=sections.plan.floors[hit.object.geometry.attributes.storey.getX(hit.face.a)]?.id
    }
    return {ids,floorId}
  }

  slice(id: string, state: FloorSliceState) {
    const b = this.all.get(id)
    if (!b || (!b.plan && !b.meta?.g07_slice_authorized)) return
    if (b.plan && state.exploded && !b.sections) {
      b.sections = new Sections(id,b.plan,b.parts,b.sculpted,b.root.userData.sectionPlateM)
      this.scene.add(b.sections.group)
      const plan = b.plan
      b.floors = plan.floors.map(({id:floorId,label:text},index)=>{
        const label = element(this.overlay,'button',anchor+pill+
          'font:600 12px/17px system-ui;padding:2px 7px;pointer-events:auto;cursor:pointer;border:0;',text)
        label.setAttribute('aria-label','选择'+text)
        label.onclick=()=>this.pickFloor(id,floorId)
        return {id:floorId,index,restY:plan.cuts[index-1] ?? 0,label}
      })
    }
    if (!b.floors.length) return
    const to = state.exploded ? b.plan?.gap ?? 4.2 : 0
    if (b.slice?.to !== to) {
      this.currentFloor = b
      b.slice = {start:performance.now(),from:b.lift,to}
    }
    b.slice.active = state.exploded ? state.activeFloorId : null
    for (const f of b.floors) {
      f.label.hidden = !state.exploded
      const active = f.id === b.slice.active
      if (b.sections) f.label.setAttribute('aria-pressed',String(active))
      f.label.style.backgroundColor = active ? '#E8F6FF' : '#fff'
      f.label.style.color = active ? '#0C4A6E' : '#193348'
      f.label.style.boxShadow = active ? '0 0 0 2px #7DD3FC, 0 2px 10px #0C4A6E44' : '0 2px 8px #12274633'
    }
    this.notice.hidden = !state.exploded || !!b.plan
    this.paint(b)
  }

  private animateSlice(now: number) {
    const b = this.currentFloor
    if (!b?.slice) return
    const {start,from,to} = b.slice
    const t = this.reduced ? 1 : T.MathUtils.clamp((now-start)/700,0,1)
    b.lift = T.MathUtils.lerp(from,to,1-(1-t)**3)
    if (b.sections) {
      b.sections.move(b.lift)
      if (t === 1 && !to) {
        b.sections.dispose()
        b.sections = undefined
        for (const f of b.floors) f.label.remove()
        b.floors = []
        b.slice = undefined
        this.paint(b)
      }
    } else {
      for (const floor of b.floors) if (floor.root) floor.root.position.y = floor.restY + floor.index*b.lift
      b.root.updateMatrixWorld(true)
      for (const part of b.parts) {
        if (part.batch && part.instance !== undefined) part.batch.setMatrixAt(part.instance, part.mesh.matrixWorld)
      }
      if (b.wire) for (const child of b.wire.children) child.position.y = child.userData.floor*b.lift
    }
    // Rebake after settling, without an extra shadow pass on each frame.
    if (t === 1) {
      this.shadowDirty = true
      this.currentFloor = undefined
    }
  }

  private place(node: HTMLElement, p: T.Vector3, camera: T.Camera) {
    p.project(camera)
    const visible = p.z >= -1 && p.z <= 1 && Math.abs(p.x) <= 1.05 && Math.abs(p.y) <= 1.1
    node.style.visibility = visible ? 'visible' : 'hidden'
    if (visible) node.style.transform = 'translate('+Math.round((p.x+1)*this.width/2)+'px,'+
      (Math.round((1-p.y)*this.height/2)-5)+'px) translate(-50%,-100%)'
  }

  private placeSections(b:Building, camera:T.Camera) {
    // Put tags just beyond the projected facade, irrespective of the bearing.
    // Thin dense labels on small screens, always retaining the active storey.
    const {min,max}=b.bounds
    const p=new T.Vector3()
    let right=-1
    for (const x of [min.x,max.x]) for (const z of [min.z,max.z]) {
      right=Math.max(right,p.set(x,b.center.y+b.lift*b.floors.length/2,z).project(camera).x)
    }
    const x=Math.min((right+1)*this.width/2+19, this.width-(this.mobile ? 80 : 388))
    const taken:number[]=[]
    const active=b.slice?.active
    const floors=b.floors.slice().sort((a,c)=>Number(c.id===active)-Number(a.id===active))
    for (const f of floors) {
      const top=b.plan!.cuts[f.index] ?? b.plan!.roofTop ?? max.y
      p.set(b.center.x,(top+f.restY)/2+f.index*b.lift,b.center.z).project(camera)
      const y=(1-p.y)*this.height/2
      const show=p.z>=-1 && p.z<=1 && x>=0 && !taken.some(t=>Math.abs(t-y)<22)
      f.label.style.visibility=show?'visible':'hidden'
      if (show) {
        taken.push(y)
        f.label.style.transform='translate('+Math.round(x)+'px,'+Math.round(y)+'px) translate(-50%,-50%)'
      }
    }
  }

  update(camera: T.Camera, now: number, animate = false) {
    this.animateSlice(now)
    const target = this.selected
    const eye = camera.position
    const ray = new T.Ray()
    let distance = 0
    const baseRays: T.Ray[] = []
    if (target) {
      ray.origin.copy(eye)
      ray.lookAt(target.center)
      distance = eye.distanceTo(target.center)
      const size = target.bounds.getSize(new T.Vector3())
      if (target.sections && this.mode === 'none') {
        for (const dx of [-.4,0,.4]) for (const dz of [-.4,.4]) {
          const base=target.center.clone().setY(1.5)
          base.x+=size.x*dx
          base.z+=size.z*dz
          baseRays.push(new T.Ray(eye).lookAt(base))
        }
      }
      const pulse = this.reduced || !animate ? 1 : 1+.024*Math.sin(now*.0038)
      this.ring.scale.set((size.x*.58+2)*pulse,1,(size.z*.68+3)*pulse)
    }
    // Distant lettering is subpixel in the overview. Always keep the selected
    // building's signs. Hysteresis avoids flicker while orbiting at the cutoff.
    const detailRange = this.mobile ? 260 : 550
    for (const b of this.all.values()) {
      const distant = target !== b && eye.distanceToSquared(b.center) > (detailRange-(b.distant ? 25 : 0))**2
      if (b.distant !== distant) {
        b.distant = distant
        for (const p of b.parts) if (detail(p.mesh.material,this.mobile)) {
          const visible = !distant && !b.obscuring && !b.faded && !b.sections
          if (p.batch && p.instance !== undefined) p.batch.setVisibleAt(p.instance,visible)
          else p.mesh.visible = visible
        }
      }
      // Clear only intervening buildings during an exploded view. Avoid
      // generating an X-ray mesh for every neighbour as the camera orbits.
      const obscuring = !!target?.sections && b !== target && this.mode === 'none'
        && b.center.clone().sub(eye).dot(ray.direction) < distance
        && (ray.intersectsBox(b.bounds) || baseRays.some(r=>r.intersectsBox(b.bounds)))
      if (obscuring !== b.obscuring) {
        b.obscuring = obscuring
        this.paint(b)
        this.shadowDirty = true
      }
      let faded = false
      if (target && b !== target && this.mode !== 'none') {
        const depth = b.center.clone().sub(eye).dot(ray.direction)
        const front = depth > 0 && depth < distance
        const explicit = target.meta?.default_front_occluders?.includes(b.buildingId) && eye.z > target.center.z && eye.y-target.center.y < .68*distance
        faded = this.mode === 'isolate_selected' || (front && (!!explicit || ray.intersectsBox(b.bounds)))
      }
      if (faded !== b.faded) { b.faded = faded; this.paint(b); this.shadowDirty = true }
      const show = !b.obscuring && !faded && !(b.name.hidden && b.badge.hidden && b.suggestion.hidden)
        && (!target?.slice?.to || b === target || !b.suggestion.hidden)
      b.label.style.display = show ? 'flex' : 'none'
      b.label.style.zIndex = b === target || b === this.hovered ? '1' : '0'
      if (show) {
        const roof=(b.plan?.roofTop ?? b.bounds.max.y)+b.lift*Math.max(0,b.floors.length-1)
        this.place(b.label,new T.Vector3(b.center.x,Math.max(b.bounds.max.y,roof),b.center.z),camera)
      }
      if (b.sections && b.slice?.to) this.placeSections(b,camera)
      else for (const f of b.floors) if (f.root && !f.label.hidden) {
        const p = f.root.getWorldPosition(new T.Vector3())
        p.x = b.bounds.max.x+1.5
        this.place(f.label,p,camera)
      }
    }
  }
}

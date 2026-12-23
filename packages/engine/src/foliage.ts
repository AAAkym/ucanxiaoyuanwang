import * as T from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { DeviceTier, SiteBlueprint } from './types.js'
import type { Resources } from './resources.js'
import { SUN_DIR } from './camera.js'

const sunGLSL = `vec3(${SUN_DIR.x.toFixed(4)}, ${SUN_DIR.y.toFixed(4)}, ${SUN_DIR.z.toFixed(4)})`

export interface TreePlacement {
  x: number; y: number; z: number; scale: number; rotY: number; species: string
}

type SpeciesKey = 'plane' | 'willow' | 'autumn' | 'pine'
const speciesOrder: SpeciesKey[] = ['plane', 'willow', 'autumn', 'pine']

function fallbackCrown(willow: boolean) {
  const cards = Array.from({length: 5}, (_, i) => {
    const card = new T.PlaneGeometry(willow ? 6 : 5.6, willow ? 6.8 : 5.4)
    card.rotateX(i < 3 ? .13 : i === 3 ? .97 : -.97)
    card.rotateY(i * Math.PI / 3)
    card.translate(0, i < 3 ? 5 : 5.7, 0)
    const normal = card.getAttribute('normal')
    for (let j = 0; j < normal.count; ++j) {
      const n = new T.Vector3().fromBufferAttribute(normal, j)
      n.y += .75
      n.normalize()
      normal.setXYZ(j, n.x, n.y, n.z)
    }
    return card
  })
  const geometry = mergeGeometries(cards)
  cards.forEach(card => card.dispose())
  return geometry
}

function extractGeometry(root: T.Object3D | null | undefined, name: string): T.BufferGeometry | null {
  if (!root) return null
  const node = root.getObjectByName(name)
  if (!node) return null
  root.updateMatrixWorld(true)
  const parts: T.BufferGeometry[] = []
  node.traverse(child => {
    if (!(child instanceof T.Mesh)) return
    const g = child.geometry.clone()
    g.applyMatrix4(child.matrixWorld)
    parts.push(g)
  })
  if (!parts.length) return null
  if (parts.length === 1) return parts[0]
  const anyNonIndexed = parts.some(g => !g.index)
  const norm = parts.map(g => {
    const out = anyNonIndexed && g.index ? g.toNonIndexed() : g
    for (const a of Object.keys(out.attributes)) if (!['position', 'normal', 'uv'].includes(a)) out.deleteAttribute(a)
    return out
  })
  const merged = mergeGeometries(norm, false)
  parts.forEach(g => g.dispose())
  norm.forEach(g => { if (!parts.includes(g)) g.dispose() })
  return merged
}

function mingde(site: SiteBlueprint, x: number, z: number) {
  return site.site_id === 'site-huel-zhengdong' && Math.abs(x-5.7) < 55 && z > 142 && z < 381
}

// Stable sampling across visits. Retain the shaded avenues, waterfront and
// landmark forecourts first, then distribute the remainder across the site.
function mobileTrees(trees: TreePlacement[], site: SiteBlueprint, fraction: number) {
  const landmarks = site.buildings.filter(b => b.is_hero_landmark && b.center_enu)
  function rank(t: TreePlacement) {
    const {x,z} = t
    const axis = mingde(site,x,z) || (site.site_id === 'site-henau-longzihu' && Math.abs(x-74)<35)
    const near = landmarks.some(({center_enu:[east,north]}) => (x-east)**2 + (z+north)**2 < 85**2)
    const hash = Math.imul(Math.round(x*1000),73856093) ^ Math.imul(Math.round(z*1000),19349663)
    return (axis || t.species === 'willow' ? 2 : near ? 1 : 0) + (hash >>> 0)/4294967296
  }
  return trees.map(t => ({t, score:rank(t)})).sort((a,b) => b.score-a.score)
    .slice(0,Math.round(trees.length*fraction)).map(row => row.t)
}

export function foliage(assets: Resources, placements: TreePlacement[], site: SiteBlueprint, tier: DeviceTier,
    speciesRoot?: T.Object3D | null) {
  const mobile = tier.startsWith('mobile')
  const trees = mobile ? mobileTrees(placements, site, tier === 'mobile-low' ? .35 : .4) : placements
  let update = (_eye: T.Vector3) => {}

  const species: Record<SpeciesKey, TreePlacement[]> = {plane: [], willow: [], autumn: [], pine: []}
  for (const tree of trees) {
    const key: SpeciesKey = /willow/i.test(tree.species) ? 'willow'
      : /pine|cedar|conifer|evergreen/i.test(tree.species) ? 'pine'
      : /autumn|redwood|ginkgo/i.test(tree.species) ? 'autumn' : 'plane'
    species[key].push(tree)
  }

  function size(transform: T.Object3D, x: number, z: number, scale: number) {
    if (mingde(site,x,z)) transform.scale.set(scale*1.19,scale*1.08,scale*1.19)
    else transform.scale.setScalar(scale)
  }

  function batchCanopy(group: TreePlacement[], geometry: T.BufferGeometry, material: T.Material, tint: string[]) {
    const mesh = new T.InstancedMesh(geometry, material, group.length)
    const transform = new T.Object3D()
    const color = new T.Color()
    group.forEach(({x,y,z,rotY,scale}, i) => {
      transform.position.set(x,y,z)
      transform.rotation.y = rotY
      size(transform,x,z,scale)
      transform.updateMatrix()
      mesh.setMatrixAt(i, transform.matrix)
      color.set(tint[i % tint.length])
      if (mingde(site,x,z)) color.setRGB(2.05 + .3*(i%3), 1.56, .63)
      mesh.setColorAt(i, color)
    })
    mesh.userData.pickable = false
    mesh.castShadow = mesh.receiveShadow = !mobile
    mesh.computeBoundingSphere()
    assets.scene.add(mesh)
  }

  // Render all 4 species' sculpted 3D branching trunks in ONE BatchedMesh DrawCall.
  const activeKeys = speciesOrder.filter(k => species[k].length > 0)
  if (trees.length && activeKeys.length) {
    const barkMat = new T.MeshStandardMaterial({color: '#735946', roughness: .92, metalness: 0})
    const fallbackTrunk = new T.CylinderGeometry(.085, .21, 5.2, 5, 1, true).translate(0, 2.6, 0)
    const rawTrunks = new Map<SpeciesKey, T.BufferGeometry>()
    for (const k of activeKeys) {
      rawTrunks.set(k, extractGeometry(speciesRoot, 'TRUNK_' + k) ?? fallbackTrunk.clone())
    }
    const anyNonIndexed = Array.from(rawTrunks.values()).some(g => !g.index)
    const cleanTrunks = new Map<SpeciesKey, T.BufferGeometry>()
    let totalVerts = 0, totalIdx = 0
    for (const [k, raw] of rawTrunks) {
      const g = anyNonIndexed && raw.index ? raw.toNonIndexed() : raw
      for (const a of Object.keys(g.attributes)) if (!['position', 'normal', 'uv'].includes(a)) g.deleteAttribute(a)
      cleanTrunks.set(k, g)
      totalVerts += g.attributes.position.count
      totalIdx += anyNonIndexed ? 0 : (g.index?.count ?? 0)
    }
    const distant = anyNonIndexed ? fallbackTrunk.toNonIndexed() : fallbackTrunk
    const barkBatch = new T.BatchedMesh(trees.length, totalVerts + distant.attributes.position.count,
      totalIdx + (distant.index?.count ?? 0), barkMat)
    const farId = barkBatch.addGeometry(distant)
    distant.dispose()
    if (distant !== fallbackTrunk) fallbackTrunk.dispose()
    const trunks: {x:number; y:number; z:number; gid:number; inst:number}[] = []
    barkBatch.frustumCulled = false
    barkBatch.perObjectFrustumCulled = true
    barkBatch.sortObjects = false
    barkBatch.castShadow = barkBatch.receiveShadow = !mobile
    barkBatch.userData.pickable = false
    const geomIds = new Map<SpeciesKey, number>()
    for (const [k, g] of cleanTrunks) {
      geomIds.set(k, barkBatch.addGeometry(g))
      g.dispose()
    }
    const transform = new T.Object3D()
    for (const k of activeKeys) {
      const gid = geomIds.get(k)!
      for (const {x, y, z, rotY, scale} of species[k]) {
        transform.position.set(x, y, z)
        transform.rotation.y = rotY
        size(transform,x,z,scale)
        transform.updateMatrix()
        const inst = barkBatch.addInstance(gid)
        trunks.push({x,y,z,gid,inst})
        barkBatch.setMatrixAt(inst, transform.matrix)
      }
    }
    // Only change the wood mesh. Leaf silhouettes and alpha shadows stay
    // stable. Use hysteresis to avoid toggling branches on a slow orbit.
    const radius = mobile ? 115 : 190
    update = eye => {
      for (const {x,y,z,gid,inst} of trunks) {
        const current = barkBatch.getGeometryIdAt(inst)
        const limit = radius + (current === gid ? 12 : 0)
        const d2 = (eye.x-x)**2 + (eye.y-y)**2 + (eye.z-z)**2
        const next = d2 < limit*limit ? gid : farId
        if (current !== next) barkBatch.setGeometryIdAt(inst,next)
      }
    }
    assets.scene.add(barkBatch)
  }

  const tints: Record<SpeciesKey, string[]> = {
    plane: ['#F4F9EE', '#E9F2DC', '#DFEBCE', '#F8FBF2', '#D8E6C8'],
    willow: ['#EEF7E4', '#E2F0D5', '#F4FAEA'],
    autumn: ['#FFE6B8', '#FFD79A', '#F9C982'],
    pine: ['#3F7354', '#37674A', '#497E5D', '#325E43'],
  }
  const textures: Record<SpeciesKey, string> = {
    plane: 'foliage_camphor',
    willow: 'foliage_willow',
    autumn: 'foliage_redwood',
    pine: 'foliage_redwood',
  }
  for (const key of activeKeys) {
    const group = species[key]
    const sculpted = extractGeometry(speciesRoot, 'CANOPY_' + key)
    const canopyGeo = sculpted ?? fallbackCrown(key === 'willow')
    canopyGeo.computeBoundingBox()
    const crownMinY = canopyGeo.boundingBox?.min.y ?? 1.5
    const crownSpan = Math.max(1.0, (canopyGeo.boundingBox?.max.y ?? 7.5) - crownMinY)
    const family = textures[key]
    const map = assets.texture(family + '_albedo.webp', true)
    const normalMap = assets.texture(family + '_normal.webp', false)
    // glTF exports UV origin at top-left (flipY=false), whereas Three.js PlaneGeometry uses bottom-left (flipY=true).
    map.flipY = !sculpted
    normalMap.flipY = !sculpted
    map.wrapS = map.wrapT = T.ClampToEdgeWrapping
    normalMap.wrapS = normalMap.wrapT = T.ClampToEdgeWrapping
    const leaves = new T.MeshStandardMaterial({
      map, normalMap, normalScale: new T.Vector2(.45, .45),
      alphaTest: key === 'autumn' || key === 'pine' ? .48 : .44,
      side: T.DoubleSide, roughness: .76, metalness: 0,
    })
    // Three's default program key only sees the callback source, not the captured species.
    leaves.customProgramCacheKey = () => 'foliage/' + key
    const sssTint = key === 'autumn' ? 'vec3(1.35, 0.90, 0.38)'
      : key === 'pine' ? 'vec3(0.55, 0.98, 0.48)'
      : 'vec3(1.15, 1.28, 0.40)'
    leaves.onBeforeCompile = shader => {
      shader.vertexShader = 'varying float vCrownFrac;\n' + shader.vertexShader.replace('#include <begin_vertex>', `
        #include <begin_vertex>
        vCrownFrac = clamp((position.y - ${crownMinY.toFixed(2)}) / ${crownSpan.toFixed(2)}, 0.0, 1.0);
      `)
      shader.fragmentShader = 'varying float vCrownFrac;\n' + shader.fragmentShader
      if (key === 'pine') {
        // Convert warm feathery redwood needles to neutral luminance before multiplying evergreen pine instance tints.
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          #include <map_fragment>
          float pineLum = dot(diffuseColor.rgb, vec3(0.299, 0.587, 0.114));
          diffuseColor.rgb = vec3(clamp(pineLum * 1.62, 0.30, 1.0)) * mix(0.76, 1.12, vCrownFrac);
        `)
      } else if (key === 'autumn') {
        // Lift warm russet redwood fronds slightly toward sunlit golden autumn foliage under AgX.
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          #include <map_fragment>
          diffuseColor.rgb = clamp(diffuseColor.rgb * vec3(1.25, 1.35, 1.05), 0.0, 1.0) * mix(0.78, 1.14, vCrownFrac);
        `)
      } else {
        // Lift dark linear camphor/willow albedo toward lush chlorophyll green with volumetric crown shading.
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          #include <map_fragment>
          diffuseColor.rgb = clamp(diffuseColor.rgb * vec3(1.02, 1.30, 0.76), 0.0, 1.0) * mix(0.68, 1.16, vCrownFrac);
        `)
      }
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <normal_fragment_begin>', `
          #include <normal_fragment_begin>
          normal = normalize(normal + mat3(viewMatrix) * vec3(0., .55, 0.));
        `)
        .replace('#include <opaque_fragment>', `
          vec3 fWN = normalize(inverseTransformDirection(normal, viewMatrix));
          vec3 fWV = normalize(inverseTransformDirection(normalize(vViewPosition), viewMatrix));
          float fBack = pow(clamp(dot(fWV, -${sunGLSL}), 0.0, 1.0), 2.5);
          float fWrap = clamp((dot(fWN, ${sunGLSL}) + 0.55) / 1.55, 0.0, 1.0);
          outgoingLight += diffuseColor.rgb * ${sssTint} * (0.14 * fWrap + 0.22 * fBack) * mix(0.45, 1.0, vCrownFrac);
          #include <opaque_fragment>
        `)
    }
    batchCanopy(group, canopyGeo, leaves, tints[key])
  }
  return {count:trees.length, update}
}

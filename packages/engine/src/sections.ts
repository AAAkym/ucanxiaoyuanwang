import * as T from 'three'
import { anchored, closeLibraryBays, structuralDeck } from './section-profiles.js'
import { surfaceFactors } from './landmark-atlas.js'
import type { FloorPlan } from './floor-plan.js'

type Surface = T.Mesh<T.BufferGeometry, T.MeshStandardMaterial>
type Part = {mesh: Surface; batch?: T.BatchedMesh}
type Vertex = number[] // world xyz, normal, UV0, baked AO UV1, optional baked RGB
const ice = new T.Color('#E8F6FF')
const slab = new T.Color('#B4B1A9')

// Sutherland–Hodgman against one horizontal plane. Preserve window reveals,
// textures and the original winding even when a wall spans many storeys.
function clip(polygon: Vertex[], y: number, above: boolean) {
  const out: Vertex[] = []
  let a = polygon[polygon.length-1]
  for (const b of polygon) {
    if ((a[1]-y)*(b[1]-y)<0) {
      const t = (y-a[1])/(b[1]-a[1])
      const v = a.map((value,i)=>value+(b[i]-value)*t)
      v[1] = y
      out.push(v)
    }
    if (above ? b[1]>=y : b[1]<=y) out.push(b)
    a = b
  }
  return out
}

class Buffer {
  positions: number[] = []
  normals: number[] = []
  uv: number[] = []
  uv1: number[] = []
  storeys: number[] = []
  colors: number[] = []
  finishes: number[] = []
  swatches: {start:number; end:number; color:T.Color}[] = []

  vertex(v: Vertex, index: number) {
    this.positions.push(v[0],v[1],v[2])
    this.normals.push(v[3],v[4],v[5])
    this.uv.push(v[6],v[7])
    this.uv1.push(v[8],v[9])
    this.storeys.push(index)
    if (v.length>10) this.colors.push(v[10],v[11],v[12])
  }

  tint(start: number, color: T.Color) {
    const end = this.storeys.length
    for (let i=start; i<end; ++i) this.colors.push(color.r,color.g,color.b)
    this.swatches.push({start,end,color})
  }

  deck(a: Vertex,b: Vertex,c: Vertex, y: number, index: number) {
    // Two faces belong to different floors and move apart with the facade.
    for (const p of [a,b,c]) this.vertex([p[0],y-.015,p[2],0,1,0,0,0,0,0],index)
    for (const p of [a,c,b]) this.vertex([p[0],y+.015,p[2],0,-1,0,0,0,0,0],index+1)
  }

  geometry() {
    const geometry = new T.BufferGeometry()
    geometry.setAttribute('position',new T.Float32BufferAttribute(this.positions,3).setUsage(T.DynamicDrawUsage))
    geometry.setAttribute('normal',new T.Float32BufferAttribute(this.normals,3))
    geometry.setAttribute('uv',new T.Float32BufferAttribute(this.uv,2))
    geometry.setAttribute('uv1',new T.Float32BufferAttribute(this.uv1,2))
    geometry.setAttribute('storey',new T.Float32BufferAttribute(this.storeys,1))
    if (this.finishes.length) geometry.setAttribute('finish',new T.Float32BufferAttribute(this.finishes,3))
    if (this.colors.length) geometry.setAttribute('color',new T.Float32BufferAttribute(this.colors,3))
    return geometry
  }
}

// The original campus batches stay untouched. Only the expanded building
// owns cut geometry, released on collapse, reselection or leaving the site.
export class Sections {
  readonly group = new T.Group()
  private active = new T.Uniform(-1)
  private pieces: {mesh:Surface; rest:Float32Array; source?:T.MeshStandardMaterial; swatches:Buffer['swatches']}[] = []
  constructor(readonly id:string, readonly plan:FloorPlan, parts:Part[], sculpted:boolean, plate?:number) {
    const {cuts} = plan
    const fixed = anchored[id]
    const shared = new Buffer()
    // A clipped atlas landmark still uses its own original lightmap. Reuse
    // the batch shader with the original UV1 and one swatch per finish.
    const facade = new Buffer()
    let surface: {material: T.MeshStandardMaterial, aoMap: T.Texture | null} | undefined
    const decks: [Vertex,Vertex,Vertex,number,number][] = []
    for (const {mesh,batch} of parts) {
      const baked = batch && batch.geometry.hasAttribute('finish')
      const target = baked ? facade : batch ? shared : new Buffer()
      const start = target.storeys.length
      const g = mesh.geometry, {position,normal,uv,uv1,color} = g.attributes
      const normalMatrix = new T.Matrix3().getNormalMatrix(mesh.matrixWorld)
      const p = new T.Vector3(), n = new T.Vector3()
      const vertices: Vertex[] = []
      for (let i=0; i<position.count; ++i) {
        p.fromBufferAttribute(position,i).applyMatrix4(mesh.matrixWorld)
        n.fromBufferAttribute(normal,i).applyNormalMatrix(normalMatrix)
        // GLB float32 quantization must not turn a face on a seam
        // into a wafer travelling with the wrong floor.
        const y=cuts.find(h=>Math.abs(h-p.y)<.0001) ?? p.y
        const v = [p.x,y,p.z,n.x,n.y,n.z,uv?.getX(i)??0,uv?.getY(i)??0,uv1?.getX(i)??0,uv1?.getY(i)??0]
        if (color && !batch) v.push(color.getX(i),color.getY(i),color.getZ(i))
        vertices.push(v)
      }
      const at = (i:number) => vertices[g.index ? g.index.getX(i) : i]
      for (let i=0; i<(g.index?.count??position.count); i+=3) {
        const a=at(i), b=at(i+1), c=at(i+2)
        const low=Math.min(a[1],b[1],c[1]), high=Math.max(a[1],b[1],c[1])
        if (fixed?.(a,b,c,low,high)) {
          target.vertex(a,-1); target.vertex(b,-1); target.vertex(c,-1)
          continue
        }
        // Standard buildings have an exact triangulated footprint at -0.30m.
        const cross = (b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2])
        if (!sculpted && !plan.gate && high<-.28 && Math.abs(cross)>1e-5) {
          cuts.forEach((y,f)=>decks.push([a,cross>0?b:c,cross>0?c:b,y,f]))
        } else if ((sculpted || plan.gate) && cross>1e-5 && high-low<.001) {
          cuts.forEach((y,f)=>{
            // Authored roof slabs preserve the courtyard voids. Never copy
            // the projecting porticoes, tower caps or dormers into the cut.
            if (plate == null ? structuralDeck(id,low,y) : Math.abs(low-plate)<.002)
              decks.push([a,b,c,y,f])
          })
        }
        let f=0
        // A top facing up at a seam closes the lower floor. A soffit
        // facing down belongs to the floor above it.
        while(f<cuts.length && low>=cuts[f] && !(high===cuts[f] && cross>0)) ++f
        let polygon = [a,b,c]
        for (; f<cuts.length && high>cuts[f]; ++f) {
          const below = clip(polygon,cuts[f],false)
          for (let j=2;j<below.length;++j) {
            target.vertex(below[0],f); target.vertex(below[j-1],f); target.vertex(below[j],f)
          }
          polygon = clip(polygon,cuts[f],true)
        }
        for (let j=2;j<polygon.length;++j) {
          target.vertex(polygon[0],f); target.vertex(polygon[j-1],f); target.vertex(polygon[j],f)
        }
      }
      if (baked) {
        const [r,m,brick]=surfaceFactors(mesh.material)
        for(let i=start;i<target.storeys.length;i++) target.finishes.push(r,m,brick)
        surface ??= {material:batch.material as T.MeshStandardMaterial,aoMap:mesh.material.aoMap}
      }
      if (batch) target.tint(start,mesh.material.color)
      else this.add(target,mesh.material)
    }
    // Swatches from the common campus batches and all horizontal cuts share
    // one draw. Custom T1 finishes retain their own textures and AO channels.
    const start=shared.storeys.length
    for (const deck of decks) shared.deck(...deck)
    if (decks.length) shared.tint(start,slab)
    if (id==='henau-bldg-574091420') {
      const wall=shared.storeys.length
      closeLibraryBays(cuts,(v,f)=>shared.vertex(v,f))
      shared.tint(wall,new T.Color('#A49C8F'))
    }
    if (shared.storeys.length) this.add(shared)
    if (surface) this.add(facade,surface.material,surface.aoMap)
  }

  private add(buffer:Buffer, source?:T.MeshStandardMaterial, localAO?:T.Texture|null) {
    const geometry=buffer.geometry()
    const material=source?.clone() ?? new T.MeshStandardMaterial({vertexColors:true,roughness:.68})
    if (localAO) {
      material.vertexColors=true
      material.aoMap=localAO
    }
    const key=source?.customProgramCacheKey() ?? 'swatch'
    material.customProgramCacheKey=()=>key+'/floor'
    material.onBeforeCompile=(shader,renderer)=>{
      source?.onBeforeCompile(shader,renderer)
      shader.uniforms.activeStorey=this.active
      shader.uniforms.ice={value:ice}
      shader.vertexShader='attribute float storey; varying float floorNumber;\n'+shader.vertexShader
        .replace('#include <begin_vertex>', '#include <begin_vertex>\n floorNumber = storey;')
      shader.fragmentShader='varying float floorNumber; uniform float activeStorey; uniform vec3 ice;\n'+
        shader.fragmentShader.replace('#include <opaque_fragment>',`
          if (floorNumber>=0. && abs(floorNumber-activeStorey)<.25) {
            outgoingLight = outgoingLight * .76 + ice * vec3(.24, .65, 1.06) * (.52 + .72 * diffuseColor.rgb);
          }
          #include <opaque_fragment>`).replace('#include <fog_fragment>',`
          #ifdef USE_FOG
            float ucanFogD = max(0.0, length(vViewPosition) - 620.0);
            #ifdef FOG_EXP2
              float fogFactor = 1.0 - exp( - fogDensity * fogDensity * ucanFogD * ucanFogD );
            #else
              float fogFactor = smoothstep( fogNear, fogFar, ucanFogD );
            #endif
            gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
          #endif`)
    }
    const mesh=new T.Mesh(geometry,material)
    mesh.castShadow=mesh.receiveShadow=true
    mesh.userData.buildingId=this.id
    this.group.add(mesh)
    const rest=Float32Array.from(buffer.storeys,(_,i)=>buffer.positions[i*3+1])
    this.pieces.push({mesh,rest,source,swatches:buffer.swatches})
  }

  paint(active?:string|null) {
    this.active.value=this.plan.floors.findIndex(f=>f.id===active)
    for (const {mesh,source,swatches} of this.pieces) {
      if (source && !swatches.length) mesh.material.color.copy(source.color)
      else {
        const attr=mesh.geometry.attributes.color
        for (const {start,end,color} of swatches) {
          if (attr.getX(start)===Math.fround(color.r) && attr.getY(start)===Math.fround(color.g) && attr.getZ(start)===Math.fround(color.b)) continue
          for (let i=start;i<end;i++) attr.setXYZ(i,color.r,color.g,color.b)
          attr.needsUpdate=true
        }
      }
    }
  }

  move(lift:number) {
    for (const {mesh,rest} of this.pieces) {
      const {position,storey}=mesh.geometry.attributes
      for(let i=0;i<rest.length;i++) position.setY(i,rest[i]+Math.max(0,storey.getX(i))*lift)
      position.needsUpdate=true
      mesh.geometry.boundingSphere=null
      mesh.geometry.boundingBox=null
    }
  }

  dispose() {
    this.group.removeFromParent()
    for (const {mesh} of this.pieces) {
      mesh.geometry.dispose()
      mesh.material.dispose()
    }
  }
}

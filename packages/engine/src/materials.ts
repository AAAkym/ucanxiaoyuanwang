import * as T from 'three'
import type { Resources } from './resources.js'
import type { CoverageState } from './types.js'

export const coverage: Record<CoverageState, [string, string, string]> = {
  full: ['#10B981', '✓', '全覆盖'],
  partial: ['#F59E0B', '◐', '部分覆盖'],
  uncovered: ['#EF4444', '×', '未覆盖'],
  unknown: ['#3B82F6', '?', '待核'],
  out_of_scope: ['#9CA3AF', '—', '不在服务范围']
}

export const surfaces: Record<string, string> = {
  MAT_WALL_LIMESTONE: 'granite_relief', MAT_WALL_REDBRICK: 'brick_relief',
  MAT_WALL_CREAM_PLASTER: 'white_plaster', MAT_WALL_GRAY_STONE: 'granite_relief',
  MAT_PLINTH_DARK: 'granite_relief', MAT_TRIM_STONE: 'plaza_granite',
  MAT_ROOF_CONCRETE: 'granite_relief', MAT_ROOF_TERRACOTTA: 'indoor_kiln_brick',
  MAT_INTERIOR_FLOOR: 'plaza_granite', MAT_INTERIOR_WALL: 'white_plaster',
  MAT_GROUND_LAWN: 'jiangnan_lawn', MAT_GROUND_LAWN_DEEP: 'jiangnan_lawn',
  MAT_GROUND_ASPHALT: 'town_asphalt', MAT_GROUND_PLAZA: 'plaza_granite',
  MAT_GROUND_CURB: 'plaza_granite', MAT_EMBANKMENT_STONE: 'bluestone_paving',
  MAT_SPORTS_TRACK: 'town_asphalt', MAT_SPORTS_TURF: 'jiangnan_lawn', MAT_SPORTS_COURT: 'white_plaster'
}
const finishes: Record<string, [number, number]> = {
  MAT_GLASS_WINDOW: [.09,.38], MAT_GLASS_CURTAIN: [.06,.48],
  MAT_INTERIOR_DARK: [.94, 0],
  MAT_METAL_DARK: [.34,.78], MAT_ROOF_SOLAR: [.16,.45], MAT_ROOF_EQUIP: [.48,.35],
  MAT_FLAG_RED: [.78, 0]
}

export class Materials {
  readonly semantic = new T.Uniform(false)
  private waves = new T.Vector2()
  private ripple?: T.Texture
  constructor(private assets: Resources) {}

  // Both real campuses use these finishes. Decode in parallel with
  // Draco workers instead of starting from the last landmark callback.
  preloadCampus() {
    for (const family of new Set(Object.values(surfaces))) {
      if (family==='indoor_kiln_brick') continue
      this.assets.texture(family+'_albedo.webp',true)
      this.assets.texture(family+'_normal.webp')
      this.assets.texture(family+'_orm.webp')
    }
  }

  // The per-primitive swatch is still set by Buildings.paint. Vary the PBR
  // factors independently of that colour and sample the original AO after it.
  landmarkFinish(aoMap:T.Texture) {
    const m=new T.MeshStandardMaterial({aoMap,aoMapIntensity:.88,envMapIntensity:1.65})
    m.name='MAT_WALL_GRAY_STONE'
    m.customProgramCacheKey=()=> 'campus/metric-brick'
    m.onBeforeCompile=shader=>{
      shader.vertexShader='attribute vec3 finish; varying vec3 vFinish; varying vec2 meters;\n'+
        shader.vertexShader.replace('#include <begin_vertex>',`
          #include <begin_vertex>
          vFinish=finish;
          meters=uv*3.2;
        `)
      shader.fragmentShader='varying vec3 vFinish; varying vec2 meters;\n'+shader.fragmentShader
        .replace('#include <roughnessmap_fragment>', 'float roughnessFactor=vFinish.x;')
        .replace('#include <metalnessmap_fragment>', 'float metalnessFactor=vFinish.y;')
        .replace('#include <color_fragment>',`
          #include <color_fragment>
          // Stagger the courses by half a brick. Fade joints before they
          // become subpixel to avoid moire in the avenue and campus views.
          vec2 cell=meters/vec2(.31,.105);
          vec2 footprint=max(fwidth(cell),vec2(.001));
          cell.x+=.5*mod(floor(cell.y),2.);
          vec2 edge=abs(fract(cell)-.5);
          vec2 joint=smoothstep(vec2(.483,.458)-.5*footprint,vec2(.483,.458)+.5*footprint,edge);
          float shade=fract(52.982*fract(dot(floor(cell),vec2(.06711,.00583))))-.5;
          float visibility=1.-smoothstep(.45,1.15,footprint.y);
          diffuseColor.rgb*=1.+vFinish.z*visibility*(.19*shade-.27*max(joint.x,joint.y));
        `)
    }
    return m
  }

  hydrate(source: T.MeshStandardMaterial) {
    const m = source.clone()
    const name = m.name.replace(/\.\d+$/, '')
    const family = surfaces[name]
    if (family) {
      const hadMap = !!m.map
      if (!m.map) m.map = this.assets.texture(family + '_albedo.webp', true)
      if (!m.normalMap) m.normalMap = this.assets.texture(family + '_normal.webp')
      m.normalScale.setScalar(.42)
      const orm = this.assets.texture(family + '_orm.webp')
      // Preserve offline Cycles-baked aoMap (UV1) on T1 hero landmarks when present.
      if (!m.aoMap) {
        m.aoMap = orm
        m.aoMapIntensity = .65
      } else {
        m.aoMapIntensity = .88
      }
      m.roughnessMap = m.metalnessMap = orm
      m.roughness = 1
      m.metalness = 1
      // Tint the sampled albedo too. Neutralizing only the material colour
      // leaves the red in a custom brick map underneath a blue Wi-Fi overlay.
      const tintable = /^MAT_(WALL_|ROOF_(CONCRETE|TERRACOTTA))/.test(name)
      m.customProgramCacheKey = () => `surface/${hadMap}/${tintable}`
      m.onBeforeCompile = shader => {
        if (tintable) {
          shader.uniforms.semantic = this.semantic
          shader.fragmentShader = 'uniform bool semantic;\n' + shader.fragmentShader
        }
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
          vec4 texel = texture2D(map, vMapUv);
          ${tintable ? 'if (semantic) texel.rgb = vec3(dot(texel.rgb,vec3(.2126,.7152,.0722)));' : ''}
          ${hadMap ? 'diffuseColor *= texel;' :
            'diffuseColor.rgb *= mix(vec3(1.), texel.rgb * 1.65, 0.38);'}
        `)
      }
    } else if (finishes[name]) {
      ;[m.roughness, m.metalness] = finishes[name]
      if (name.startsWith('MAT_GLASS')) m.envMapIntensity = 2.65
      if (name === 'MAT_FLAG_RED') m.side = T.DoubleSide
    } else if (name === 'MAT_WATER_LAKE') {
      m.roughness = .07
      m.metalness = .24
      m.envMapIntensity = 2.35
      m.normalMap = this.ripple = this.assets.texture('water_ripple_normal.webp')
      m.normalScale.setScalar(.32)
      const wavelet = this.assets.texture('jiangnan_wavelet_normal.webp')
      m.onBeforeCompile = shader => {
        shader.uniforms.wavelet = { value: wavelet }
        shader.uniforms.drift = { value: this.waves }
        shader.fragmentShader = 'uniform sampler2D wavelet; uniform vec2 drift;\n' +
          shader.fragmentShader.replace('#include <normal_fragment_maps>',
            T.ShaderChunk.normal_fragment_maps.replace('mapN.xy *= normalScale;', `
              vec3 wave = texture2D(wavelet, vNormalMapUv.yx * 1.83 + drift).xyz * 2. - 1.;
              mapN.xy = (mapN.xy + wave.yx * .68) * normalScale;
            `))
      }
    }
    if (name.startsWith('MAT_GROUND_LAWN')) {
      const tiled = m.onBeforeCompile.bind(m)
      m.customProgramCacheKey = () => 'lawn/world'
      m.onBeforeCompile = (shader,renderer) => {
        tiled(shader,renderer)
        shader.vertexShader = 'varying vec2 lawnXZ;\n' + shader.vertexShader.replace(
          '#include <begin_vertex>', '#include <begin_vertex>\n lawnXZ = (modelMatrix * vec4(position,1.)).xz;')
        shader.fragmentShader = `
          varying vec2 lawnXZ;
          float lawnHash(vec2 p) {
            vec3 q = fract(p.xyx * vec3(.1031,.1030,.0973));
            q += dot(q,q.yzx + 33.33);
            return fract((q.x+q.y)*q.z);
          }
          float lawnNoise(vec2 p) {
            vec2 i = floor(p), f = fract(p);
            f = f*f*(3.-2.*f);
            return mix(mix(lawnHash(i),lawnHash(i+vec2(1,0)),f.x),
                       mix(lawnHash(i+vec2(0,1)),lawnHash(i+vec2(1)),f.x),f.y);
          }
        ` + shader.fragmentShader.replace('#include <color_fragment>', `
          #include <color_fragment>
          float patchTone = .68*lawnNoise(lawnXZ/53.) + .32*lawnNoise(lawnXZ/17.);
          diffuseColor.rgb *= mix(vec3(.69,.79,.78),vec3(1.54,1.34,1.08),patchTone);
        `)
      }
    }
    return m
  }

  animate(seconds: number) {
    this.ripple?.offset.set(seconds * .017, seconds * .009)
    this.waves.set(-seconds * .036, seconds * .021)
  }
}

/** Screen-door fade at the city/site transition. The same threshold is used
 * for all surfaces at a pixel so buildings maintain normal depth occlusion. */
export function enableCampusFade(scene: T.Scene, fade: T.Uniform<number>) {
  const seen = new Set<T.Material>()
  scene.traverseVisible(mesh => {
    if (!(mesh instanceof T.Mesh)) return
    const material: T.Material = mesh.material
    if (seen.has(material)) return
    seen.add(material)
    const key = material.customProgramCacheKey()
    const compile = material.onBeforeCompile.bind(material)
    material.customProgramCacheKey = () => key + '/campus-fade'
    material.onBeforeCompile = (shader,renderer) => {
      compile(shader,renderer)
      shader.uniforms.campusFade = fade
      shader.fragmentShader = 'uniform float campusFade;\n' + shader.fragmentShader.replace(
        '#include <clipping_planes_fragment>', `
          #include <clipping_planes_fragment>
          if (campusFade < 1.0 && fract(52.982 * fract(dot(gl_FragCoord.xy, vec2(.06711056,.00583715)))) >= campusFade) discard;
        `)
    }
  })
}

import * as T from 'three'
import type { Resources } from './resources.js'
import type { CoverageState } from './types.js'
import { SUN_DIR } from './camera.js'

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
// Measured linear RGB albedo means + ORM R-channel median + detail blend strength.
// Normalizing tiling maps around 1.0 prevents double-darkening authored swatches.
const surfaceStats: Record<string, [number, number, number, number, number]> = {
  granite_relief: [0.506, 0.481, 0.421, 0.561, 0.42],
  brick_relief: [0.138, 0.144, 0.138, 0.565, 0.46],
  white_plaster: [0.817, 0.795, 0.709, 0.549, 0.34],
  plaza_granite: [0.251, 0.246, 0.227, 0.553, 0.42],
  indoor_kiln_brick: [0.086, 0.086, 0.081, 0.549, 0.42],
  jiangnan_lawn: [0.072, 0.173, 0.034, 0.549, 0.40],
  town_asphalt: [0.032, 0.034, 0.036, 0.878, 0.42],
  bluestone_paving: [0.184, 0.189, 0.178, 0.553, 0.44],
}
const finishes: Record<string, [number, number]> = {
  MAT_GLASS_WINDOW: [.08,.16], MAT_GLASS_CURTAIN: [.05,.22],
  MAT_INTERIOR_DARK: [.94, 0],
  MAT_METAL_DARK: [.34,.78], MAT_ROOF_SOLAR: [.16,.45], MAT_ROOF_EQUIP: [.48,.35],
  MAT_FLAG_RED: [.78, 0]
}
const sunGLSL = `vec3(${SUN_DIR.x.toFixed(4)}, ${SUN_DIR.y.toFixed(4)}, ${SUN_DIR.z.toFixed(4)})`
const worldPosChunk = `
  vec4 ucanWPos = vec4(transformed, 1.0);
  #ifdef USE_BATCHING
    ucanWPos = batchingMatrix * ucanWPos;
  #endif
  #ifdef USE_INSTANCING
    ucanWPos = instanceMatrix * ucanWPos;
  #endif
  ucanWPos = modelMatrix * ucanWPos;
`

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
    const m=new T.MeshStandardMaterial({aoMap,aoMapIntensity:.86,envMapIntensity:1.35})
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
      const hadBakedAO = !!m.aoMap
      const isGround = /^MAT_(GROUND_|EMBANKMENT_|SPORTS_|WATER_)/.test(name)
      const [mr, mg, mb, aoMed, mixStr] = surfaceStats[family]
      if (!m.map) m.map = this.assets.texture(family + '_albedo.webp', true)
      if (!m.normalMap) m.normalMap = this.assets.texture(family + '_normal.webp')
      m.normalScale.setScalar(isGround ? .36 : .42)
      const orm = this.assets.texture(family + '_orm.webp')
      // Preserve offline Cycles-baked aoMap (UV1) on T1 hero landmarks when present.
      if (!hadBakedAO) {
        m.aoMap = orm
        m.aoMapIntensity = .68
      } else {
        m.aoMapIntensity = .84
      }
      m.roughnessMap = m.metalnessMap = orm
      m.roughness = 1
      m.metalness = 1
      // Tint the sampled albedo too. Neutralizing only the material colour
      // leaves the red in a custom brick map underneath a blue Wi-Fi overlay.
      const tintable = /^MAT_(WALL_|ROOF_(CONCRETE|TERRACOTTA))/.test(name)
      const dryMasonry = /^MAT_(WALL_|ROOF_CONCRETE|TRIM_STONE|PLINTH_DARK|GROUND_PLAZA|GROUND_CURB|EMBANKMENT_STONE)/.test(name)
      const contactAO = !isGround && !hadBakedAO
      m.customProgramCacheKey = () => `surface/${family}/${hadMap}/${hadBakedAO}/${tintable}/${contactAO}/${dryMasonry}`
      m.onBeforeCompile = shader => {
        if (contactAO) {
          shader.vertexShader = 'varying float vUcanGroundY;\n' + shader.vertexShader.replace(
            '#include <project_vertex>', `#include <project_vertex>\n${worldPosChunk}\nvUcanGroundY = ucanWPos.y;`
          )
          shader.fragmentShader = 'varying float vUcanGroundY;\n' + shader.fragmentShader
        }
        if (tintable) {
          shader.uniforms.semantic = this.semantic
          shader.fragmentShader = 'uniform bool semantic;\n' + shader.fragmentShader
        }
        shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', hadMap ? `
          vec4 texel = texture2D(map, vMapUv);
          ${tintable ? 'if (semantic) texel.rgb = vec3(dot(texel.rgb,vec3(.2126,.7152,.0722)));' : ''}
          diffuseColor *= texel;
        ` : `
          vec4 texel = texture2D(map, vMapUv);
          vec3 normTex = clamp(texel.rgb / vec3(${mr}, ${mg}, ${mb}), 0.48, 1.60);
          ${tintable ? 'if (semantic) normTex = vec3(dot(normTex,vec3(.2126,.7152,.0722)));' : ''}
          diffuseColor.rgb *= mix(vec3(1.), normTex, ${mixStr});
        `)
        if (dryMasonry) {
          shader.fragmentShader = shader.fragmentShader.replace('#include <roughnessmap_fragment>', `
            #include <roughnessmap_fragment>
            roughnessFactor = clamp(roughnessFactor * 1.18, 0.70, 0.96);
          `)
        }
        if (!hadBakedAO || contactAO) {
          let aoCode = !hadBakedAO
            ? T.ShaderChunk.aomap_fragment.replace(
                'texture2D( aoMap, vAoMapUv ).r',
                `clamp(1.0 + (texture2D( aoMap, vAoMapUv ).r - ${aoMed}) * 1.45, 0.58, 1.0)`
              )
            : '#include <aomap_fragment>'
          if (contactAO) {
            aoCode += `
              float ucanBase = smoothstep(-0.05, 3.0, vUcanGroundY);
              reflectedLight.indirectDiffuse *= mix(0.56, 1.0, ucanBase);
              reflectedLight.indirectSpecular *= mix(0.70, 1.0, ucanBase);
            `
          }
          shader.fragmentShader = shader.fragmentShader.replace('#include <aomap_fragment>', aoCode)
        }
      }
    } else if (finishes[name]) {
      ;[m.roughness, m.metalness] = finishes[name]
      if (name.startsWith('MAT_GLASS')) {
        const curtain = name === 'MAT_GLASS_CURTAIN'
        m.envMapIntensity = 2.05
        m.customProgramCacheKey = () => curtain ? 'glass/curtain' : 'glass/window'
        m.onBeforeCompile = shader => {
          shader.vertexShader = 'varying vec3 vUcanGlassPos;\n' + shader.vertexShader.replace(
            '#include <project_vertex>', `#include <project_vertex>\n${worldPosChunk}\nvUcanGlassPos = ucanWPos.xyz;`
          )
          shader.fragmentShader = 'varying vec3 vUcanGlassPos;\n' + shader.fragmentShader.replace(
            '#include <opaque_fragment>', `
              vec3 gWN = normalize(inverseTransformDirection(normal, viewMatrix));
              vec3 gWV = normalize(inverseTransformDirection(normalize(vViewPosition), viewMatrix));
              vec3 gWR = reflect(-gWV, gWN);
              float gNdv = clamp(dot(gWN, gWV), 0.0, 1.0);
              float gFres = 0.10 + 0.90 * pow(1.0 - gNdv, 3.0);
              vec3 gSky = mix(vec3(0.46, 0.68, 0.88), vec3(0.16, 0.40, 0.74), smoothstep(0.0, 0.68, abs(gWR.y)));
              float gBand = 0.90 + 0.10 * sin(vUcanGlassPos.y * 1.85);
              float gSpec = pow(max(dot(gWR, ${sunGLSL}), 0.0), ${curtain ? '96.0' : '72.0'});
              vec3 gGlint = vec3(1.60, 1.46, 1.20) * gSpec * ${curtain ? '0.95' : '0.65'};
              outgoingLight = outgoingLight * 0.84 + gSky * gFres * gBand * ${curtain ? '0.48' : '0.34'} + gGlint;
              #include <opaque_fragment>
            `
          )
        }
      }
      if (name === 'MAT_FLAG_RED') m.side = T.DoubleSide
    } else if (name === 'MAT_WATER_LAKE') {
      m.roughness = .06
      m.metalness = .08
      m.envMapIntensity = 1.95
      m.normalMap = this.ripple = this.assets.texture('water_ripple_normal.webp')
      m.normalScale.setScalar(.28)
      const wavelet = this.assets.texture('jiangnan_wavelet_normal.webp')
      m.customProgramCacheKey = () => 'water/lake'
      m.onBeforeCompile = shader => {
        shader.uniforms.wavelet = { value: wavelet }
        shader.uniforms.drift = { value: this.waves }
        shader.vertexShader = 'varying vec2 vUcanWaterXZ;\n' + shader.vertexShader.replace(
          '#include <project_vertex>', `#include <project_vertex>\n${worldPosChunk}\nvUcanWaterXZ = ucanWPos.xz;`
        )
        shader.fragmentShader = 'uniform sampler2D wavelet; uniform vec2 drift; varying vec2 vUcanWaterXZ;\n' +
          shader.fragmentShader
            .replace('#include <normal_fragment_maps>',
              T.ShaderChunk.normal_fragment_maps.replace('mapN.xy *= normalScale;', `
                vec3 wave = texture2D(wavelet, vNormalMapUv.yx * 1.83 + drift).xyz * 2. - 1.;
                mapN.xy = (mapN.xy + wave.yx * .68) * normalScale;
              `))
            .replace('#include <opaque_fragment>', `
              vec3 wWN = normalize(inverseTransformDirection(normal, viewMatrix));
              vec3 wWV = normalize(inverseTransformDirection(normalize(vViewPosition), viewMatrix));
              float wNdv = clamp(dot(wWN, wWV), 0.0, 1.0);
              float wFres = 0.04 + 0.96 * pow(1.0 - wNdv, 4.6);
              vec3 wRefl = reflect(-wWV, wWN);
              vec3 wSky = mix(vec3(0.42, 0.68, 0.88), vec3(0.14, 0.38, 0.72), smoothstep(0.0, 0.65, max(0.0, wRefl.y)));
              float wVar = 0.5 + 0.5 * sin(vUcanWaterXZ.x * 0.045) * cos(vUcanWaterXZ.y * 0.045);
              vec3 wDeep = mix(vec3(0.02, 0.14, 0.21), vec3(0.05, 0.21, 0.28), wVar);
              float wSun = pow(max(dot(wRefl, ${sunGLSL}), 0.0), 140.0);
              outgoingLight = mix(outgoingLight * 0.35 + wDeep * 0.68, outgoingLight * 0.52 + wSky * 0.48, wFres)
                + vec3(2.20, 2.00, 1.55) * wSun;
              #include <opaque_fragment>
            `)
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
          diffuseColor.rgb *= mix(vec3(.62,.90,.48),vec3(.98,1.12,.54),patchTone);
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

/** Use true per-pixel Euclidean distance from camera for fog. GeoFrame keeps viewMatrix
 * rotation at identity (breaking -mvPosition.z), and per-vertex length breaks on large ground planes. */
export function enableRadialFog(scene: T.Scene, fogStart: number) {
  const seen = new Set<T.Material>()
  scene.traverseVisible(mesh => {
    if (!(mesh instanceof T.Mesh)) return
    const material: T.Material = mesh.material
    if (seen.has(material) || ('fog' in material && !material.fog)) return
    seen.add(material)
    const key = material.customProgramCacheKey()
    const compile = material.onBeforeCompile.bind(material)
    material.customProgramCacheKey = () => key + '/rfog-' + fogStart
    material.onBeforeCompile = (shader, renderer) => {
      compile(shader, renderer)
      if (shader.fragmentShader.includes('vViewPosition')) {
        shader.fragmentShader = shader.fragmentShader.replace('#include <fog_fragment>', `
          #ifdef USE_FOG
            float ucanFogD = max(0.0, length(vViewPosition) - ${fogStart.toFixed(1)});
            #ifdef FOG_EXP2
              float fogFactor = 1.0 - exp( - fogDensity * fogDensity * ucanFogD * ucanFogD );
            #else
              float fogFactor = smoothstep( fogNear, fogFar, ucanFogD );
            #endif
            gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
          #endif
        `)
      } else {
        shader.vertexShader = shader.vertexShader.replace('#include <fog_vertex>', `
          #ifdef USE_FOG
            vFogDepth = max(0.0, length(mvPosition.xyz) - ${fogStart.toFixed(1)});
          #endif
        `)
      }
    }
  })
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

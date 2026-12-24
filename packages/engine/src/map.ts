import maplibre, { type Map as LibreMap, type StyleSpecification, type CustomRenderMethodInput,
  type GeoJSONSource, type FilterSpecification, type MapOptions, type DragPanOptions } from 'maplibre-gl'
import { Protocol } from 'pmtiles'
import * as T from 'three'
import type { Campus3DEngineOptions, EngineEvents, MapPreset, SiteBlueprint, SpatialBlueprint } from './types.js'
import { json, local } from './resources.js'

export const ZHENGZHOU_BOUNDS: [[number, number], [number, number]] = [[112.60, 34.15], [114.35, 35.15]]
export const PAN_INERTIA: DragPanOptions = { linearity: 0.25, deceleration: 2000, maxSpeed: 1800 }

let protocol: Protocol | undefined
function resource(path: string) {
  const archive = path.startsWith('pmtiles://')
  const url = local(archive ? path.slice(10) : path).replaceAll('%7B', '{').replaceAll('%7D', '}')
  return archive ? 'pmtiles://' + url : url
}

export async function styleFor(options: Campus3DEngineOptions, signal: AbortSignal) {
  const style = await json<StyleSpecification>(options.styleUrl ?? '/map/style.daylight.json', signal)
  if (typeof style.sprite === 'string') style.sprite = local(style.sprite)
  else style.sprite?.forEach(s => { s.url = local(s.url) })
  if (style.glyphs) style.glyphs = resource(style.glyphs)
  for (const source of Object.values(style.sources)) {
    if ('url' in source && source.url) source.url = resource(source.url)
    if ('tiles' in source && source.tiles) source.tiles = source.tiles.map(resource)
  }
  // The calibrated source below replaces the generic POI labels.
  style.layers = style.layers.filter(l => l.id !== 'universities')
  return style
}

export function view(preset: MapPreset) {
  return {center: preset.center_wgs84, zoom: preset.zoom, pitch: preset.pitch, bearing: preset.bearing, elevation: 0}
}

export function cityView(data: SpatialBlueprint, container: HTMLElement) {
  const preset = view(data.city_overview_camera.zhengzhou_city)
  const w = Math.max(320, container.clientWidth)
  // Shift initial desktop overview slightly west-north at zoom 11.0 so
  // Zhengzhou University (Main Campus) stays unclustered AND clear of the top-left KPI card.
  if (w >= 960) {
    preset.center = [preset.center[0] - 0.048, preset.center[1] + 0.015]
  }
  preset.zoom += Math.min(0, Math.log2(w / 1024))
  return preset
}

export function createMap(container: HTMLElement, style: StyleSpecification, data: SpatialBlueprint,
    ratio: number, reduced: boolean, select: (pin: EngineEvents['campusClick']) => void, error: (e: Error) => void,
    onHover?: (active: boolean) => void, compact=false) {
  if (!protocol) {
    protocol = new Protocol()
    maplibre.addProtocol('pmtiles', protocol.tile)
  }
  const map = new maplibre.Map({
    container, style, ...cityView(data,container),
    localIdeographFontFamily: false,
    // MapLibre 5 accepts true at runtime but narrows its declaration to false | options.
    attributionControl: true as MapOptions['attributionControl'],
    transformRequest: url => ({url: resource(url)}),
    dragPan: reduced ? true : PAN_INERTIA,
    dragRotate: false,
    boxZoom: false,
    clickTolerance: 6,
    bearingSnap: 0,
    maxBounds: ZHENGZHOU_BOUNDS,
    maxPitch: 82, maxZoom: 23, minZoom: 9.2, pixelRatio: ratio,
    renderWorldCopies: false, canvasContextAttributes: { antialias: !compact },
    ...(compact?{maxTileCacheSize:48,fadeDuration:0}:{}),
  })
  map.scrollZoom.setWheelZoomRate(1 / 380)
  // Enable shader-affecting extensions before MapLibre compiles the city.
  // Enabling them on first entry can invalidate the entire live program cache.
  const gl=map.getCanvas().getContext('webgl2')
  gl?.getExtension('WEBGL_multi_draw')
  gl?.getExtension('WEBGL_clip_cull_distance')
  gl?.getExtension('KHR_parallel_shader_compile')
  map.on('error', e => error(e.error))
  map.once('load', () => {
    const points = data.city_context_verified_anchors.map(a => ({...a, calibrated: false}))
    for (const site of Object.values(data.sites)) {
      if (!site.is_isolated_demo && site.wgs84_origin)
        points.push({site_id: site.site_id, name: site.name, wgs84: site.wgs84_origin, calibrated: true})
    }
    map.addSource('campuses', {
      type: 'geojson', cluster: true, clusterMaxZoom: 12, clusterRadius: 44,
      data: {type: 'FeatureCollection', features: points.map(({site_id, name, wgs84, calibrated}) => ({
        type: 'Feature', geometry: {type: 'Point', coordinates: wgs84}, properties: {site_id, name, calibrated}
      }))}
    })
    map.addLayer({id:'campus-groups', type:'circle', source:'campuses', filter:['has','point_count'],
      paint:{'circle-color':'#E60012','circle-radius':19,'circle-stroke-width':2,'circle-stroke-color':'#fff'}})
    map.addLayer({id:'campus-count', type:'symbol', source:'campuses', filter:['has','point_count'],
      layout:{'text-field':'{point_count}','text-font':['Noto Sans Medium'],'text-size':15,'text-allow-overlap':true},
      paint:{'text-color':'#fff'}})
    map.addLayer({id:'campus-pins', type:'symbol', source:'campuses', filter:['!', ['has','point_count']],
      layout:{
        'icon-image':['case',['get','calibrated'],'pin-campus-unicom','pin-campus-pending'],
        'icon-anchor':'bottom','icon-allow-overlap':true,'icon-size':.9,
        'text-field':['get','name'],'text-font':['Noto Sans Medium'],'text-size':15,
        'text-anchor':'top','text-offset':[0,.12],'text-optional':true,'text-max-width':13,
        'symbol-sort-key':['case',['get','calibrated'],0,1]
      }, paint:{'text-color':'#142f47','text-halo-color':'#fff','text-halo-width':2}})
    map.on('click', 'campus-groups', async e => {
      const feature = e.features?.[0]
      if (!feature || feature.geometry.type !== 'Point') return
      const source = map.getSource<GeoJSONSource>('campuses')
      if (!source) return
      try {
        const zoom = await source.getClusterExpansionZoom(feature.properties.cluster_id)
        map.easeTo({center: feature.geometry.coordinates as [number,number], zoom, duration: reduced ? 0 : 480})
      } catch (reason) { error(reason as Error) }
    })
    map.on('click', 'campus-pins', e => {
      const f = e.features?.[0]
      if (!f || f.geometry.type !== 'Point') return
      const siteId = String(f.properties.site_id)
      const campusId = data.campuses.find(c => c.site_id === siteId)?.campus_id ?? null
      const tier = data.sites[siteId]?.priority_tier
      const available = tier === 'stage1_golden_vertical_slice' || tier === 'stage2_showcase_campus'
      if (!available) map.flyTo({center: f.geometry.coordinates as [number,number], zoom: 15, duration: reduced ? 0 : 850})
      select({siteId, campusId, name: f.properties.name, available})
    })
    for (const layer of ['campus-pins', 'campus-groups']) {
      map.on('mouseenter', layer, () => {
        if (onHover) onHover(true)
        else map.getCanvas().style.cursor = 'pointer'
      })
      map.on('mouseleave', layer, () => {
        if (onHover) onHover(false)
        else map.getCanvas().style.cursor = ''
      })
    }
  })
  return map
}

const campusHiddenLabels = new Set([
  'minor-road-names', 'road-names', 'river-names', 'lake-names',
  'city-lakes', 'neighbourhoods', 'districts',
])
const campusPaint: Record<string,string> = {
  land:'#D8D5CE', earth:'#D8D5CE', vegetation:'#B8C7A8', 'land-use':'#D1CFC6',
  walkways:'#C1BCAF', local:'#A6A6A2', arterial:'#919498', express:'#888C91',
  'local-case':'#BDB9AF', 'arterial-case':'#B9B6AE', 'express-case':'#B1ADA6',
}

export function showCampusPins(map: LibreMap, visible: boolean) {
  for (const id of ['campus-pins','campus-groups','campus-count']) {
    if (map.getLayer(id)) map.setLayoutProperty(id,'visibility',visible ? 'visible' : 'none')
  }
}

export function maskBuildings(map: LibreMap, style: StyleSpecification, site?: SiteBlueprint) {
  for (const layer of style.layers) {
    if (!map.getLayer(layer.id)) continue
    if (layer.type === 'fill-extrusion' && layer['source-layer'] === 'buildings') {
      let filter: FilterSpecification | null = layer.filter ?? null
      if (site?.bbox_wgs84) {
        const [w,s,e,n] = site.bbox_wgs84
        const polygon = {type:'Polygon', coordinates:[[[w,s],[e,s],[e,n],[w,n],[w,s]]]}
        // "within" only accepts point/line features. Distance is zero for polygons
        // contained in or touching the footprint, including tile-clipped features.
        const outside: FilterSpecification = ['>', ['distance', polygon], 0]
        filter = filter ? ['all', filter, outside] as FilterSpecification : outside
      }
      map.setFilter(layer.id, filter)
      continue
    }
    if (campusHiddenLabels.has(layer.id)) {
      map.setLayoutProperty(layer.id, 'visibility', site ? 'none' : 'visible')
    } else if (campusPaint[layer.id]) {
      const original = layer.paint as Record<string, unknown> | undefined
      const color = layer.type + '-color'
      map.setPaintProperty(layer.id, color, site ? campusPaint[layer.id] : original?.[color] ?? null)
      if (layer.type === 'line') {
        map.setPaintProperty(layer.id, 'line-opacity', site ? 1 : original?.['line-opacity'] ?? null)
      }
    }
  }
  // Enable daylight skybox + light-blue horizon atmospheric fog inside campus view (Zoom >= 14.5)
  // so 360° orbit and bird's-eye views detach from the flat 2D electronic basemap.
  if (typeof map.setSky === 'function') {
    map.setSky((site ? {
      'sky-color': '#7AB8F0',
      'horizon-color': '#D6EAF8',
      'fog-color': '#D4E6F5',
      'sky-horizon-blend': 0.55,
      'horizon-fog-blend': 0.85,
      'fog-ground-blend': 0.42,
    } : undefined) as never)
  }
}

export type MatrixInput = CustomRenderMethodInput | Float64Array | Float32Array | number[]
export class GeoFrame {
  readonly model: T.Matrix4
  readonly mvp = new T.Matrix4()
  readonly scale: number
  constructor(site: SiteBlueprint) {
    const m = maplibre.MercatorCoordinate.fromLngLat(site.wgs84_origin!, 0)
    this.scale = m.meterInMercatorCoordinateUnits()
    this.model = new T.Matrix4().makeTranslation(m.x,m.y,m.z)
      .scale(new T.Vector3(this.scale,-this.scale,this.scale)).multiply(new T.Matrix4().makeRotationX(Math.PI/2))
  }
  geographic(point: T.Vector3) {
    const {x,y,z} = point.clone().applyMatrix4(this.model)
    return new maplibre.MercatorCoordinate(x,y,z).toLngLat()
  }
  project(input: MatrixInput, camera: T.Camera) {
    const raw = 'length' in input ? input : input.defaultProjectionData?.mainMatrix ?? input.modelViewProjectionMatrix
    // Matrix4.elements are JS numbers. Cancel the Mercator origin at double
    // precision before WebGL uploads any uniforms. Also recover the true eye
    // for view-dependent IBL and occlusion (the inverse image of clip-space Z).
    this.mvp.fromArray(raw).multiply(this.model)
    const inverse = camera.projectionMatrixInverse.copy(this.mvp).invert()
    const eye = new T.Vector4(0,0,1,0).applyMatrix4(inverse)
    camera.position.set(eye.x,eye.y,eye.z).divideScalar(eye.w)
    camera.updateMatrixWorld()
    // Cancel Three's view translation. projection * view remains exactly MVP.
    camera.projectionMatrix.copy(this.mvp).multiply(camera.matrixWorld)
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()
  }
}

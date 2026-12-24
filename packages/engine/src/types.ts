export type DeviceTier = 'desktop-high' | 'desktop-medium' | 'mobile-medium' | 'mobile-low'
export type SemanticLayerMode = 'original' | 'wifi' | 'wired' | 'cellular_5g'
export type CoverageState = 'full' | 'partial' | 'uncovered' | 'unknown' | 'out_of_scope'
export type EngineMode = 'city' | 'site' | 'isolated_sandbox'
export type OcclusionMode = 'none' | 'xray_occluders' | 'isolate_selected'
export type CameraAngle = 'front' | 'back' | 'left' | 'right' | 'top' | 'auto'
export interface FocusOptions { angle?: CameraAngle; orbit?: boolean }
export interface FloorSliceState { exploded: boolean; activeFloorId?: string | null }
export interface Campus3DEngineOptions {
  container: HTMLElement
  blueprintUrl?: string
  styleUrl?: string
  initialMode?: 'city' | 'isolated_sandbox'
  deviceTier?: DeviceTier | 'auto'
  reducedMotion?: boolean
  /** Keep authored geometry while limiting resolution, texture memory and foliage. */
  compact?: boolean
  /** Disable the default pin navigation when the host handles campusClick. */
  autoEnterOnPin?: boolean
  /** Override filenames for deployments with a custom asset manifest (no extension). */
  modelNames?: Record<string, string>
}
export interface BuildingStatePayload {
  coverage: CoverageState
  hasSuggestion?: boolean
  suggestionCount?: number
  label?: string
}
export type BuildingStates = Record<string, BuildingStatePayload>
export interface EngineDiagnostics {
  mode: EngineMode
  activeSiteId: string | null
  activeCampusId: string | null
  fps: number
  idle: boolean
  drawCalls: number
  triangles: number
  geometries: number
  textures: number
  buildingCount: number
  treeCount: number
  deviceTier: DeviceTier
  renderCount?: number
}
export type LngLatPair = [number, number]
export interface MapPreset { center_wgs84: LngLatPair; zoom: number; pitch: number; bearing: number }
export interface SandboxPreset { target_enu: [number, number, number]; camera_enu: [number, number, number] }
export interface CampusZone {
  campus_id: string
  name: string
  colocated_with?: string
  service_buildings: string[]
  camera_presets?: Record<string, SandboxPreset>
}
export interface BuildingBlueprint {
  building_id: string
  name: string
  category: string
  levels: number | null
  height_m: number
  height_source: string
  center_enu: [number, number]
  center_wgs84?: LngLatPair
  default_front_occluders?: string[]
  zone_campus_id?: string
  g07_slice_authorized?: boolean
  is_hero_landmark?: boolean
}
export interface SiteBlueprint {
  site_id: string
  name: string
  priority_tier: string
  is_isolated_demo: boolean
  wgs84_origin: LngLatPair | null
  bbox_wgs84?: [number, number, number, number]
  camera_presets?: Record<string, MapPreset>
  zones?: CampusZone[]
  buildings: BuildingBlueprint[]
}
export interface CampusBlueprint {
  campus_id: string
  site_id: string
  school_id: string
  name: string
  is_isolated_demo: boolean
  colocated_with?: string
}
export interface SpatialBlueprint {
  sites: Record<string, SiteBlueprint>
  campuses: CampusBlueprint[]
  city_context_verified_anchors: { site_id: string; name: string; wgs84: LngLatPair }[]
  city_overview_camera: { zhengzhou_city: MapPreset; longzihu_corridor: MapPreset }
}
export interface EngineEvents {
  siteInterrupted: { siteId: string }
  siteLoading: {siteId:string; phase:string}
  siteVisible: { siteId: string }
  buildingHover: { buildingId: string | null }
  buildingSelect: { buildingId: string | null }
  floorSelect: { buildingId: string; floorId: string }
  candidatePick: { buildingIds: string[]; x: number; y: number }
  siteReady: { siteId: string; campusId: string; month: string; mode: EngineMode }
  cameraChange: { mode: EngineMode; center: [number, number, number]; bearing: number; pitch: number }
  metrics: EngineDiagnostics
  campusClick: { siteId: string; campusId: string | null; name: string; available: boolean }
  error: Error
}
export type EngineEvent = keyof EngineEvents

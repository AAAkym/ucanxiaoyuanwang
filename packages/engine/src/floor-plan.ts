// Heights of the horizontal seams in the authored GLBs, in metres above the
// campus datum. The last seam separates the crown, not an extra storey.
const seams: Record<string, number[]> = {
  'huel-bldg-574058097': [5.8,9.95,14.1,18.25,22.4,26],
  'huel-bldg-574058098': [4.62,8.72,12.84,16.96,21.08,26],
  'huel-bldg-574058100': [4.62,8.72,12.84,16.96,21.08,26],
  'huel-bldg-574058125': [4.38,8.69,13],
  'huel-bldg-574058101': [3.8,7.6,11.4,15.2,19.32,23.5],
  'huel-bldg-574058103': [3.66,8.28,12.9,17.52,22.14,26.76,31.38,36,40.62,45.24,48.52,56.83],
  'huel-bldg-central-ne': [5.45,9.84,13.72,17.46,20.12],
  'huel-bldg-central-w': [4.5,8.3,12.1,15.9,19.72],
  'huel-bldg-south-w': [6.7545],
  // Keep the arched arcade, glazed monitors and the eight hipped roofs intact.
  'henau-bldg-574091420': [5.97,8.57,11.17,13.84,17.25],
  'henau-bldg-574392449': [5.35,8.55,11.85,15.95],
  'henau-bldg-1079770665': [6.97],
  'henau-bldg-1183688791': [8.4828],
  // Photographic estimates in model space. Survey and ledger stay unchanged.
  'henau-bldg-545129412': [5.2,10,15,21.4],
  'henau-bldg-545129413': [5.2,10,15,21],
  'henau-bldg-545129414': [5.2,10,15,21],
  'henau-bldg-1079770663': [5.2,10,15,21],
  'henau-bldg-1079770664': [5.2,10,15,21.4],
  'henau-bldg-574091419': [4.54,9.08,13.62,18.16],
  'henau-bldg-1079679065': [4.88,9.95,14.6,20],
  'henau-bldg-1079679066': [4.88,9.95,14.6,20],
  'henau-bldg-1079679067': [4.88,9.95,14.6,20],
  'henau-bldg-574091418': [4.91,8.23,11.55,14.87,18.66],
  'henau-bldg-574091417': [7.51,17.6],
}

interface Source {
  buildingId: string
  levels: number | null
  modelLevels?: number | null
  heightM: number | null
  g07SliceAuthorized?: boolean
}

export function floorPlan({buildingId, levels, modelLevels, heightM, g07SliceAuthorized}: Source) {
  const custom = seams[buildingId]
  // Missing storey counts follow the same 3.6 m fallback as architecture.py.
  // Never write these illustrative counts back to the ledger or to G07.
  // Physical records can differ from the archived mesh. Keep controls in
  // sync with the renderer, whose seams are based on the original model.
  const count = modelLevels ?? levels ?? custom?.length ?? Math.max(2,Math.round((heightM ?? 0)/3.6))
  if (!g07SliceAuthorized && (!/^(huel|henau)-/.test(buildingId) || !heightM)) return null
  const cuts = custom ?? Array.from({length:count},(_,i)=>(i+1)*(heightM ?? 0)/count)
  const gate = cuts.length === 1
  const floors = Array.from({length:cuts.length+1},(_,i)=>({
    id: buildingId + (i === cuts.length ? '-ROOF' : '-F'+(i+1)),
    label: i === cuts.length ? (gate ? '门顶' : '屋顶') : gate ? '门体' : (i+1)+'F',
  }))
  const note = modelLevels && levels && modelLevels!==levels
    ? `按原模型展示 ${modelLevels} 层结构，公开资料为 ${levels} 层。网络状态仅到整栋。`
    : g07SliceAuthorized ? '仅有整栋口径，严禁自动推算单层信号' :
    (gate ? '门体结构示意' : '楼层结构示意' + (levels ? '' : '（按模型估算 '+count+' 层）')) + ' · 覆盖数据仅到整栋'
  // Only the lower auditorium rises beside the stationary clock.
  const clock = buildingId === 'huel-bldg-central-ne'
  const gap = clock ? 2.75 : 4.2
  const roofTop = clock ? 22.27 : undefined
  return {cuts, floors, note, gate, gap, roofTop}
}
export type FloorPlan = NonNullable<ReturnType<typeof floorPlan>>

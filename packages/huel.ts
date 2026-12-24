import records from '../data/registry/huel-scenario.json' with { type: 'json' }
import sources from '../data/registry/huel-public.json' with { type: 'json' }

export const HUEL = records.campus
export const evidence = sources
export const mockNames: Record<string,string> = records.aliases
const mockLevels: Record<string,number> = records.levels
type Medium = 'wired'|'wifi'|'cellular_5g'
type State = 'full'|'partial'|'uncovered'|'unknown'|'out_of_scope'
type Example = {
  network: Record<Medium,Record<string,string>>
  equipment: Record<string,number[]>
  landline_count:number
  wired_count:number
  broadband_accounts:number
}
const samples: Record<string,Example> = records.months
export interface HuelBuilding {
  reference?: { label?: string; alias?: string; levels?: number; area?: string; history?: string }
  modelLevels?: number|null
  simulatedCoverage?: boolean
  simulatedName?: boolean
  simulatedLevels?: boolean
}
interface Row extends HuelBuilding {
  buildingId:string
  name:string
  levels:number|null
  coverage: State
  sourceComplete:boolean
  acceptanceDate:string|null
}
interface Ledger {
  campusId:string
  equipment: {key:string; planned:number|null; installed:number|null; diff:number|null}[]
  landline_count:number|null
  wired_count:number|null
  broadband_accounts:number|null
}
export function withPreview<C extends Ledger, R extends Row>(
  original:C, items:R[], month:string, medium:Medium, show:boolean,
) {
  const ex = samples[month]
  const enabled = show && original.campusId === HUEL && ex && records.kind === 'simulation'
  if (!enabled) return {campus: original, rows:items}
  const rows = items.map(b=>{
    const id=b.buildingId
    const state=ex.network[medium][id]
    const row={...b}
    if (mockNames[id] && b.name.includes('待核')) {
      row.name=mockNames[id]+' · 模拟'
      row.simulatedName=true
    }
    if (mockLevels[id] && b.levels == null) {
      row.levels=mockLevels[id]
      row.simulatedLevels=true
    }
    if (!b.sourceComplete && !b.acceptanceDate && b.coverage==='unknown'
      && (state==='full'||state==='partial'||state==='uncovered')) {
      row.coverage=state
      row.simulatedCoverage=true
    }
    return row
  })
  // Do not mix a partial real ledger with made-up inventory.
  const empty = original.equipment.every(r=>r.installed==null && r.planned==null && ex.equipment[r.key])
    && original.landline_count==null && original.wired_count==null && original.broadband_accounts==null
  const campus = {...original, simulatedView:true, simulatedLedger:empty}
  if (empty) {
    campus.equipment = original.equipment.map(r=>{
      const [planned, installed]=ex.equipment[r.key]
      return {...r,planned,installed,diff:installed-planned}
    })
    for (const k of ['landline_count','wired_count','broadband_accounts'] as const) campus[k]=ex[k]
  }
  return {campus, rows}
}

export function referenceText(row: Row) {
  const ref=row.reference
  return [
    ref?.alias && ref.alias+' · 楼名按校内实拍索引对应',
    ref?.label && ref.label+' · 公寓管理清单列为 '+ref.levels+' 层',
    ref?.area,
    ref?.history,
    ref?.levels && row.modelLevels && ref.levels!==row.modelLevels
      ? `原三维模型标为 ${row.modelLevels} 层。档案按物业文件显示，模型外形保留。` : '',
    row.simulatedName && '名称为临时模拟编号，按北、中、南顺序排列。',
    row.simulatedLevels && '层数为演示值，按模型高度和每层 3.6 米估算。',
  ].filter(Boolean).join('　')
}

export function totals(rows: Row[]) {
  const result = {full:0, partial:0, uncovered:0, unknown:0, total:0}
  for(const b of rows) if (b.coverage!=='out_of_scope') {
    result[b.coverage]++
    result.total++
  }
  return result
}

import records from '../data/registry/huel-scenario.json' with { type: 'json' }
import sources from '../data/registry/huel-public.json' with { type: 'json' }
import longzihu from '../data/registry/henau-scenario.json' with { type: 'json' }
import henauPublic from '../data/registry/henau-public.json' with { type: 'json' }

export const HUEL = records.campus
export const HENAU = longzihu.campus
export const evidence = sources
export const henauEvidence = henauPublic.sources
export const hasPreview = (id?:string|null) => id === HUEL || id === HENAU
type Medium = 'wired'|'wifi'|'cellular_5g'
type State = 'full'|'partial'|'uncovered'|'unknown'|'out_of_scope'
type Example = {
  network: Record<Medium,Record<string,string>>
  equipment: Record<string,number[]>
  landline_count:number
  wired_count:number
  broadband_accounts:number
}
type Scenario = {
  campus:string
  kind:string
  months:Record<string,Example>
  aliases:Record<string,string>
  levels:Record<string,number>
}
const scenarios = new Map<string,Scenario>([[HUEL,records],[HENAU,longzihu]])
const henauLinks: Record<string,string[]> = henauPublic.links
const linkLabels: Record<string,string> = {
  guide:'新生网络指南', dorm:'宿舍组团清单', library:'管网工程公告', lab1:'消防维保公告', lab2:'实验楼建设报道',
}
export function referenceLinks(b: Row) {
  if (!b.reference) return []
  if (b.buildingId.startsWith('henau-')) {
    const urls: Record<string,string> = henauEvidence
    return (henauLinks[b.buildingId] ?? []).map(key=>({label:linkLabels[key],url:urls[key]}))
  }
  if (!b.buildingId.startsWith('huel-')) return []
  return [{label:'物业招标附件',url:evidence.source},
    ...(b.reference.history ? [{label:'图书馆报道',url:evidence.history}] : [])]
}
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
  acceptanceId?:string|null
}
interface Ledger {
  campusId:string
  month?:string
  equipmentSample?:unknown[]
  equipment: {key:string; planned:number|null; installed:number|null; diff:number|null}[]
  landline_count:number|null
  wired_count:number|null
  broadband_accounts:number|null
}
export function withPreview<C extends Ledger, R extends Row>(
  original:C, items:R[], month:string, medium:Medium, show:boolean,
) {
  const scenario = scenarios.get(original.campusId)
  const ex = scenario?.months[month]
  if (!show || scenario?.kind!=='simulation' || !ex?.network?.[medium]
    || (original.month && original.month!==month)
    || !items.length || items.some(b=>!Object.hasOwn(ex.network[medium],b.buildingId))) {
    return {campus:original, rows:items}
  }
  const {aliases:mockNames, levels:mockLevels} = scenario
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
    if (!b.sourceComplete && !b.acceptanceDate && !b.acceptanceId && b.coverage==='unknown'
      && (state==='full'||state==='partial'||state==='uncovered')) {
      row.coverage=state
      row.simulatedCoverage=true
    }
    return row
  })
  // Do not mix a partial real ledger with made-up inventory.
  const empty = !original.equipmentSample?.length && original.equipment.length===Object.keys(ex.equipment).length
    && original.equipment.every(r=>r.installed==null && r.planned==null && ex.equipment[r.key])
    && original.landline_count==null && original.wired_count==null && original.broadband_accounts==null
  const simulatedView = empty || rows.some(b=>b.simulatedName || b.simulatedLevels || b.simulatedCoverage)
  const campus = {...original, simulatedView, simulatedLedger:empty}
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
      ? `原模型为 ${row.modelLevels} 层。档案采用公开资料，三维剖切保留原模型结构。` : '',
    row.simulatedName && '按模型位置临时编号，仅用于演示。',
    row.simulatedLevels && (row.buildingId==='henau-bldg-1183688791'
      ? '按单层门体模拟，未取得实测层数。' : '按模型高度和每层 3.6 米估算，仅用于演示。'),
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

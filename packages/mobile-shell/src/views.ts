import { HUEL, HENAU, evidence, henauEvidence, hasPreview } from '../../huel'
import type { CoverageState, SemanticLayerMode } from '@ucan/engine'
import { accounts, type Account, type Building, type Campus, type CoverageSummary, type Medium, type Review } from './api'
import { icon, type IconName } from './icons'

export const layers: Record<SemanticLayerMode, string> = { original: '原貌', wifi: 'Wi-Fi', wired: '有线', cellular_5g: '5G' }
export const coverage: Record<CoverageState, [string, string]> = {
  full: ['✓', '全覆盖'], partial: ['◐', '部分'], uncovered: ['×', '未覆盖'], unknown: ['?', '待核'],
  out_of_scope: ['—', '不在服务范围'],
}
export const zones = { 'east-demo': '东苑', 'beichen-demo': '北辰', 'xihu-demo': '西湖' }
const category: Record<string, string> = { auditorium:'大学生科创中心 · 报告厅', training:'大学生科创中心 · 实训楼', lecture_hall:'学术讲堂', gate:'校门', lab:'实验楼', academic:'教学楼', gym:'体育馆', support:'配套服务', landmark:'地标', dorm: '宿舍', teaching: '教学楼', library: '图书馆', canteen: '食堂', sports: '体育设施', admin: '行政楼', other: '其他' }
const heightSource: Record<string, string> = { model_estimate:'模型估高', clock_estimate:'含钟塔，主体约 21 m', roof_estimate:'含屋顶，主体约 22 m', assumed: '估算，细节待核', demo_parametric_spec: '演示参数', levels: '按楼层推算', measured: '实测', osm_height: 'OSM 标注', osm_levels: '按 OSM 楼层推算' }

export const escape = (value: string) => value.replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]!))
export const badge = (state: CoverageState) => `<span class="badge ${state}"><b aria-hidden="true">${coverage[state][0]}</b> ${coverage[state][1]}</span>`
export const suggestionBadge = '<span class="badge suggested">待验收建议</span>'
export const summary = (counts: CoverageSummary) =>
  `${counts.full}/${counts.total} 全覆盖 · 部分${counts.partial} · 未覆盖${counts.uncovered} · 待核${counts.unknown}`

export function chip(action: string, label: string, value = '', selected?: boolean) {
  return `<button type="button" class="chip" data-action="${action}" data-value="${escape(value)}"${selected === undefined ? '' : ` aria-pressed="${selected}"`}>${escape(label)}</button>`
}

export function iconButton(action: string, name: IconName, label: string, selected?: boolean) {
  return `<button type="button" class="icon-button" data-action="${action}" aria-label="${label}"${selected === undefined ? '' : ` aria-pressed="${selected}"`}>${icon(name)}<span>${label}</span></button>`
}

export function overview(campus: Campus | null, medium: Medium) {
  if (!campus) return '<p class="muted">在地图上轻触校址，或搜索学校、校区和楼号。</p><button type="button" class="secondary" data-action="reviews">我的待核查</button>'
  const zone = campus.colocatedWith ?? campus.campusId
  const counts = campus.coverage[medium]
  const status = counts.total || !hasPreview(campus.campusId) ? summary(counts) : '暂无正式覆盖统计，应服务范围待核'
  return `<p class="campus-summary"><strong>${layers[medium]}</strong> ${status}</p>
    ${hasPreview(campus.campusId)?`<div class="chips">${chip('huel-toggle',campus.simulatedView?'关闭模拟':'显示模拟')+' '+chip('equipment','校区台账')}</div>`:''}
    ${campus.campusId===HUEL?`<p class="muted">联通合同要求 ≥ 500 M · 郑东、文北　<a href="${evidence.contract}" target="_blank" rel="noreferrer">附件 ↗</a></p>`:''}
    ${campus.campusId===HENAU?`<p class="muted">龙子湖、文化路合计约 2.3 万个信息点　<a href="${henauEvidence.upgrade}" target="_blank" rel="noreferrer">校方公告 ↗</a>　<a href="/registry.html?school=4141010466">河农档案 ↗</a></p>`:''}
    ${campus.simulatedView ? `<p class="compliance">${escape(campus.month)} · 按模型对象模拟，不计入正式统计。</p>`:counts.sourceComplete ? '' : '<p class="muted">当期来源批次待核</p>'}
    ${campus.isIsolatedDemo ? `<div class="chips" aria-label="演示分区">${Object.entries(zones).map(([id, label]) => chip('zone', label, id, id === zone)).join('')}</div>` : ''}
    ${campus.colocatedSiblings.length ? `<div class="chips" aria-label="切换共址档案">${campus.colocatedSiblings.map(sibling => chip('sibling', '共址 · ' + sibling.campusName, sibling.campusId)).join('')}</div>` : ''}
    <button type="button" class="secondary" data-action="reviews">我的待核查 ${icon('next')}</button>`
}

export function buildingMeta(building: Building) {
  return [
    category[building.category] ?? building.category,
    building.levels === null ? '楼层待核' : building.levels + (building.simulatedLevels?' 层（模拟）':building.reference?.levels?' 层（公开资料）':' 层'),
    building.heightSource?.endsWith('_estimate') && building.heightM != null
      ? `约 ${building.heightM} m（${heightSource[building.heightSource]}）`
      : building.heightSource ? '高度来源 · ' + (heightSource[building.heightSource] ?? building.heightSource) : '高度来源待核',
  ].filter(Boolean).map(escape).join(' · ')
}

export function acceptance(building: Building) {
  return `<dl class="acceptance">
    <dt>正式验收依据</dt><dd>${escape(building.acceptanceBasis ?? '暂无')}</dd>
    <dt>验收日期</dt><dd>${escape(building.acceptanceDate ?? '待验收')}</dd>
  </dl>`
}

export function buildingRow(building: Building | Review, action = 'building', value = building.buildingId) {
  const subtitle = 'campusName' in building ? building.campusName : buildingMeta(building)
  return `<button type="button" class="result-row" data-action="${action}" data-value="${escape(value)}">
    <span class="row-main"><strong>${escape(building.name)}</strong><small>${'campusName' in building ? escape(subtitle) : subtitle}</small></span>
    <span class="row-status">${building.simulatedCoverage?'<small>模拟</small>':''}${badge(building.coverage)}${building.hasSuggestion ? suggestionBadge : ''}</span>${icon('next')}
  </button>`
}

export function suggestions(building: Building) {
  if (!building.suggestions.length) return ''
  const labels = { submitted: '已提交', in_review: '审核中', needs_evidence: '待补证', closed: '已结案', verified_by_acceptance: '已正式验收' }
  return `<section class="suggestion-list"><h3>现场建议</h3>${building.suggestions.map(item =>
    `<article><header><strong>${escape(item.id)}</strong><span class="badge suggested">${labels[item.status]}</span></header>
    <p>建议${coverage[item.suggestedState][1]}</p><p class="muted">${escape(item.evidenceNote)}</p></article>`,
  ).join('')}</section>`
}

export function claimLabel(building: Building, account: Account) {
  return building.claimant === account ? '已由我认领' : building.claimant ? '已认领 · ' + (accounts[building.claimant as Account] ?? building.claimant) : '待认领'
}

export function equipment(campus: Campus) {
  const count = (value: number | null) => value ?? '—'
  return `${campus.simulatedLedger?'<p class="compliance">设备与用户均为模拟值，差额为实装减规划。</p>':''}<div class="equipment-list">${campus.equipment.map(item =>
    `<article><h3>${escape(item.label)}</h3><dl><dt>规划</dt><dd>${count(item.planned)}</dd>
    <dt>实装</dt><dd>${count(item.installed)}</dd><dt>差额</dt><dd>${item.diff !== null && item.diff > 0 ? '+' : ''}${count(item.diff)}</dd></dl></article>`,
  ).join('')}</div><dl class="standalone">
    <dt>固话</dt><dd>${count(campus.landline_count)}</dd><dt>有线宽带</dt><dd>${count(campus.wired_count)}</dd>
    <dt>宽带用户数</dt><dd>${count(campus.broadband_accounts)}</dd>
  </dl>`
}

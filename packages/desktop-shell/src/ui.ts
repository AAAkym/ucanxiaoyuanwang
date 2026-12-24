import { HUEL, HENAU, evidence, henauEvidence, hasPreview, referenceLinks, referenceText, totals } from '../../huel'
import { floorPlan } from '@ucan/engine'
import type { CoverageState, EngineMode, FloorSliceState, OcclusionMode, SemanticLayerMode } from '@ucan/engine'
import { accounts, counts, current, months, type Building, type Campus, type Ledger, type Snapshot } from './api'

const paths = {
  search: 'M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
  month: 'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16m-12 4h2m4 0h2',
  person: 'M4 21a8 7 0 0 1 16 0M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  phone: 'M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2M11 18h2',
  pin: 'M20 10q0 5-8 12Q4 15 4 10a8 8 0 1 1 16 0M15 10a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
  school: 'M2 9l10-5 10 5-10 5zM6 11v6q6 5 12 0v-6m4-2v7',
  tasks: 'M8 5H5v16h14V5h-3M8 3h8v5H8zM9 14l2 2 4-5',
  original: 'M12 3l10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
  wired: 'M5 3h14v11H5zM12 14v6M5 20h14M4 19v2m16-2v2M8 10h1m3 0h1',
  wifi: 'M2 8Q12 0 22 8M5 12q7-6 14 0M8 16q4-4 8 0M12 20v-.5',
  cellular_5g: 'M6 3q-6 6 0 12M18 3q6 6 0 12M9 6q-3 3 0 6m6-6q3 3 0 6M8 21l4-12 4 12m-6-4h4',
  eye: 'M1.5 12Q12-4 22.5 12Q12 28 1.5 12M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  isolate: 'M3 8V3h5m8 0h5v5m0 8v5h-5M8 21H3v-5M9 8h6v8H9z',
  top: 'M3 8V3h5m8 0h5v5m0 8v5h-5M8 21H3v-5M8 12h8m-4-4v8',
  north: 'M12 2l8 19-8-4-8 4zM12 2v15',
  reset: 'M4 10a8.5 8.5 0 1 1 1 7M4 4v6h6',
  list: 'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
  book: 'M5 4h15v16H5zM3 8h4m-4 4h4m-4 4h4m3-8h6m-6 4h4',
  close: 'M6 6l12 12M6 18 18 6',
  right: 'M9 5l7 7-7 7',
  play: 'M6 4v16l13-8z',
  pause: 'M8 5v14m8-14v14',
}
export function icon(key: string) {
  return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[key as keyof typeof paths]}"/></svg>`
}
export const esc = (value: unknown) => String(value ?? '—').replaceAll('&','&amp;').replaceAll('<','&lt;')
  .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
export const layers = { original: '原貌', wired: '有线', wifi: 'Wi-Fi', cellular_5g: '5G信号' }
export const states = {
  full: ['✓','全覆盖','#10B981'], partial: ['◐','部分覆盖','#F59E0B'], uncovered: ['×','未覆盖','#EF4444'],
  unknown: ['?','待核','#3B82F6'], out_of_scope: ['—','不在范围','#9CA3AF'],
}
const categories: Record<string,string> = {
  dorm:'宿舍', academic:'教学楼', canteen:'食堂', gym:'体育馆', admin:'行政楼', lab:'实验楼', library:'图书馆',
  auditorium:'大学生科创中心 · 报告厅', training:'大学生科创中心 · 实训楼', lecture_hall:'学术讲堂',
  support:'配套服务', landmark:'地标', gate:'校门',
}
const heights: Record<string,string> = {
  model_estimate:'模型估高', clock_estimate:'含钟塔，主体约 21 m', roof_estimate:'含屋顶，主体约 22 m',
  assumed:'模型估高', estimated_from_levels:'按层数估算', osm_measured:'OSM 标注', demo_parametric_spec:'演示参数',
}
const statuses: Record<string,string> = {
  submitted:'待验收建议', in_review:'审核中', needs_evidence:'待补证', closed:'已关闭', verified_by_acceptance:'已验收',
}
const modelStatus: Record<string,string> = {
  layout_calibrated_stage0:'布局已校准', layout_calibrated_stage0_partial:'局部已校准',
  located_missing_layout:'已定位 · 布局待核', demo_sandbox_ready:'隔离沙盘',
}
export const tabs = { detail:'楼栋与验收', ledger:'校区台账', list:'楼栋名单' }
export interface State {
  preview: boolean
  mode: EngineMode
  siteId: string
  campusId: string
  buildingId: string | null
  layer: SemanticLayerMode
  occlusion: OcclusionMode
  floorSlice: FloorSliceState
  filter: CoverageState | null
  account: string
  month: string
  playing: boolean
  tab: keyof typeof tabs | null
  editing: boolean
}
export const medium = (s: State) => s.layer === 'original' ? 'wifi' : s.layer
export const locked = (s: State) => s.playing || s.month !== current
const pressed = (test: boolean) => `aria-pressed="${test}"`
const diff = (n: number | null) => `<span class="${n && n < 0 ? 'red' : ''}">${n && n > 0 ? '+' : ''}${esc(n)}</span>`
const scope = (o: {full:number; total:number}) => o.full + '/' + o.total
function coverage(key: CoverageState) {
  const [symbol,label,color] = states[key]
  return `<span class="coverage"><b style="background:${color}">${symbol}</b>${label}</span>`
}
export function matches(items: Campus[]) {
  return items.map(c => `<button data-campus="${esc(c.campusId)}">
    <strong>${esc(c.schoolName)} · ${esc(c.campusName)}</strong>
    <small>${esc(c.district)}　·　${c.siteId === 'site-henau-longzihu' || c.siteId === 'site-huel-zhengdong' ? '三维可用' : esc(modelStatus[c.modelingStatus] ?? c.modelingStatus)}</small>
  </button>`).join('') || '<p>未找到匹配的校区</p>'
}
function metric(key: string, label: string, value: string | number) {
  return `<div class="line">${icon(key)}${label}<strong>${value}</strong></div>`
}
function reviewMenu(data: Snapshot) {
  const { reviews } = data
  return `<button class="line review-btn" data-action="reviews" aria-controls="reviews" aria-expanded="false">${icon('tasks')}我的待核查 <strong>${!reviews.length && data.missing?'缺批次':reviews.length}</strong>${icon('right')}</button>
    <div class="glass popup" id="reviews" hidden>${reviews.map(r =>
      `<button data-review="${esc(r.buildingId)}" data-review-campus="${esc(r.campusId)}"><strong>${esc(r.name)}</strong>
        <small>${r.hasSuggestion ? '跟进验收 · '+esc(r.suggestion) : '现场核验'} · ${esc(r.claimant ? accounts[r.claimant]+'已认领' : '未认领')}</small></button>`
    ).join('') || `<p>${data.missing ? '当期来源批次待核' : '暂无待核查事项'}</p>`}</div>`
}
export function kpis(s: State, data: Snapshot) {
  const o = data.overview
  if (hasPreview(s.campusId)) {
    const henau = s.campusId===HENAU
    const name = henau?'河农龙子湖':'河财郑东'
    const code = henau?'4141010466':'4141010484'
    const ap = data.ledger?.equipment.find(e=>e.key==='ap')
    let info = metric('wired','联通接入要求','≥ 500 M')
    if (henau) info = data.ledger?.simulatedLedger && ap
      ? metric('wired','模拟 AP 实装 / 规划',ap.installed+' / '+ap.planned)
      : metric('school','宿舍组团 · 2023 年','7 组')
    const {full,total} = totals(data.rows)
    const extra = data.rows.filter(b=>b.simulatedCoverage).length
    return `<div class="line caption">${name} <small>${s.month}</small></div>
      ${metric('school',henau?'公开资料关联对象':'物业资料匹配',data.rows.filter(b=>b.reference).length+' / '+data.rows.length)}
      ${info}
      <div class="huel-switch">
        <b>${extra?layers[medium(s)]+' 模拟全覆盖　'+full+'/'+total:'原始记录 · 无模拟覆盖'}</b>
        <button data-action="huel-toggle" aria-pressed="${s.preview}">${s.preview?'关闭模拟':'显示模拟'}</button>
      </div>
      <a class="registry-entry" href="/registry.html?school=${code}">${name.slice(0,2)}档案与依据　↗</a>`
  }
  if (o.scope === 'real') return metric('pin','已核校准校址',o.verifiedSites)
    + metric('school','普通高校候选',o.ordinaryCandidates) + metric('tasks','成人高校待核',o.adultCandidates) + reviewMenu(data)
    + '<a class="registry-entry" href="/registry.html?tab=ledger">高校档案与台账　↗</a>'
  const mediumKey = medium(s)
  return `<div class="line caption">沙盘汇总 <small>${layers[mediumKey]} · ${s.month}</small></div>
    ${metric(mediumKey,'全覆盖',o.sourceComplete ? scope(o) : '当期待核')}
    ${metric('tasks','待核查',o.sourceComplete ? o.unknown : '—')}
    ${metric('wired','北辰 AP 差额',diff(o.apDiff))}
    <div class="zones">${o.campuses.map(c =>
      `<button data-zone="${esc(c.campusId)}" ${pressed([s.campusId,data.ledger?.colocatedWith].includes(c.campusId))}>
        ${esc(c.campusName.split('（')[0])}<b>${o.sourceComplete ? scope(c) : '待核'}</b></button>`).join('')}</div>
    ${reviewMenu(data)}
    ${s.account === 'admin_zz' ? `<button class="reset" data-action="reset-db" ${locked(s)?'disabled':''}>重置演示库</button>` : ''}`
}
export function legend(s: State, data: Snapshot) {
  const rows = data.rows
  const total = rows.filter(r => r.coverage !== 'out_of_scope').length
  const simulated = rows.some(b=>b.simulatedCoverage)
  const hits = s.filter ? rows.filter(r => r.coverage === s.filter).length : total
  return `<div class="line caption" title="命中数 / 当前模型对象数">${simulated?'模拟 ':''}${layers[medium(s)]} <strong>${hits} / ${total}</strong></div>
    ${(Object.keys(states) as CoverageState[]).map(k => `<button data-filter="${k}" ${pressed(s.filter === k)}>${coverage(k)}<small>${rows.filter(r=>r.coverage===k).length}</small></button>`).join('')}
    ${simulated?'<small>模型对象 · 不计入验收</small>':'<div class="coverage"><b class="orange">!</b>待验收建议</div>'}
    ${!simulated && s.mode==='site' ? '<small>模型对象 · 应服务范围待核</small>' : ''}`
}
export function controls(s: State, data?: Snapshot) {
  const o = data?.overview, prev = data?.previous
  const counter = o?.scope === 'demo'
    ? o.sourceComplete ? (prev?.sourceComplete ? scope(prev)+' → ' : '')+scope(o) : '当期待核'
    : data?.rows.some(b=>b.simulatedCoverage) ? '模拟数据' : s.mode === 'site' ? '当期待核' : ''
  return `<div id="layers" class="glass pill">${Object.entries(layers).map(([k,label]) =>
    `<button data-layer="${k}" ${pressed(s.layer === k)}>${icon(k)}${label}</button>`).join('')}</div>
    ${s.mode === 'city' ? '' : `<div class="glass pill" id="camera">
      <button data-occ="xray_occluders" ${pressed(s.occlusion==='xray_occluders')} ${!s.buildingId?'disabled':''}>${icon('eye')}淡化挡楼</button>
      <button data-occ="isolate_selected" ${pressed(s.occlusion==='isolate_selected')} ${!s.buildingId?'disabled':''}>${icon('isolate')}单楼隔离</button>
      <button data-action="top">${icon('top')}一键俯视</button>
      <button data-action="north">${icon('north')}正北</button>
      <button data-action="reset">${icon('reset')}复位</button>
    </div>`}
    <div class="glass pill" id="timeline">
      <button data-action="play" aria-label="${s.playing?'暂停':'播放'}">${icon(s.playing?'pause':'play')}</button>
      <div class="track">
        <input type="range" aria-label="按月回放" min="0" max="2" value="${months.indexOf(s.month)}" style="--progress:${months.indexOf(s.month)*50}%">
        <div>${months.map(m=>`<button data-month="${m}" ${pressed(m===s.month)}>${m}</button>`).join('')}</div>
      </div>
      ${counter ? '<strong>'+counter+'</strong>' : ''}${locked(s)?'<small>只读</small>':''}
    </div>`
}

function ledger(c: Ledger, s: State) {
  const sample = !s.editing && c.equipmentSample
  const field = (name: string, label: string, value: number | null) => s.editing
    ? `<input type="number" min="0" step="1" aria-label="${esc(label)}" name="${esc(name)}" value="${value ?? ''}" ${value === null ? '' : 'required'}>`
    : esc(value)
  return `${c.isIsolatedDemo?'':'<a class="registry-entry" href="/registry.html?campus='+encodeURIComponent(c.campusId)+'">公开资料与参考台账　↗</a>'}${c.colocatedSiblings.map(other =>
    `<button class="switch" data-colocated="${esc(other.campusId)}" title="${esc(other.schoolName)}">共址切换 · ${esc(other.campusName)}${icon('right')}</button>`).join('')}
    ${c.campusId===HUEL ? `<article class="huel-source"><b>公开合同 · 郑东及文北</b>
      <p>联通宽带最低 500 M，含两校互联光纤。项目总带宽至少 6.6 G，医保专线另计。均为合同要求。</p>
      <a href="${esc(evidence.contract)}" target="_blank" rel="noreferrer">查看技术要求 · 第 7 页 ↗</a></article>` : ''}
    ${c.campusId===HENAU ? `<article class="huel-source"><b>校方公告 · 2026 年校园网升级</b>
      <p>龙子湖、文化路合计约 2.3 万个信息点。中标单位为河南翼东家实业有限公司，公告未列龙子湖月度实装量。</p>
      <a href="${esc(henauEvidence.upgrade)}" target="_blank" rel="noreferrer">项目范围 ↗</a>　
      <a href="${esc(henauEvidence.award)}" target="_blank" rel="noreferrer">中标公告 ↗</a></article>` : ''}
    ${c.simulatedLedger ? '<p class="huel-sim">设备与用户均为模拟值，差额为实装减规划。</p>':''}
    <form id="fields"><div class="line"><h3>${c.simulatedLedger?'月度设备（模拟）':sample ? '脱敏设备样本' : '月度设备'} · 8 类</h3>
      ${!locked(s) && c.canEditFields && !c.simulatedLedger ? `<button type="button" data-action="edit">${s.editing?'取消':sample?'编辑月度台账':'编辑台账'}</button>` : '<small>只读</small>'}</div>
    ${sample ? '<small>统计月待核 · 仅供对照，未计入月度统计</small>' : ''}
    <table><thead><tr><th>设备</th><th>规划</th><th>实装</th><th>差额</th></tr></thead>
    <tbody>${(sample || c.equipment).map(row=>`<tr><td>${esc(row.label)}</td>
      <td>${field('plan_'+row.key,row.label+'规划',row.planned)}</td>
      <td>${field('installed_'+row.key,row.label+'实装',row.installed)}</td>
      <td>${diff(row.diff)}</td></tr>`).join('')}</tbody></table>
    ${c.equipment.filter(row=>row.changeReason).map(row=>`<p>${esc(row.label)} · ${esc(row.changeReason)}</p>`).join('')}
    <div class="counts">${(Object.keys(counts) as (keyof typeof counts)[]).map(key =>
      `<label>${counts[key]}<b>${field(key,counts[key],c[key])}</b></label>`).join('')}</div>
    ${s.editing ? '<input name="reason" placeholder="变更原因（选填）" maxlength="2048"><button class="primary">保存台账</button>' : ''}
    </form>`
}
const options = Object.entries(states).filter(([k])=>k!=='out_of_scope').map(([k,v])=>`<option value="${k}">${v[1]}</option>`).join('')
function detail(b: Building, c: Ledger, s: State) {
  const slice = s.floorSlice, plan = floorPlan(b)
  const writable = !b.simulatedCoverage && !locked(s) && b.coverage !== 'out_of_scope'
  const claimable = writable && c.canSubmitSuggestion && b.coverage==='unknown' && b.sourceComplete && !b.claimant
  const info = referenceText(b)
  return `<h2>${esc(b.name)}</h2>
    <p>${esc(categories[b.category] ?? b.category)}　·　${b.levels == null ? '层数待核' : esc(b.levels)+' 层'+(b.simulatedLevels?'（模拟）':b.reference?.levels?'（公开资料）':'')}　·　${b.modelLevels && b.modelLevels!==b.levels?'原模型 ':''}${b.heightSource?.endsWith('_estimate')?'约 ':''}${esc(b.heightM)} m（${esc(heights[b.heightSource] ?? b.heightSource)}）</p>
    ${info?`<article class="huel-source">${esc(info)}
      ${b.reference?`<p>${referenceLinks(b).map(link=>`<a href="${esc(link.url)}" target="_blank" rel="noreferrer">${esc(link.label)} ↗</a>`).join('　')}</p>`:''}</article>`:''}
    <div class="angles">${['front','back','left','right','auto'].map((a,i)=>
      `<button data-angle="${a}">${['正面','背面','左侧','右侧','环绕'][i]}</button>`).join('')}</div>
    ${plan ? `<button class="switch" data-action="slice" ${pressed(slice.exploded)}>${icon('original')}${slice.exploded?'收起楼层':'展开楼层'}</button>
      ${slice.exploded ? `<div class="floors" aria-label="选择楼层">${plan.floors.map(({id,label})=>
        `<button data-floor="${esc(id)}" ${pressed(slice.activeFloorId===id)}>${label}</button>`).join('')}</div>` : ''}
      <p>${esc(plan.note)}</p>` : `<p>${esc(b.g07DisabledReason)}</p>`}
    ${b.simulatedCoverage?`<section><div class="line"><h3>${layers[medium(s)]} · 模拟覆盖</h3>${coverage(b.coverage)}</div>
      <p class="huel-sim">未查到本楼的公开验收记录。此处仅为 ${s.month} 演示值，不计入正式统计。</p>
      <a class="registry-entry" href="/registry.html?campus=${encodeURIComponent(c.campusId)}">查看校区网络资料　↗</a></section>`:`
    <section><div class="line"><h3>${layers[medium(s)]} 正式覆盖</h3>${coverage(b.coverage)}</div>
    <dl>${b.acceptanceId ? '<dt>验收编号</dt><dd>'+esc(b.acceptanceId)+'</dd>' : ''}<dt>验收依据</dt><dd>${esc(b.acceptanceBasis)}</dd><dt>验收日期</dt><dd>${esc(b.acceptanceDate)}</dd></dl></section>
    <section><div class="line"><h3>现场核验</h3>
      ${claimable ? '<button data-action="claim">认领</button>' : b.claimant ? '<small>'+esc(accounts[b.claimant])+'已认领</small>' : ''}</div>
      ${b.suggestions.map(item=>`<article class="${['closed','verified_by_acceptance'].includes(item.status)?'':'pending'}">
        <b>${esc(item.id)} · ${esc(statuses[item.status])} · ${states[item.suggestedState][1]}</b><p>${esc(item.evidenceNote)}</p>
        ${writable && c.canPublishAcceptance && c.isIsolatedDemo && !['closed','verified_by_acceptance'].includes(item.status) ? `
          <form class="review" data-suggestion="${esc(item.id)}">
            <label>建议处理<select name="action"><option value="review">开始审核</option><option value="return">退回补证</option><option value="close">关闭建议</option></select></label>
            <input name="comment" maxlength="2048" placeholder="审核意见（退回或关闭时必填）" aria-label="审核意见">
            <button>保存审核意见</button>
          </form>` : ''}</article>`).join('')}
      ${writable && c.canSubmitSuggestion && (!b.claimant || b.claimant===s.account || s.account==='admin_zz') ? `
        <form id="suggest"><label>建议状态<select name="suggestedState">${options}</select></label>
          <textarea name="evidenceNote" rows="2" maxlength="2048" placeholder="记录现场核验依据，建议不改变正式覆盖" required></textarea>
          <button class="primary">提交现场核验建议</button>
        </form>` : '<p>当前档案只读</p>'}</section>
    ${writable && c.canPublishAcceptance && s.account === 'admin_zz' && c.isIsolatedDemo ? `
      <section><h3>管理员验收</h3><form id="publish">
        <label>正式结论<select name="state">${options}</select></label>
        <label>验收日期<input type="date" name="acceptanceDate" value="${s.month}-23" required></label>
        <input name="acceptanceNo" maxlength="128" aria-label="验收编号" value="YS-${esc(b.buildingId)}-${medium(s)}-${b.version+1}" required>
        <input name="basis" maxlength="2048" aria-label="验收依据" value="隔离沙盘现场复核" required>
        <button class="primary">模拟正式验收发布</button></form></section>` : ''}`}`
}
export function drawer(s: State, data: Snapshot) {
  const c = data.ledger
  if (!c) return ''
  if (!s.tab) return `${s.buildingId?'<button data-tab="detail">'+icon('pin')+'楼栋与验收</button>':''}
    <button data-tab="list">${icon('list')}楼栋名单</button><button data-tab="ledger">${icon('book')}校区台账</button>`
  const b = data.rows.find(r => r.buildingId === s.buildingId)
  return `<div class="heading"><div><strong>${esc(c.campusName)}${c.simulatedView?'<span class="huel-flag">含模拟数据</span>':''}</strong><small>${esc(c.schoolName)} · ${s.month}${locked(s)?' · 只读':''}</small></div>
      <button aria-label="收起详情" data-action="collapse">${icon('close')}</button></div>
    <div class="tabs">${Object.entries(tabs).map(([k,t])=>`<button data-tab="${k}" ${pressed(k===s.tab)} ${k==='detail'&&!b?'disabled':''}>${t}</button>`).join('')}</div>
    <div class="scroll">${s.tab==='ledger' ? ledger(c,s) : s.tab==='detail' && b ? detail(b,c,s) : `
      <input type="search" id="building-search" placeholder="搜索楼名、类型或编号" aria-label="搜索楼栋">
      <div id="buildings">${[...data.rows].sort((a,b)=>Number(a.coverage==='out_of_scope')-Number(b.coverage==='out_of_scope')).map(row=>
        `<button class="line" data-building="${esc(row.buildingId)}" data-coverage="${row.coverage}" data-query="${esc([row.name,row.reference?.label,row.reference?.alias,row.buildingId,categories[row.category]].join(' '))}">
          <span>${esc(row.name)}${row.reference?.alias?'<small class="huel-alias">'+esc(row.reference.alias)+'</small>':''}${row.hasSuggestion?'<i class="dot" title="待验收建议"></i>':''}</span>${coverage(row.coverage)}</button>`).join('')}</div>
      <p id="empty" hidden>没有匹配楼栋</p>`}</div>`
}

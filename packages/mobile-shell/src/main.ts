import 'maplibre-gl/dist/maplibre-gl.css'
import './style.css'
import {mountAssistant} from '../../assistant/panel'
import {fromSite,sites,periods} from '../../assistant/query'
import {archiveUrl} from '../../assistant/navigation'
import { hasPreview, withPreview, totals, referenceLinks, referenceText } from '../../huel'
import {
  Campus3DEngine, floorPlan, type BuildingStates, type CoverageState, type FloorSliceState,
  type OcclusionMode, type SemanticLayerMode,
} from '@ucan/engine'
import {
  campusPath, request, type Account, type Building, type Campus, type CampusSummary,
  type Items, type Medium, type Reviews, type SuggestedState,
} from './api'
import { icon, knot } from './icons'
import {
  acceptance, badge, buildingMeta, buildingRow, chip, claimLabel, coverage, equipment,
  escape, iconButton, layers, overview, suggestionBadge, suggestions,
} from './views'

type DrawerState = 'collapsed' | 'peek' | 'expanded'
type Sheet = 'list' | 'reviews' | 'equipment' | 'layers'
type Filter = 'all' | CoverageState
interface Draft {
  stage: 'claim' | 'evidence'
  state: SuggestedState
  note: string
  error: string
  requestId?: string
}

function element<T extends HTMLElement = HTMLElement>(id: string) {
  return document.getElementById(id) as T
}
const scene = element('scene')
const search = element<HTMLInputElement>('search')
const results = element('search-results')
const accountSelect = element<HTMLSelectElement>('account')
const drawer = element('drawer')
const handle = element<HTMLButtonElement>('handle')
const heading = element('drawer-heading')
const detail = element('detail')
const toolBar = element('tools')
const sheet = element<HTMLDialogElement>('sheet')
const sheetBody = element('sheet-body')
const toast = element('toast')

element('brand').innerHTML = knot
element('search-icon').innerHTML = icon('search')
element('close-sheet').innerHTML = icon('close')
toolBar.innerHTML =
  iconButton('reset', 'reset', '复位') + iconButton('top', 'top', '俯视') +
  iconButton('back', 'back', '返回') + iconButton('list', 'list', '名单') +
  iconButton('layers', 'layers', '图层')

const engine = new Campus3DEngine({ container: scene, compact:true, initialMode: 'city', autoEnterOnPin: false })
const demoSite = 'site-demo-isolated'
const henauSite = 'site-henau-longzihu'
const henauCampus = 'campus-henau-longzihu'
const huelSite = 'site-huel-zhengdong'
const huelCampus = 'campus-huel-zhengdong'
let account: Account = 'emp_east'
let month = ''
let preview = true
let siteId: string | null = null
let campusId: string | null = null
let campus: Campus | null = null
let buildings: Building[] = []
let selectedId: string | null = null
let layer: SemanticLayerMode = 'original'
let occlusion: OcclusionMode = 'none'
let floorSlice: FloorSliceState = { exploded: false }
let drawerState: DrawerState = 'peek'
let activeSheet: Sheet | null = null
let filter: Filter = 'all'
let assistant:ReturnType<typeof mountAssistant>|undefined
let agentIds:Set<string>|null=null
function clearAssistantFilter(){
  if(agentIds){agentIds=null;engine.setLegendFilter(null)}
}
let reviews: Reviews | null = null
let reviewsError = ''
let navigation = false
let writing = false
let draft: Draft | null = null
let dataLoad: AbortController | undefined
let searchLoad: AbortController | undefined
let searchTimer = 0
let toastTimer = 0
let searchCampuses: CampusSummary[] = []
let loadError = ''

const building = () => buildings.find(item => item.buildingId === selectedId)
const medium = (): Medium => layer === 'original' ? 'wifi' : layer
const query = () => '?' + new URLSearchParams({ month, medium: medium() })
const errorMessage = (error: unknown) => error instanceof Error ? error.message : '操作未完成，请重试。'
const showError = (error: unknown) => notify(errorMessage(error))
const run = (work: Promise<unknown>) => { void work.catch(showError) }
const ready = Promise.all([engine.ready, request<{ currentMonth: string }>(account, '/me')]).then(([, me]) => { month = me.currentMonth })
run(ready)
const loadHint = document.createElement('div')
loadHint.className = 'model-hint'
loadHint.hidden = true
loadHint.setAttribute('aria-live','polite')
document.body.appendChild(loadHint)
engine.on('siteLoading',({siteId:id,phase})=>{if(siteId===id)loadHint.textContent=phase+'…'})
engine.on('siteVisible',({siteId:id})=>{if(siteId===id)loadHint.hidden=true})
engine.on('siteInterrupted',()=>{loadHint.textContent='三维渲染中断，正在恢复模型…';loadHint.hidden=false})

function notify(message: string) {
  toast.textContent = message
  toast.hidden = false
  clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => { toast.hidden = true }, 3200)
}

function applyStates() {
  const states: BuildingStates = Object.fromEntries(buildings.map(item => [item.buildingId, {
    coverage: item.coverage, hasSuggestion: item.hasSuggestion, label: item.name,
    suggestionCount: item.suggestions.filter(s => s.status !== 'closed' && s.status !== 'verified_by_acceptance').length,
  }]))
  engine.applyBuildingStates(states)
}

function setDrawerState(state: DrawerState) {
  drawerState = state
  drawer.dataset.state = state
  const expanded = state === 'expanded'
  detail.hidden = state === 'collapsed'
  heading.hidden = state === 'collapsed'
  handle.setAttribute('aria-expanded', String(state !== 'collapsed'))
  handle.setAttribute('aria-label', state === 'collapsed' ? '打开详情' : expanded ? '收起详情' : '展开详情')
  if (state === 'collapsed') detail.scrollTop = 0
}

function canWrite(item: Building) {
  return !navigation && !!campus?.canSubmitSuggestion &&
    item.coverage === 'unknown' && item.sourceComplete && !item.hasSuggestion &&
    (!item.claimant || item.claimant === account)
}

function renderDraft(item: Building) {
  if (!draft) {
    if (canWrite(item)) return `<button type="button" class="primary" data-action="start-suggestion">${item.claimant ? '提交现场核验建议' : '认领并提交现场核验建议'}</button>`
    if (item.coverage !== 'unknown') return ''
    const reason = item.hasSuggestion ? '已有建议待验收' : !item.sourceComplete ? '当期来源批次待核' :
      item.claimant && item.claimant !== account ? claimLabel(item, account) : '当前账号或月份不可提交'
    return `<p class="muted write-status">${escape(reason)}</p>`
  }
  const error = draft.error ? `<p class="form-error" role="alert">${escape(draft.error)}</p>` : ''
  const disabled = writing ? ' disabled' : ''
  const cancel = `<button type="button" class="secondary" data-action="cancel-suggestion"${disabled}>取消</button>`
  if (draft.stage === 'claim') return `<section class="suggestion-form">
    <h3>认领待核事项</h3><p class="muted">${escape(claimLabel(item, account))} · ${layers[medium()]}</p>${error}
    <button type="button" class="primary" data-action="claim"${disabled}>${writing ? '正在认领…' : '确认认领'}</button>${cancel}
  </section>`
  return `<form id="suggestion-form" class="suggestion-form">
    <h3>填写核验建议</h3><p class="muted">本次核验 · ${layers[medium()]}</p>
    <label>建议覆盖状态<select name="state"${disabled}>${(['full', 'partial', 'uncovered'] as const).map(state =>
      `<option value="${state}"${draft?.state === state ? ' selected' : ''}>${coverage[state][1]}</option>`,
    ).join('')}</select></label>
    <label>现场证据<textarea name="evidence" rows="2" maxlength="2048" required placeholder="简述现场位置和核验结果"${disabled}>${escape(draft.note)}</textarea></label>
    ${error}<button class="primary" type="submit"${disabled}>${writing ? '正在提交…' : '提交现场核验建议'}</button>${cancel}
  </form>`
}

function renderDrawer() {
  assistant?.sync()
  const item = building()
  const plan = item && floorPlan(item)
  const title = item?.name ?? campus?.campusName ?? (siteId ? '正在读取校区' : '郑州全市')
  heading.innerHTML = `<div class="drawer-heading">
    <span class="heading-icon">${icon(item ? 'building' : 'pin')}</span>
    <div class="heading-main"><h1>${escape(title)}${campus?.simulatedView?'<small class="sim-label">含模拟</small>':''}</h1>
    <p class="muted">${item ? buildingMeta(item) : escape(campus?.schoolName ?? '校园网一站式看台')}</p></div>
    ${item ? `<div class="heading-status"><span>${item.simulatedCoverage?'模拟覆盖':'正式覆盖'} · ${layers[medium()]}</span>${badge(item.coverage)}${item.hasSuggestion ? suggestionBadge : ''}</div>` : ''}</div>
    ${campus?.isIsolatedDemo ? `<p class="compliance">${escape(campus.complianceBanner ?? '隔离测试库 · 虚构业务沙盘')}</p>` : ''}`
  if (loadError) {
    detail.innerHTML = `<p class="muted">${escape(loadError)}</p><button type="button" class="secondary" data-action="retry">重新加载</button>`
    return
  }
  detail.innerHTML = item ? `
    <div class="tool-row">
      ${iconButton('xray', 'xray', '淡化挡楼', occlusion === 'xray_occluders')}
      ${plan ? iconButton('floors', 'floors', floorSlice.exploded ? '合拢楼层' : '展开楼层', floorSlice.exploded) : ''}
      ${iconButton('orbit', 'orbit', '绕楼视角')}
      ${iconButton('equipment', 'equipment', '8类设备')}
    </div>
    ${plan && floorSlice.exploded ? `<div class="floor-section">
      <p class="muted">${escape(plan.note)}</p>
      <div class="chips floor-chips" aria-label="选择楼层">${plan.floors.map(({id,label})=>
        chip('floor', label, id, floorSlice.activeFloorId === id)).join('')}</div>
    </div>` : ''}
    ${referenceText(item)?`<p class="muted">${escape(referenceText(item))}</p>
      ${referenceLinks(item).map(link=>`<a href="${escape(link.url)}" target="_blank" rel="noreferrer">${escape(link.label)} ↗</a>`).join('　')}`:''}
    ${item.simulatedCoverage?'<p class="compliance">仅演示网络状态，不计入正式验收。</p>':acceptance(item)+renderDraft(item)}${suggestions(item)}` :
    campusId && !campus ? '<p class="muted" role="status">正在读取校区数据…</p>' : overview(campus, medium())
}

function renderHeader() {
  const active = siteId === demoSite ? 'demo' : siteId === henauSite ? 'henau' : siteId === huelSite ? 'huel' : siteId ? null : 'city'
  scene.classList.toggle('isolated-demo', active === 'demo')
  for (const button of document.querySelectorAll('.places button')) {
    button.setAttribute('aria-pressed', String((button as HTMLElement).dataset.action === active))
  }
  toolBar.querySelector('[data-action="layers"]')!.setAttribute('aria-label', `图层，当前${layers[layer]}`)
}

async function refreshCampus() {
  if (!campusId) return
  dataLoad?.abort()
  const controller = dataLoad = new AbortController()
  const path = campusPath(campusId)
  try {
    const [current, list] = await Promise.all([
      request<Campus>(account, path + query(), undefined, controller.signal),
      request<Items<Building>>(account, path + '/buildings' + query(), undefined, controller.signal),
    ])
    if (controller.signal.aborted) return
    const view = withPreview(current,list.items,month,medium(),preview)
    campus = view.campus
    buildings = view.rows
    if (campus.simulatedView) {
      const key=medium()
      campus.coverage = {...current.coverage,[key]:{...current.coverage[key],...totals(buildings)}}
    }
    loadError = ''
    applyStates()
    renderDrawer()
    if (activeSheet === 'list' || activeSheet === 'equipment') renderSheet()
  } catch (error) {
    if (controller.signal.aborted) return
    loadError = errorMessage(error)
    renderDrawer()
    throw error
  }
}

async function navigate(nextSite: string | null, nextCampus: string | null, nextMonth?: string) {
  if (navigation || writing) return false
  clearAssistantFilter()
  navigation = true
  try {
    await ready
    month = nextMonth ?? month
    const previousSite = siteId
    const wasColocated = nextSite === previousSite && !!campus && nextCampus !== null &&
      campus.colocatedSiblings.some(sibling => sibling.campusId === nextCampus)
    if (!wasColocated && selectedId) engine.resetView()
    dataLoad?.abort()
    closeSearch()
    closeSheet()
    draft = null
    campus = null
    buildings = []
    siteId = nextSite
    campusId = nextCampus
    loadError = ''
    if (!wasColocated) {
      selectedId = null
      floorSlice = { exploded: false }
      setOcclusion('none', false)
      setDrawerState('peek')
    }
    engine.applyBuildingStates({})
    renderHeader()
    renderDrawer()
    loadHint.hidden=!nextSite||nextSite===previousSite||wasColocated
    loadHint.textContent='正在加载三维楼栋…'
    if (nextSite === null || nextCampus === null) await engine.flyToCity()
    else if (wasColocated) await engine.switchColocatedCampus(nextCampus, month)
    else if (nextSite === demoSite) await engine.enterIsolatedDemo(nextCampus, month)
    else await engine.enterSite(nextSite, nextCampus, month)
    navigation = false
    await refreshCampus()
    const selected = building()
    if (selectedId && (!selected || !floorPlan(selected)) && floorSlice.exploded) setFloorSlice(selectedId, { exploded: false })
    return true
  } catch (error) {
    loadHint.hidden=true
    if (engine.getDiagnostics().activeSiteId !== nextSite) {
      siteId = null
      campusId = null
      selectedId = null
      renderHeader()
      renderDrawer()
    }
    throw error
  } finally {
    navigation = false
  }
}

function enterCity() { return navigate(null, null) }
function enterSite(id = henauSite, record = henauCampus, activeMonth?: string) { return navigate(id, record, activeMonth) }
function enterDemo(zone = 'east-demo', activeMonth?: string) {
  const id = Object.entries({ 东苑: 'east-demo', 北辰: 'beichen-demo', 西湖: 'xihu-demo' }).find(([name]) => name === zone)?.[1] ?? zone
  return navigate(demoSite, id, activeMonth)
}

async function selectBuilding(id: string) {
  if (navigation || writing) return
  if (!buildings.some(item => item.buildingId === id)) {
    notify('当前校区没有这栋楼。')
    return
  }
  closeSheet()
  closeSearch()
  await engine.focusBuilding(id)
  if (selectedId === id && drawerState === 'collapsed') setDrawerState('peek')
}

async function setLayer(value: SemanticLayerMode) {
  if (writing || navigation || layer === value) return
  clearAssistantFilter()
  const previousMedium = medium()
  layer = value
  engine.setSemanticLayer(value)
  renderHeader()
  if (previousMedium === medium()) {
    applyStates()
    renderDrawer()
    return
  }
  buildings = []
  draft = null
  engine.applyBuildingStates({})
  renderDrawer()
  await refreshCampus()
}

function setOcclusion(value: OcclusionMode, render = true) {
  occlusion = value
  engine.setOcclusionMode(value)
  if (render) renderDrawer()
}

function setFloorSlice(id: string, slice: boolean | FloorSliceState, activeFloorId: string | null = null) {
  const value = typeof slice === 'boolean' ? { exploded: slice, activeFloorId } : slice
  const target = buildings.find(item => item.buildingId === id)
  if (value.exploded && (!target || !floorPlan(target))) {
    notify(target?.g07DisabledReason ?? '当前档案无该楼栋的授权分层图纸。')
    return
  }
  engine.setFloorSlice(id, value)
  floorSlice = value
  renderDrawer()
}

engine.on('floorSelect', ({ buildingId, floorId }) => {
  if (selectedId !== buildingId || !floorSlice.exploded || navigation || writing) return
  setFloorSlice(buildingId,true,floorSlice.activeFloorId === floorId ? null : floorId)
})
engine.on('buildingSelect', ({ buildingId }) => {
  if (selectedId === buildingId) return
  selectedId = buildingId
  floorSlice = { exploded: false }
  setOcclusion('none', false)
  draft = null
  detail.scrollTop = 0
  setDrawerState('peek')
  renderDrawer()
})
engine.on('campusClick', ({ siteId: id, campusId: record, available }) => {
  if (available && record) run(enterSite(id, record))
  else notify('该校址暂未开放三维模型。')
})
engine.on('error', showError)

function closeSheet() {
  if (sheet.open) sheet.close()
  activeSheet = null
}

function openSheet(kind: Sheet) {
  activeSheet = kind
  if (!sheet.open) sheet.showModal()
  renderSheet()
  sheetBody.scrollTop = 0
}

function renderSheet() {
  const labels = { list: '楼栋名单', reviews: '我的待核查', equipment: '月度设备', layers: '三维图层' }
  if (!activeSheet) return
  element('sheet-title').textContent = labels[activeSheet]
  element('sheet-context').textContent = activeSheet === 'reviews' ? [month, layers[medium()]].filter(Boolean).join(' · ') :
    activeSheet === 'layers' ? '' : [campus?.campusName, campus?.simulatedView?'含模拟数据':'',month, activeSheet === 'list' ? layers[medium()] : ''].filter(Boolean).join(' · ')
  if (activeSheet === 'layers') {
    sheetBody.innerHTML = `<div class="chips layer-chips">${Object.entries(layers).map(([value, label]) => chip('layer', label, value, value === layer)).join('')}</div>`
    return
  }
  if (activeSheet === 'equipment') {
    const picker = hasPreview(campusId) ? `<div class="chips" aria-label="设备月份">${periods.map(m=>
      chip('equipment-month',Number(m.slice(-2))+'月',m,m===month)).join('')}${chip('huel-toggle',preview?'关闭模拟':'显示模拟')}</div>` : ''
    sheetBody.innerHTML = campus ? picker + equipment(campus) : '<p class="empty">当前没有月度设备数据。</p>'
    return
  }
  if (activeSheet === 'reviews') {
    if (!reviews) {
      sheetBody.innerHTML = `<p class="empty" role="status">${escape(reviewsError || '正在读取待核事项…')}</p>`
      return
    }
    const rows = reviews.items.map((item, index) => buildingRow(item, 'review', String(index))).join('')
    sheetBody.innerHTML = (rows || '<p class="empty">当前没有待核事项。</p>') +
      reviews.missingSources.map(item => `<p class="muted source-status">${escape(item.campusName)} · ${escape(item.reason)}</p>`).join('')
    return
  }
  const filters = { all: agentIds?'清除筛选':'全部', unknown: '待核', uncovered: '未覆盖', partial: '部分', full: '全覆盖' }
  if(agentIds)element('sheet-context').textContent+=' · 助手筛选 '+agentIds.size+' 项'
  const rows = buildings.filter(item => (!agentIds||agentIds.has(item.buildingId))&&(filter === 'all' || item.coverage === filter)).map(item => buildingRow(item)).join('')
  sheetBody.innerHTML = `<div class="chips filters" aria-label="筛选覆盖状态">${Object.entries(filters).map(([value, label]) => chip('filter', label, value, !agentIds&&value === filter)).join('')}</div>
    ${rows || `<p class="empty">${campusId ? '没有符合条件的楼栋。' : '请先选择校区。'}</p>`}`
}

async function openReviews() {
  reviews = null
  reviewsError = ''
  openSheet('reviews')
  try {
    await ready
    reviews = await request<Reviews>(account, '/reviews' + query())
    reviews.items = reviews.items.filter(item=>item.siteId!==demoSite)
    reviews.missingSources = reviews.missingSources.filter(item=>!item.campusId.endsWith('-demo'))
  } catch (error) {
    reviewsError = errorMessage(error)
  }
  if (activeSheet === 'reviews') renderSheet()
}

function closeSearch() {
  clearTimeout(searchTimer)
  searchLoad?.abort()
  results.hidden = true
  search.value = ''
  search.blur()
}

async function find(queryText: string) {
  searchLoad?.abort()
  const controller = searchLoad = new AbortController()
  results.hidden = false
  results.innerHTML = '<p class="empty" role="status">正在搜索…</p>'
  const normalize = (input: string) => input.normalize('NFKC').toLowerCase().replace(/\s/g, '')
  const term = normalize(queryText)
  const local = buildings.filter(item => normalize([item.name,item.reference?.label,item.reference?.alias,item.buildingId].join(' ')).includes(term))
  let remote = ''
  let error = ''
  try {
    await ready
    const campusTerm = term === '河农龙子湖' ? henauCampus : queryText
    const params = new URLSearchParams({ q: campusTerm, month })
    const found = await request<Items<CampusSummary>>(account, '/campuses?' + params, undefined, controller.signal)
    if (controller.signal.aborted) return
    searchCampuses = found.items.filter(c=>!c.isIsolatedDemo)
    remote = searchCampuses.map((item, index) => `<button type="button" class="result-row" data-action="search-campus" data-value="${index}">
      <span class="row-main"><strong>${escape(item.schoolName)} · ${escape(item.campusName)}</strong>
      <small>${escape(item.district)}</small></span>${icon('next')}</button>`).join('')
  } catch (reason) {
    if (controller.signal.aborted) return
    error = `<p class="empty">${escape(errorMessage(reason))}</p>`
  }
  results.innerHTML = (local.length ? '<h2>当前校区楼栋</h2>' + local.map(item => buildingRow(item)).join('') : '') +
    (remote ? '<h2>校区</h2>' + remote : '') + error || '<p class="empty">没有找到校区或楼栋。</p>'
}

search.addEventListener('input', () => {
  clearTimeout(searchTimer)
  searchLoad?.abort()
  const value = search.value.trim()
  if (!value) { results.hidden = true; return }
  searchTimer = window.setTimeout(() => run(find(value)), 180)
})
element('search-form').addEventListener('submit', event => {
  event.preventDefault()
  clearTimeout(searchTimer)
  if (search.value.trim()) run(find(search.value.trim()))
})
accountSelect.addEventListener('change', () => {
  if (writing || navigation) { accountSelect.value = account; return }
  clearAssistantFilter()
  account = accountSelect.value as Account
  draft = null
  buildings = []
  engine.applyBuildingStates({})
  closeSearch()
  closeSheet()
  renderDrawer()
  run(refreshCampus())
})
scene.addEventListener('pointerdown', closeSearch)

function updateBuilding(id: string, view: Building) {
  buildings = buildings.map(item => item.buildingId === id ? { ...item, ...view } : item)
  applyStates()
}

async function writeSuggestion(kind: 'claim' | 'suggestions') {
  const item = building()
  const form = draft
  if (!campusId || !item || !form || writing || !canWrite(item)) return
  if (kind === 'suggestions' && !form.note.trim()) {
    form.error = '请填写现场证据。'
    renderDrawer()
    element('suggestion-form').querySelector('textarea')?.focus()
    return
  }
  // getRandomValues also works on HTTP LAN origins used by field phones.
  form.requestId ??= Array.from(crypto.getRandomValues(new Uint32Array(4)), value => value.toString(16)).join('-')
  const url = campusPath(campusId) + '/buildings/' + encodeURIComponent(item.buildingId) + '/' + kind
  const activeAccount = account
  const body = { month, medium: medium(), requestId: form.requestId }
  writing = true
  scene.inert = true
  form.error = ''
  renderDrawer()
  try {
    const view = await request<Building>(activeAccount, url, kind === 'claim' ? body : {
      ...body, suggestedState: form.state, evidenceNote: form.note.trim(),
    })
    updateBuilding(item.buildingId, view)
    if (kind === 'claim') {
      form.stage = 'evidence'
      delete form.requestId
    } else {
      draft = null
      notify('已提交现场核验建议 · 待验收')
    }
  } catch (error) {
    form.error = errorMessage(error)
    if (draft !== form) showError(error)
  } finally {
    writing = false
    scene.inert = false
    renderDrawer()
    if (draft?.stage === 'evidence' && !draft.error) detail.querySelector('.suggestion-form')?.scrollIntoView({ block: 'nearest' })
  }
}

detail.addEventListener('input', event => {
  if (!draft || !(event.target instanceof HTMLTextAreaElement || event.target instanceof HTMLSelectElement)) return
  if (event.target.name === 'evidence') draft.note = event.target.value
  if (event.target.name === 'state') draft.state = event.target.value as SuggestedState
  delete draft.requestId
})
detail.addEventListener('submit', event => {
  event.preventDefault()
  run(writeSuggestion('suggestions'))
})

function reset() {
  clearAssistantFilter()
  setOcclusion('none', false)
  engine.resetView()
  renderDrawer()
}

const actions: Record<string, (value: string) => unknown> = {
  'huel-toggle': () => {
    if (!hasPreview(campusId)) return
    clearAssistantFilter()
    preview = !preview
    closeSearch()
    return refreshCampus()
  },
  'equipment-month': value => {
    if (!hasPreview(campusId) || !periods.includes(value) || month===value) return
    clearAssistantFilter()
    month = value
    engine.setTimelineMonth(value)
    return refreshCampus()
  },
  city: enterCity, henau: () => enterSite(), huel: () => enterSite(huelSite, huelCampus),
  reset, top: () => engine.setTopDownView(),
  back: () => selectedId ? reset() : siteId && enterCity(),
  list: () => { filter = 'all'; openSheet('list') },
  layers: () => openSheet('layers'),
  layer: value => { closeSheet(); return setLayer(value as SemanticLayerMode) },
  filter: value => {
    clearAssistantFilter()
    filter = value as Filter
    renderSheet()
    sheetBody.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus({ preventScroll: true })
  },
  zone: value => enterDemo(value),
  sibling: value => siteId && enterSite(siteId, value),
  building: selectBuilding,
  xray: () => setOcclusion(occlusion === 'xray_occluders' ? 'none' : 'xray_occluders'),
  floors: () => {
    if (!selectedId) return
    setFloorSlice(selectedId, !floorSlice.exploded)
    if (floorSlice.exploded) detail.querySelector('.floor-section')?.scrollIntoView({ block: 'nearest' })
  },
  floor: value => selectedId && setFloorSlice(selectedId, { exploded: true, activeFloorId: floorSlice.activeFloorId === value ? null : value }),
  orbit: () => selectedId && engine.focusBuilding(selectedId, { angle: 'auto', orbit: true }),
  equipment: () => openSheet('equipment'),
  reviews: openReviews,
  review: async value => {
    const item = reviews?.items[Number(value)]
    if (!item) return
    if (item.campusId === campusId || await enterSite(item.siteId, item.campusId)) await selectBuilding(item.buildingId)
  },
  'search-campus': value => {
    const record = searchCampuses[Number(value)]
    if (!record) return
    if (record.siteId === 'archive') return location.assign('/registry.html?school='+encodeURIComponent(record.campusId.slice(8)))
    if (!record.isIsolatedDemo && record.siteId !== henauSite && record.siteId !== huelSite) {
      notify('该校址暂未开放三维模型。')
      return
    }
    return enterSite(record.siteId, record.campusId)
  },
  'close-sheet': closeSheet,
  'start-suggestion': () => {
    const item = building()
    if (!item || !canWrite(item)) return
    draft = { stage: item.claimant ? 'evidence' : 'claim', state: 'full', note: '', error: '' }
    setDrawerState('expanded')
    renderDrawer()
    detail.querySelector('.suggestion-form')?.scrollIntoView({ block: 'nearest' })
  },
  'cancel-suggestion': () => { draft = null; renderDrawer() },
  claim: () => writeSuggestion('claim'),
  retry: refreshCampus,
}

document.addEventListener('click', event => {
  const target = event.target instanceof Element ? event.target.closest<HTMLButtonElement>('button[data-action]') : null
  if (!target) return
  const action = actions[target.dataset.action ?? '']
  if (!action) return
  if ((writing || navigation) && target.dataset.action !== 'close-sheet') {
    notify(writing ? '正在保存现场核验，请稍候。' : '正在载入校址，请稍候。')
    return
  }
  run(Promise.resolve(action(target.dataset.value ?? '')))
})

sheet.addEventListener('click', event => { if (event.target === sheet) closeSheet() })
sheet.addEventListener('cancel', event => {
  event.preventDefault()
  closeSheet()
})
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return
  if (results.hidden && !sheet.open && !writing) return
  event.preventDefault()
  if (!results.hidden) closeSearch()
  else if (sheet.open) closeSheet()
}, { capture: true })

// Keep panel gestures away from the canvas and any document-level camera listeners.
for (const panel of [drawer, sheet, results]) {
  for (const type of ['touchmove', 'wheel']) panel.addEventListener(type, event => event.stopPropagation(), { passive: true })
}

let dragStart: number | null = null
let dragged = false
handle.addEventListener('pointerdown', event => {
  if (event.button !== 0) return
  dragged = false
  dragStart = event.clientY
  handle.setPointerCapture(event.pointerId)
})
handle.addEventListener('pointerup', event => {
  if (dragStart === null) return
  const offset = event.clientY - dragStart
  dragStart = null
  if (Math.abs(offset) < 22) return
  dragged = true
  const states: DrawerState[] = ['collapsed', 'peek', 'expanded']
  const next = Math.max(0, Math.min(2, states.indexOf(drawerState) + (offset < 0 ? 1 : -1)))
  setDrawerState(states[next])
})
handle.addEventListener('pointercancel', () => { dragStart = null })
handle.addEventListener('click', event => {
  if (dragged && event.detail !== 0) { dragged = false; return }
  setDrawerState(drawerState === 'collapsed' ? 'peek' : drawerState === 'peek' ? 'expanded' : 'collapsed')
})

const mobile = {
  engine, enterCity, enterSite, enterDemo, selectBuilding, setLayer, setOcclusion, setFloorSlice, setDrawerState,
  getState: () => ({
    mode: engine.getDiagnostics().mode, siteId, campusId, month, account, layer, medium: medium(),
    selectedBuildingId: selectedId, selectedBuilding: building() ?? null,
    occlusion, floorSlice: { ...floorSlice }, drawerState, activeSheet,
  }),
}
declare global { interface Window { __UCAN_MOBILE__: typeof mobile } }
window.__UCAN_MOBILE__ = mobile
assistant=mountAssistant({
  mobile:true,
  context:()=>({scope:fromSite(siteId),month:month||'2026-12',medium:layer,account,page:'mobile',
    buildingId:selectedId,buildingName:building()?.name,preview}),
  run:async a=>{
    if(draft||writing||navigation)throw new Error('请先完成编辑或等待页面切换。')
    if(a.kind==='archive'||a.kind==='proposal'){location.assign(archiveUrl(a));return}
    if(a.kind==='city'){await enterCity();return}
    if(!a.scope)return
    const id=sites[a.scope].id
    clearAssistantFilter()
    preview=a.preview!==false
    if(siteId!==id||month!==a.month)await enterSite(id,id.replace('site-','campus-'),a.month)
    else {if(selectedId)reset();await refreshCampus()}
    await setLayer(a.layer||'wifi')
    if(a.building)return selectBuilding(a.building)
    if(a.show==='list'){
      filter='all'
      const ids=a.filter==='gap'?buildings.filter(b=>['partial','uncovered'].includes(b.coverage)).map(b=>b.buildingId):a.ids
      if(ids?.length){agentIds=new Set(ids);engine.setLegendFilter(null,ids)}
      openSheet('list')
    }else if(a.show==='ledger')openSheet('equipment')
  }
})
setDrawerState(drawerState)
renderHeader()
renderDrawer()

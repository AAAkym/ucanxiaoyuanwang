import 'maplibre-gl/dist/maplibre-gl.css'
import './style.css'
import { Campus3DEngine, floorPlan, type CameraAngle, type CoverageState, type FloorSliceState,
  type OcclusionMode, type SemanticLayerMode, type SpatialBlueprint } from '@ucan/engine'
import type { Map as LibreMap } from 'maplibre-gl'
import { accounts, ApiError, campusPath, current, load, months, request, type Campus, type Snapshot } from './api'
import { controls, drawer, esc, icon, kpis, legend, locked, matches, medium, type State } from './ui'

const el = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T
const query = el<HTMLInputElement>('query')
const user = el<HTMLSelectElement>('account')
const month = el<HTMLSelectElement>('month')
const panel = el('drawer')
const candidates = el('candidates')
const results = el('matches')
const blueprintUrl = '/data/spatial/spatial_blueprint.json'
const engine = new Campus3DEngine(el('stage'), {
  blueprintUrl, styleUrl: '/map/style.daylight.json', initialMode: 'city',
})
const s: State = {
  mode: 'city', siteId: '', campusId: '', buildingId: null, layer: 'original', occlusion: 'none',
  floorSlice: {exploded:false}, filter: null, account: 'emp_east', month: current, playing: false, tab: null, editing: false,
}
let data: Snapshot | undefined
let generation = 0
let latest = Promise.resolve()
let toastTimer: number, playTimer: number
let writing = false

document.querySelectorAll<HTMLElement>('[data-icon]').forEach(i => i.innerHTML = icon(i.dataset.icon!))
for (const [id, name] of Object.entries(accounts)) user.add(new Option(name, id))
for (const m of [...months].reverse()) month.add(new Option(m, m))
panel.addEventListener('wheel', event => event.stopPropagation(), {passive:true})

function toast(message: string) {
  const node = el('toast')
  node.textContent = message
  node.hidden = false
  clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => node.hidden = true, 3700)
}
function report(error: unknown) {
  toast(error instanceof Error ? error.message : String(error))
}
function renderDrawer() {
  el('controls').classList.toggle('sliced',s.floorSlice.exploded)
  panel.hidden = !data?.ledger
  panel.classList.toggle('open', !!s.tab)
  panel.innerHTML = data ? drawer(s,data) : ''
  if (s.tab === 'list' && data?.ledger) filterBuildings()
}
function render() {
  month.value = s.month
  user.value = s.account
  document.querySelectorAll<HTMLElement>('[data-mode]').forEach(node => {
    const active = node.dataset.site ? s.siteId === node.dataset.site : node.dataset.mode === s.mode
    node.setAttribute('aria-pressed', String(active))
  })
  el('ribbon').hidden = s.mode !== 'isolated_sandbox'
  el('kpis').hidden = !data
  el('legend').hidden = !data?.ledger
  el('kpis').innerHTML = data ? kpis(s,data) : ''
  el('legend').innerHTML = data?.ledger ? legend(s,data) : ''
  el('controls').innerHTML = controls(s,data)
  renderDrawer()
}

// Apply one coherent account, month, campus and medium snapshot. Late responses
// from a previous view must never repaint the current campus or expose its forms.
function refresh() {
  const token = ++generation
  s.editing = false
  panel.inert = true
  const task = load(s.account,s.month,medium(s),s.mode==='isolated_sandbox',s.campusId).then(next => {
    if (token !== generation) return
    data = next
    const selected = next.rows.find(b=>b.buildingId===s.buildingId)
    if (s.floorSlice.exploded && s.buildingId && (!selected || !floorPlan(selected))) {
      s.floorSlice = {exploded:false}
      engine.setFloorSlice(s.buildingId,s.floorSlice)
    }
    engine.applyBuildingStates(Object.fromEntries(next.rows.map(b=>[b.buildingId,{
      coverage:b.coverage, label:b.name, hasSuggestion:b.hasSuggestion, suggestionCount:b.suggestions.length,
    }])))
    render()
  }).catch(error => {
    if (token !== generation) return
    data = undefined
    engine.applyBuildingStates({})
    render()
    throw error
  }).finally(() => { if (token === generation) panel.inert = false })
  latest = task
  return task
}
function pause() {
  clearTimeout(playTimer)
  s.playing = false
}
function resetSelection() {
  s.buildingId = null
  s.floorSlice = {exploded:false}
  s.occlusion = 'none'
  s.tab = null
  s.editing = false
  candidates.hidden = true
  engine.setOcclusionMode('none')
}
function prepareCity() {
  pause()
  resetSelection()
  s.mode = 'city'
  s.siteId = s.campusId = ''
  s.filter = null
  engine.setLegendFilter(null)
  data = undefined
  ++generation
  render()
}
async function enterCity() {
  prepareCity()
  await Promise.all([engine.flyToCity(), refresh()])
}
engine.on('siteReady', event => {
  pause()
  if (s.siteId !== event.siteId) resetSelection()
  s.mode = event.mode
  s.siteId = event.siteId
  s.campusId = event.campusId
  if (months.includes(event.month)) s.month = event.month
  s.filter = null
  engine.setLegendFilter(null)
  engine.applyBuildingStates({})
  data = undefined
  render()
  void refresh().catch(report)
})
engine.on('campusClick', pin => {
  if (!pin.available) toast(pin.name+' · 当前仅支持地图定位')
})
engine.on('error', report)

async function navigate(site: string, id: string, m: string) {
  pause()
  if (site !== s.siteId) {
    prepareCity()
    el('ribbon').hidden = site !== 'site-demo-isolated'
    toast('正在加载三维校址…')
  }
  try {
    if (site === s.siteId) await engine.switchColocatedCampus(id,m)
    else if (site === 'site-demo-isolated') await engine.enterIsolatedDemo(id,m)
    else await engine.enterSite(site,id,m)
  } catch (error) {
    await enterCity()
    throw error
  }
  if (el('toast').textContent === '正在加载三维校址…') el('toast').hidden = true
  await latest
}
function enterSite(siteId='site-henau-longzihu', campusId='campus-henau-longzihu', m=s.month) {
  return navigate(siteId,campusId,m)
}
function enterDemo(campusId='east-demo', m=s.month) {
  return navigate('site-demo-isolated',campusId,m)
}

engine.on('floorSelect', ({buildingId,floorId}) => {
  if (buildingId !== s.buildingId || !s.floorSlice.exploded || s.editing) return
  s.tab = 'detail'
  void setFloorSlice(buildingId,true,s.floorSlice.activeFloorId===floorId ? null : floorId).catch(report)
})
engine.on('buildingSelect', ({buildingId}) => {
  if (!buildingId) resetSelection()
  else {
    s.buildingId = buildingId
    s.tab = 'detail'
    s.floorSlice = {exploded:false}
    s.editing = false
  }
  render()
})
async function selectBuilding(id: string, angle: CameraAngle='auto', orbit=false) {
  await latest
  if (!data?.rows.some(b => b.buildingId === id)) throw new Error('当前校区未找到楼栋')
  candidates.hidden = true
  await engine.focusBuilding(id,{ angle, orbit })
  s.tab = 'detail'
  s.editing = false
  renderDrawer()
}
engine.on('candidatePick', ({buildingIds, x, y}) => {
  candidates.innerHTML = '<small>选择重叠楼栋</small>'+buildingIds.map(id =>
    `<button data-building="${esc(id)}">${esc(data?.rows.find(b=>b.buildingId===id)?.name ?? id)}</button>`).join('')
  candidates.hidden = false
  candidates.style.left = Math.max(10,Math.min(innerWidth-candidates.offsetWidth-10, x+8))+'px'
  candidates.style.top = Math.max(10,Math.min(innerHeight-candidates.offsetHeight-10, y+8))+'px'
})
function setOcclusion(mode: OcclusionMode) {
  s.occlusion = s.buildingId ? mode : 'none'
  engine.setOcclusionMode(s.occlusion)
  el('controls').innerHTML = controls(s,data)
}
async function setFloorSlice(id: string, value: boolean | FloorSliceState, floor: string | null=null) {
  await latest
  const building = data?.rows.find(b=>b.buildingId===id)
  if (!building || !floorPlan(building)) return
  const token = generation
  if (s.buildingId !== id) await selectBuilding(id)
  if (token !== generation || s.buildingId !== id) return
  s.floorSlice = typeof value === 'boolean' ? {exploded:value,activeFloorId:floor} : {...value}
  engine.setFloorSlice(id,s.floorSlice)
  renderDrawer()
}
function setLayer(layer: SemanticLayerMode) {
  s.layer = layer
  s.filter = null
  engine.setLegendFilter(null)
  engine.setSemanticLayer(layer)
  return refresh()
}
function setAccount(account: string) {
  if (!Object.hasOwn(accounts,account)) throw new Error('未知账号')
  s.account = account
  data = undefined
  engine.applyBuildingStates({})
  render()
  return refresh()
}
function setMonth(value: string, playback=false) {
  if (!months.includes(value)) throw new Error('月份超出范围')
  if (!playback) pause()
  s.month = value
  engine.setTimelineMonth(value)
  return refresh()
}
async function play() {
  if (s.playing) { pause(); render(); return }
  s.playing = true
  const tick = async () => {
    try {
      await setMonth(months[(months.indexOf(s.month)+1)%months.length],true)
      if (!s.playing) return
      if (s.month === current) { pause(); render() }
      else playTimer = window.setTimeout(tick,1900)
    } catch (error) { pause(); render(); report(error) }
  }
  await tick()
}

let found: Campus[] = []
let searchId = 0
async function search() {
  const token = ++searchId
  const {items} = await request<{items: Campus[]}>(s.account,'/campuses?q='+encodeURIComponent(query.value.trim()))
  if (token !== searchId) return
  found = items.filter(c=>!c.isIsolatedDemo)
  results.innerHTML = matches(found)
  results.hidden = false
}
function closeSearch() {
  ++searchId
  results.hidden = true
}
for (const name of ['input','focus']) query.addEventListener(name, () => void search().catch(report))
query.addEventListener('keydown', event => {
  if (event.isComposing) return
  if (event.key==='Enter' && !results.hidden) results.querySelector('button')?.click()
  if (event.key==='ArrowDown') results.querySelector('button')?.focus()
})
async function goTo(c: Campus) {
  closeSearch()
  query.value = ''
  query.blur()
  if (c.siteId === 'site-henau-longzihu' || c.siteId === 'site-huel-zhengdong') return enterSite(c.siteId,c.campusId)
  // These calibrated points have no Stage 1 GLB. Keep the engine in city
  // mode and move only its MapLibre camera, never request a nonexistent model.
  await enterCity()
  const blueprint: SpatialBlueprint = await (await fetch(blueprintUrl)).json()
  const center = blueprint.sites[c.siteId]?.wgs84_origin ??
    blueprint.city_context_verified_anchors.find(a => a.site_id === c.siteId)?.wgs84
  const map = (engine as unknown as {map?: LibreMap}).map
  if (center && map && s.mode === 'city') map.flyTo({center,zoom:15,duration:850})
  toast(c.campusName+' · 当前仅支持地图定位')
}
function dismiss(target?: Element) {
  if (!target?.closest('#search')) closeSearch()
  if (!target?.closest('#reviews,[data-action="reviews"]')) {
    const reviews = el('reviews')
    if (reviews) reviews.hidden = true
    document.querySelector('[data-action="reviews"]')?.setAttribute('aria-expanded','false')
  }
  if (!target?.closest('#candidates')) candidates.hidden = true
}
document.addEventListener('pointerdown', event => dismiss(event.target as Element))
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return
  event.preventDefault()
  const popup = !results.hidden || !candidates.hidden || el('reviews')?.hidden === false
  dismiss()
  if (popup) return
  if (s.occlusion !== 'none') setOcclusion('none')
  else if (s.buildingId) engine.resetView()
  else { s.tab = null; s.editing = false; renderDrawer() }
},true)
user.onchange = () => void setAccount(user.value).catch(report)
month.onchange = () => void setMonth(month.value).catch(report)
el('controls').onchange = event => {
  const slider = event.target as HTMLInputElement
  if (slider.type==='range') void setMonth(months[slider.valueAsNumber]).catch(report)
}
panel.oninput = event => {
  if ((event.target as HTMLInputElement).id==='building-search') filterBuildings()
}
function filterBuildings() {
  const term = el<HTMLInputElement>('building-search').value.trim().toLowerCase()
  const buttons = panel.querySelectorAll<HTMLElement>('[data-query]')
  buttons.forEach(b=> b.hidden = !b.dataset.query!.toLowerCase().includes(term)
    || !!s.filter && b.dataset.coverage !== s.filter)
  el('empty').hidden = Array.from(buttons).some(b=>!b.hidden)
}

async function write(path: string, payload: object, message: string, method?: string) {
  if (writing || locked(s) || panel.inert) return
  writing = true
  panel.setAttribute('aria-busy','true')
  try {
    await request(s.account,path,payload,method)
    toast(message)
    await refresh()
  } catch (err) {
    if (err instanceof ApiError && err.status===409) {
      await refresh()
      toast('版本或状态冲突，已刷新最新记录，请核对后重试。'+err.message)
    } else throw err
  } finally { writing = false; panel.removeAttribute('aria-busy') }
}
function buildingPath() {
  return campusPath(s.campusId)+'/buildings/'+encodeURIComponent(s.buildingId!)
}
const period = () => ({month:s.month,medium:medium(s)})
async function submit(form: HTMLFormElement) {
  const c = data?.ledger
  if (!c || locked(s)) return
  const input = Object.fromEntries(new FormData(form))
  if (form.id==='fields' && s.editing && c.canEditFields) {
    const changes: Record<string,number> = {}
    for (const field of form.querySelectorAll<HTMLInputElement>('input[type=number]')) {
      if (field.value !== field.defaultValue && field.value !== '') changes[field.name] = field.valueAsNumber
    }
    if (!Object.keys(changes).length) return toast('尚未修改台账')
    return write(campusPath(c.campusId)+'/fields',{
      month:s.month, expectedVersion:c.version, changes, reason:String(input.reason).trim() || undefined,
    },'台账已保存','PATCH')
  }
  const b = data?.rows.find(row=>row.buildingId===s.buildingId)
  if (!b || b.coverage==='out_of_scope') return
  if (form.dataset.suggestion && c.canPublishAcceptance && c.isIsolatedDemo) {
    const item = b.suggestions.find(row=>row.id===form.dataset.suggestion)
    if (!item) return
    if (input.action !== 'review' && !String(input.comment).trim()) return toast('退回或关闭时请填写审核意见')
    return write('/suggestions/'+encodeURIComponent(item.id)+'/review',
      {...input,comment:String(input.comment).trim() || undefined,expectedVersion:item.version},'审核意见已保存，正式覆盖保持不变')
  }
  if (form.id==='suggest' && c.canSubmitSuggestion) {
    if (!String(input.evidenceNote).trim()) return toast('请填写核验依据')
    return write(buildingPath()+'/suggestions',{...period(),...input},'建议已提交，正式覆盖保持不变')
  }
  if (form.id==='publish' && c.canPublishAcceptance && c.isIsolatedDemo) {
    return write('/acceptance/publish',{...period(),...input,campusId:c.campusId,
      buildingId:b.buildingId,expectedVersion:b.version},'模拟正式验收已发布')
  }
}
panel.onsubmit = event => {
  event.preventDefault()
  void submit(event.target as HTMLFormElement).catch(report)
}
async function click(button: HTMLButtonElement) {
  const d = button.dataset
  if (d.mode==='city') return enterCity()
  if (d.mode==='site') return enterSite(d.site || 'site-henau-longzihu', d.siteCampus || 'campus-henau-longzihu')
  if (d.campus) return goTo(found.find(c=>c.campusId===d.campus)!)
  if (d.zone || d.colocated) return enterDemo(d.zone || d.colocated)
  if (d.review) {
    const item = data?.reviews.find(r=>r.campusId===d.reviewCampus && r.buildingId===d.review)
    if (!item) return
    dismiss()
    if (item.campusId!==s.campusId) await navigate(item.siteId,item.campusId,s.month)
    return selectBuilding(item.buildingId)
  }
  if (d.tab) { s.tab = d.tab as State['tab']; s.editing = false; renderDrawer(); return }
  if (d.layer) return setLayer(d.layer as SemanticLayerMode)
  if (d.occ) return setOcclusion(s.occlusion===d.occ?'none':d.occ as OcclusionMode)
  if (d.month) return setMonth(d.month)
  if (d.filter && data) {
    s.filter = s.filter === d.filter ? null : d.filter as CoverageState
    engine.setLegendFilter(s.filter ? [s.filter] : null)
    el('legend').innerHTML = legend(s,data)
    if (s.tab === 'list') filterBuildings()
    return
  }
  if (d.building) return selectBuilding(d.building)
  if (d.angle) return selectBuilding(s.buildingId!,d.angle as CameraAngle,d.angle==='auto')
  if (d.floor) return setFloorSlice(s.buildingId!,true,s.floorSlice.activeFloorId===d.floor ? null : d.floor)
  switch (d.action) {
    case 'reviews':
      el('reviews').hidden = !el('reviews').hidden
      button.setAttribute('aria-expanded',String(!el('reviews').hidden))
      break
    case 'play': return play()
    case 'top': return engine.setTopDownView()
    case 'north': return engine.setNorthUp()
    case 'reset': return engine.resetView()
    case 'slice': return setFloorSlice(s.buildingId!, !s.floorSlice.exploded)
    case 'collapse': s.tab = null; s.editing = false; renderDrawer(); break
    case 'edit': s.editing = !s.editing; renderDrawer(); break
    case 'claim': return write(buildingPath()+'/claim',period(),'已认领待核查事项')
    case 'reset-db':
      if (confirm('重置演示库会清除所有演示修改，确认继续？')) return write('/demo/reset',{},'演示库已重置')
  }
}
document.addEventListener('click',event => {
  const button = (event.target as Element).closest('button')
  if (button && !button.closest('#stage') && !button.disabled) void click(button).catch(report)
})
if (new URLSearchParams(location.search).get('debug') === '1') {
  const bar = el('telemetry')
  bar.hidden = false
  let last = 0
  engine.on('metrics', d => {
    const now = performance.now()
    if (!d.idle && now-last < 100) return
    last = d.idle ? 0 : now
    const state = d.idle ? 'Idle (0% GPU)' : `FPS ${d.fps}`
    bar.textContent = `${state} | DrawCalls ${d.drawCalls} | Tris ${d.triangles.toLocaleString('en-US')} | Tier ${d.deviceTier}`
  })
}
engine.setTimelineMonth(s.month)
void refresh().catch(report)
Object.assign(window,{__UCAN_APP__:{
  engine, enterCity, enterSite, enterDemo, selectBuilding, setLayer, setOcclusion, setFloorSlice, setMonth, setAccount,
  getState: () => structuredClone({...s,medium:medium(s),...data}),
}})

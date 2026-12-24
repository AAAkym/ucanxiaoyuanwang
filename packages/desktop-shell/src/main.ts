import 'maplibre-gl/dist/maplibre-gl.css'
import './style.css'
import { mountAssistant } from '../../assistant/panel'
import { fromSite, sites, type Action } from '../../assistant/query'
import { archiveUrl, mapAction } from '../../assistant/navigation'
import { HUEL, withPreview } from '../../huel'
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
const compact = new URLSearchParams(location.search).get('quality')!=='detail'
const engine = new Campus3DEngine(el('stage'), {
  compact, blueprintUrl, styleUrl: '/map/style.daylight.json', initialMode: 'city',
})
const s: State = {
  huelPreview: true, mode: 'city', siteId: '', campusId: '', buildingId: null, layer: 'original', occlusion: 'none',
  floorSlice: {exploded:false}, filter: null, account: 'emp_east', month: current, playing: false, tab: null, editing: false,
}
let data: Snapshot | undefined
let helper:ReturnType<typeof mountAssistant>|undefined
let agentIds:Set<string>|null=null
let generation = 0
let latest = Promise.resolve()
let toastTimer: number, playTimer: number
let writing = false
const modelLoading = el('model-loading')
const archives = el<HTMLDialogElement>('archives')
const frame = archives.querySelector('iframe')!
const siteNames: Record<string,string> = { 'site-henau-longzihu':'河农龙子湖', 'site-huel-zhengdong':'河财郑东' }
let pendingSite = ''
let loadWatch:number
const fallback = el('loading-options')
function changeQuality(){
  const url=new URL(location.href)
  if(pendingSite)url.searchParams.set('site',pendingSite)
  if(compact)url.searchParams.set('quality','detail')
  else url.searchParams.delete('quality')
  location.assign(url.href)
}
const qualityButton=el<HTMLButtonElement>('quality')
qualityButton.textContent=compact?'流畅':'精细'
qualityButton.title=compact?'当前为流畅三维，点击切换到精细三维并重新加载':'当前为精细三维，点击切回流畅模式并重新加载'
qualityButton.onclick=changeQuality
el('retry-stage').onclick=()=>{if(!compact)changeQuality();else location.reload()}
el('cancel-stage').onclick=()=>void enterCity().catch(report)
let navigationId = 0
function pendingModel(id: string, drawing = false) {
  clearTimeout(loadWatch)
  fallback.hidden=true
  pendingSite=id
  helper?.sync()
  if (siteNames[id]) loadWatch=window.setTimeout(()=>{
    if(pendingSite===id){
      fallback.hidden=false
      modelLoading.textContent=siteNames[id]+' · 加载较慢，仍可用问看台查数'
    }
  },drawing?6500:12500)
  modelLoading.hidden = !siteNames[id]
  modelLoading.textContent = siteNames[id] ? siteNames[id]+(drawing?' · 正在绘制楼栋…':' · 正在加载三维楼栋…') : ''
}
function updateAddress(site: string) {
  const url = new URL(location.href)
  url.searchParams.set('site',siteNames[site]?site:'city')
  for(const key of ['building','ask','ids','show','layer','month','preview','gap'])url.searchParams.delete(key)
  history.replaceState(null,'',url)
}
function openArchive(path: string) {
  const dest=new URL(path,location.origin)
  dest.searchParams.set('demo',s.account)
  frame.src=dest.href
  archives.showModal()
}
el('restore-scene').onclick = ()=>archives.close()
archives.addEventListener('close',()=>{frame.src='about:blank';void refresh().catch(report)})
archives.addEventListener('click',e=>{if(e.target===archives)archives.close()})
document.addEventListener('click',event=>{
  const link=(event.target as Element).closest<HTMLAnchorElement>('a.registry-entry')
  if(link&&!event.metaKey&&!event.ctrlKey&&!event.shiftKey){event.preventDefault();openArchive(link.href)}
})
window.addEventListener('message',e=>{
  if(e.origin!==location.origin||e.source!==frame.contentWindow||!archives.open||e.data?.type!=='campus-3d')return
  const site=e.data.site
  archives.close()
  const action=typeof e.data.scene==='string'?mapAction(new URLSearchParams(e.data.scene)):undefined
  if(action&&site===sites[action.scope!].id)void runAssistant(action).catch(report)
  else if(site==='city')void enterCity().catch(report)
  else if(Object.hasOwn(siteNames,site)) {
    const ready = site===s.siteId ? latest : enterSite(site,site.replace('site-','campus-'))
    void ready.then(()=>focusFromArchive(e.data.building)).catch(report)
  }
})
engine.on('siteLoading',({siteId,phase})=>{
  if(siteId===pendingSite)modelLoading.textContent=siteNames[siteId]+' · '+phase+'…'
})
engine.on('siteVisible',event=>{if(event.siteId===pendingSite)pendingModel('')})
engine.on('siteInterrupted',({siteId})=>{
  pendingModel(siteId)
  modelLoading.textContent='三维渲染中断，正在恢复模型…'
})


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
  if (agentIds && data?.ledger) {
    const clear=document.createElement('button')
    clear.textContent='助手筛选 · '+agentIds.size+' 项　×'
    clear.className='agent-selection'
    clear.dataset.action='clear-agent'
    panel.querySelector('.tabs')?.after(clear)
    if(!s.tab)panel.append(clear)
  }
  if (s.tab === 'list' && data?.ledger) filterBuildings()
}
function render() {
  helper?.sync()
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
    if (next.ledger && s.campusId===HUEL) {
      const view = withPreview(next.ledger,next.rows,s.month,medium(s),s.huelPreview)
      next.ledger = view.campus
      next.rows = view.rows
    }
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
  agentIds=null
  engine.setLegendFilter(null)
  data = undefined
  ++generation
  render()
}
async function enterCity() {
  ++navigationId
  pendingModel('')
  el('stage').removeAttribute('aria-busy')
  updateAddress('city')
  prepareCity()
  await Promise.all([engine.flyToCity(), refresh()])
}
engine.on('siteReady', event => {
  if(event.siteId===pendingSite)pendingModel(event.siteId,true)
  updateAddress(event.siteId)
  pause()
  if (s.siteId !== event.siteId) resetSelection()
  s.mode = event.mode
  s.siteId = event.siteId
  s.campusId = event.campusId
  if (months.includes(event.month)) s.month = event.month
  s.filter = null
  agentIds=null
  engine.setLegendFilter(null)
  engine.applyBuildingStates({})
  data = undefined
  render()
  void refresh().catch(report)
})
engine.on('campusClick', pin => {
  if (pin.available) pendingModel(pin.siteId)
  else toast(pin.name+' · 当前仅支持地图定位')
})
engine.on('error', error=>{pendingModel('');report(error)})

async function navigate(site: string, id: string, m: string) {
  if (site===pendingSite && site!==s.siteId && el('stage').getAttribute('aria-busy')==='true') return
  const token=++navigationId
  pause()
  if (site !== s.siteId) {
    prepareCity()
    if (siteNames[site]) updateAddress(site)
    el('ribbon').hidden = site !== 'site-demo-isolated'
    pendingModel(site)
    el('stage').setAttribute('aria-busy','true')
  }
  try {
    if (site === s.siteId) await engine.switchColocatedCampus(id,m)
    else if (site === 'site-demo-isolated') await engine.enterIsolatedDemo(id,m)
    else await engine.enterSite(site,id,m)
  } catch (error) {
    if (token!==navigationId) return
    pendingModel('')
    el('stage').removeAttribute('aria-busy')
    await enterCity()
    throw error
  }
  if (token!==navigationId) return
  el('stage').removeAttribute('aria-busy')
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
async function focusFromArchive(id: unknown) {
  if (typeof id!=='string' || s.campusId!==HUEL || !data?.rows.some(b=>b.buildingId===id)) return
  s.filter = null
  agentIds=null
  engine.setLegendFilter(null)
  render()
  await selectBuilding(id)
}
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
  agentIds=null
  engine.setLegendFilter(null)
  engine.setSemanticLayer(layer)
  return refresh()
}
function setAccount(account: string) {
  if (!Object.hasOwn(accounts,account)) throw new Error('未知账号')
  clearAgent()
  s.account = account
  data = undefined
  engine.applyBuildingStates({})
  render()
  return refresh()
}
function setMonth(value: string, playback=false) {
  if (!months.includes(value)) throw new Error('月份超出范围')
  if (!playback) pause()
  clearAgent()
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
  if (c.siteId === 'archive') return openArchive('/registry.html?school='+encodeURIComponent(c.campusId.slice(8)))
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
  if (event.key !== 'Escape' || archives.open || document.body.classList.contains('ai-open')) return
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
    || !!agentIds && !agentIds.has(b.dataset.building!)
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
  if (!c || locked(s) || c.simulatedLedger) return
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
  if (!b || b.simulatedCoverage || b.coverage==='out_of_scope') return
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
    clearAgent()
    s.filter = s.filter === d.filter ? null : d.filter as CoverageState
    engine.setLegendFilter(s.filter ? [s.filter] : null)
    el('legend').innerHTML = legend(s,data)
    renderDrawer()
    return
  }
  if (d.building) return selectBuilding(d.building)
  if (d.angle) return selectBuilding(s.buildingId!,d.angle as CameraAngle,d.angle==='auto')
  if (d.floor) return setFloorSlice(s.buildingId!,true,s.floorSlice.activeFloorId===d.floor ? null : d.floor)
  switch (d.action) {
    case 'clear-agent': clearAgent();renderDrawer();return
    case 'huel-toggle':
      clearAgent()
      if (s.campusId!==HUEL) return
      pause()
      s.huelPreview = !s.huelPreview
      s.filter = null
      engine.setLegendFilter(null)
      candidates.hidden = true
      return refresh()
    case 'reviews':
      el('reviews').hidden = !el('reviews').hidden
      button.setAttribute('aria-expanded',String(!el('reviews').hidden))
      break
    case 'play': return play()
    case 'top': return engine.setTopDownView()
    case 'north': return engine.setNorthUp()
    case 'reset': clearAgent();renderDrawer();return engine.resetView()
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
function clearAgent(){
  if(!agentIds)return
  agentIds=null
  engine.setLegendFilter(null)
}
async function runAssistant(a:Action){
  if(writing||s.editing)throw new Error('请先完成或取消正在编辑的表单。')
  pause()
  dismiss()
  if(a.kind==='archive'||a.kind==='proposal'){openArchive(archiveUrl(a));return}
  if(a.kind==='city')return enterCity()
  if(!a.scope)return
  const id=sites[a.scope].id,m=a.month||s.month
  if(a.scope==='huel')s.huelPreview=a.preview!==false
  if(s.siteId!==id){
    if(pendingSite===id&&el('stage').getAttribute('aria-busy')==='true'){
      const start=Date.now()
      while(pendingSite===id&&s.siteId!==id&&Date.now()-start<12000)await new Promise(r=>setTimeout(r,150))
    }else await enterSite(id,id.replace('site-','campus-'),m)
  }
  if(s.siteId!==id)throw new Error('校区尚未就绪，请在楼栋加载后重试。')
  if(s.month!==m)await setMonth(m)
  if(s.buildingId)engine.resetView()
  await setLayer(a.layer||'wifi')
  if(s.siteId!==id||!data?.ledger||s.month!==m)return
  if(a.building)return selectBuilding(a.building)
  const ids=a.filter==='gap'?data.rows.filter(b=>['partial','uncovered'].includes(b.coverage)).map(b=>b.buildingId):a.ids
  if(ids?.length){
    agentIds=new Set(data.rows.filter(b=>ids.includes(b.buildingId)).map(b=>b.buildingId))
    engine.setLegendFilter(null,[...agentIds])
  }
  s.tab=a.show||null
  render()
}
helper=mountAssistant({
  context:()=>({scope:fromSite(pendingSite||s.siteId),account:s.account,month:s.month,medium:s.layer,
    buildingId:s.buildingId,buildingName:data?.rows.find(b=>b.buildingId===s.buildingId)?.name,preview:s.huelPreview,page:'map'}),
  run:runAssistant
})
engine.setTimelineMonth(s.month)
const initialParams=new URLSearchParams(location.search)
if(initialParams.get('assistant')==='1')helper.open()
const requestedSite = initialParams.get('site') ?? (initialParams.has('debug') ? 'city' : 'site-huel-zhengdong')
if (requestedSite==='site-henau-longzihu' || requestedSite==='site-huel-zhengdong') {
  pendingModel(requestedSite)
  const requestedBuilding = new URLSearchParams(location.search).get('building')
  const requestedAction=mapAction(new URLSearchParams(location.search))
  void engine.ready.then(async()=>{
    if(navigationId!==0)return
    await enterSite(requestedSite,requestedSite.replace('site-','campus-'))
    if(requestedAction)await runAssistant(requestedAction)
    else await focusFromArchive(requestedBuilding)
  }).catch(report)
} else void refresh().catch(report)
Object.assign(window,{__UCAN_APP__:{
  engine, enterCity, enterSite, enterDemo, selectBuilding, setLayer, setOcclusion, setFloorSlice, setMonth, setAccount,
  getState: () => structuredClone({...s,medium:medium(s),...data}),
}})

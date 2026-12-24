import {fromSite,media,periods,sites,type Action} from './query'

const draftKey='campus-ask-draft'
export function archiveUrl(action:Action){
  const params=new URLSearchParams({tab:action.tab||'directory'})
  if(action.code)params.set('school',action.code)
  if(action.kind==='proposal'&&action.code&&action.note?.trim()){
    sessionStorage.setItem(draftKey,JSON.stringify({code:action.code,note:action.note,until:Date.now()+90000}))
    params.set('draft','1')
  }
  return '/registry.html?'+params
}
export function readDraft(code:string){
  const raw=sessionStorage.getItem(draftKey)
  sessionStorage.removeItem(draftKey)
  if(!raw)return
  try{
    const d=JSON.parse(raw)
    if(d.code===code&&d.until>Date.now()&&typeof d.note==='string')return d.note.slice(0,1000)
  }catch{return}
}
// The archive can request scene navigation, never a write or an arbitrary link.
export function mapUrl(action:Action){
  const p=new URLSearchParams({site:action.scope?sites[action.scope].id:'city',ask:'1'})
  if(action.layer)p.set('layer',action.layer)
  if(action.month)p.set('month',action.month)
  if(action.building)p.set('building',action.building)
  if(action.show)p.set('show',action.show)
  if(action.ids?.length)p.set('ids',action.ids.join(','))
  if(action.preview===false)p.set('preview','off')
  if(action.filter==='gap')p.set('gap','1')
  return '/?'+p
}
export function mapAction(p:URLSearchParams):Action|undefined{
  const scope=fromSite(p.get('site'))
  if(scope==='city'||!p.has('ask'))return
  const month=p.get('month')||'',layer=p.get('layer')||''
  const ids=p.get('ids')?.split(',').slice(0,120)
  return {kind:'map',label:'地图定位',scope,month:periods.includes(month)?month:undefined,
    layer:Object.hasOwn(media,layer)?layer as Action['layer']:'original',preview:p.get('preview')!=='off',ids,
    building:p.get('building')||undefined,filter:p.get('gap')==='1'?'gap':undefined,
    show:p.get('show')==='list'?'list':p.get('show')==='ledger'?'ledger':undefined}
}

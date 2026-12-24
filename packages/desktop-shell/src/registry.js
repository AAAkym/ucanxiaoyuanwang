import './registry.css'
import {mountAssistant} from '../../assistant/panel'
import {fromCode} from '../../assistant/query'
import {readDraft,mapUrl} from '../../assistant/navigation'
import henau from '../../../data/registry/henau-scenario.json'
import longzihu from '../../../data/registry/henau-public.json'
import huel from '../../../data/registry/huel-scenario.json'
import publication from '../../../data/registry/huel-public.json'
import 'maplibre-gl/dist/maplibre-gl.css'
const $=id=>document.getElementById(id)
const esc=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const tag=(s,c='')=>`<span class="tag ${c}">${esc(s)}</span>`
const btn=(s,action,id='',css='')=>`<button class="${css}" data-do="${action}" data-id="${esc(id)}">${esc(s)}</button>`
const link=(url,s)=>/^https?:\/\//.test(url)?`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(s)} ↗</a>`:esc(s)
const table=(titles,rows)=>`<div class="table"><table><thead><tr>${titles.map(t=>`<th>${esc(t)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
const stats=items=>`<div class="stats">${items.map(([label,v])=>`<div><small>${esc(label)}</small><b>${esc(v)}</b></div>`).join('')}</div>`
const empty=s=>`<p class="empty">${esc(s)}</p>`
const note=(s,c='hint')=>`<div class="${c}">${esc(s)}</div>`
const section=(title,body,right='')=>`<section><div class="spread"><h3>${esc(title)}</h3>${right}</div>${body}</section>`
const opts=arr=>arr.map(([id,name])=>`<option value="${esc(id)}">${esc(name)}</option>`).join('')
const date=s=>s?new Date(s).toLocaleString('zh-CN',{hour12:false}):'日期未标明'
const norm=s=>s.normalize('NFKC').replace(/\s+/g,'').toLowerCase()
const routes={directory:'高校档案',ledger:'参考台账',review:'核查中心',month:'月度复盘',history:'变更记录'}
const params=new URLSearchParams(location.search)
let tab=Object.hasOwn(routes,params.get('tab'))?params.get('tab'):'directory'
let code=params.get('school')||'4141011068', selected=params.get('row')||'5', group=tab==='ledger'?'ref':'all',geoId=params.get('geo')||'',map,seq=0,D,rows=[],school,token='',timer
let month=params.get('month')||new Date().toISOString().slice(0,7), queue='alias',reportPlace='',reportMedium=''
const networks={wifi:'Wi-Fi',wired:'有线宽带',cellular_5g:'5G'}
const canShowPlace=p=>D.actor?.admin||D.actor?.codes.includes(p.id.slice(0,10))||D.actor?.places?.includes(p.id)
const stateLabels={unknown:'待核',full:'全覆盖',uncovered:'未覆盖',partial:'部分覆盖',out_of_scope:'不在本批次'}
const box=$('box')
if(window.parent!==window){
 document.body.classList.add('embedded')
 document.addEventListener('click',e=>{
   const a=e.target.closest('a')
   if(!a||a.origin!==location.origin||a.pathname!=='/')return
   e.preventDefault()
   const scene=new URL(a.href)
   parent.postMessage({type:'campus-3d',site:scene.searchParams.get('site'),building:scene.searchParams.get('building'),scene:scene.search},location.origin)
 })
}
const isHuel=s=>s.code==='4141010484'
const isHenau=s=>s.code==='4141010466'
const hasExample=s=>isHuel(s)||isHenau(s)
const aliases={...huel.aliases,...henau.aliases}
const displayName=b=>D.labels[b.id]||(aliases[b.id]?aliases[b.id]+' · 模拟':b.name)
function findModel(s,label,id=''){
 const site=isHenau(s)?'site-henau-longzihu':'site-huel-zhengdong'
 return `<a class="btn tiny" href="/?site=${site}${id?'&amp;building='+encodeURIComponent(id):''}">${esc(label)} ↗</a>`
}
const getKey=l=>l.hash+':'+l.row
const action=(op,obj)=>api('/action',{rev:D.rev,op,...obj})
function toast(s){$('msg').hidden=false;$('msg').textContent=s;clearTimeout(timer);timer=setTimeout(()=>$('msg').hidden=true,4100)}
function error(e){if(box.open&&$('error'))$('error').textContent=e.message;else toast(e.message)}
async function api(path,body){
 const res=await fetch('/api/registry'+path,{method:body?'POST':'GET',headers:{...(body?{'Content-Type':'application/json'}:{}),...(token?{Authorization:'Bearer '+token}:{})},body:body?JSON.stringify(body):undefined})
 const obj=await res.json()
 if(!res.ok)throw Error(obj.error||'本机服务异常')
 return obj
}
async function load(){
 const previous=D?.actor?.name
 D=await api('/index')
 if(previous!==D.actor?.name)assistant.reset()
 if(window.parent===window&&matchMedia('(max-width:790px)').matches)document.querySelectorAll('a[href="/"]').forEach(el=>el.href='/m/')
 if(params.has('campus')){
   const match=D.schools.find(s=>s.models.some(m=>m.campus===params.get('campus')))
   if(match)code=match.code
   params.delete('campus')
 }
 rows=D.batches.flatMap(b=>b.lines.map(l=>({...l,hash:b.hash,columns:b.columns,batch:b.name,date:b.date})))
 for(const s of D.schools){
   s.rows=rows.filter(l=>l.code===s.code)
   s.geo=D.geo.filter(g=>g.code===s.code)
   s.pending=s.models.flatMap(m=>m.pending)
   s.geo.sort((a,b)=>b.count-a.count)
   s.key=norm([s.name,s.code,isHuel(s)?'河财 财大 HUEL':'',isHenau(s)?'河农龙子湖 河南农大 HENAU':'',...s.rows.map(l=>l.values[2]),...s.geo.map(g=>g.label),...s.places.flatMap(p=>[p.name,p.address,s.name+p.name]),s.base].join(' '))
 }
 D.schools.sort((a,b)=>Number(!!b.rows.length)-Number(!!a.rows.length)||Number(!!b.notes.length)-Number(!!a.notes.length))
 if(!D.schools.some(s=>s.code===code))code=D.schools[0].code
 render()
}
function directory(){
 const filters={all:['全部学校',()=>true],ref:['有台账',s=>s.rows.length],unmatched:['别名待核',s=>s.rows.some(l=>!l.place)],geo:['有地图',s=>s.geo.length],none:['缺地图',s=>!s.geo.length],model:['已校准',s=>s.models.some(m=>m.status.includes('calibrated'))],facts:['有校级数据',s=>s.profile.facts?.length],events:['有专题资料',s=>s.notes.length],adult:['成人高校',s=>s.level==='成人高校']}
 filters.example=['有模拟台账',hasExample]
 $('filter').innerHTML=opts(Object.entries(filters).map(([k,[n,f]])=>[k,n+' · '+D.schools.filter(f).length]))
 if(!filters[group])group='all'
 $('filter').value=group
 const q=norm($('q').value)
 const shown=D.schools.filter(s=>filters[group][1](s)&&s.key.includes(q))
 $('count').textContent=shown.length+' / '+D.schools.length+' 所'
 $('list').innerHTML=shown.map(s=>`<button data-do="school" data-id="${s.code}" class="${s.code===code?'active':''}"><b>${esc(s.name)}</b><small>${s.rows.length?s.rows.length+' 条台账　':''}${s.places.length?s.places.length+' 条地址':'底册线索'}　${s.geo.length?s.geo.length+' 个地图点':'地图待补'}</small></button>`).join('')||empty('未匹配，请试试校名或重置筛选')
 return shown
}
function chooseSchool(){
 const match=directory()[0]
 if(match){code=match.code;selected='';geoId=''}
 render()
 $('list').scrollTop=0
}
$('q').oninput=chooseSchool
$('filter').onchange=()=>{group=$('filter').value;chooseSchool()}
function go(t,c=code,row=''){
 tab=t;code=c;selected=row;geoId='';group=tab==='ledger'?'ref':'all';$('q').value='';render();window.scrollTo(0,0)
}
function render(){
 ++seq;map?.remove();map=undefined
 school=D.schools.find(s=>s.code===code)
 const log=D.actor
 $('nav').innerHTML=Object.entries(routes).map(([k,n])=>btn(n,'tab',k,k===tab?'active':'')).join('')
 $('user').innerHTML=log?btn(log.name+' · 退出','logout'):btn('资料登录','login')
 $('title').textContent=routes[tab]
 const diffs=rows.flatMap(l=>l.devices.map(v=>v.diff)).filter(v=>v!==null)
 const known=D.schools.reduce((n,s)=>n+s.places.length,0),mapped=new Set(D.geo.map(g=>g.code)).size
 const metrics=tab==='ledger'?[[rows.length,'原始记录',new Set(rows.map(l=>l.code)).size+' 所学校 · 51 列'],[rows.filter(l=>!l.place).length,'待匹配','不按区名自动合并'],[diffs.filter(d=>d!==0).length,'设备差异',diffs.length+' 组可比 · 含零值'],[D.batches.length,'参考批次','不计入月度统计']]:[[D.schools.length,'学校条目','76 所普通候选 · 4 条成人线索'],[known,'地址记录','含旧址、注册地址及共址'],[D.geo.length,'候选地图点',mapped+' 所学校 · 位置待核准'],[rows.length,'参考台账',rows.length?rows.filter(l=>!l.place).length+' 条别名待核 · 统计月未定':'仅在本机授权范围显示']]
 $('metrics').innerHTML=metrics.map(([v,t,p])=>`<div><b>${v}</b>${esc(t)}<p>${esc(p)}</p></div>`).join('')
 const full=!['directory','ledger'].includes(tab)
 document.querySelector('.columns').classList.toggle('full',full)
 if(tab==='ledger'&&group==='ref'&&!school.rows.length&&hasExample(school))group='example'
 if(tab==='ledger'&&group==='ref'&&!school.rows.length&&rows.length){school=D.schools.find(s=>s.rows.length)||school;code=school.code}
 if(tab==='ledger'&&group==='ref'&&!rows.length)group='all'
 assistant.sync()
 const found=full||directory().length
 if(!found){$('detail').innerHTML=section('暂无结果',empty('请输入其他关键词，或选择全部学校。'));return}
 const html={directory:profile,ledger:ledgerPage,review:review,month:monthly,history:historyPage}[tab]()
 $('detail').innerHTML=html
 if($('report-place')){$('report-place').value=reportPlace;$('report-medium').value=reportMedium}
 if($('map'))drawMap(geoId,seq).catch(e=>{if($('map'))$('map').textContent='地图暂不可用 · '+e.message})
 history.replaceState(null,'','?'+new URLSearchParams({tab,school:code,...(tab==='ledger'&&selected?{row:selected}:{}),...(tab==='month'?{month}:{}),...(geoId?{geo:geoId}:{})}))
}
const identity=s=>`<div class="spread"><h2>${esc(s.name)}</h2>${tab==='ledger'?btn('查看学校资料','school',s.code,'tiny'):s.rows.length?btn('查看台账 · '+s.rows.length,'ledger',s.code,'primary'):tag(s.geo.length?'有地图线索':'位置待核','amber')}</div><p class="sub">${esc(s.level)}　·　${esc(s.owner)}　·　${s.code}　${tag(s.reason)}</p>`
function campusArchive(s){
 if(!hasExample(s))return ''
 const isLongzihu=isHenau(s)
 const scenario=isLongzihu?henau:huel
 const model=s.models.find(m=>m.campus===scenario.campus)
 if(!model)return ''
 const pub=isLongzihu?longzihu.buildings:publication.buildings
 const entries=model.objects.map(b=>{
   const r=pub[b.id]||{}
   const desc=[r.label,r.alias,r.levels && r.levels+' 层',r.area,r.history].filter(Boolean).map(esc).join(' · ')
   const simulated=scenario.levels[b.id]?tag(scenario.levels[b.id]+' 层 · 模拟','amber'):''
   return [esc(displayName(b)),desc||simulated||'采用原模型参数',findModel(s,'定位',b.id)]
 })
 const official=isLongzihu?longzihuSummary():stats([['物业资料匹配',Object.keys(pub).length+' 个对象'],['学生公寓',Object.values(pub).filter(x=>x.label).length+' 栋'],['联通接入要求','≥ 500 M'],['合同总带宽要求','≥ 6.6 G']])+
   `<p class="source">带宽为郑东及文北两校区的合同要求，医保专线另计。${link(publication.contract,'技术附件第 7 页')}　${link(publication.source,'物业公告及附件')}</p>`
 const buildingNote=isLongzihu?'宿舍按楼翼建模，组团与整栋数据只计一次。两座生活区配套楼和西北配套楼按位置模拟编号。':'物业范围以原件为准。多栋合计值不可重复相加。东北配套楼使用模拟编号，缺失楼层按模型高度估算。'
 return section(model.name+' · 楼栋与网络',official+
  `<details><summary>楼栋明细与三维定位 · ${entries.length} 个对象</summary>
   <p class="sub">${buildingNote}</p>
   <div class="huel-objects">${table(['楼名','资料及口径','模型'],entries)}</div></details>`+
   simulatedLedger(scenario,isLongzihu?'henau':'huel'),findModel(s,isLongzihu?'打开河农三维':'打开河财三维'))
}
function longzihuSummary(){
 const {sources,groups,buildings}=longzihu
 const rooms=groups.reduce((n,g)=>n+g.rooms,0)
 return stats([['公开资料关联',Object.keys(buildings).length+' 个对象'],['2023 年宿舍组团',groups.length+' 组'],['该项目宿舍',rooms+' 间'],['两校区信息点','约 2.3 万个']])+
   `<p>2026 年升级项目涉及龙子湖和文化路，中标单位为河南翼东家实业有限公司。两校区合计约 116 栋楼，未披露单校区月度实装数。</p>
    <p class="source">${link(sources.upgrade,'遴选范围')}　${link(sources.award,'中标公告')}　${link(sources.guide,'2024 级网络指南')}</p>
    <details><summary>学生公寓组团与楼翼 · 2023 年</summary>
    <p>组团共涉及 9 个园名。房间数和面积取自当年洗衣设施项目，仅按组团汇总。${link(sources.dorm,'原始清单')}</p>
    ${table(['组团','公寓','建筑面积 / ㎡','宿舍 / 间','模型部件'],groups.map(g=>[esc(g.code),esc(g.name),g.area,g.rooms,g.wings.length]))}</details>`
}
function simulatedLedger(scenario,scope){
 const med=Object.keys(networks)
 const periods=Object.entries(scenario.months).reverse()
 const example=periods.map(([month,row])=>{
   const url=mapUrl({scope,month,show:'ledger',layer:'wifi',preview:true})
   return [`<a href="${esc(url)}">${esc(month)} ↗</a>`,...med.map(k=>{
     const v=Object.values(row.network[k])
     return ['full','partial','uncovered'].map(t=>v.filter(c=>c===t).length).join(' / ')
   }),row.landline_count,row.wired_count,row.broadband_accounts]
 })
 const labels={ap:'AP',onu:'ONU',switch:'交换机',ac:'AC',gateway:'出口网关',bras:'BRAS',firewall:'防火墙',server:'服务器'}
 const equipment=Object.entries(labels).map(([key,label])=>[label,...periods.map(([,row])=>{
    const [plan,installed]=row.equipment[key]
    return [plan,installed,installed-plan].join(' / ')
 })])
 return `<details ${scope==='henau'||tab==='ledger'?'open':''}><summary>网络与设备模拟台账 · ${periods.length} 个月 ${tag('仅供演示','amber')}</summary>
   <p>网络依次列全覆盖、部分覆盖、未覆盖的模型对象数。点月份可回到对应三维台账。下表均为模拟值，不计入正式月报或验收。</p>
   ${table(['模拟月份',...med.map(k=>networks[k]),'固话','有线宽带数','宽带用户 / 户'],example)}
   <p><b>8 类月度设备 · 模拟</b>　规划 / 实装 / 差额（实装减规划）</p>
   ${table(['设备',...periods.map(([m])=>m)],equipment)}</details>`
}
function serviceTag(s){
 if(isHenau(s))return tag('2024 年有联通服务点记录 · 当前未取得验收单','amber')
 if(isHuel(s))return tag('郑东、文北有联通接入合同要求','green')
 return tag('联通服务范围待核','amber')
}
function profile(){
 const s=school,src=s.source
 const overview=`<section>${identity(s)}
 <div class="stats facts">${(s.profile.facts||[]).map(x=>`<div><small>校级资料</small><b>${esc(x)}</b></div>`).join('')}</div>
 ${s.profile.facts?.length?`<p class="source">${link(s.profile.url,s.profile.title||'河南省阳光高考 · 院校简介')}　${esc(s.profile.period||'统计时间未标明')} · 仅供参考，不分摊至校区</p>`:''}
 ${s.rows.length?`<div class="record">${s.rows.map(rowBtn).join('')}</div>`:''}
 <div class="spread block"><h3>地址与办学线索</h3>${serviceTag(s)}</div>
 ${s.places.map(p=>`<div class="item spread"><b>${esc(p.name)}</b><span>${esc(p.address)} ${D.actor?.admin?`<small>${esc(p.id)}</small>`:""}</span></div>`).join('')}
 ${s.base&&!s.places.length?note(s.base):''}${s.hint?note(s.hint,'notice'):''}
 <p class="source block">${link(src.url,src.title)}　${esc(src.date||src.type)} ${s.other?link(s.other,'补充出处'):''}</p>
 <details><summary>查看来源与核查记录</summary><p>${link(D.baseUrl,'教育部 · 全国高等学校名单')}（截至 2026-06-17）</p><p>办学资料核查时间　${esc(src.checked?.slice(0,10))}　${esc(src.type)}</p>${src.digest?`<small>正文指纹　<code>${esc(src.digest)}</code></small>`:''}${s.profile.url?`<p>院校简介采集　${esc(date(s.profile.checked))}　${link(s.profile.url,'校级来源')}</p>`:''}<p>地址记录包括公开的办学、办公、注册或历史地点，不代表校界、当前投用或联通覆盖。</p></details></section>`
 const observations=s.notes.map(n=>`<div class="item">${tag(n.tag)} <small>${esc(n.date)}</small><p>${esc(n.body)}</p><div class="source">${link(n.url,n.title)}　核查于 ${n.checked}</div></div>`).join('')
 const current=s.rows.find(l=>getKey(l)===selected||String(l.row)===selected)
 const place=s.places.find(p=>p.id===current?.place)
 const mapped=s.geo.find(g=>g.id===geoId)||s.geo.find(g=>place&&g.label.includes(place.name))||s.geo[0]
 geoId=mapped?.id||''
 const geo=`<section id="location"><div class="spread"><h3>地图与楼群</h3>${s.models.filter(m=>/henau-longzihu|huel-zhengdong/.test(m.site)).map(m=>`<a class="btn tiny" href="/?site=${m.site}">进入精细三维 · ${esc(m.name)} ↗</a>`).join('')}</div>
 ${hasExample(s)&&parent!==window?note('可从楼栋明细直接定位至精细三维模型。'):mapped?`<div class="events block">${s.geo.map(g=>btn(g.label,'geo',g.id,g===mapped?'active tiny':'tiny')).join('')}</div><div id="map" aria-label="离线校址轮廓"></div>
 <div class="spread"><small>© OpenStreetMap contributors · ODbL 1.0 / Protomaps</small>${tag(mapped.count?mapped.count+' 个候选轮廓':'暂无建筑轮廓','amber')}</div>
 <p class="sub">仅按底图名称匹配学校，具体校区与边界待核。${mapped.count?'楼高按 16 米示意，轮廓不参与覆盖率统计。':''}点击地图后可滚轮缩放。</p>`:note('尚未匹配到可靠的本地地图对象，保留地址线索，未放置猜测坐标。','notice')}
 ${s.pending.map(b=>`<div class="item spread">${esc(displayName(b))} ${D.actor?.admin?btn('核定名称','label',b.id):tag(D.labels[b.id]?'已确认':aliases[b.id]?'示意编号':'名称待核','amber')}</div>`).join('')}</section>`
 return overview+campusArchive(s)+(observations?section('公开资料与项目记录',observations,btn('提交复核','propose',s.code,'tiny')):'')+geo+section('联通业务核查',note('服务归属、覆盖范围及正式验收按月份和网络类型单独核实。公开项目不直接用于本月验收。')+btn('提交核查建议','propose',s.code)+' '+btn('查看月度复盘','tab','month'))
}
async function drawMap(id,ticket){
 const [g,{default:ml},{Protocol},style]=await Promise.all([api('/geo/'+id),import('maplibre-gl'),import('pmtiles'),fetch('/map/style.daylight.json').then(r=>r.json())])
 if(ticket!==seq)return
 if(!protocol){protocol=new Protocol();ml.addProtocol('pmtiles',protocol.tile)}
 style.sources.zz.url='pmtiles://'+location.origin+'/map/zhengzhou.pmtiles'
 style.glyphs=location.origin+style.glyphs;style.sprite=location.origin+style.sprite
 const m=map=new ml.Map({container:'map',style,center:g.point,zoom:15,pitch:38,localIdeographFontFamily:false,renderWorldCopies:false})
 m.addControl(new ml.NavigationControl())
 m.scrollZoom.disable()
 m.on('click',()=>{m.scrollZoom.enable()})
 m.once('load',()=>{
   if(ticket!==seq)return
   if(g.area){
     m.addSource('perimeter',{type:'geojson',data:{type:'Feature',geometry:g.area,properties:{}}})
     m.addLayer({id:'shade',type:'fill',source:'perimeter',paint:{'fill-color':'#057f77','fill-opacity':.09}})
     m.addLayer({id:'outline',type:'line',source:'perimeter',paint:{'line-color':'#087c75','line-width':2.4}})
     const bounds=new ml.LngLatBounds()
     const extend=a=>typeof a[0]==='number'?bounds.extend(a):a.forEach(extend)
     extend(g.area.coordinates);m.fitBounds(bounds,{padding:39,pitch:40,duration:0,maxZoom:17})
   }
   if(g.buildings.length){
     m.addSource('parts',{type:'geojson',data:{type:'FeatureCollection',features:g.buildings.map(b=>({type:'Feature',properties:{id:b.id},geometry:b.geometry}))}})
     m.addLayer({id:'blocks',type:'fill-extrusion',source:'parts',paint:{'fill-extrusion-color':'#389795','fill-extrusion-height':16,'fill-extrusion-opacity':.88}})
     m.on('click','blocks',e=>{new ml.Popup().setLngLat(e.lngLat).setText('底图轮廓 '+e.features[0].properties.id+' · 名称、用途和服务范围待核').addTo(m)})
   }
   new ml.Marker({color:'#b62639',scale:.72}).setLngLat(g.point).setPopup(new ml.Popup().setText(g.label+' · 底图候选')).addTo(m)
 })
}
let protocol

function rowBtn(l){
 return `<button data-do="row" data-id="${getKey(l)}" class="${selected===getKey(l)?'active':''}"><div class="spread"><b>${esc(String(l.values[2]||'未填校区').replace(l.values[1],''))}</b>${l.place?tag('已关联','green'):tag('别名待核','amber')}</div><small>第 ${l.row} 行　·　${l.devices.filter(d=>d.diff!==null&&d.diff!==0).length} 项设备差异</small></button>`
}
function diff(n){return n===null?'—':n===0?'0':`<b class="${n<0?'neg':'pos'}">${n>0?'+':''}${n}</b>`}
function compare(l){
 return table(['设备','规划','实装','差额','实装 / 规划','来源列'],l.devices.map((d,i)=>{
   const rate=d.plan&&d.actual!=null?d.actual/d.plan:null
   return [esc(d.label),esc(d.plan),esc(d.actual),diff(d.diff),rate==null?'—':`<span class="meter"><i class="${rate<1?'low':''}" style="width:${Math.min(100,rate*100)}%"></i></span>${+(rate*100).toFixed(1)}%`,esc(l.columns[25+i]+l.row+' / '+l.columns[33+i]+l.row)]
 }))
}
function renderFields(l){
 const groups=[[0,12,'档案及归属'],[13,21,'人数与设施'],[22,24,'上联资料'],[25,32,'规划设备'],[33,40,'实装设备'],[41,43,'终端和用户'],[44,50,'认证、网络及费用']]
 return groups.map(([from,to,t])=>`<details><summary>${t}　<small>${l.columns[from]} – ${l.columns[to]}</small></summary>${table(['原单元格','源字段','值'],D.headers.slice(from,to+1).map((name,i)=>{
   const k=from+i;return [esc(l.columns[k]+l.row),esc(name),!D.actor?.admin&&(k>=4&&k<=12||k>=22&&k<=24||k>=44)?'仅管理员':esc(l.values[k])]
 }))}</details>`).join('')
}
function ledgerPage(){
 const s=school
 const l=s.rows.find(x=>getKey(x)===selected||String(x.row)===selected)||s.rows[0]
 if(!l&&hasExample(s))return campusArchive(s)+section('资料范围',note('演示记录独立保存，学校档案保留网络及楼栋资料原文链接。')+btn('学校公开资料','school',s.code))
 if(!l)return section('参考台账',empty('该校暂未导入台账。可在本机登录后上传 Excel 文件。')+btn('查看学校档案','school',s.code))
 selected=getKey(l)
 const mapped=s.places.find(x=>x.id===l.place)
 const dif=l.devices.map(x=>x.diff)
 const issues=[...l.issues]
 if(s.rows.some(x=>x!==l&&x.values[13]===l.values[13]&&l.values[13]!=null))issues.push('本校多行在校生人数相同，确认是否为全校统计前不相加。')
 if(s.code.endsWith('11068')&&String(l.values[2]).includes('金河')&&l.values[19]===0)issues.push('T'+l.row+' 图书馆为 0，校方官网提到金河校区图书馆楼。请核对独立馆舍统计范围，保留原值。')
 if(l.devices.some(x=>x.plan>0&&x.actual>10*x.plan))issues.push('实装数量超过规划十倍，请核对设备分类和源列，暂不修正。')
 return `<section>${identity(s)}<div class="record">${s.rows.map(rowBtn).join('')}</div>
 <div class="spread"><b>${esc(l.values[2])}</b>${tag('统计月待确认','amber')}</div>
 <p class="sub">${esc(l.batch)}　·　高校台账 / 第 ${l.row} 行</p>
 ${mapped?note('已关联 '+mapped.name+' · '+mapped.address+'。仅作参考，不纳入月报。'):note('原名尚未认定。'+(s.code.endsWith('12582')?'候选为花园路校区，金水是行政区名。':s.code.endsWith('13885')?'鑫苑路5号对应章程的金水校区。':'请对照校区编码或原始门牌。')+' 暂存于本校，不自动分配。','notice')}
 <div class="row">${!mapped?btn('确认校区别名','alias',selected,'tiny'):btn('核实月份并预览','publish',selected,'tiny')}${btn('提交复核','propose',s.code,'tiny')}${btn('查看公开依据','school',s.code,'tiny')}</div>
 ${stats([['在校生 · 原表 / 人',l.values[13]],['宿舍楼',l.values[14]],['教学楼',l.values[15]],['宽带用户 / 户',l.values[43]]])}
 </section>
 ${section('设备规划与实装',compare(l)+'<small>差额 = 实装 − 规划。规划为 0 或缺项时不计算百分比。差异仅作盘点线索。</small>',tag('低于 '+dif.filter(x=>x<0).length+'　相同 '+dif.filter(x=>x===0).length+'　高于 '+dif.filter(x=>x>0).length))}
 ${issues.length?section('建议复核',issues.map(x=>note(x,'notice')).join('')):''}
 ${section('原表字段与来源',`<p class="sub">导入于 ${date(l.date)}　·　51 列　·　${D.actor?.admin?'原始脱敏值':'本机摘要，受限字段需登录'}</p>`+renderFields(l))}`
}
const taskT=(title,body,buttons)=>`<div class="item"><div class="spread"><h4>${esc(title)}</h4><div class="row">${buttons}</div></div><p>${esc(body)}</p></div>`
const fieldName=i=>(i>=25&&i<33?'规划 · ':i>=33&&i<41?'实装 · ':'')+D.headers[i]
const placeName=id=>{const s=D.schools.find(x=>x.code===id.slice(0,10));return s?s.name+' '+(s.places.find(p=>p.id===id)?.name||'未匹配'):id}
function review(){
 const items={
 checks:['口径待核',D.schools.flatMap(s=>s.notes.filter(n=>/冲突|馆舍口径|学校用地/.test(n.tag)).map(n=>taskT(s.name+' · '+n.tag,n.body,link(n.url,'查原文')+btn('学校档案','school',s.code)+btn('提交复核','propose',s.code))))],
 alias:['校区待匹配',rows.filter(l=>!l.place).map(l=>taskT(l.values[2]||'原行缺校区',l.batch+' · 第 '+l.row+' 行',btn('查看原行','row',getKey(l))+(l.code?btn('确认别名','alias',getKey(l)):'')))],
 diff:['设备差异',rows.flatMap(l=>l.devices.filter(x=>x.diff!==0&&x.diff!=null).map(x=>taskT(l.values[2]+' · '+x.label,'规划 '+x.plan+'　实装 '+x.actual+'　差额 '+(x.diff>0?'+':'')+x.diff,btn('查原表','row',getKey(l))+btn('提报','propose',l.code))))],
 geo:['楼名待核',D.schools.flatMap(s=>s.pending.filter(b=>!D.labels[b.id]).map(b=>taskT(s.name+' · '+displayName(b),aliases[b.id]?'按位置模拟编号，尚无正式命名依据。':b.id,(hasExample(s)?findModel(s,'查看三维',b.id):btn('查地图','school',s.code))+btn('核定名称','label',b.id))))],
 sources:['范围与验收',D.schools.flatMap(s=>s.models.map(m=>{
   const model=m.campus===huel.campus||m.campus===henau.campus
   const intro=isHenau(s)?'两校区有网络升级公告。':'有两校区接入合同。'
   return taskT(s.name+' · '+m.name,model?intro+'已补全三类网络模拟记录，逐栋验收仍需原件。':'按月份和网络类型查看应服务清单与正式验收。资料不全时不计算覆盖率。',(model?findModel(s,'模拟效果'):'')+btn('查看批次','tab','month'))
 }))],
 task:['员工建议',D.tasks.map(t=>taskT(t.status+' · '+t.subject,(t.place?placeName(t.place)+'　':'')+t.actor+' / '+t.note+(t.reply?'　反馈：'+t.reply:''),btn('查看学校','school',t.code)+(t.status==='待补证'&&D.actor?.name===t.actor?btn('补证重提','supplement',t.id):'')+(D.actor?.admin?btn('审核','reply',t.id):'')))],
 conflict:['月表冲突',Object.entries(D.conflicts).map(([k,v])=>taskT(placeName(k.split('/')[0])+' · '+k.split('/')[1],fieldName(+k.split('/')[2])+' · '+v.length+' 个候选值',btn('裁决','resolve',k)))],
 evidence:['公开项目',D.schools.flatMap(s=>s.notes.filter(n=>/成交|服务|合同|交流|启用|采购|项目|校园网升级/.test(n.tag)).map(n=>taskT(s.name+' · '+n.tag,n.body,link(n.url,n.date)+btn('查看档案','school',s.code))))]
 }
 return section('核查队列',`<div class="events block">${Object.entries(items).map(([k,[label,a]])=>btn(label+' '+a.length,'queue',k,k===queue?'active':'')).join('')}</div>`+
 note('设备差异按原始记录逐项对照，未判断盈亏。员工建议与月表冲突需登录查看，任何建议都不会直接改变网络覆盖。')+(items[queue][1].join('')||empty('当前权限下没有此类记录。')))
}
function monthly(){
 const t=Object.entries(D.ledger).filter(([k])=>k.split('/')[1]===month&&(!reportPlace||k.startsWith(reportPlace+'/')))
 const a=D.acceptance.filter(x=>x.month===month&&(!reportPlace||x.place===reportPlace)&&(!reportMedium||x.medium===reportMedium))
 const places=D.schools.flatMap(s=>s.places.filter(canShowPlace).map(p=>[p.id,s.name+' · '+p.name]))
 const switches=D.actor?`<div class="row block"><select aria-label="复盘校区" id="report-place">${opts([['','全部授权地点'],...places])}</select><select aria-label="验收网络" id="report-medium">${opts([['','全部网络'],...Object.entries(networks)])}</select></div>`:''
 const topics=D.schools.filter(s=>!reportPlace||s.code===reportPlace.slice(0,10)).flatMap(s=>s.notes.filter(n=>n.date?.startsWith(month)).map(n=>({s,n})))
 const total=new Set(t.map(([k])=>k.split('/')[0])).size
 const list=a.map(x=>{
   const states=x.scope.map(id=>x.results.find(z=>z.id===id)?.state||'unknown')
   const counts=['full','partial','uncovered','unknown'].map(k=>states.filter(s=>s===k).length)
   return `<div class="item"><b>${esc(placeName(x.place))} · ${esc(networks[x.medium])}</b>
   ${stats([['应服务',states.length],['全覆盖',counts[0]],['部分',counts[1]],['未覆盖',counts[2]],['待核',counts[3]]])}
   <p>全覆盖占比 ${(100*counts[0]/states.length).toFixed(1)}% · ${esc(x.number)} / ${esc(x.date)} / ${esc(x.basis)}</p>
   ${modelFor(x)?btn('三维核对','inspection',D.acceptance.indexOf(x),'tiny'):''}
   <details><summary>逐栋明细</summary>${table(['对象','结论'],x.scope.map((id,i)=>[esc(id),stateLabels[states[i]]]))}</details></div>`
 }).join('')
 const report=`${month} 可见范围内，${total} 个校区有已发布月表，${a.length} 份验收批次。${a.length?'按校区及网络类型逐项核对，避免重复计数。':'缺正式验收，暂不计算覆盖率。'}未定月台账、历史项目与未裁决新值不计入。`
 return section('月度简报 · 按已核数据生成',note(D.actor?report:'当前为本机预览。正式月表、验收与简报明细需登录；未定月参考批次不进入月报。')+switches+`<div class="row">${D.actor?.admin?btn('导入验收批次','formal'):''} ${btn('打印本页','print')} ${btn('查看参考台账','tab','ledger')}</div>`,`<input id="month" type="month" aria-label="统计月份" value="${esc(month)}">`)
 +section('已发布月度字段',t.length?table(['校区','字段','值','原始位置','依据'],t.map(([k,e])=>[esc(placeName(k.split('/')[0])),esc(fieldName(+k.split('/')[2])),esc(e.value),esc(e.column+e.row+' · '+e.hash.slice(0,8)),esc(e.reason)])):empty('没有可见的正式月表，未用历史值填补。'))
 +section('应服务范围与逐栋验收',list||empty('暂无可见验收批次 · 覆盖率待核'))
 +section('当月公开动态 · 按发布日期',topics.map(({s,n})=>taskT(s.name,n.body,link(n.url,n.date))).join('')||empty('当前资料未收录该月公开事件。'))
}
function historyPage(){
 return section('变更记录',!D.actor?.admin?note('请使用本机资料管理员凭证查看审核记录和历史。')+btn('资料登录','login'):note('仅撤销最近一次变更。操作会创建新版本，不会删除旧快照。')+D.history.map(x=>taskT('版本 '+x.rev+' · '+x.actor,x.reason+'　'+date(x.ts),x.rev===D.rev?btn('撤销此版本','restore',x.rev-1):'')).join(''))
}

const reason=`<label>依据或原因<textarea id="reason" maxlength="500" placeholder="填写原始凭据、核准口径和处理理由"></textarea></label>`
const form=(title,body,button,fn)=>{
 box.innerHTML=`<div class="spread"><h2>${esc(title)}</h2>${btn('关闭','close')}</div>${body}<p class="error" id="error" role="alert"></p><button id="submit" class="primary">${esc(button)}</button>`
 if(!box.open)box.showModal()
 box.scrollTop=0
 $('submit').onclick=async e=>{
   const el=e.currentTarget;el.disabled=true
   try{await fn()}catch(err){error(err)}finally{el.disabled=false}
 }
}
async function saved(op,args){
 const response=await action(op,args)
 box.close();await load();toast(response.duplicate?'重复文件，已保留原批次':'已保存 · 版本 '+D.rev)
}
function login(after){
 form('登录本机资料库',note('资料库与三维演示账号隔离。请选择本机私有目录 private / registry 中分配给你的 .key 文件。凭证只在本页内存中使用，刷新即退出。')+'<label>资料凭证<input id="key" type="file" accept=".key"></label>','登录',async()=>{
  const file=$('key').files[0]
  if(!file||file.size>128)throw Error('请选择有效的凭证文件')
  token=(await file.text()).trim()
  if(!/^[a-zA-Z0-9_-]{43}$/.test(token)){token='';throw Error('凭证格式无效')}
  try{await load();box.close();toast('已登录 '+D.actor.name)}catch(e){token='';throw e}
  if(after)await after()
 })
}
function upload(){
 form('导入高校台账',note('支持 51 列台账与旧版重复分公司模板。导入后只保存参考记录，核准统计期和用途后单独发布。')+'<label>Excel 工作簿<input type="file" id="file" accept=".xlsx"></label>','解析并预览',async()=>{
   const file=$('file').files[0]
   if(!file||file.size>5000000)throw Error('请选择 5 MB 以内的文件')
   const content=await new Promise((resolve,reject)=>{const rd=new FileReader();rd.onload=()=>resolve(rd.result.split(',')[1]);rd.onerror=reject;rd.readAsDataURL(file)})
   const args={name:file.name,content},v=await action('preview',args)
   form('预览 · '+v.name,note(v.duplicate?'此文件已存在，不会重复入库。':'原始行仅进入参考库。校区不明时保留原名，禁止默认绑定。')+
   table(['行','学校','校区','状态'],v.lines.map(l=>[l.row,esc(l.values[1]),esc(l.values[2]),esc(l.issues.join('、')||(l.place?'名称匹配':'待匹配'))]))+
   v.lines.map(l=>`<details><summary>第 ${l.row} 行 · 查看原表与差异</summary>${compare({...l,columns:v.columns})}${renderFields({...l,columns:v.columns})}</details>`).join(''),v.duplicate?'返回':'确认存为参考',async()=>{
     if(v.duplicate)return box.close()
     await saved('import',{...args,hash:v.hash});go('ledger',v.lines.find(l=>l.code)?.code||code)
   })
 })
}
function publish(l){
 form('核准统计月份',note('仅针对本行。需要原始统计月、人数口径和该批脱敏数据可以用于统计的明确依据。请勿用文件名代替。','notice')+
 `<label>统计月<input type="month" id="period"></label>${reason}`,'预览字段变化',async()=>{
   const args={hash:l.hash,rows:[l.row],month:$('period').value,reason:$('reason').value}
   const p=await action('monthPreview',args)
   const changes=Object.entries(p.apply),conflicts=Object.entries(p.conflicts)
   form('发布预览 · '+args.month,note('新增 '+changes.length+' 项，同值 '+p.same+' 项，冲突 '+conflicts.length+' 项，阻断 '+p.blocked.length+' 行。冲突项保留原值，另行裁决。')+
   table(['字段','处理','候选值'],[...changes.map(([k,v])=>[esc(fieldName(+k.split('/')[2])),'新增',esc(v.value)]),...conflicts.map(([k,v])=>[esc(fieldName(+k.split('/')[2])),'待裁决',esc(v.map(x=>x.value).join(' / '))])])+
   '<label><input type="checkbox" id="ok"> 已核原始月份、字段范围及正式使用权限</label>','确认发布',async()=>{
     await saved('month',{...args,confirmed:$('ok').checked});month=args.month;go('month')
   })
 })
}
function formal(){
 form('正式验收 · 导入前核验',note('本地采用独立 JSON 交换格式。必须核对联通正式原件、签发依据、应服务范围及网络类型。禁止导入普通月表或网页资料。','notice')+
 '<details><summary>查看交换格式</summary><p>place 为校区编号，scope 为当期应服务的唯一楼栋编号。medium 取 wired、wifi 或 cellular_5g。结果为 full、partial、uncovered 或 unknown，未出现的对象待核。</p><code>'+esc(JSON.stringify({place:'校区编号',month:'YYYY-MM',medium:'wifi',number:'正式验收单号',date:'YYYY-MM-DD',basis:'签发材料定位',scope:['楼栋编号'],results:[{id:'楼栋编号',state:'unknown'}]},null,2))+'</code></details><label>验收文件<input type="file" id="file" accept=".json"></label>'+reason,'校验范围',async()=>{
   const f=$('file').files[0];if(!f||f.size>1000000)throw Error('请选择 1 MB 以内的验收 JSON 文件')
   const args={item:JSON.parse(await f.text()),reason:$('reason').value}
   const {item,previous}=await action('formalPreview',args)
   form('核对验收单',note(placeName(item.place)+' · '+item.month+' · '+item.medium+' · '+item.number+' · '+item.basis)+(previous?note('将替换原批次 '+previous.number+'，旧版本在审计记录保留。','notice'):'')+table(['应服务对象','正式结果'],item.scope.map(id=>[esc(id),esc(item.results.find(x=>x.id===id)?.state||'缺记录 · 待核')]))+'<label><input id="ok" type="checkbox"> 已核对签发的正式原件，确认发布本批次</label>','确认发布',async()=>{await saved('formal',{...args,confirmed:$('ok').checked});month=item.month;go('month')})
 })
}
async function handle(el){
 const {do:op,id}=el.dataset,l=rows.find(x=>getKey(x)===id)
 if(op==='close')return box.close()
 if(op==='tab')return go(id,id==='ledger'&&!school.rows.length&&!hasExample(school)?rows.find(x=>x.code)?.code||code:code,id==='directory'&&tab==='ledger'?selected:'')
 if(op==='ledger')return go('ledger',id,selected)
 if(op==='row'){
   if(!l?.code)throw Error('缺少匹配学校，请核对原始工作簿')
   if(tab==='ledger'&&code===l.code){selected=id;render();return}
   return go('ledger',l.code,id)
 }
 if(op==='school'){
   if(tab==='ledger'&&el.closest('aside')&&D.schools.some(s=>s.code===id&&(s.rows.length||hasExample(s)))){code=id;selected='';render();return}
   if(tab!=='directory'||!el.closest('aside'))return go('directory',id,tab==='ledger'&&code===id?selected:'')
   code=id;geoId='';selected='';render();window.scrollTo(0,0);return
 }
 if(op==='geo'){geoId=id;render();return}
 if(op==='queue'){queue=id;render();return}
 if(op==='print')return window.print()
 if(op==='logout'){token='';reportPlace=reportMedium='';await load();return}
 if(!D.actor||op==='login')return login()
 if(op==='import')return upload()
 if(op==='inspection')return inspect3D(D.acceptance[+id])
 if(op==='supplement')return form('补充现场材料',note(D.tasks.find(t=>t.id===+id)?.reply||'请补充原始依据')+'<label>补充说明<textarea id="note" maxlength="1000"></textarea></label>','重新提交',()=>saved('supplement',{id:+id,note:$('note').value}))
 if(op==='propose'){
   const s=D.schools.find(x=>x.code===id)
   const places=s.places.filter(canShowPlace)
   if(!places.length&&!D.actor.admin&&!D.actor.codes.includes(id))throw Error('该校不在责任范围')
   const whole=D.actor.admin||D.actor.codes.includes(id)
   return form('提交核查建议',`<label>责任范围<select id="task-place">${whole?'<option value="">校级或待确认校区</option>':'<option value="">请选择责任校区</option>'}${opts(places.map(p=>[p.id,p.name+' · '+p.address]))}</select></label><label>对象与范围<input id="subject" value="${esc(s.name)}" maxlength="160"></label><label>问题、时间和证据<textarea maxlength="1000" id="note"></textarea></label>`,'提交',()=>saved('propose',{code:id,place:$('task-place').value,subject:$('subject').value,note:$('note').value}))
 }
 if(!D.actor.admin)throw Error('需要资料管理员权限')
 const ask=(title,body,fn)=>form(title,body+reason,'确认保存',()=>saved(op,{...fn(),reason:$('reason').value}))
 if(op==='alias'){
   const s=D.schools.find(x=>x.code===l.code)
   return ask('核对校区别名',note(l.values[2]+' · 本批次及同源同校同名记录将使用此映射。请用内部地址或校区编码确认。')+`<label>本校标准校区<select id="place"><option value="">请选择</option>${opts(s.places.filter(p=>/校区$|^校本部$/.test(p.name)).map(p=>[p.id,p.name+' · '+p.address]))}</select></label>`,()=>({hash:l.hash,row:l.row,place:$('place').value}))
 }
 if(op==='label')return ask('核定楼名',note(id+' · 请先比对校图及相邻楼栋，记录证据链接或原件位置。')+'<label>核实后名称<input id="label" maxlength="70"></label>',()=>({id,code:D.schools.find(s=>s.pending.some(b=>b.id===id)).code,name:$('label').value}))
 if(op==='resolve')return ask('同月字段裁决',`<select id="choice">${opts(D.conflicts[id].map((e,i)=>[i,e.value+' · '+e.column+e.row+' / '+e.hash.slice(0,8)]))}</select>`,()=>({key:id,choice:+$('choice').value}))
 if(op==='reply')return ask('处理建议','<select id="status"><option>审核中</option><option>待补证</option><option>已关闭</option></select>',()=>({id:+id,status:$('status').value}))
 if(op==='restore')return ask('撤销最近一次操作',note('将恢复至版本 '+id+'。本次操作会另存一个版本。','notice'),()=>({target:+id}))
 if(op==='publish')return publish(l)
 if(op==='formal')return formal()
}
document.addEventListener('click',e=>{const el=e.target.closest('[data-do]');if(el)handle(el).catch(error)})
document.addEventListener('change',e=>{if(e.target.id==='month'&&e.target.value){month=e.target.value;render()}if(e.target.id==='report-place'){reportPlace=e.target.value;render()}if(e.target.id==='report-medium'){reportMedium=e.target.value;render()}})
if(tab==='ledger')group='ref'
async function useProposal(id,text){
 if(!D.actor)return login(()=>useProposal(id,text))
 await handle({dataset:{do:'propose',id}})
 $('note').value=text.slice(0,1000)
 $('note').focus()
}
const assistant=mountAssistant({
 context:()=>{
   const global=['review','month','history'].includes(tab)
   const selected=tab==='month'&&reportPlace?reportPlace.slice(0,10):global?undefined:code
   const label=selected?D?.schools.find(s=>s.code===selected)?.name:routes[tab]
   return {scope:fromCode(selected),code:selected,month,medium:networks[reportMedium]?reportMedium:'wifi',page:tab,account:parent!==window&&['emp_east','emp_beichen','admin_zz'].includes(params.get('demo'))?params.get('demo'):'emp_east',preview:tab!=='month',revision:D?.rev,
      label,place:reportPlace,reportMedium}
 },
 directory:()=>D,
 run:async a=>{
   if(!D)throw Error('档案还在加载。')
   if(a.kind==='archive'||a.kind==='proposal'){
     go(a.tab||'directory',a.code||code)
     if(a.kind==='proposal')await useProposal(code,a.note||'')
     return
   }
   const url=new URL(mapUrl(a),location.origin)
   if(parent!==window)parent.postMessage({type:'campus-3d',site:url.searchParams.get('site'),scene:url.search},location.origin)
   else location.assign(url.href)
 }
})
load().then(()=>{
 if(params.get('draft')==='1'){
   const draft=readDraft(code)
   if(draft)useProposal(code,draft).catch(error)
 }
}).catch(e=>{$('detail').innerHTML=section('加载失败',note(e.message,'notice'))})


// Formal records are only painted in the authorized archive. All object IDs must
// match the same detailed campus, otherwise the report remains tabular.
function modelFor(item){
 const school=D.schools.find(s=>s.code===item.place.slice(0,10))
 const place=school?.places.find(p=>p.id===item.place)
 return school?.models.find(m=>m.name===place?.name&&['site-huel-zhengdong','site-henau-longzihu'].includes(m.site)
   &&item.scope.every(id=>m.objects?.some(b=>b.id===id)))
}
async function inspect3D(item){
 const m=modelFor(item)
 if(!m||!D.actor)throw Error('该批次还未关联精细模型')
 box.classList.add('inspection')
 box.innerHTML=`<div class="spread"><h2>${esc(placeName(item.place))} · ${esc(item.month)} · ${esc(networks[item.medium])}</h2>${btn('关闭','close')}</div><p>${esc(item.number)} · 仅本批次应服务对象着色</p><div id="scene-check"></div><p id="check-label">正在加载精细三维…</p>`
 const container=$('scene-check')
 box.showModal()
 let engine
 box.addEventListener('close',()=>{engine?.dispose();container.remove();box.classList.remove('inspection')},{once:true})
 const {Campus3DEngine}=await import('@ucan/engine')
 if(!box.open||!container.isConnected)return
 engine=new Campus3DEngine(container,{initialMode:'city',autoEnterOnPin:false})
 const coverage=id=>item.scope.includes(id)?item.results.find(r=>r.id===id)?.state||'unknown':'out_of_scope'
 engine.on('buildingSelect',({buildingId:id})=>{
   const b=m.objects.find(b=>b.id===id)
   if(b)$('check-label').textContent=(D.labels[id]||b.name)+' · '+stateLabels[coverage(id)]+' · '+id
 })
 engine.on('siteVisible',()=>{$('check-label').textContent='点击楼栋查看本批次结论。缺记录显示待核。'})
 await engine.ready
 if(!box.open||!container.isConnected)return
 await engine.enterSite(m.site,m.campus,item.month)
 if(!box.open||!container.isConnected)return
 engine.setSemanticLayer(item.medium)
 engine.applyBuildingStates(Object.fromEntries(m.objects.map(b=>[b.id,{label:D.labels[b.id]||b.name,coverage:coverage(b.id)}])))
}

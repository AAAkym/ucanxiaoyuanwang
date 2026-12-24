import { totals, withPreview, referenceLinks, referenceText } from '../huel'
import type { Building, Ledger } from '../desktop-shell/src/api'

export const sites={
  henau:{name:'河农龙子湖',id:'site-henau-longzihu',code:'4141010466'},
  huel:{name:'河财郑东',id:'site-huel-zhengdong',code:'4141010484'},
}
export const media={wifi:'Wi-Fi',wired:'有线',cellular_5g:'5G',original:'原貌'}
export const labels={full:'全覆盖',partial:'部分覆盖',uncovered:'未覆盖',unknown:'待核',out_of_scope:'范围外'}
const cats={all:'全部对象',dorm:'宿舍',academic:'教学楼',canteen:'食堂',library:'图书馆'}
export const periods=['2026-10','2026-11','2026-12']
export type Scope=keyof typeof sites
export type Medium=keyof typeof media
type Filter=keyof typeof labels|'gap'|'all'
export type Intent='coverage'|'compare'|'inventory'|'check'|'building'|'profile'|'report'|'present'|'improve'|'correction'|'help'|'city'|'other'
export type Plan={intent:Intent;scope:Scope|'directory'|'both'|'city'|'current';month:string;medium:Medium|'current';category:keyof typeof cats;filter:Filter;target:string;advice:string}
export type Context={scope:Scope|'city'|'directory';month:string;medium:Medium;preview:boolean;account:string;page:string;code?:string;buildingId?:string|null;buildingName?:string;revision?:number;label?:string;place?:string;reportMedium?:string}
export type Action={
  label:string; kind:'map'|'archive'|'proposal'|'city';scope?:Scope;layer?:Medium;month?:string;building?:string;preview?:boolean;
  ids?:string[];filter?:Filter;show?:'list'|'ledger'|'detail';tab?:string;code?:string;note?:string;sub?:string
}
type FactSchool={code:string;name:string;places:{name:string;address:string}[];profile:{facts?:string[]};notes:{tag:string;body:string;date:string;url?:string}[];models:{site:string}[]}
type ReferenceLine={code?:string;place?:string;devices:{label:string;plan:number|null;actual:number|null;diff:number|null}[]}
export type Directory={schools:FactSchool[];rev:number;geo:unknown[];batches:{lines:ReferenceLine[]}[];conflicts:Record<string,unknown>;tasks:unknown[]
  actor?:{admin?:boolean};ledger?:Record<string,unknown>;history?:{rev:number;reason:string}[]
  acceptance?:{month:string;medium:string;place:string;scope:string[];results:{id:string;state:string}[]}[]
}
export type Result={title:string;refs?:{label:string;url:string}[];context:string;lines:string[];stats?:[string,number|string,string?][];note?:string;actions:Action[];targets?:Action[];draft?:string;tip?:string;source?:string;follow?:string[];tour?:Action[];scope?:Scope;month?:string;medium?:Medium}
const norm=(text:string)=>text.normalize('NFKC').toLowerCase().replace(/[\s·（）()]/g,'')
const delta=(value:number)=>value>0?'+'+value:String(value)
const names={huel:/河财|河南财经政法|财大郑东|huel/i,henau:/河农|河南农业大学|农大龙子湖|henau/i}
export const fromSite=(id?:string|null)=>id===sites.huel.id?'huel':id===sites.henau.id?'henau':'city'
export const fromCode=(code?:string)=>code===sites.huel.code?'huel':code===sites.henau.code?'henau':'directory'
function queryType(q:string):Intent {
  if(/核查建议|复核建议|修改申请|修改草稿|改成|改为|改一下|改掉|变更为|提交|新增|修正|更正|更改|删除|写入|替我改|修改.{0,14}(数据|台账|记录|覆盖|楼名|状态|用户|数量|楼层)/i.test(q))return 'correction'
  if(/月报|简报|汇报稿|复盘稿/.test(q))return 'report'
  if(/演示路线|带我演示|怎么演示|如何演示|讲稿|展示路线|路演|讲解|怎么讲|带我看|汇报顺序|^演示|演示这个/.test(q))return 'present'
  if(/优化|改进|建议|改造|修改方向|怎么改|怎样改|改善|更好|如何展示|怎么展示|怎么展现|如何展现|卡死|卡顿|加载慢/.test(q))return 'improve'
  if(/对比|比较|相比|比上个?月|上个?月比|变化|环比|提升|增减/.test(q))return 'compare'
  if(/公开资料|招标|中标|采购|服务点|营业厅|网络维护|网口|信息点|组团|校园网升级|全校.*(?:AP|设备)|(?:AP|设备).*来源/i.test(q))return 'profile'
  if(/设备|差额|实装|规划|AP|ONU|AC|BRAS|交换机|防火墙|网关|服务器|固话|用户数|账户数|宽带用户|有线宽带数|校区台账|月度台账/i.test(q))return 'inventory'
  if(/楼高|几层|楼层|面积|哪里|定位|放大|飞到|找到|详情|这栋|这个楼|这幢/.test(q))return 'building'
  if(/合同|依据|来源|简介|地址|学生人数|在校|档案|带宽|校园网(?:信息|资料|情况|介绍|[？?]?$)/.test(q))return 'profile'
  if(/先去|优先|待核查|变更记录|查漏|核查|待办|待匹配|待审核|哪里缺|差异|缺什么|台账/.test(q))return 'check'
  if(/全市|几所|多少所/.test(q))return 'city'
  if(/有线|无线|覆盖|待核|宿舍|上个月|5g|wi[- ]?fi|信号|图层|原貌|名单|几个|多少/.test(q.toLowerCase()))return 'coverage'
  if(/怎么用|功能|帮助|你好|能做什么|如何操作|怎么操作/.test(q))return 'help'
  return 'other'
}
const explicitMedium=(q:string):Medium|undefined=>/5g|蜂窝|手机信号/i.test(q)?'cellular_5g':/wi[\s-]?fi|无线/i.test(q)?'wifi':/有线/.test(q)?'wired':/原貌|原景/.test(q)?'original':undefined
const explicitCategory=(q:string):Plan['category']|undefined=>/宿舍|公寓/.test(q)?'dorm':/教学楼/.test(q)?'academic':/食堂|餐厅/.test(q)?'canteen':/图书馆/.test(q)?'library':undefined
const explicitFilter=(q:string):Filter|undefined=>/缺口|薄弱|未完全|覆盖不足|未全覆盖|没全覆盖|弱覆盖/.test(q)?'gap':/待核|未知|待确认/.test(q)?'unknown':/没覆盖|未覆盖|没有覆盖|没网/.test(q)?'uncovered':/部分覆盖|部分有/.test(q)?'partial':/全覆盖|全部覆盖/.test(q)?'full':undefined
export function interpret(question:string,ctx:Context,ai?:Plan,previous?:Plan):Plan {
  const q=question.normalize('NFKC')
  const a=names.henau.test(q),b=names.huel.test(q)
  const scope=a&&b?'both':a?'henau':b?'huel':/全市|全郑州/.test(q)?'city':ai?.scope??'current'
  const kind=queryType(q)
  const intent=kind==='correction'||kind==='report'||kind==='present'||kind==='improve'||kind==='compare'?kind:ai?.intent&&ai.intent!=='other'?ai.intent:kind
  const follow=/^(和上|生成本月|起草本月|起草覆盖|有哪些需要改进|按刚才|同上|按上次|与上|那|再|换成|也看|同样|刚才|它|上个|上月|这栋|还有|改看)|呢[？?]?$/.test(q)
  const same=follow && previous && (scope==='current'||scope===previous.scope||(!a&&!b&&scope===ctx.scope))
  const dateText=q.replace(/\s+/g,'')
  const month=dateText.match(/(?:20\d\d[-年/])?(?:1[0-2]|0?[1-9])月/)?.[0]||dateText.match(/20\d\d-\d\d/)?.[0]
  const period=month?month.includes('-')&&!month.endsWith('月')?month:(month.match(/^20\d\d/)?.[0]||'2026')+'-'+(month.match(/(\d{1,2})月/)?.[1]||'').padStart(2,'0'):/上个?月/.test(q)&&intent!=='compare'?'previous':intent==='compare'&&ai?.month==='previous'?'current':ai?.month
  return {
    intent:follow&&previous&&['other','coverage'].includes(intent)&&!explicitFilter(q)&&!explicitMedium(q)?previous.intent:intent,
    scope:same?previous.scope:scope==='current'?ctx.scope:scope,
    medium:explicitMedium(q)??(ai?.medium&&ai.medium!=='current'?ai.medium:same?previous.medium:ctx.medium),
    category:explicitCategory(q)??(ai?.category&&ai.category!=='all'?ai.category:same?previous.category:'all'),
    filter:explicitFilter(q)??(ai?.filter&&ai.filter!=='all'?ai.filter:same?previous.filter:'all'),
    month:!period||period==='current'?(same?previous.month:ctx.month):period,
    target:ai?.target||'',advice:ai?.advice||''
  }
}
const hit=(row:Building,filter:Filter)=>filter==='all'||(filter==='gap'?['partial','uncovered'].includes(row.coverage):row.coverage===filter)
const archive=(code?:string,tab='directory',label='查公开依据'):Action=>({kind:'archive',label,code,tab})
const view=(scope:Scope,label:string,layer:Medium,month:string,preview:boolean):Action=>({kind:'map',label,scope,layer,month,preview})
const tools={review:archive(undefined,'review','打开核查中心'),ledger:archive(undefined,'ledger','参考台账'),month:archive(undefined,'month','月度复盘')}
function campusLabel(c:Context){return c.scope==='city'?'郑州全市':c.scope==='directory'?'高校档案':sites[c.scope].name}
async function read<T>(path:string,c:Context,signal:AbortSignal){
  const res=await fetch('/api/'+path,{headers:{'X-Demo-User':c.account},signal})
  if(!res.ok)throw Error('未能读取本机页面数据，请检查服务或当前账号。')
  return await res.json() as T
}
async function snapshot(scope:Scope,month:string,layer:Medium,preview:boolean,c:Context,signal:AbortSignal){
  const medium=layer==='original'?'wifi':layer
  const base='v1/campuses/'+sites[scope].id.replace('site-','campus-')
  const query='?month='+month+'&medium='+medium
  const [ledger,list]=await Promise.all([read<Ledger>(base+query,c,signal),read<{items:Building[]}>(base+'/buildings'+query,c,signal)])
  const {campus,rows}=withPreview(ledger,list.items,month,medium,preview)
  return {campus,rows,simulated:rows.some(r=>r.simulatedCoverage),complete:rows.some(b=>b.sourceComplete)}
}
function profile(s:FactSchool,q:string,scope?:Scope):Result {
  let prefer=/./
  if(/网络|带宽|联通|合同|采购|接入/.test(q))prefer=/联通|接入|合同|出口/
  if(/宿舍|公寓|组团/.test(q))prefer=/宿舍|公寓/
  if(/图书馆|网口|Wi-?Fi/i.test(q))prefer=/图书馆 Wi-Fi|^图书馆$/
  if(/服务点|营业厅|网络维护/.test(q))prefer=/联通服务点|网络维护/
  if(/全校.*(?:AP|设备)|(?:AP|设备).*来源|出口带宽/i.test(q))prefer=/全校 AP|全校设备/
  if(/项目|升级|中标|信息点|校园网(?:信息|资料|情况|介绍|[？?]?$)/.test(q)&&scope==='henau')prefer=/校园网升级/
  const notes=[...s.notes].sort((a,b)=>Number(prefer.test(b.tag))-Number(prefer.test(a.tag)))
  const lines=notes.slice(0,2).map(n=>n.tag+' · '+n.date+'\n'+n.body)
  if(!lines.length||/学生|人数|面积|简介/.test(q))lines.unshift((s.profile.facts||[]).join('，')||'当前没有可核实的校级数量。')
  if(/地址|在哪|位置/.test(q)&&!/服务点|营业厅/.test(q)||!notes.length)lines.unshift(s.places.slice(0,3).map(p=>p.name+' · '+p.address).join('\n'))
  const refs=notes.slice(0,2).flatMap(n=>n.url&&/^https?:\/\//i.test(n.url)?[{label:n.tag+'原文',url:n.url}]:[])
  return {title:s.name,scope,refs,context:'公开档案 · 校级信息',lines,note:'项目要求与校级数据不能直接用于逐栋验收。',source:'高校档案 · '+notes.length+' 条专题资料',actions:[archive(s.code),...(scope?[view(scope,'打开三维','original',periods[2],true)]:[])]}
}
function guide(scope:Scope,month:string,ctx:Context):Result {
  return {title:'两分钟看懂校园网',context:'演示路线 · 可逐步切换',lines:['先用原貌说明校区布局，再用覆盖图找出薄弱楼栋，最后回到设备台账和公开依据。','河农和河财的模拟覆盖及设备数均可关闭。查看公开资料时，请留意校区、时间和统计范围。'],
    actions:[tools.review],tour:[
      {...view(scope,'看校区原貌','original',month,ctx.preview),sub:'先指给观众看校园布局。三维对象是定位依据，正式覆盖率还要核对应服务清单。'},
      {...view(scope,'看 Wi-Fi 缺口','wifi',month,true),filter:'gap',show:'list',sub:'当前是模拟覆盖。点名单里的任一楼名，可从全景下钻到具体楼栋。'},
      {...view(scope,'对照设备台账','wifi',month,true),show:'ledger',sub:'对照模拟 AP 规划和实装，说明差额需要查工单。不把合同带宽当作实测网速。'},
      {...archive(sites[scope].code,'directory','核对公开依据'),sub:scope==='henau'?'查看河农升级项目公告，区分两校区总数和龙子湖模拟月表。':'最后展示可追溯的公开合同。'}
    ],follow:['生成本月简报','怎么优化这个大屏？']}
}
function matchBuilding(rows:Building[],question:string,plan:Plan,selected?:string|null) {
  const text=norm(question),target=norm(plan.target)
  const aliases=(r:Building)=>[r.name,r.reference?.label,r.reference?.alias,r.name.split('（')[0],r.name.replace(/ · 模拟$/,'')].filter(Boolean).map(n=>norm(n!))
  const found=rows.map(b=>({b,h:Math.max(0,...aliases(b).filter(a=>a.length>1&&(text.includes(a)||a===target)).map(a=>a.length))})).sort((x,y)=>y.h-x.h)
  if(found[0]?.h>0)return found.filter(v=>v.h===found[0].h).map(v=>v.b)
  if(/这栋|该楼|这幢|这里|当前楼|选中的/.test(text)&&selected)return rows.filter(r=>r.buildingId===selected)
  const part=target.replace(/(河财|河农|龙子湖|郑东|校区|河南农业大学|河南财经政法大学)/g,'')
  if(part.length>=2)return rows.filter(r=>aliases(r).some(n=>n.includes(part)))
  return []
}
function growth(rows:Building[],previous:Building[],category:string) {
  const base=new Map(previous.map(b=>[b.buildingId,b]))
  const same=rows.filter(b=>base.has(b.buildingId)&&b.coverage!=='out_of_scope'&&base.get(b.buildingId)?.coverage!=='out_of_scope')
  const before=totals(same.map(r=>base.get(r.buildingId)!)),now=totals(same)
  const changes=same.filter(r=>r.coverage!==base.get(r.buildingId)!.coverage)
  return {before,now,changes,text:`同口径对比 ${same.length} 个${category==='全部对象'?'对象':category}，全覆盖由 ${before.full} 变为 ${now.full}（${delta(now.full-before.full)}），共有 ${changes.length} 个对象的状态发生变化。`}
}


export async function inspect(question:string,plan:Plan,c:Context,signal:AbortSignal,dir?:Directory):Promise<Result>{
  const q=question.normalize('NFKC')
  const month=plan.month==='previous'?periods[periods.indexOf(c.month)-1]:plan.month
  const kind=plan.intent
  const raw=plan.medium==='current'?c.medium:plan.medium
  const layer=raw==='original'?'wifi':raw
  const preview=/只看真|真实|正式|原始数据|不含模拟|关闭模拟|不要模拟|待核(?!查)/.test(q)?false:/模拟|演练/.test(q)?true:c.preview
  const directory=()=>dir?Promise.resolve(dir):read<Directory>('registry/index',c,signal)
  const model=plan.scope==='henau'||plan.scope==='huel'?plan.scope:undefined
  const code=model?sites[model].code:plan.scope==='directory'?c.code:undefined
  const base={context:campusLabel(c),lines:[] as string[],actions:[] as Action[]}
  const namedSchool=names.henau.test(q)||names.huel.test(q)
  if(dir&&!namedSchool&&['review','history','month'].includes(c.page)&&!['improve','correction','present','help','profile','city'].includes(kind)){
    const context='授权可见范围 · 资料版本 '+dir.rev
    if(c.page==='month'){
      const place=c.place
      const network=explicitMedium(q)||c.reportMedium
      const lines=Object.keys(dir.ledger||{}).filter(k=>k.split('/')[1]===month&&(!place||k.startsWith(place+'/')))
      const count=new Set(lines.map(k=>k.split('/')[0])).size
      const batches=(dir.acceptance||[]).filter(x=>x.month===month&&(!place||x.place===place)&&(!network||network===x.medium))
      const prefix=month+' · '+(c.label||'当前可见范围')+' · 资料版本 '+dir.rev
      if(!dir.actor)return {...base,title:'正式月报需要资料登录',context:prefix,lines:['请在档案页登录后查看授权月表和验收批次。未定月参考批次及模拟数据均未计入。'],actions:[tools.month]}
      const summary=[prefix,`有正式月表的校区 ${count} 个，可见验收批次 ${batches.length} 份。`,
        ...batches.map(b=>{
          const states=b.scope.map(id=>b.results.find(t=>t.id===id)?.state||'unknown')
          const location=dir.schools.flatMap(s=>s.places).find(p=>('id' in p)&&p.id===b.place)?.name||'校区'
          return location+' · '+(media[b.medium as Medium]||b.medium)+' · 应服务 '+states.length+'，'+Object.entries(labels).slice(0,4).map(([k,label])=>label+' '+states.filter(s=>s===k).length).join('，')
        }),batches.length?'请分别核对校区和网络范围，避免跨批次累加。':'缺正式验收批次，暂不计算覆盖率。','未定月参考批次、模拟数值不计入正式月报。']
      return {...base,title:'正式月度复盘',context:prefix,stats:[['月表校区',count],['已发布字段',lines.length],['验收批次',batches.length]],lines:kind==='report'?[]:summary.slice(1),draft:kind==='report'?summary.join('\n\n'):undefined,actions:[tools.month,tools.review]}
    }
    if(c.page==='history'){
      const rows=dir.actor?.admin?dir.history||[]:[]
      return {...base,title:'变更记录',context,lines:rows.length?rows.slice(0,4).map(h=>'版本 '+h.rev+' · '+h.reason):[dir.actor?.admin?'没有可见记录。':'变更记录需要资料管理员登录。'],actions:[archive(undefined,'history','打开记录')]}
    }
    if(!/台账|差额|设备/.test(q)){
      const unlinked=dir.batches.flatMap(b=>b.lines).filter(l=>!l.place).length
      return {...base,title:'待核查事项',context,stats:[['校区别名',unlinked],['建议记录',dir.actor?dir.tasks.length:'需登录'],['月表冲突',dir.actor?Object.keys(dir.conflicts).length:'需登录']],
        lines:['先核对原表校区与标准地址，再确认统计月。仅依据区名不能合并。'],actions:[tools.ledger,tools.review]}
    }
  }
  if((!month||!periods.includes(month))&&!['profile','help','improve','city'].includes(kind)&&c.page!=='ledger')return {...base,title:'所选月份暂无三维快照',lines:['当前三维场景支持 2026 年 10 月至 12 月。可以到月度复盘查看授权批次。'],actions:[tools.month]}
  if(/龙子湖/.test(q)&&!namedSchool&&plan.scope!=='henau')return {...base,title:'需要指定学校',lines:['多所高校位于龙子湖区域。请选择要继续查看的校区。'],follow:['河农龙子湖覆盖情况','河财郑东覆盖情况']}
  if(kind==='present')return guide(model||'huel',month,c)
  if(kind==='improve'){
    const ui=/展示|展现|修改方向|交互|大屏|页面|系统|卡顿|卡死|设计|汇报|可视化|应用|建模|助手|提问|3d/i.test(q)
    const subject=c.page==='map'?'大屏':c.page==='mobile'?'手机看台':'档案与台账'
    if(model&&!ui){
      const snapshotNow=await snapshot(model,month,layer,preview,c,signal)
      const issues=snapshotNow.rows.filter(r=>hit(r,snapshotNow.simulated?'gap':'unknown')&&(plan.category==='all'||r.category===plan.category))
      const focus=issues.find(r=>r.buildingId===c.buildingId)
      const list={...view(model,'查看问题名单',layer,month,preview),ids:issues.map(b=>b.buildingId),show:'list' as const}
      const desc=snapshotNow.simulated?'模拟场景 · 未覆盖及部分覆盖':'原始状态 · 待核'
      return {...base,context:sites[model].name+' · '+month+' · '+media[layer],title:'现场核查建议',source:'三维清单 · '+desc,
        lines:[desc+'共 '+issues.length+' 项。',focus?focus.name+' 可以先核对楼名和楼层，再查验收范围与现场工单。':snapshotNow.simulated?'选取一栋未覆盖宿舍进行演练，再对照 AP 规划、实装与工单，核实差额原因。':'先补应服务清单及正式验收批次。仅凭待核状态无法判定哪里需要增加设备。'],
        tip:plan.advice,actions:[...(issues.length?[list]:[]),archive(sites[model].code),tools.review]}
    }
    return {...base,title:ui?subject+'优化建议':'现场核查建议',lines:ui&&c.page!=='map'&&c.page!=='mobile'?
      ['演示时挑一条可核实的记录，按原始行、校区别名、统计月、复核依据依次展示。','可把最需要复核的字段突出显示，便于从差异跳回原表。']:ui?
      ['展示时先选「流畅」，用一栋楼讲清楚问题，再回到全景。','建议把管理层关注的覆盖缺口、设备差额和来源放在同一条演示路径里。']:
      ['先核对服务范围，再按网络类型筛选问题楼栋。对照规划与实装后，记录证据和复查时间。'],
      tip:plan.advice,actions:[tools.review,tools.ledger],follow:['带我演示这个大屏','优先核对哪些楼？','起草一份本月简报']}
  }
  if(kind==='correction'){
    const schools=(await directory()).schools
    const school=schools.find(s=>q.includes(s.name))||schools.find(s=>s.code===code)
    const range=school?.name||campusLabel(c)
    const selected=c.buildingName&&c.scope===model?c.buildingName:''
    const subject=/^起草覆盖核查建议[。？?]?$/.test(q)?'请核对'+(selected||'本校区')+'是否纳入当月应服务范围，并核实'+media[layer]+'逐栋验收状态。':question
    const draft=[range+' · '+month+' · '+media[layer]+(selected?' · '+selected:''),subject,
      '建议核查应服务清单、验收单与现场工单，补充记录日期和原始凭据。','现场证据及材料编号（请补充）','建议处理结果（请补充）'].join('\n\n')
    return {...base,title:'核查建议草稿',context:range,lines:['未改动业务记录。补充依据后，可在档案中由有权限的人员提交复核。'],draft,
      actions:school?[{kind:'proposal',label:'带入核查表单',code:school.code,note:draft},archive(school.code)]:[tools.review]}
  }
  if(kind==='help'||kind==='other'&&(!model||!plan.target&&!/楼|馆|苑|书院/.test(q))){
    return {...base,title:kind==='help'?'可以这样问':'请指定要看的校园网问题',lines:['问“河财 Wi-Fi 未覆盖的宿舍”，点结果就能在地图上筛选，再点楼名查看楼层。','问“起草覆盖核查建议”，可以编辑后带到复核表单。保存需用本机资料账号确认。'],tip:kind==='help'?plan.advice:'',follow:['定位河财图书馆','河农哪些楼需要核查？','怎么优化这个大屏？']}
  }
  if((c.page==='ledger'||c.page==='review'||/参考台账|待匹配|核查中心|导入的台账|台账差异/.test(q))&&dir&&['check','inventory','coverage','other'].includes(kind)&&!names.henau.test(q)&&!names.huel.test(q)){
    const all=dir.batches.flatMap(b=>b.lines)
    const rows=all.filter(l=>c.page==='review'||!code||/全部|全市/.test(q)||l.code===code)
    const diffs=rows.flatMap(l=>l.devices).filter(x=>x.diff!=null&&x.diff!==0)
    return {...base,title:'参考台账核查',context:(dir.schools.find(s=>s.code===code)?.name||'当前可见范围')+' · 版本 '+dir.rev,
      stats:[['记录',rows.length],['待匹配',rows.filter(l=>!l.place).length],['设备差异',diffs.length]],
      lines:[rows.length?'先确认校区别名和统计月份，再按原表复核差额。':'此范围没有可见的参考记录。',...diffs.slice(0,4).map(x=>`${x.label} · 规划 ${x.plan}，实装 ${x.actual}，差额 ${delta(x.diff!)}`)],
      note:'参考记录未计入正式月份。差额不能直接认定为漏装。',source:'本机授权视图 · 台账原行',actions:[tools.review,archive(code,'ledger','查看原行')]}
  }
  if(kind==='profile'||plan.scope==='directory'||(!model&&/大学|学院/.test(q))){
    const d=await directory()
    const named=d.schools.filter(s=>q.includes(s.name)||plan.target.length>=3&&s.name.includes(plan.target))
    const school=named.length===1?named[0]:!namedSchool&&/(?:大学|学院)/.test(q)?undefined:d.schools.find(s=>s.code===code)
    if(school&&named.length<2)return profile(school,q,fromCode(school.code)==='directory'?undefined:fromCode(school.code) as Scope)
    if(named.length)return {...base,title:'请选择学校',lines:['有多个学校匹配。'],actions:named.slice(0,5).map(s=>archive(s.code,'directory',s.name))}
    if(kind==='profile'||/大学|学院/.test(q))return {...base,title:'未找到唯一的学校',lines:['请补充校名，例如“河南农业大学的接入采购依据”。'],actions:[archive(undefined,'directory','学校目录')]}
  }
  if(plan.scope==='both'||/两校|跨校/.test(q)){
    const both=await Promise.all((['henau','huel'] as Scope[]).map(s=>snapshot(s,month,layer,preview,c,signal)))
    return {...base,title:'两校区口径对照',context:month+' · '+media[layer],
      lines:both.map(({rows,simulated},i)=>{
        const n=totals(rows)
        return (i?'河财郑东':'河农龙子湖')+' · '+n.total+' 个三维对象，'+(simulated?`模拟全覆盖 ${n.full}，部分 ${n.partial}，未覆盖 ${n.uncovered}`:`待核 ${n.unknown}，暂无完整验收批次`)
      }),note:'两校缺少可比的正式验收分母，不按模拟数值排名。',actions:[view('henau','看河农',layer,month,preview),view('huel','看河财',layer,month,preview)]}
  }
  if(!model||kind==='city'){
    const d=await directory()
    const models=d.schools.flatMap(s=>s.models).filter(m=>fromSite(m.site)!=='city')
    return {...base,title:'郑州高校总览',context:'学校档案 · 同校去重',stats:[['学校条目',d.schools.length],['地址记录',d.schools.reduce((a,b)=>a+b.places.length,0)],['精细三维',models.length]],
      lines:['可进入河农龙子湖或河财郑东。请点名校区，再查楼栋、设备或月报。'],note:'学校和地图条目不能作为联通覆盖率分母。',actions:[{kind:'city',label:'全市地图'},view('henau','河农龙子湖','original',month,preview),view('huel','河财郑东','original',month,preview),tools.review],follow:['两校覆盖情况对比','带我演示看台']}
  }
  const current=await snapshot(model,month,layer,preview,c,signal)
  const {rows,campus,simulated}=current
  const source='三维对象清单 · '+(simulated?'模拟场景':'原始状态')+(campus.version?' · 台账版本 '+campus.version:'')
  const category=cats[plan.category]
  const scoped=(r:Building)=>plan.category==='all'||r.category===plan.category
  const selection=rows.filter(scoped),n=totals(selection)
  const name=sites[model].name
  const context=`${name} · ${month} · ${media[layer]} · ${category}`
  const note=simulated?'模拟数据 · 不计入正式验收或月报。':!current.complete?'缺少应服务清单及正式验收。待核表示证据不足，不能计作未覆盖。':'以当月验收为准。'
  const map=(label:string,display:Medium=layer)=>view(model,label,display,month,preview)
  const list=(items:Building[],label='地图筛选'):Action=>({...map(label),ids:items.map(r=>r.buildingId),show:'list'})
  const ledger:Action={...map('校区台账'),show:'ledger'}
  const overview:Action={...map('查看图层')}
  const proof=archive(code)
  const targets=(items:Building[]):Action[]=>items.map(b=>({...map(b.name),building:b.buildingId,show:'detail',sub:labels[b.coverage]+(b.simulatedCoverage?' · 模拟':'')}))
  const namesOf=(items:Building[])=>items.slice(0,4).map(r=>r.name).join('、')
  const comparison=periods[periods.indexOf(month)-1]
  const details=matchBuilding(rows,q,plan,model===c.scope?c.buildingId:undefined)
  const common={scope:model,medium:layer,month,context,source,note}
  if(kind==='building'||(details.length===1&&['coverage','other'].includes(kind)&&plan.filter==='all'&&!/几栋|多少栋|所有/.test(q))){
    const found=details.length?details:plan.category!=='all'?selection:[]
    if(found.length!==1)return {...common,title:found.length?'选择要定位的楼栋':'暂未匹配到这栋楼',lines:[found.length?'点选下方楼名可直接定位。':'请使用楼栋名单内的名称，或先在地图点选楼栋。'],targets:targets(found),actions:[list(rows,'全部楼栋')]}
    const b=found[0],extra=referenceText(b)
    return {...common,title:b.name,refs:referenceLinks(b),lines:[extra||'可打开模型查看建筑外形和分层示意。'],
      stats:[['层数',b.levels?b.levels+(b.simulatedLevels?'（模拟）':b.reference?.levels?'（公开）':'（模型）'):'待核'],[media[layer],labels[b.coverage]]],
      actions:[{...targets(found)[0],label:'定位到这栋楼',layer:raw},proof],follow:['起草覆盖核查建议','生成本月简报']}
  }
  if(kind==='inventory'){
    const rows=campus.equipment.filter(e=>e.installed!=null&&e.planned!=null)
    const focus=rows.filter(e=>norm(q).includes(norm(e.label))||norm(q).includes(norm(e.key))||(e.key==='gateway'&&q.includes('网关')))
    const items=focus.length?focus:rows
    return {...common,context:name+' · '+month,title:campus.simulatedLedger?'校区设备与用户 · 模拟':'校区设备与用户',lines:items.length?items.map(e=>`${e.label}　规划 ${e.planned} · 实装 ${e.installed} · 差额 ${delta(e.diff!)}`):['没有本月实装和规划记录，无法判断设备差额。'],
      stats:rows.length?[['固话',campus.landline_count??'—'],['有线宽带',campus.wired_count??'—'],['宽带用户',campus.broadband_accounts??'—']]:[],
      source:(campus.simulatedLedger?'模拟台账':'校区台账')+' · 差额为实装减规划',note:campus.simulatedLedger?'模拟设备与用户，仅作演示。差额原因需查原始工单。':'缺报不按零值计算。',actions:[ledger,proof]}
  }
  const noBatch=!simulated&&!current.complete
  const stats:Result['stats']=[['全覆盖',noBatch?'—':n.full,'full'],['部分',noBatch?'—':n.partial,'partial'],['未覆盖',noBatch?'—':n.uncovered,'uncovered'],['待核',n.unknown,'unknown']]
  if(kind==='compare'||kind==='report'){
    const prev=comparison?await snapshot(model,comparison,layer,preview,c,signal):null
    const valid=prev&&((simulated&&prev.simulated)||(current.complete&&prev.complete))
    const g=valid?growth(selection,prev.rows.filter(scoped),category):null
    const change=g?g.text:!prev?'没有更早的可比快照。':'缺少同口径验收批次，暂不计算环比。'
    const ap=campus.equipment.find(e=>e.key==='ap'),beforeAp=prev?.campus.equipment.find(e=>e.key==='ap')
    const api=ap?.installed!=null&&beforeAp?.installed!=null?`校区 AP 实装由 ${beforeAp.installed} 变为 ${ap.installed}，环比 ${delta(ap.installed-beforeAp.installed)}。`:''
    if(kind==='compare')return {...common,context:name+' · '+media[layer]+' · '+(comparison?comparison+' → ':'')+month,title:'月度变化',stats,lines:[change,api].filter(Boolean),targets:targets(g?.changes||[]),actions:[g?.changes.length?list(g.changes,'看变化楼栋'):overview,ledger]}
    const stamp='查询时间 '+new Date().toLocaleString('zh-CN',{hour12:false})+' · '+source
    const draft=[context+(simulated?' · 模拟演示稿':' · 核查草稿'),`三维清单含 ${n.total} 个对象。`+(simulated||current.complete?`全覆盖 ${n.full}，部分覆盖 ${n.partial}，未覆盖 ${n.uncovered}，待核 ${n.unknown}。`:`其中 ${n.unknown} 个待核，未取得可计算正式覆盖率的分母。`),change,api,note,stamp,'下一步建议先核对应服务范围和验收批次，再按楼栋补充现场记录。'].filter(Boolean).join('\n\n')
    return {...common,title:'月度简报草稿',draft,lines:[],actions:[overview,ledger,tools.month]}
  }
  const filter=kind==='check'&&plan.filter==='all'?(simulated?'gap':'unknown'):plan.filter
  const results=selection.filter(r=>hit(r,filter)).sort((a,b)=>Number(a.coverage==='partial')-Number(b.coverage==='partial'))
  const desc=filter==='all'?'覆盖分布':filter==='gap'?'未覆盖与部分覆盖':labels[filter]
  const intro=noBatch?`${n.total} 个三维对象中有 ${n.unknown} 个待核。当前无法确认实际覆盖数量。`:
    filter==='all'?`共 ${n.total} 个对象，${n.full} 个全覆盖。`:
    results.length?`符合条件的有 ${results.length} 个，包括${namesOf(results)}${results.length>4?'等':''}。`:'该范围没有符合条件的对象。'
  return {...common,title:category+' · '+desc,stats,
    lines:[intro,...(kind==='check'?[noBatch?'先取得应服务清单和当期验收单，再确定现场核查顺序。':'可从未覆盖对象开始演练，再复查部分覆盖对象。']:[])],
    targets:filter==='all'?[]:targets(results),
    actions:[...(filter!=='all'&&results.length||plan.category!=='all'&&results.length?[list(results,'在地图上筛选')]:[raw==='original'&&/原貌|原景/.test(q)?map('切回原貌','original'):overview]),
      ...(simulated?[view(model,'只看原始数据',layer,month,false)]:[]),proof],
    follow:['和上月比呢？','生成本月简报','有哪些需要改进？']}
}

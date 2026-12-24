import { inspect, interpret, sites, media, type Action, type Context, type Directory, type Plan, type Result } from './query'
import css from './panel.css?inline'
import './entry.css'

type Options={
  context:()=>Context
  directory?:()=>Directory|undefined
  run:(a:Action)=>void|Promise<void>
  mobile?:boolean
}
const spark='<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="currentColor"><path d="M10 3C11.6 10.2 13.2 11.6 20 13.2 13.2 14.6 11.5 16.5 10 23 8.6 16.5 6.8 14.6 0 13.2 6.8 11.6 8.5 10.2 10 3Z"/><path d="M19 0c.7 3.4 1.5 4.2 5 5-3.5.8-4.3 1.6-5 5-.8-3.4-1.6-4.2-5-5 3.4-.8 4.2-1.6 5-5Z"/></svg>'
function node<K extends keyof HTMLElementTagNameMap>(tag:K,cls='',value=''){
  const item=document.createElement(tag)
  item.className=cls
  item.textContent=value
  return item
}
function button(name:string,click:()=>void,cls=''){
  const b=node('button',cls,name)
  b.type='button'
  b.onclick=click
  return b
}
const key='campus-assistant-local'
export function mountAssistant(opts:Options) {
  const launch=button('',()=>box.hidden?open():close())
  launch.id='ask-campus'
  launch.innerHTML=spark+'<span>问看台</span>'
  launch.title='问看台 · 校园网助手 (Ctrl+K)'
  launch.setAttribute('aria-label','问看台')
  launch.setAttribute('aria-expanded','false')
  document.getElementById('ask-slot')!.replaceChildren(launch)
  const host=node('div')
  host.id='campus-agent'
  host.style.cssText='position:fixed;inset:0;z-index:40;pointer-events:none;display:block'
  const root=host.attachShadow({mode:'open'})
  document.body.append(host)
  const style=node('style','',css)
  const box=node('section',opts.mobile?'mobile':'')
  box.hidden=true
  box.setAttribute('aria-label','校园网助手')
  box.innerHTML=`<header><div class="brand"><i>${spark}</i><strong>问看台</strong><button class="mode" title="切换 DeepSeek 和本地模式"></button></div><div><button class="reset" title="清空会话" aria-label="清空会话">↺</button><button class="close" aria-label="关闭助手">×</button></div></header>
  <div class="context"></div><main role="log" aria-live="polite"></main>
  <footer><div class="compose"><textarea aria-label="向看台提问" placeholder="问覆盖、定位楼栋，或起草修改建议…" rows="2" maxlength="340"></textarea><button class="send" aria-label="发送问题">↑</button></div><small></small></footer>`
  const tour=node('div','tour')
  function showTour(value:boolean){
    tour.hidden=!value
    host.classList.toggle('guiding',value)
  }
  showTour(false)
  root.append(style,box,tour)
  const get=<T extends HTMLElement=HTMLElement>(sel:string)=>box.querySelector<T>(sel)!
  const log=get('main'),input=get<HTMLTextAreaElement>('textarea'),send=get<HTMLButtonElement>('.send'),mode=get<HTMLButtonElement>('.mode')
  let last:Plan|undefined, active:AbortController|undefined, account='',previousView='', currentPrompts=''
  let detach=false
  let ready=false,localOnly=localStorage.getItem(key)==='1',working=false
  const cloud=()=>ready&&!localOnly
  const refreshMode=()=>{
    mode.textContent=cloud()?'DeepSeek':'本地模式'
    mode.disabled=!ready
    mode.setAttribute('aria-pressed',String(cloud()))
    get('footer small').textContent=cloud()?'问题与查询范围发送给 DeepSeek，台账留在本机。请勿填写隐私。':'本地查询 · 不发送到云端，支持常用问法。'
  }
  mode.onclick=()=>{
    localOnly=!localOnly
    localStorage.setItem(key,localOnly?'1':'0')
    refreshMode()
  }
  const scroll=()=>{log.scrollTop=log.scrollHeight}
  function prompts(items:string[],cls='pills'){
    const group=node('div',cls)
    for(const text of items)group.append(button(text,()=>void ask(text)))
    return group
  }
  function intro(c:Context) {
    const hello=node('article','intro')
    hello.append(node('span','kicker','校园网助手'),node('h2','','这次想看什么？'))
    const current=c.page==='month'?'按授权范围起草月报':c.page==='history'?'有哪些变更记录？':c.page==='review'?'现在有哪些待核查事项？':c.buildingId?'这栋楼有几层，覆盖怎么样？':c.page==='ledger'?'参考台账有哪些差异？':c.page==='directory'?'这所学校有哪些公开资料来源？':c.scope==='henau'?'河农龙子湖月度设备和宽带用户数':'河财哪些宿舍 Wi-Fi 没覆盖？'
    const examples=['带我演示这个大屏',current,'对比两校的 Wi-Fi 覆盖']
    if(c.page!=='month')examples.push(c.scope==='city'||c.scope==='directory'?'起草河财本月简报':'起草本月简报')
    if(c.scope==='huel'||c.scope==='henau'||c.code)examples.push('起草覆盖核查建议')
    examples.push('这个页面有哪些改进方向？')
    hello.append(prompts(examples,'suggest'))
    log.replaceChildren(hello)
  }
  function reset(){
    detach=false
    previousView=''
    active?.abort()
    active=undefined
    last=undefined
    input.value=''
    showTour(false)
    tour.replaceChildren()
    log.replaceChildren()
    setBusy(false)
    intro(opts.context())
  }
  function sync(){
    const c=opts.context()
    if(c.account!==account){
      account=c.account
      reset()
      ready=false
      refreshMode()
      void fetch('/api/v1/assistant/status',{headers:{'X-Demo-User':account}}).then(r=>r.ok?r.json():null).then(status=>{
        if(c.account===account){ready=!!status?.available;refreshMode()}
      }).catch(()=>{})
    }
    const view=[c.page,c.scope,c.month,c.medium,c.code,c.preview,c.buildingId,c.revision,c.place,c.reportMedium,c.label].join('|')
    if(view!==previousView){
      last=undefined
      previousView=view
      detach=false
      if(active){active.abort();active=undefined;setBusy(false);log.querySelector('.loading')?.remove();log.append(node('small','info','页面已切换，请重新提问。'))}
      scopeLabels(c)
    }
    if(log.querySelector('.intro')&&view!==currentPrompts){currentPrompts=view;intro(c)}
  }
  function scopeLabels(c:Context){
    const scope=c.label||(c.scope==='city'?'郑州全市':c.scope==='directory'?'高校档案':sites[c.scope].name)
    const tags=get('.context')
    tags.classList.add('scope')
    const scoped=c.scope==='henau'||c.scope==='huel'||c.code
    const title=detach?'恢复当前范围':c.buildingName||scope
    const badge=scoped?button(title+(detach?' ↺':' ×'),()=>{
      if(active)return
      detach=!detach
      last=undefined
      scopeLabels(c)
    }):node('span','',title)
    badge.title=detach?'恢复当前页面范围':'本次提问不限定校区'
    tags.replaceChildren(badge,node('span','',c.month))
    if(['map','mobile','month'].includes(c.page))tags.append(node('span','',c.page==='month'&&!c.reportMedium?'全部网络':media[c.medium]))
    if(!detach&&(c.scope==='huel'||c.scope==='henau')&&c.preview)tags.append(node('span','simulated','含模拟'))
    if(detach)tags.append(node('span','','全市'))
  }
  function open(){
    localOnly=localStorage.getItem(key)==='1'
    refreshMode()
    sync()
    box.hidden=false
    showTour(false)
    document.body.classList.add('ai-open')
    launch.setAttribute('aria-expanded','true')
    if(!opts.mobile)input.focus({preventScroll:true})
  }
  function close(){
    box.hidden=true
    document.body.classList.remove('ai-open')
    launch.setAttribute('aria-expanded','false')
    if(tour.childElementCount)showTour(true)
    if(document.activeElement===host)launch.focus({preventScroll:true})
  }
  async function execute(a:Action,steps?:Action[],i=0){
    if(working)return
    working=true
    tour.replaceChildren()
    showTour(false)
    close()
    try{
      await opts.run(a)
      if(steps&&i+1<steps.length){
        if(a.sub)tour.append(node('p','',a.sub))
        tour.append(node('span','',(i+1)+' / '+steps.length),button('下一步 · '+steps[i+1].label,()=>void execute(steps[i+1],steps,i+1)),button('退出',()=>{showTour(false);tour.replaceChildren()}))
        showTour(box.hidden)
      }
    }catch(e){
      open()
      log.append(node('p','warning',e instanceof Error?e.message:'页面切换失败，请重试。'))
      scroll()
    }finally{working=false}
  }
  function display(result:Result,origin:string){
    const card=node('article','answer')
    card.append(node('small','meta',origin),node('h3','',result.title),node('div','range',result.context))
    if(result.stats?.length){
      const stats=node('div','stats')
      for(const [label,value,state] of result.stats){
        const stat=node('div',state)
        stat.append(node('b','',String(value)),node('small','',label))
        stats.append(stat)
      }
      card.append(stats)
    }
    for(const line of result.lines)if(line)card.append(node('p','',line))
    if(result.note)card.append(node('p','warning',result.note))
    if(result.tip)card.append(node('p','tip','AI 建议 · '+result.tip))
    for(const ref of result.refs||[]){
      const anchor=node('a','reference',ref.label+' ↗')
      anchor.target='_blank'
      anchor.rel='noopener noreferrer'
      anchor.href=ref.url
      card.append(anchor)
    }
    if(result.source)card.append(node('small','source','依据 · '+result.source))
    let draft:HTMLTextAreaElement|undefined
    if(result.draft){
      const text=node('textarea','draft')
      draft=text
      text.value=result.draft
      text.setAttribute('aria-label','编辑草稿')
      const copy=button('复制草稿',async()=>{
        try{await navigator.clipboard.writeText(text.value);copy.textContent='已复制'}catch{text.select();copy.textContent='请手动复制'}
      },'copy')
      text.oninput=()=>copy.textContent='复制草稿'
      card.append(text,copy)
    }
    const steps=result.tour
    if(steps){
      const list=node('div','steps')
      steps.forEach((a,i)=>list.append(button((i+1)+'　'+a.label,()=>void execute(a,steps,i))))
      card.append(list)
    }
    const actions=node('div','actions')
    for(const a of result.actions)actions.append(button(a.label,()=>void execute(a.kind==='proposal'?{...a,note:draft?.value}:a)))
    card.append(actions)
    if(result.targets?.length){
      const targets=node('div','targets')
      for(const a of result.targets){
        const item=button(a.label,()=>void execute(a))
        item.append(node('small','',a.sub+'  ↗'))
        targets.append(item)
      }
      card.append(node('small','source','点选定位 · '+result.targets.length+' 个对象'),targets)
    }
    log.append(card)
    if(result.follow?.length)log.append(prompts(result.follow))
    log.scrollTop=card.offsetTop-36
  }


  function setBusy(busy:boolean){
    send.textContent=busy?'■':'↑'
    send.setAttribute('aria-label',busy?'停止回答':'发送问题')
    mode.disabled=busy||!ready
    log.setAttribute('aria-busy',String(busy))
  }
  async function ask(question:string){
    const q=question.trim()
    if(!q||active||working)return
    localOnly=localStorage.getItem(key)==='1'
    refreshMode()
    sync()
    if(/sk-[\w-]{6,}|密码|手机号|身份[证證]|联系方式|[0-9 -]{9,}\d|密钥|api[_ -]?key/i.test(q.normalize('NFKC'))){
      log.append(node('p','warning','内容可能包含敏感信息，请脱敏后再问。问题未发送。'))
      input.value='';scroll();return
    }
    const c={...opts.context()},ctrl=new AbortController()
    if(detach)Object.assign(c,{scope:'city',code:undefined,buildingId:null,buildingName:undefined,place:undefined,label:undefined,page:'map'})
    active=ctrl
    const remote=cloud()&&interpret(q,c).intent!=='correction'
    const waiting=node('div','loading',remote?'DeepSeek 正在理解问题…':'正在读取本机数据…')
    log.querySelector('.intro')?.remove()
    log.append(node('div','user',q),waiting)
    while(log.childElementCount>31)log.firstElementChild?.remove()
    input.value=''
    setBusy(true)
    scroll()
    try{
      let ai:Plan|undefined
      let origin='本地规则'+(cloud()&&!remote?' · 修改内容仅在本机起草':'')
      if(remote){
        try{
          const r=await fetch('/api/v1/assistant/plan',{
            method:'POST',headers:{'Content-Type':'application/json','X-Demo-User':c.account,'X-UCAN-Assistant':'1'},
            body:JSON.stringify({question:q,scope:c.scope,month:c.month,medium:c.medium,page:c.page,lastIntent:last?.intent}),
            signal:AbortSignal.any([ctrl.signal,AbortSignal.timeout(16000)])
          })
          const response=r.ok?await r.json():{}
          if(response.mode==='deepseek'&&response.plan){ai=response.plan;origin='DeepSeek 解析 · 本地查证'}
          else origin+=' · '+(response.reason||'模型不可用')
        }catch{origin+=' · 模型未响应'}
      }
      ctrl.signal.throwIfAborted()
      waiting.textContent='正在核对本机记录…'
      const plan=interpret(q,c,ai,last)
      const result=await inspect(q,plan,c,AbortSignal.any([ctrl.signal,AbortSignal.timeout(9000)]),opts.directory?.())
      if(ctrl!==active)return
      last={...plan,month:result.month||plan.month,scope:result.scope||plan.scope,medium:result.medium||plan.medium}
      waiting.remove()
      display(result,origin)
    }catch{
      if(ctrl===active){
        waiting.replaceWith(node('p','warning','暂时无法读取本机记录。请检查服务和当前账号，再试一次。'),button('重新提问',()=>void ask(q)))
        scroll()
      }
    }finally{if(ctrl===active){active=undefined;setBusy(false)}}
  }
  send.onclick=()=>{
    if(active){active.abort();active=undefined;setBusy(false);log.querySelector('.loading')?.replaceWith(node('small','info','已停止回答'))}
    else void ask(input.value)
  }
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();void ask(input.value)}}
  get('.reset').onclick=()=>{reset();sync()}
  get('.close').onclick=close
  window.addEventListener('keydown',e=>{
    if(document.querySelector('dialog[open]'))return
    if((e.ctrlKey||e.metaKey||e.altKey)&&e.key.toLowerCase()==='k'){e.preventDefault();open()}
    if(e.key==='Escape'&&!box.hidden){e.preventDefault();e.stopPropagation();close()}
  },true)
  sync()
  return {sync,open,close,reset}
}

"""Assemble an offline, source-linked reference release. Never touch monthly/acceptance tables."""
from collect import *
import unicodedata
local=pathlib.Path(__file__).parent
notes=json.loads((local/'source-notes.json').read_text('utf8'))
edits=json.loads((local/'profile-notes.json').read_text('utf8'))
addr={s.split()[0]:' '.join(s.split()[1:]) for s in (local/'addresses.txt').read_text('utf8').splitlines() if s.strip()}
bp=json.loads((root/'data/spatial/spatial_blueprint.json').read_text('utf8'))
codes={s['school_id']:s['moe_code'] for s in bp['schools']}
def norm(s):return unicodedata.normalize('NFKC',s).replace(' ','')
def read(f):return json.loads(f.read_text('utf-8')) if f.exists() else {}
def build(r):
    code=r['学校标识码']
    k=code[-5:]
    name=r['学校名称']
    data=read(cache/(code+'.json'))
    profile=read(cache/('profile-'+code+'.json'))
    places=[]
    source={}
    alert=read(cache/(code+'.error.json')).get('error','')
    extra=edits.get(k)
    if extra and extra.get('url'):
        profile=extra.copy()
    elif extra and profile.get('digest')==extra['digest']:
        profile['facts']=extra['facts']+([] if extra['replace'] else profile['facts'])
    elif extra:
        alert='简介版本变化，需要复核摘录'
    if code.startswith('4141') and not profile.get('facts'):
        alert=alert or '校级资料待复核'
    if k in notes['more']:
        title,url,placestr=notes['more'][k]
        source=dict(title=title,url=url,checked='2026-12-23',type='公开页面复核')
    elif k in addr and data.get('blocks'):
        placestr=addr[k]
        source={key:data[key] for key in ['title','url','checked','digest']}
        source['type']='省阳光高考 · 招生章程'
        date=next((b[:10] for b in data['blocks'] if re.match(r'2026-\d\d-\d\d',b)),None)
        source['date']=date
    else:
        placestr=''
        if '在郑证据' in r:
            source=dict(title=r['证据类型'],url=r['在郑证据'],type='成人高校 · 底册线索',checked='2026-12-23')
            if k=='51287':placestr='龙子湖校区:龙子湖北路36号 黄河路校区:黄河路124号'
            else:
                placestr={'50673':'继续教育平台地址:上街区济源路1号','50674':'教学点联系地址:中原区工人路84号','51411':'合署办公地址:高新区莲花街100号'}.get(k,'')
                source['checked']='2026-12-24'
        else:alert=data.get('error','章程待核')
    for place in placestr.split():
        label,address=place.split(':')
        if k in addr:
            idx=next((n for n,b in enumerate(data['blocks']) if norm(address) in norm(b)),None)
            if idx is None:
                print('跳过，原地址需复查',name,address)
                alert='原地址需复查'
                continue
        places.append(dict(name=label,address=address,id=code+'-'+hashlib.sha256((label+'|'+address).encode()).hexdigest()[:12]))
    if k=='10466' and places:
        # The registered address is also the Longzihu campus per the college contacts page.
        places[0]['name']='龙子湖校区'
        places.append(dict(name='文化路校区',address='金水区农业路63号',id=code+'-'+hashlib.sha256('文化路校区|金水区农业路63号'.encode()).hexdigest()[:12]))
    models=[]
    for c in bp['campuses']:
        if codes.get(c['school_id'])!=code: continue
        pending=[]
        objects=[]
        if 'calibrated' in c['modeling_status']:
            lay=read(root/bp['sites'][c['site_id']]['dataset_path'])
            objects=[dict(id=b['building_id'],name=b['name']) for b in lay.get('buildings',[])]
            pending=[dict(id=b['building_id'],name=b['name']) for b in lay.get('buildings',[]) if '待核' in b['name']]
        models.append(dict(site=c['site_id'],campus=c['campus_id'],name=c['name'],status=c['modeling_status'],pending=pending,objects=objects))
    return dict(code=code,name=name,level=r.get('办学层次','成人高校'),owner=r['主管部门'],reason=r.get('入册依据','成人高校线索'),area=r.get('教育部所列所在地',''),remark=r.get('教育部备注',''),base=r.get('在郑校区或地址线索',''),hint=r.get('待核事项') or r.get('校区核对提示',''),places=places,source=source,profile=profile,models=models,alert=alert,notes=[n for n in notes['notes'] if k in n['schools']],other=r.get('补充证据',''))
schools=[build(r) for r in roster()]
assert len(schools)==len({s['code'] for s in schools})==80
assert all(n['url'].startswith('https://') or n['url'].startswith('http://') for n in notes['notes'])
doc=dict(generated=datetime.now(timezone.utc).isoformat(timespec='seconds'),baseUrl='https://www.moe.gov.cn/jyb_xxgk/s5743/s5744/A03/202606/t20260618_1441074.html',schools=schools)
target=out/'schools.json'
if target.exists():
    old=target.read_bytes()
    backup=cache/('version-'+hashlib.sha256(old).hexdigest()[:16]+'.json')
    backup.write_bytes(old)
    if any(s['alert'] for s in schools) and '--allow-incomplete' not in sys.argv:
        raise SystemExit('有来源待复核，保留当前快照')
tmp=out/'schools.tmp'
tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=1),encoding='utf8')
tmp.replace(target)
print('schools, charters, addresses, facts',len(schools),sum('digest' in s['source'] for s in schools),sum(len(s['places']) for s in schools),sum(len(s['profile'].get('facts',[])) for s in schools))

"""Fetch public admission charters only. No ledger data is read by this job."""
import csv, pathlib, time, json, hashlib, re, sys, subprocess, urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urljoin, urlparse
root=pathlib.Path(__file__).resolve().parents[2]
cache=root/'private'/'survey'
cache.mkdir(parents=True,exist_ok=True)
out=root/'data'/'registry'
out.mkdir(exist_ok=True)
ua="CampusArchive/1.0"
def roster():
    for f in ['郑州高校候选底册','郑州成人高校待核']:
        with (root/'docs'/'reference'/(f+'.csv')).open(encoding='utf-8-sig') as src:
            yield from csv.DictReader(src)
def clean(s):
    return re.sub(r'\s+','',unescape(re.sub(r'<[^>]*>','',s))).replace('\u200b','')
def get(url):
    res=subprocess.run(['curl','-sS','--max-time','18','--max-filesize','3000000','--proto','=https','-A',ua,'-w','\n%{http_code}',url],capture_output=True)
    if res.returncode: raise ValueError('读取失败 '+str(res.returncode))
    body,status=res.stdout.rsplit(b'\n',1)
    return int(status),body.decode('utf-8','replace')
def fetch(row):
    name=row['学校名称']
    code=row['学校标识码']
    if not re.fullmatch(r'4141\d{6}',code): return
    file=cache/(code+'.json')
    if file.exists() and '--refresh' not in sys.argv and json.loads(file.read_text(encoding='utf8')).get('blocks'): return
    base='https://'+code[-5:]+'.gaokao.haedu.cn'
    page=base+'/policy/brochure/'
    item=dict(name=name,checked=datetime.now(timezone.utc).isoformat(timespec='seconds'),url=page)
    try:
        status,txt=get(base+'/robots.txt')
        if status not in [200,404]:raise ValueError('站点规则暂不可查 '+str(status))
        policy=urllib.robotparser.RobotFileParser()
        policy.parse(txt.splitlines() if status==200 else [])
        delay=max(3,policy.crawl_delay(ua) or 0)
        def pageget(url):
            if urlparse(url).netloc!=urlparse(base).netloc or not policy.can_fetch(ua,url):raise ValueError('来源受限')
            time.sleep(delay)
            status,s=get(url)
            if status!=200:raise ValueError('HTTP '+str(status))
            return s
        s=pageget(page)
        links=[]
        for url,t in re.findall(r'<a[^>]*?href=["\x27]([^"\x27]+)["\x27][^>]*>(.*?)</a>',s,re.S|re.I):
            title=clean(t)
            if '/policy/brochure/20' in url and '招生章程' in title and '2026' in title and not re.search('对口|专升本|单招|五年|单独|专项|体育单',title):
                links.append((urljoin(page,url),title))
        if not links:raise ValueError('未检出 2026 普招章程')
        url,title=links[0]
        s=pageget(url)
        if name not in clean(s) or name not in title:raise ValueError('来源校名不一致')
        s=re.sub(r'<(script|style).*?</\1>','',s,flags=re.S|re.I)
        lines=[clean(l) for l in re.split(r'</?(?:p|div|h\d|br|tr|li|td|section)\b[^>]*>',s,flags=re.I)]
        blocks=list(dict.fromkeys(l for l in lines if len(l)>3))
        if not any('第一条' in b or '办学' in b or '郑州' in b and ('地址' in b or '路' in b or '校区' in b) for b in blocks):raise ValueError('正文待复核')
        item.update(url=url,title=title,digest=hashlib.sha256('\n'.join(blocks).encode()).hexdigest(),blocks=blocks)
        file.with_suffix('.error.json').unlink(missing_ok=True)
    except Exception as e:
        item['error']=str(e)[:75]
        if file.exists() and json.loads(file.read_text(encoding='utf8')).get('blocks'):
            file=cache/(code+'.error.json')
    file.write_text(json.dumps(item,ensure_ascii=False),encoding='utf8')
    print(code,name,item.get('error') or len(item['blocks']),flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(fetch,roster()))

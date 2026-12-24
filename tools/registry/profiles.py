from collect import *
import unicodedata
def extract(row):
    code=row['学校标识码']
    if not code.startswith('4141'):return
    url='https://'+code[-5:]+'.gaokao.haedu.cn/'
    dest=cache/('profile-'+code+'.json')
    if dest.exists() and '--refresh' not in sys.argv:return
    try:
        status,txt=get(url+'robots.txt')
        if status not in (404,200):return
        rp=urllib.robotparser.RobotFileParser()
        rp.parse(txt.splitlines() if status==200 else [])
        if not rp.can_fetch(ua,url):return
        time.sleep(max(3,rp.crawl_delay(ua) or 0))
        status,txt=get(url)
        if status!=200 or row['学校名称'] not in txt:return
        # The portal stores the visible introduction in a template attribute, not a text node.
        intro=max(re.findall(r'v-html="`([^`]+)`',txt),key=len,default=txt)
        body=unicodedata.normalize('NFKC',clean(re.sub(r'<(script|style).*?</\1>','',intro,flags=re.S|re.I)))
        stats=[]
        for pattern in [r'(?:全日制(?:本专科|普通|各类)?|各类)?在校(?:大学生|学生|生)(?:人数|规模|总数)?(?:达|约|近|有|为|共|超过|现有|计|共计|将近|达到|突破)?[\d,.]+[万千余多约]*人',r'(?:(?:校园|校区|学校)?(?:总)?占地(?:总)?面积|学校占地)(?:为|达|约|近|共|现有|共计)?[\d,.]+[余万多]*亩',r'(?:馆藏纸质图书|纸质图书|纸质藏书)(?:总量|达|约|共|有)?[\d,.]+[万千余多]*册']:
            m=re.search(pattern,body)
            if m:stats.append(m.group())
        date=re.search(r'数据(?:统计|更新)?(?:时间|截至|截止|更新至)[为:至]*((?:19|20)\d\d年\d{1,2}月(?:\d{1,2}日)?)',body)
        obj=dict(facts=stats,url=url,checked=datetime.now(timezone.utc).isoformat(timespec='seconds'),digest=hashlib.sha256(body.encode()).hexdigest(),period=date[1] if date else None)
        (cache/('intro-'+code+'.txt')).write_text(body,'utf8')
        dest.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8')
    except Exception as e:print(code,str(e))
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(extract,roster()))

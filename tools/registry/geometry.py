"""Rebuild derived ODbL campus polygons, preserving feature IDs across tile clips."""
import sys
from collect import *
sys.path.insert(0,str(root/'private'/'geo'))
from shapely.geometry import shape,mapping,Point
from shapely import union_all,STRtree,set_precision
from collections import defaultdict
schools={r['学校名称']:r['学校标识码'] for r in roster()}
POI={}
parts=defaultdict(list)
for name,kind,layer,fid,g in json.loads((cache/'sites.json').read_text('utf8')):
    if not fid or kind not in ('university','college','school'):continue
    if layer=='landuse':
        parts[fid].append(shape(g).buffer(0))
        continue
    if layer!='pois' or g['type']!='Point':continue
    base=name.replace('(','（').replace(')','）')
    for school in sorted(schools,key=len,reverse=True):
        tail=base.removeprefix(school).strip('（）')
        if base.startswith(school) and (not tail or re.fullmatch(r'[一-龥]{1,10}(校区|东区|西区|南区|北区)',tail)):
            POI[fid]=(schools[school],base,g['coordinates'])
            break
def join(geoms):
    return union_all([set_precision(g,0.0000001) for g in geoms]).buffer(0)
def pack(g):
    return json.loads(json.dumps(mapping(set_precision(g,0.0000001))))
bp=defaultdict(list)
for name,fid,g in json.loads((cache/'buildings.json').read_text('utf8')):
    if fid:bp[fid].append(shape(g).buffer(0))
buildings=[join(g) for g in bp.values()]
keys=list(bp)
tree=STRtree(buildings)
result=[]
for fid,(code,name,pt) in POI.items():
    geom=join(parts[fid])
    valid=not geom.is_empty and geom.contains(Point(pt))
    footprints=[]
    if valid:
        for idx in sorted(tree.query(geom)):
            b=buildings[idx]
            if b.area>1e-9 and geom.contains(b.representative_point()) and geom.intersection(b).area/b.area>.8:
                footprints.append(dict(id=str(keys[idx]),geometry=pack(b)))
    result.append(dict(id=str(fid),code=code,label=name,point=pt,area=pack(geom) if valid else None,buildings=footprints))
file=out/'geo.json'
file.write_text(json.dumps(result,separators=(',',':'),ensure_ascii=False),encoding='utf8')
print(len(result),len({i['code'] for i in result}),sum(i['area'] is not None for i in result),sum(len(i['buildings']) for i in result))
print([(i['label'],len(i['buildings'])) for i in result if i['code'][-5:] in ('11068','12582','13885')])

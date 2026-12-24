"""Reproduce the Zhengdong public crosswalk and the separate offline scenario."""
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile
import hashlib
import json
import re
import sys

root = Path(__file__).resolve().parents[2]
source = Path(sys.argv[1]) if len(sys.argv) > 1 else root / 'private/survey/huel-4.docx'
digest = '4fa9672aedee91dd1d53de3ba70a210d4739acd806d2727fc152267ef505e1a5'
if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
    raise ValueError('物业采购附件版本不同，请先重新比对表头、楼名及范围')
with ZipFile(source) as doc:
    tables = ElementTree.fromstring(doc.read('word/document.xml')).findall('.//{*}tbl')


def table(number):
    return [[''.join(t.text or '' for t in c.findall('.//{*}t')) for c in r.findall('{*}tc')]
            for r in tables[number].findall('{*}tr')]


def save(name, data):
    path = root / 'data/registry' / name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf8')


model = json.loads((root/'data/spatial/campuses/huel-zhengdong.json').read_text('utf8'))
notes = {n['tag']: n['url'] for n in json.loads((Path(__file__).parent/'source-notes.json').read_text('utf8'))['notes']
         if '10484' in n['schools']}
objects = {b['building_id']: b for b in model['buildings']}
areas = {r[1]: r[2] for r in table(8)[1:] if r[2]}
dining = {r[0]: r[1:3] for r in table(10)[2:]}
dorms = {}
for r in table(14)[1:13]:
    name, lo, hi = re.match(r'(.苑)(\d+)(?:-+(\d+))?号楼', r[1]).groups()
    for i in range(int(lo), int(hi or lo)+1):
        dorms[f'{name}{i}号楼'] = int(r[2])
assert len(dorms) == 21 and sum(v == 11 for v in dorms.values()) == 4

# Only unambiguous names and local photo indices are mapped. Group areas stay grouped.
photo = {'574058098': '文韬楼', '574058100': '文锦楼', 'east-s': '建树楼'}
groups = {'静苑': '静苑1--6号楼', '雅苑': '雅苑1--8号楼', '馨苑': '馨苑1--3号楼'}
crosswalk = {}
for key, obj in objects.items():
    name = obj['name']
    short = key.removeprefix('huel-bldg-')
    row = {}
    match = re.search(r'([雅馨静怡])苑?(\d+)(?:号楼)?$', name)
    if match:
        label = f'{match[1]}苑{match[2]}号楼'
        row.update(label=label, levels=dorms[label])
        group = groups.get(label[:2], label)
        row['area'] = (group.replace('--', '–') + '合计' if group != label else '该楼建筑面积') + ' ' + areas[group] + ' ㎡'
    if short in photo:
        row['alias'] = photo[short]
    label = {'行政楼':'行政办公楼', '第一教学楼':'1、2号教学楼', '第二教学楼':'1、2号教学楼',
             '知行楼（综合实验楼）':'综合实验楼', '东侧教学组团南翼':'建树楼'}.get(name, name)
    if label in areas and not match:
        row['area'] = (label + '合计' if label == '1、2号教学楼' else label + '建筑面积') + ' ' + areas[label] + ' ㎡'
    if name + '一楼餐厅' in dining:
        area, seats = dining[name + '一楼餐厅']
        row['area'] = f'一楼餐厅建筑面积 {area} ㎡，其中就餐区 {seats} ㎡'
    if name == '图书馆':
        row['levels'] = 12
        row['history'] = '主馆地上 12 层，地下 1 层，见大河网历史报道。'
    if row:
        crosswalk[key] = row

assert len({r['label'] for r in crosswalk.values() if 'label' in r}) == 21
save('huel-public.json', dict(campus='campus-'+model['campus_id'], sha256=digest, source=notes['学生公寓'],
     attachment=notes['面积口径冲突'], contract=notes['联通接入要求'], history=notes['图书馆'],
     photos='docs/huel-photo-landmarks.md', buildings=crosswalk))

# Synthetic inputs, deliberately separate from the school archive, employee records and acceptance API.
aliases = {'huel-bldg-ne-annex-'+k: f'东北配套 {letter} 座（{direction}）'
           for k, letter, direction in zip('nms', 'ABC', '北中南')}
assert set(aliases) == {k for k, b in objects.items() if '待核' in b['name']}
levels = {k: max(1, round(b['height_m']/3.6)) for k, b in objects.items() if b['levels'] is None}
plans = {'ap': (1220, 1092, 42), 'onu': (460, 408, 14), 'switch': (168, 151, 6),
         'ac': (4, 3, 0), 'gateway': (4, 4, 0), 'bras': (2, 2, 0),
         'firewall': (4, 4, 0), 'server': (24, 20, 1)}
months = {}
ids = sorted(objects)
for n, month in enumerate(['2026-10', '2026-11', '2026-12']):
    network = {}
    for medium, offset, full in [('wifi', 21, 49), ('wired', 3, 52), ('cellular_5g', 39, 43)]:
        states = {}
        for i, key in enumerate(ids):
            rank = (i*19 + offset) % len(ids)
            if key.endswith('central-se') or (key.endswith('south-w') and medium == 'wired'):
                rank = 67
            states[key] = 'full' if rank < full+2*n else 'partial' if rank < full+10+n else 'uncovered'
        network[medium] = states
    equipment = {k: [planned, installed+step*n] for k, (planned, installed, step) in plans.items()}
    months[month] = dict(network=network, equipment=equipment, landline_count=326-3*n,
                         wired_count=7810+125*n, broadband_accounts=11600+200*n)
save('huel-scenario.json', dict(campus='campus-'+model['campus_id'], kind='simulation', aliases=aliases, levels=levels, months=months))
print('public objects', len(crosswalk), 'dorms', len(dorms), 'simulated names', len(aliases),
      'simulated levels', len(levels), 'simulated network states', len(ids)*3*len(months))

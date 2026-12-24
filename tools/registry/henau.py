"""Rebuild the Longzihu public annotations and isolated three-month demo."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
dest = root / 'data/registry'
model = json.loads((root / 'data/spatial/campuses/henau-longzihu.json').read_text('utf8'))
campus = 'campus-' + model['campus_id']
objects = {b['building_id']: b for b in model['buildings']}
notes = json.loads((Path(__file__).parent / 'source-notes.json').read_text('utf8'))['notes']
urls = {n['tag']: n['url'] for n in notes if '10466' in n['schools']}
assert campus == 'campus-henau-longzihu' and len(objects) == len(model['buildings']) == 92


def save(filename, data):
    (dest / filename).write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf8')


# 2023-01-17, HNNDHQBX[2023]01号, section 3. D5 and D10 each cover two gardens.
groups = [
    ('D1', '青梅园', 17884, 347, ['qingmei']),
    ('D2', '兰亭园', 17884, 347, ['lanting']),
    ('D3', '紫竹园', 17884, 347, ['zizhu']),
    ('D4', '菊潭园', 17884, 341, ['jutan']),
    ('D5', '海棠园、玉兰园', 28284, 545, ['haitang', 'yulan']),
    ('D9', '牡丹园', 19999, 379, ['mudan']),
    ('D10', '桂花园、桃李园', 31452, 595, ['guihua', 'taoli']),
]
sources = {
    'upgrade': '校园网升级范围', 'award': '校园网升级中标', 'guide': '宿舍网络与图书馆 Wi-Fi',
    'dorm': '宿舍组团', 'library': '图书馆与行政中心', 'lab1': '第一实验楼', 'lab2': '第二实验楼',
    'report': '全校 AP 与出口', 'maintenance': '龙子湖网络维护',
}
buildings = {}
links = {}


def annotate(key, refs, **values):
    assert key in objects and key not in buildings and set(refs) <= sources.keys()
    buildings[key] = values
    links[key] = refs


public_groups = []
for code, name, area, rooms, parts in groups:
    wings = [k for k in objects if k.startswith('henau-dorm-') and k.split('-')[2] in parts]
    assert len(wings) == (5 if len(parts) == 2 else 3)
    public_groups.append(dict(code=code, name=name, area=area, rooms=rooms, wings=wings))
    for key in wings:
        info = '2024 级指南介绍宿舍墙面网口和 CMCC-HENAU 无线接入。'
        if code == 'D4':
            info += '菊潭 126 为当年信息化办公室服务点，具体楼翼未标明。'
        annotate(key, ['dorm', 'guide'], area=f'{code} {name} · 2023 年组团合计 {area:,} ㎡、{rooms} 间，勿按楼翼累加。',
                 history=info)
assert sum(g['rooms'] for g in public_groups) == 2901
assert set(buildings) == {k for k, b in objects.items() if b['category'] == 'dorm'}
annotate('henau-bldg-574091420', ['guide', 'library'], area='2017 年工程公告列示图书馆约 47,000 ㎡。',
         history='2024 级指南明确龙子湖图书馆在 HENAU-WiFi 服务范围内。')
annotate('henau-bldg-1079770647', ['guide'], history='2024 级指南列有第二餐厅负一层联通、移动办理点。营业厅位置不代表网络验收。')
annotate('henau-bldg-574091419', ['lab1'], area='2019 年消防维保公告列示第一实验楼 50,000 ㎡。')
for suffix in ['1079679065', '1079679066', '1079679067']:
    annotate('henau-bldg-' + suffix, ['lab2'], levels=5,
             area='第二实验楼整栋 12 万㎡、666 间，南中北三区合计。',
             history='2021 年校方报道为地上 5 层、地下 1 层。')
for key, b in objects.items():
    if b['name'].startswith('繁塔楼'):
        annotate(key, ['guide'], history='2024 级指南将教学楼列入 CMCC-HENAU 服务区域，未区分繁塔楼各区。')
    if b['name'] == '行政综合楼':
        annotate(key, ['guide'], history='2024 级指南提到办公楼可接入 CMCC-HENAU，未列单栋验收结果。')

save('henau-public.json', dict(campus=campus, notes=[n for n in notes if '10466' in n['schools']],
                              sources={key: urls[tag] for key, tag in sources.items()},
                              groups=public_groups, buildings=buildings, links=links))

# Everything below is a fictional exercise. It never derives a campus share from school totals.
aliases = {
    'henau-bldg-west-svc-n': '生活区配套 A 座（北）',
    'henau-bldg-west-svc-s': '生活区配套 B 座（南）',
    'henau-bldg-nw-g': '西北配套 G 座',
}
levels = {'henau-bldg-1183688791': 1, 'henau-bldg-east-service': 3}
assert set(aliases) == {k for k, b in objects.items() if '待核' in b['name']}
assert set(levels) == {k for k, b in objects.items() if b['levels'] is None}

# Plan, followed by October / November / December installed counts.
plans = {
    'ap': (1860, 1728, 1784, 1824), 'onu': (520, 476, 498, 511),
    'switch': (246, 228, 236, 242), 'ac': (6, 5, 5, 6),
    'gateway': (4, 4, 4, 4), 'bras': (2, 2, 2, 2),
    'firewall': (4, 4, 4, 4), 'server': (28, 24, 26, 27),
}
# Explicit exceptions for the exercise, with separate progressions for each medium.
# A status is attached to a model part, never used as evidence for the whole dormitory.
progress = {
    'wifi': {
        'upp': ['dorm-mudan-e', 'bldg-1183688791'],
        'uup': ['bldg-west-svc-s'],
        'uuu': ['bldg-nw-g', 'dorm-taoli-w'],
        'upf': ['dorm-haitang-e', 'bldg-nw-f3'],
        'ppp': ['dorm-qingmei-w', 'dorm-yulan-e', 'bldg-574091417', 'bldg-574091453'],
        'ppf': ['dorm-zizhu-w', 'bldg-nw-e', 'bldg-574091445', 'bldg-574392449'],
        'pff': ['dorm-lanting-e', 'bldg-1079679066', 'bldg-574091435', 'bldg-west-svc-n'],
    },
    'wired': {
        'uuu': ['bldg-1183688791', 'bldg-1079770665'],
        'upp': ['bldg-nw-g'],
        'upf': ['bldg-west-svc-s', 'dorm-qingmei-w'],
        'ppp': ['bldg-574091425', 'bldg-nw-f1', 'dorm-guihua-w'],
        'ppf': ['bldg-574091433', 'bldg-574091456', 'dorm-taoli-w'],
        'pff': ['dorm-haitang-e', 'bldg-1079770659', 'bldg-1079770647'],
    },
    'cellular_5g': {
        'uuu': ['bldg-west-svc-n', 'dorm-jutan-w'],
        'uup': ['bldg-574091434', 'dorm-lanting-e'],
        'upp': ['bldg-1079679065', 'dorm-mudan-s'],
        'upf': ['bldg-nw-f2', 'dorm-guihua-w'],
        'ppp': ['dorm-zizhu-w', 'dorm-taoli-guihua-m', 'bldg-574091453', 'bldg-574091429',
                'bldg-574091417', 'bldg-1079770647', 'bldg-east-service'],
        'ppf': ['bldg-574091423', 'bldg-574091451', 'bldg-574091444', 'dorm-qingmei-s'],
        'pff': ['bldg-574091432', 'dorm-haitang-n', 'bldg-574392449'],
    },
}
states = {'u': 'uncovered', 'p': 'partial', 'f': 'full'}
months = {}
for i, month in enumerate(['2026-10', '2026-11', '2026-12']):
    network = {}
    for medium, changes in progress.items():
        rows = dict.fromkeys(objects, 'full')
        seen = set()
        for sequence, parts in changes.items():
            for part in parts:
                key = 'henau-' + part
                assert key in rows and key not in seen
                seen.add(key)
                rows[key] = states[sequence[i]]
        network[medium] = rows
    equipment = {key: [v[0], v[i+1]] for key, v in plans.items()}
    months[month] = dict(network=network, equipment=equipment, landline_count=[288, 285, 282][i],
                         wired_count=[6350, 6490, 6580][i], broadband_accounts=[10620, 10870, 11040][i])
save('henau-scenario.json', dict(campus=campus, kind='simulation', aliases=aliases, levels=levels, months=months))
print('Public annotations:', len(buildings), 'groups:', len(public_groups), 'simulated statuses:', len(objects)*9)

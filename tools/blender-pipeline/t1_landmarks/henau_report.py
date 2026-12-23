"""Assemble a local-only, offline photo/contact sheet and WebGL inspection page."""

import json
from html import escape

from henau_audit import QA, ROOT, audit

OUT = QA / "henau"
CHANGES = {
    "fanta_a": "南面门廊向西校正，按入口两侧的不同开间重排竖窗，坡顶每边改为五扇老虎窗。",
    "fanta_b": "调整向南的楼梯间角亭、压低西侧窗列密度，抬高跨院拱廊檐口。",
    "fanta_c": "将山花入口改为方形鼓座下的大拱，增高主穹顶鼓座，东部改为低矮灰色穹顶。",
    "fanta_d": "校正北侧角亭与西墙分带，重排避开交叉屋脊的天窗并抬高拱廊。",
    "fanta_e": "向北面右侧调整门廊，重新分配两侧窗列与各五扇老虎窗，降低端部方亭。",
    "lab1": "四角塔向内收退，南北门廊加宽加深，降低并重排天窗，校正穹顶和塔尖。",
    "lab2_s": "调整西端山花和穿院拱门的拱幅、起拱点，缩短与中翼相接的檐口。",
    "lab2_m": "院内窗列改成 2＋9＋2 分组，增加中央采光格和坡面天窗。",
    "lab2_n": "调整东端山花及穿院拱门进深，修正跨界檐口和老虎窗排列。",
    "admin": "重新定位庭院底板，调整门廊两侧方亭高度差，补横廊老虎窗。",
    "gym": "抬高屋脊并向北移，南侧附翼改为上四下五的开间，调整门厅和双塔窗距。",
}
VIEWS = [
    ("webgl", "WebGL 近景"),
    ("overlay_50pct", "50% 叠图"),
    ("reference", "实拍"),
    ("facade", "相机匹配"),
    ("preview_sheet", "五向预览"),
    ("proof/overlay_50pct", "首轮叠图"),
    ("ao_1024", "AO"),
]


def read(file):
    return json.loads((OUT / file).read_text())


def main():
    mapping = audit()
    run = read("webgl.json")
    assert not run["errors"] and not run["external"]
    data = []
    for tier in ("desktop", "h5"):
        stats = run[tier]
        assert set(stats["slices"]) == {r["id"] for r in mapping.values()}
        assert not stats["idleDelta"]
        assert stats["semantic"]["orig"] == stats["semantic"]["restored"]
        for mode in ("wifi", "wired"):
            assert all(b > g > r for r, g, b in stats["semantic"][mode])
        for sample in stats["slices"].values():
            assert sample["clippedAO"] and sample["originalHidden"] and sample["deck"]
            assert sample["active"] == 1 and all(sample["counts"])
        for orbit in ("orbit", "campusOrbit"):
            d = stats[orbit]
            assert d["maxTriangles"] <= 750000 and d["maxCalls"] <= 60
            assert d["fps"] >= (55 if tier == "desktop" else 24)
        for sample in [stats["overview"], *stats["slices"].values()]:
            assert sample["triangles"] <= 750000 and sample["drawCalls"] <= 60
        o = stats["campusOrbit"]
        data.append(
            f"<tr><th>{'桌面' if tier == 'desktop' else 'H5 模拟'}</th><td>{o['fps']:.2f}</td><td>{stats['orbit']['fps']:.2f}</td><td>{o['maxCalls']}</td><td>{o['maxTriangles']:,}</td></tr>"
        )
    footprints = {f["id"]: f for f in read("footprints.json")}
    items = []
    for key, r in mapping.items():
        folder = QA / ("henau_" + key)
        report = json.loads((folder / "report.json").read_text())
        assert report["id"] == r["id"]
        asset = ROOT / "public/assets/models/landmarks" / (r["id"] + ".glb")
        assert asset.read_bytes() == (folder / asset.name).read_bytes(), r["id"]
        assert report["device"] == "OPTIX" and report["denoiser"] == "OIDN RT"
        assert report["bytes"] == asset.stat().st_size <= 1500000
        assert report["aoBytes"] == (folder / "ao_1024.webp").stat().st_size <= 180000
        for tier in ("desktop", "h5"):
            decoded = {row["id"]: row for row in run[tier]["decoded"]}[r["id"]]
            assert decoded["roots"] == 1 and abs(decoded["ground"]) < 0.0005
            for field in ("bytes", "aoBytes", "triangles"):
                assert decoded[field] == report[field]
        f = footprints[r["id"]]
        assert f["triangles"] == report["triangles"] <= 25000
        assert f["baseBoundaryError_mm"] < 1 and f["uvLayers"] == 2
        for name, _ in VIEWS:
            assert (folder / (name + ".png")).is_file()
        items.append(
            {
                "key": key,
                "name": r["name"],
                "bid": r["id"],
                "change": CHANGES[key],
                "source": r["source"],
                "fit": r["rms_px"],
                "stats": f"{report['triangles']:,} 三角面　GLB {report['bytes']:,} B　AO {report['aoBytes']:,} B　底板偏差 {f['baseBoundaryError_mm']:.3f} mm",
            }
        )
    content = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>龙子湖校区 · 11 个实拍单体</title>
<style>
body{background:#f4f5f2;color:#192f34;font:15px/1.6 system-ui;margin:0 auto;max-width:1250px;padding:16px}
h1{font-size:clamp(21px,3vw,31px);margin:0 0 6px} small,footer{color:#52686c}
nav,section{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}
button,a{cursor:pointer;color:#17545a;background:#fff;border:1px solid #d2dedb;padding:6px 10px;border-radius:7px;font:inherit;text-decoration:none}
button.active,a:hover{color:white;background:#135c60}figure{margin:0;background:#e5e8e6;border-radius:10px}
figure a{background:none;border:0;padding:0;display:block} img{display:block;object-fit:contain;width:100%;max-height:78vh;border-radius:9px}
table{width:100%;border-collapse:collapse;background:white;font-variant-numeric:tabular-nums}
td,th{text-align:right;padding:6px;border-bottom:1px solid #cbd5d5}th:first-child{text-align:left}
footer{margin:12px 0}#desc{margin:6px 0}#numbers{font-weight:600}#tabs button{font-size:14px}
</style>
<h1>河南农业大学 · 龙子湖校区</h1><small>实拍核验　/　11 个独立模型　/　点击画面可查看原尺寸</small>
<nav id="buildings"></nav><div id="numbers"></div><div id="desc"></div>
<section id="tabs"></section><figure><a id="full" target="_blank"><img id="picture" alt="建筑对照"></a></figure>
<small id="origin"></small><section>LINKS</section>
<table><tr><th>视口</th><th>整校 FPS</th><th>近景 FPS</th><th>绘制峰值</th><th>三角面峰值</th></tr>ROWS</table>
<footer>WebGL 2 · RTX 4060 Laptop · 桌面 1440×900，H5 为 390×844、DPR 3 触控模拟。近景取繁塔楼 C 区。底板误差仅针对 ENU 数据。尺寸、遮挡部位与不可辨识的标牌待核。<br>
实拍来自河南农业大学校园风光、马尔凯理工学院，以及 Windmemories 于 2022-05-21 拍摄的龙子湖航拍（Wikimedia Commons，CC BY-SA 4.0）。部分画面经裁切、缩放或与渲染图叠加，仅供本地对照。</footer>
<script>
const items=ITEMS,views=VIEWS,el=id=>document.getElementById(id)
let item=5,view=0
function choices(id,labels,active,fn){el(id).replaceChildren(...labels.map((s,i)=>{const b=document.createElement('button');b.textContent=s;b.classList.toggle('active',i===active);b.onclick=()=>{fn(i);update()};return b}))}
function update(){
const b=items[item]
choices('buildings',items.map(a=>a.name),item,i=>item=i)
choices('tabs',views.map(v=>v[1]),view,i=>view=i)
el('numbers').textContent=b.stats
el('desc').textContent=b.change
el('origin').textContent=b.bid+'　·　相机控制点均方根误差 '+b.fit+' px　·　'+b.source
el('picture').src=el('full').href='../henau_'+b.key+'/'+views[view][0]+'.png'
el('picture').alt=b.name+' '+views[view][1]
}
update()
</script></html>"""
    links = [
        ("axis.png", "龙子湖中轴"),
        ("wifi.png", "Wi-Fi"),
        ("floor.png", "楼层剖切"),
        ("mobile.png", "H5 全景"),
        ("../henau_fanta_c/webgl-h5.png", "H5 近景"),
        ("wifi-h5.png", "H5 叠色"),
        ("huel/axis.png", "河财中轴"),
        ("huel/wifi.png", "河财 Wi-Fi"),
        ("huel/mobile.png", "河财 H5"),
    ]
    links = [(path, label) for path, label in links if (OUT / path).exists()]
    content = (
        content.replace(
            "LINKS",
            "".join(
                f'<a href="{escape(p)}" target="_blank">{label}</a>'
                for p, label in links
            ),
        )
        .replace("ROWS", "".join(data))
        .replace("ITEMS", json.dumps(items, ensure_ascii=False))
        .replace("VIEWS", json.dumps(VIEWS, ensure_ascii=False))
    )
    (OUT / "index.html").write_text(content)


if __name__ == "__main__":
    main()

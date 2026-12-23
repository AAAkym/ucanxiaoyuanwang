"""Native-resolution verification maps. Banners are outside the imagery."""

import math
from functools import lru_cache
from pathlib import Path

from fetch import CACHE, OUT, SRC, load, tile
from PIL import Image, ImageColor, ImageDraw, ImageFont
from traces import GRID

DEST = OUT / "verification"
INK = "#081929"
MUTE = "#C1D4E5"
CYAN = "#00E5FF"
PINK = "#FF28B0"
GOLD = "#FFD166"
WATER = "#06B6D4"
ROLES = {"hero": "#FF3B30", "dorm": "#10B981", "other": "#3B82F6", "gate": "#F59E0B"}
FONT = next(
    p
    for p in [
        Path("/usr/share/fonts/adobe-source-han-sans/SourceHanSansCN-Bold.otf"),
        Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc"),
    ]
    if p.exists()
)


@lru_cache(None)
def font(size):
    return ImageFont.truetype(str(FONT), size)


def text(draw, xy, s, size, color="white", anchor="lm", **kw):
    opts = dict(font=font(size), anchor=anchor, **kw)
    x, y, X, Y = draw.textbbox(xy, s, **opts)
    w, h = draw.im.size
    if min(x, y) < 0 or X > w or Y > h:
        raise ValueError((s, (x, y, X, Y), (w, h)))
    draw.text(xy, s, fill=color, **opts)


def label(draw, pt, s, color="white", size=28):
    x, y = pt
    l, t, r, b = draw.textbbox(pt, s, font=font(size), anchor="mm")
    draw.rounded_rectangle((l - 13, t - 9, r + 13, b + 10), radius=8, fill=INK, outline=color, width=2)
    text(draw, (x, y), s, size, color, "mm")


class Map:
    def __init__(self, site, audit, comparison=False):
        self.site = site
        self.code = site.split("-")[0]
        self.data = load(OUT / f"campuses/{site}.json")
        self.audit = audit
        self.compare = comparison
        self.ox, self.oy = GRID[self.code]
        self.crop = (
            (0, 0, 4352, 3410)
            if comparison
            else ((230, 240, 3100, 3200) if self.code == "henau" else (130, 350, 2880, 3340))
        )
        self.base = Image.open(CACHE / f"esri_z18_{self.code}.jpg").crop(self.crop)
        self.w, self.h = self.base.size
        self.scale = math.cos(math.radians(self.data["origin"][1])) * 2 * math.pi * 6378137 / (256 * 2**18)

    def xy(self, pt):
        u, v = tile(*pt)
        return (round((u - self.ox) * 256) - self.crop[0], round((v - self.oy) * 256) - self.crop[1])

    def ring(self, pts):
        ring = list(map(self.xy, pts))
        if not all(0 < x < self.w and 0 < y < self.h for x, y in ring):
            raise ValueError(("cropped polygon", ring))
        return ring

    def layers(self):
        fill = Image.new("RGBA", self.base.size)
        d = ImageDraw.Draw(fill)
        lines = []
        for feature in self.data["waterbodies"]:
            lines.extend(
                (self.ring(r), WATER, 4)
                for r in [feature["footprint_wgs84"]] + feature.get("holes_wgs84", [])
            )
        for r in self.data["buildings"] + [g for g in self.data["gates"] if "footprint_wgs84" in g]:
            role = "hero" if r.get("is_hero_landmark") else r.get("category", "gate")
            color = ROLES.get(role, ROLES["other"]) if not self.compare else "#00D0C1"
            edge = GOLD if r["geometry_source"] == "esri_z18_verified" else "white"
            ring = self.ring(r["footprint_wgs84"])
            d.polygon(ring, fill=ImageColor.getrgb(color) + (128,))
            lines.append((ring, edge, 2))
            for hole in r.get("holes_wgs84", []):
                ring = self.ring(hole)
                d.polygon(ring, fill=(0, 0, 0, 0))
                lines.append((ring, edge, 2))
        assert fill.getchannel("A").getextrema() == (0, 128)
        self.base.paste(fill, mask=fill.getchannel("A"))
        draw = ImageDraw.Draw(self.base)
        for ring, color, width in lines:
            draw.line(ring, color, width, joint="curve")
        boundary = self.ring(self.data["boundary_wgs84"])
        draw.line(boundary, INK, 8, joint="curve")
        draw.line(boundary, CYAN, 5, joint="curve")
        if self.compare:
            self.ghost()
        else:
            self.labels(draw)

    def labels(self, d):
        # Positions in the source mosaic; callouts adjacent to, not covering, roofs.
        if self.code == "henau":
            items = [
                (1595, 665, "英林讲堂"),
                (1850, 688, "北门"),
                (1758, 1312, "图书馆"),
                (1433, 1965, "行政综合楼"),
                (1312, 2340, "第一实验楼"),
                (820, 2450, "第二实验楼"),
                (2096, 2380, "繁塔楼 A–E"),
                (2600, 2685, "创新大厦"),
                (1754, 2733, "南门"),
                (2471, 1170, "东区宿舍 · 25 翼"),
                (2448, 2121, "第一餐厅"),
                (1840, 1644, "中心湖"),
                (1459, 2672, "南湖"),
                (1260, 1090, "西北组团"),
            ]
        else:
            items = [
                (1380, 2090, "图书馆"),
                (1142, 2460, "第一教学楼"),
                (1594, 2460, "第二教学楼"),
                (1100, 2760, "行政楼 · 至善楼"),
                (1695, 1872, "教学科研楼 · 博文楼"),
                (1930, 2145, "实验楼 · 知行楼"),
                (860, 2490, "第一食堂"),
                (1090, 1680, "第二食堂"),
                (1968, 1512, "第三食堂"),
                (803, 1254, "校医院 · 待核"),
                (1450, 1320, "怡苑"),
                (824, 1984, "静苑"),
                (860, 1645, "雅苑"),
                (786, 1435, "馨苑"),
                (2380, 1275, "体育训练馆"),
                (1384, 3015, "南门"),
                (1685, 1750, "在建组团 · 名称待核"),
                (2254, 1880, "建树楼候选"),
                (1760, 690, "敏苑社区"),
            ]
        for x, y, s in items:
            label(d, (x - self.crop[0], y - self.crop[1]), s)

    def ghost(self):
        v = load(SRC / "huel-zhengdong/data/buildings_v21.json")
        lon, lat = v["campus"]["lon0"], v["campus"]["lat0"]
        ghost = Image.new("RGBA", self.base.size)
        g = ImageDraw.Draw(ghost)
        rings = []
        for r in v["buildings"]:
            ring = self.ring(
                [(lon + x / (111320 * math.cos(math.radians(lat))), lat + y / 111320) for x, y in r["pts"]]
            )
            rings.append(ring + [ring[0]])
            g.polygon(ring, ImageColor.getrgb(PINK) + (128,))
        self.base.paste(ghost, mask=ghost.getchannel("A"))
        d = ImageDraw.Draw(self.base)
        for ring in rings:
            d.line(ring, "#FF96DD", 3)
        lib = self.audit["affine"]["points"][0]
        start, end = self.xy(lib["raw_wgs84"]), self.xy(lib["osm_wgs84"])
        x, y = start
        X, Y = end
        angle = math.atan2(Y - y, X - x)
        for pos in (start, end):
            d.ellipse((pos[0] - 22, pos[1] - 22, pos[0] + 22, pos[1] + 22), outline=GOLD, width=6)
        d.line([start, end], INK, 15)
        d.line([start, end], GOLD, 8)
        d.polygon(
            [end] + [(X - 48 * math.cos(angle + t), Y - 48 * math.sin(angle + t)) for t in (-0.45, 0.45)],
            GOLD,
        )
        label(d, (x, y - 142), "原始图书馆  /  WEB", "#FFA3DA", 38)
        label(d, (X, Y + 145), "图书馆  /  OSM", CYAN, 38)
        label(d, ((x + X) // 2, (y + Y) // 2), f"图书馆偏移  {lib['raw_offset_m']:.2f} m", GOLD, 42)

    def render(self):
        self.layers()
        page = Image.new("RGB", (self.w, self.h + 415), INK)
        page.paste(self.base, (0, 189))
        d = ImageDraw.Draw(page)
        name = "河南农业大学  /  龙子湖校区" if self.code == "henau" else "河南财经政法大学  /  郑东校区"
        title = "原始示意坐标与真实地理轮廓" if self.compare else "建筑轮廓核验"
        text(d, (65, 60), f"{name}     {title}", 54)
        lon, lat = self.data["origin"]
        text(
            d,
            (67, 137),
            f"WGS84   {lon:.6f}° E    {lat:.6f}° N      /      OSM Overpass WGS84  +  Esri World Imagery Z18  ({self.scale:.2f} m/px)      /      填充透明度 50%   ·   α 128",
            30,
            MUTE,
        )
        scale = round(100 / self.scale)
        x = self.w - 2 * scale - 240
        for i in range(2):
            d.rectangle(
                (x + i * scale, 85, x + (i + 1) * scale, 104),
                fill=["white", INK][i],
                outline="white",
                width=3,
            )
        for i in range(3):
            text(d, (x + i * scale, 56), str(100 * i) + (" m" if i == 2 else ""), 27, "white", "mm")
        x = self.w - 100
        d.polygon([(x, 27), (x - 29, 106), (x, 90), (x + 29, 106)], CYAN)
        text(d, (x, 136), "N", 34, "white", "mm")
        y = self.h + 239
        legend = (
            [("真实轮廓", "#00D0C1"), ("原始示意图  v21", PINK), ("图书馆偏移", GOLD)]
            if self.compare
            else [
                ("地标", ROLES["hero"]),
                ("宿舍", ROLES["dorm"]),
                ("教学及其他", ROLES["other"]),
                ("门厅", ROLES["gate"]),
            ]
        )
        legend += [("校界", CYAN), ("水域", WATER), ("OSM 轮廓", "white"), ("影像描绘", GOLD)]
        for i, (s, color) in enumerate(legend):
            x = 65 + i * ((self.w - 100) // len(legend))
            d.rectangle(
                (x, y - 14, x + 39, y + 14),
                fill=color if i < len(legend) - 4 else None,
                outline=color,
                width=4,
            )
            text(d, (x + 58, y), s, 30)
        stats = self.audit["counts"]
        summary = f"建筑 {stats['total']}    /    OSM {stats['osm_wgs84']}    /    影像描绘 {stats['esri_z18_verified']}"
        if self.code == "huel":
            a = self.audit["affine"]
            drift = self.audit["raw_drift"]
            if self.compare:
                summary = f"原始偏移   均值 {drift['mean_m']:.2f} m    /    最大 {drift['max_m']:.2f} m    /    web_buildings 控制点"
            summary += f"       ·       属性配准   {a['control_count']} 点 RMSE {a['rmse_m']:.2f} m    /    最大残差 {a['max_m']:.2f} m"
            note = (
                f"本片区 Esri Z18 呈约 27° 侧视（屋顶向北北东倾倒 ΔN≈0.5H），白框 OSM 与金框影像补绘均已统一对齐墙脚基底；东围墙已按影像拉直；鼎新楼、校医院归属待核。"
                if not self.compare
                else "洋红色为 v21 原点及局部米制轮廓回投，箭头与统计取自 web_buildings。本片区影像约 27° 侧视，真实青框对齐墙脚基底。"
            )
        else:
            note = "东区 7 组院落拆为 25 翼，9 个门厅保留 OSM 轮廓；本片区影像近正射（<5° 倾角），基底与屋顶重合。"
            summary += f"       ·       旧纬向投影在校界的最大偏差 {self.audit['projection']['max_boundary_north_delta_m']:.2f} m"
        text(d, (65, y + 70), summary, 34)
        text(
            d,
            (65, y + 134),
            note + "     © OpenStreetMap contributors  ·  Esri World Imagery",
            25,
            MUTE,
        )
        suffix = "before_vs_after" if self.compare else "sat"
        path = DEST / (self.site.replace("-", "_") + f"_{suffix}_overlay_50.png")
        page.save(path, compress_level=4)
        print(path.name, page.size, flush=True)


if __name__ == "__main__":
    reports = load(DEST / "georef_audit_report.json")["campuses"]
    for site in ("henau-longzihu", "huel-zhengdong"):
        Map(site, reports[site]).render()
    Map("huel-zhengdong", reports["huel-zhengdong"], True).render()

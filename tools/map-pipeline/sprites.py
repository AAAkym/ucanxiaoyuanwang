"""Supersampled 1x / 2x MapLibre sprite atlases with transparent gutters."""
import json
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path("public/map/sprites")
OUT.mkdir(parents=True, exist_ok=True)
S = 8
WHITE = "#FFFFFF"
INK = "#355872"


def draw(name, color):
    im = Image.new("RGBA", (40 * S, 40 * S))
    pen = ImageDraw.Draw(im)
    def points(values):
        return [round(v * S) for v in values]
    def circle(x, y, r, fill=WHITE):
        pen.ellipse(points([x-r, y-r, x+r, y+r]), fill)
    def line(*coords, width=2.5, fill=WHITE):
        pen.line(points(coords), fill, round(S * width), joint="curve")
        for x, y in (coords[:2], coords[-2:]):
            circle(x, y, width/2, fill)
    def polygon(*coords, fill=WHITE):
        pen.polygon(points(coords), fill)
    def rect(x1, y1, x2, y2, fill=WHITE, radius=1):
        pen.rounded_rectangle(points([x1, y1, x2, y2]), radius*S, fill)

    if name.startswith("pin-"):
        for r, tip, fill in ((15, 39, WHITE), (12.8, 35.5, color)):
            circle(20, 16, r, fill)
            polygon(20-r*.8, 16+r*.6, 20, tip, 20+r*.8, 16+r*.6, fill=fill)
        circle(20, 16, 5.3)
    elif name == "badge-suggestion":
        rect(1, 5, 39, 32, radius=10)
        polygon(8, 30, 8, 39, 21, 30)
        rect(3, 7, 37, 30, color, 8)
        polygon(10, 29, 10, 35, 18, 29, fill=color)
        for x in (13, 20, 27):
            circle(x, 18.5, 2)
    elif name.startswith("badge-"):
        circle(20, 20, 18)
        circle(20, 20, 16, color)
        if name == "badge-full":
            line(12, 20, 18, 26, 28, 15, width=3.5)
        elif name == "badge-partial":
            circle(20, 20, 9.5)
            pen.pieslice(points([13, 13, 27, 27]), -90, 90, color)
        elif name == "badge-uncovered":
            line(14, 14, 26, 26, width=3.5)
            line(14, 26, 26, 14, width=3.5)
        elif name == "badge-unknown":
            pen.arc(points([13, 9, 27, 22]), 186, 435, WHITE, 3*S)
            line(22, 20, 20, 22, 20, 23, width=3)
            circle(20, 28, 1.9)
        else:
            line(12, 20, 28, 20, width=3.5)
    else:
        circle(20, 20, 18, "#B8CED7")
        circle(20, 20, 16.5)
        if name == "icon-gate":
            rect(10, 14, 30, 17, INK)
            rect(13, 10, 27, 13, INK)
            for x in (13, 24):
                rect(x, 16, x+3, 29, INK)
        if name == "icon-library":
            polygon(8, 16, 20, 9, 32, 16, fill=INK)
            for x in (13, 20, 27):
                line(x, 19, x, 25, fill=INK)
            line(10, 29, 30, 29, fill=INK)
        if name == "icon-dorm":
            rect(12, 10, 28, 30, INK)
            for x in (15, 22):
                for y in (13, 19):
                    rect(x, y, x+3, y+3, radius=0)
            rect(18, 25, 22, 30, radius=0)
        if name == "icon-sport":
            rect(8, 12, 32, 28, INK, 8)
            rect(10, 14, 30, 26, WHITE, 6)
            rect(12, 16, 28, 24, "#10B981", 4)
            line(20, 16, 20, 24, fill=WHITE, width=1.5)
    return im


palette = {
    "pin-campus-unicom": "#E60012", "pin-campus-pending": "#56758F",
    "badge-full": "#10B981", "badge-partial": "#F59E0B", "badge-uncovered": "#EF4444",
    "badge-unknown": "#3B82F6", "badge-outofscope": "#9CA3AF", "badge-suggestion": "#F97316",
    "icon-gate": INK, "icon-library": INK, "icon-dorm": INK, "icon-sport": INK,
}
for ratio, suffix in [(1, ""), (2, "@2x")]:
    side = ratio * 40
    sheet = Image.new("RGBA", (side * 4, side * 3))
    manifest = {}
    for index, (name, color) in enumerate(palette.items()):
        x, y = index % 4 * side, index // 4 * side
        sheet.paste(draw(name, color).resize((side, side), Image.Resampling.LANCZOS), (x, y))
        manifest[name] = dict(x=x, y=y, width=side, height=side, pixelRatio=ratio)
    sheet.save(OUT / f"campus-sprite{suffix}.png")
    (OUT / f"campus-sprite{suffix}.json").write_text(json.dumps(manifest, indent=2) + "\n")

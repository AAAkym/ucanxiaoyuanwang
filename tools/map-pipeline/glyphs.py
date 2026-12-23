"""MapLibre glyph PBFs, 24 px/em, radius 8, border 3, rendered at 4x."""
from collections import defaultdict
from pathlib import Path
import json
import sys
import unicodedata

import freetype as ft
import numpy as np
from fontTools import subset
from fontTools.ttLib import TTFont
from scipy.ndimage import distance_transform_edt as edt

ROOT = Path("public/map")
FONTS = Path("/usr/share/fonts")
HAN = FONTS / "adobe-source-han-sans/SourceHanSansCN-Regular.otf"
SCALE = 4


def varint(n):
    result = bytearray()
    while n >= 128:
        result.append((n & 127) | 128)
        n >>= 7
    result.append(n)
    return bytes(result)


def field(tag, value):
    if isinstance(value, int):
        return varint(tag << 3) + varint(value)
    return varint((tag << 3) | 2) + varint(len(value)) + value


def glyph(face, cp):
    face.load_char(cp, ft.FT_LOAD_RENDER | ft.FT_LOAD_NO_HINTING)
    slot = face.glyph
    b = slot.bitmap
    left = slot.bitmap_left // SCALE
    top = -(-slot.bitmap_top // SCALE)
    x = slot.bitmap_left - left * SCALE
    y = top * SCALE - slot.bitmap_top
    w = (x + b.width + SCALE - 1) // SCALE
    h = (y + b.rows + SCALE - 1) // SCALE
    mask = np.zeros(((h + 6) * SCALE, (w + 6) * SCALE), dtype=bool)
    if b.width and b.rows:
        x += 3 * SCALE
        y += 3 * SCALE
        pixels = np.frombuffer(bytes(b.buffer), dtype=np.uint8).reshape(b.rows, b.pitch)
        mask[y:y + b.rows, x:x + b.width] = pixels[:, :b.width] >= 128
    if mask.any():
        distance = (edt(mask) - edt(~mask)) / SCALE
        sdf = distance.reshape(h + 6, SCALE, w + 6, SCALE).mean(axis=(1, 3))
        bitmap = np.clip(np.rint(255 * (0.75 + sdf / 8)), 0, 255).astype("u1").tobytes()
    else:
        bitmap = bytes((w + 6) * (h + 6))
    advance = max(0, round(slot.advance.x / (64 * SCALE)))
    # MapLibre server glyphs use an origin roughly 27 pixels above baseline.
    def signed(n):
        return (n << 1) ^ (n >> 31)
    return (field(1, cp) + field(2, bitmap) + field(3, w) + field(4, h)
            + field(5, signed(left)) + field(6, signed(top - 27)) + field(7, advance))


def build(weight, codes, extra, credits):
    stack = "Noto Sans " + weight
    folder = ROOT / "glyphs" / stack
    folder.mkdir(exist_ok=True, parents=True)
    paths = [FONTS / f"noto/NotoSans-{weight}.ttf",
             HAN.with_name(f"SourceHanSansCN-{weight}.otf"),
             FONTS / f"noto-cjk/NotoSansCJK-{weight}.ttc"]
    paths += [FONTS / f"noto/Noto{name}-Regular.ttf" for name in (
        "SansSymbols", "SansSymbols2", "SansArabic", "SansDevanagari", "SansBengali",
        "SansSinhala", "SansThai", "SansLao", "SerifTibetan", "SansMyanmar", "SansKhmer")]
    paths.append(extra)
    faces = []
    for path in paths:
        face = ft.Face(str(path))
        face.set_pixel_sizes(0, 24 * SCALE)
        faces.append(face)
        with TTFont(path, fontNumber=0, lazy=True) as font:
            credits.add(font["name"].getDebugName(0))
    ranges = defaultdict(bytearray)
    count = 0
    missing = []
    for cp in sorted(codes):
        if unicodedata.category(chr(cp)) in {"Cc", "Cn"}:
            continue
        face = next((f for f in faces if f.get_char_index(cp)), None)
        if face:
            ranges[cp // 256].extend(field(3, glyph(face, cp)))
            count += 1
        elif cp in required:
            missing.append(chr(cp))
    if missing:
        raise ValueError(f"Unmapped label characters: {missing}")
    for group, data in ranges.items():
        label = f"{group * 256}-{group * 256 + 255}"
        pbf = field(1, field(1, stack.encode()) + field(2, label.encode()) + data)
        (folder / f"{label}.pbf").write_bytes(pbf)
    for previous in folder.glob('[0-9]*-[0-9]*.pbf'):
        if int(previous.stem.split('-')[0]) // 256 not in ranges:
            previous.unlink()
    return {"glyphs": count, "ranges": len(ranges)}


def webfont(codes, folder):
    # Rename the derived font to comply with the OFL reserved name.
    font = TTFont(HAN)
    options = subset.Options()
    options.name_IDs += [13, 14]
    operation = subset.Subsetter(options)
    operation.populate(unicodes=codes)
    operation.subset(font)
    for record in font["name"].names:
        if record.nameID in (1, 3, 4, 6, 16):
            record.string = "CampusHan-Regular".encode(record.getEncoding())
    cff = font["CFF "].cff
    cff.fontNames = ["CampusHan-Regular"]
    cff.topDictIndex[0].FamilyName = "CampusHan"
    cff.topDictIndex[0].FullName = "CampusHan Regular"
    font.flavor = "woff2"
    font.save(folder / "CampusHan-Regular.woff2")


if __name__ == "__main__":
    required = set(map(ord, Path(sys.argv[1]).read_text()))
    codes = required.copy()
    for block in (0, 1, 2, 3, 4, 30, 32, 33, 34, 36, 37, 38, 39, 48, 49, 254, 255):
        codes.update(range(block * 256, block * 256 + 256))
    # Also cover standard simplified Chinese outside today's label inventory.
    for row in range(0xb0, 0xf8):
        for col in range(0xa1, 0xff):
            codes.update(map(ord, bytes([row, col]).decode("gb2312", "ignore")))
    credits = set()
    summary = {w: build(w, codes, sys.argv[2], credits) for w in ("Regular", "Medium")}
    folder = ROOT / "fonts"
    folder.mkdir(exist_ok=True)
    webfont(codes, folder)
    ofl = Path("/usr/share/licenses/adobe-source-han-sans-cn-fonts/LICENSE.txt").read_text()
    (folder / "OFL.txt").write_text("Derived glyph and font subsets of Noto, Plangothic and Source Han Sans.\n"
                                     + "\n".join(sorted(credits)) + "\n\n" + ofl)
    (folder / "inventory.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)

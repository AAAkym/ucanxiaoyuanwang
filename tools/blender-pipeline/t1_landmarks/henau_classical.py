"""Longzihu masonry details, in edge-local metres (right, inward, up).

The common Hero exporter owns UVs, Cycles/OIDN, preview/contact sheets and
Draco. Only the neutral stone palette, entrance axes and roof forms differ.
"""

import sys
from math import cos, pi, sin
from pathlib import Path

import bpy
import numpy as np
from campus_hero import (
    CURTAIN,
    EQUIP,
    GLASS,
    GRAY,
    LIME,
    PALETTE,
    PLINTH,
    ROOF,
    STEEL,
    TRIM,
    Hero,
    export,
    preview,
    zx,
)
from henau_audit import QA, ROWS, SITE, audit, photo
from mathutils import Vector

SLATE = ROOF


def run(script, design):
    key = Path(script).stem.removeprefix("henau_")
    entry = audit()[key]
    proof = "--proof" in sys.argv
    qa = QA / Path(script).stem
    if proof:
        qa /= "proof"
    qa.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    g = Hero(ROWS[entry["id"]], photo(entry["shot"], qa), qa)
    g.key = key
    g.edge(entry["front"])
    _x, _y, c, s, _ = g.basis
    g.facing = Vector((s, -c, 0))
    w, h = bpy.data.images.load(str(g.photo)).size[:]
    f, u, v = entry["pixels"]
    g.cam = (
        Vector(entry["eye"]),
        Vector(entry["aim"]),
        36 * f / w,
        0.5 - u / w,
        (v - h * 0.5) / w,
    )
    design(g)
    # Zhixing's shared module globals are local to this Blender process.
    zx.SITE, zx.QA, zx.CENTER = SITE, qa, g.center
    zx.ORIGIN, zx.ROT = np.zeros(2), np.eye(2)
    zx.PALETTE = dict(PALETTE)
    for name, hexcode in {
        "WALL_LIMESTONE": "DDCEB9",
        "TRIM_STONE": "F6EDDA",
        "WALL_REDBRICK": "91462F",
        "ROOF_CONCRETE": "42434E",
        "GLASS_WINDOW": "304656",
        "GLASS_CURTAIN": "193344",
        "PLINTH_DARK": "998B7A",
        "WALL_GRAY_STONE": "BCAB97",
    }.items():
        mat = "MAT_" + name
        zx.PALETTE[mat] = (hexcode, *PALETTE[mat][1:])
    obj, mats = g.object()
    obj["detailStatus"] = "外观按实拍拟合，尺寸及遮挡处细节待核"
    obj["frontNormalENU"] = [float(s), float(-c)]
    obj["sectionPlateM"] = g.h + 0.18
    assert len(obj.data.loop_triangles) <= 25000
    sc = zx.cycles()
    if not proof:
        sc.world = bpy.data.worlds.new("AO")
        sc.world.light_settings.distance = 2.35
        zx.bake(sc, obj, mats)
        export(g, obj)
    preview(g, sc, obj, proof)
    print("T1_OK", g.id, flush=True)


def shaft(g, x, y, z, t, r, segments=8):
    # Attic base and a tapered shaft, echinus and square abacus
    g.box(TRIM, x, y, z, 2.65 * r, 2.65 * r, 0.56 * r, "flrbt")
    g.ring(LIME, x, y, z + 0.56 * r, 1.28 * r, r, 0.55 * r, segments)
    g.ring(TRIM, x, y, z + 1.11 * r, r, 0.84 * r, t - z - 2.38 * r, segments)
    g.ring(LIME, x, y, t - 1.27 * r, 0.84 * r, 1.32 * r, 0.76 * r, segments)
    g.box(TRIM, x, y, t - 0.51 * r, 2.8 * r, 2.8 * r, 0.51 * r, "flrbu")


def arch(g, x, y, z, r, band, depth, n=10, mat=TRIM):
    # Intrados, projecting archivolt and extrados.
    def pt(i, a, b):
        t = pi * i / n
        return x + a * cos(t), b, z + a * sin(t)

    for i in range(n):
        j = i + 1
        g.face(mat, pt(i, r, y), pt(i, r + band, y), pt(j, r + band, y), pt(j, r, y))
        g.face(mat, pt(i, r, y), pt(j, r, y), pt(j, r, y + depth), pt(i, r, y + depth))
        g.face(
            mat,
            pt(j, r + band, y),
            pt(i, r + band, y),
            pt(i, r + band, y + depth),
            pt(j, r + band, y + depth),
        )


def opening(
    g, x, w, z, t, wall=LIME, arched=False, rich=False, depth=0.22, glass=GLASS
):
    """One cut opening and its returns. The caller fills adjacent spandrels."""
    l, r = x - w / 2, x + w / 2
    spring = t - w / 2 if arched else t
    g.side(wall, l, 0, depth, z, spring)
    g.side(wall, r, depth, 0, z, spring)
    g.deck(TRIM, l, r, 0, depth, z)
    g.plane(glass, l, r, depth, z, spring)
    if arched:
        n = 8 if rich else 5

        def pt(i, y):
            return (
                x + w * 0.5 * cos(pi * i / n),
                y,
                spring + w * 0.5 * sin(pi * i / n),
            )

        for i in range(n):
            a, b = pt(i, 0), pt(i + 1, 0)
            g.face(wall, a, b, pt(i + 1, depth), pt(i, depth))
            g.face(glass, (x, depth, spring), pt(i, depth), pt(i + 1, depth))
            # End at a continuous horizontal lintel slightly above the arc.
            g.face(wall, b, a, (a[0], 0, t + 0.035), (b[0], 0, t + 0.035))
        if rich:
            arch(g, x, -0.17, spring, w / 2, 0.16, 0.17, n)
    else:
        g.deck(wall, r, l, 0, depth, t)
    if rich:
        for u in (l - 0.08, r + 0.08):
            g.box(TRIM, u, -0.074, z - 0.1, 0.16, 0.18, spring - z + 0.1, "flr")
        g.box(TRIM, x, -0.11, z - 0.16, w + 0.55, 0.38, 0.17, "flrtu")
        if not arched:
            g.box(TRIM, x, -0.10, t, w + 0.4, 0.22, 0.12, "flrtu")
        for k in range(max(1, round((spring - z) / 1.8))):
            g.box(
                STEEL,
                x,
                depth - 0.061,
                z + (spring - z) * (k + 0.5) / max(1, round((spring - z) / 1.8)),
                w,
                0.08,
                0.079,
                "ftu",
            )
    g.box(STEEL, x, depth - 0.047, z, 0.08, 0.089, spring - z, "flr")
    return t + (0.035 if arched else 0)


def bays(g, a, b, count, registers, wall=LIME, ratio=0.51, rich=False, pier=False):
    """Recessed window stacks. Stone mullions subdivide the tall piano nobile."""
    pitch = (b - a) / count
    prev = a
    for j in range(count):
        x = a + pitch * (j + 0.5)
        w = pitch * ratio
        l, r = x - w / 2, x + w / 2
        g.strip(wall, prev, l, 0, 0, g.h)
        base = 0
        for z, t, arc in registers:
            g.strip(wall, l, r, 0, base, z)
            base = opening(g, x, w, z, t, wall, arc, rich and t > 6)
        g.strip(wall, l, r, 0, base, g.h)
        prev = r
        if pier and j:
            u = x - pitch / 2
            g.box(TRIM, u, -0.17, 5.0, 0.72, 0.42, g.h - 5.6, "flr")
            for h in [5, g.h - 1.0]:
                g.box(TRIM, u, -0.25, h, 1.05, 0.54, 0.39, "flrtu")
    g.strip(wall, prev, b, 0, 0, g.h)


def simple(g, a, b, n=4, spacing=4.7, wall=LIME, base=0):
    if b - a < 3:
        g.strip(wall, a, b, 0, 0, g.h)
        return
    dz = (g.h - base - 0.55) / n
    regs = [(base + (i + 0.22) * dz, base + (i + 0.80) * dz, False) for i in range(n)]
    bays(g, a, b, max(1, round((b - a) / spacing)), regs, wall, 0.44)


def ledges(g, w, heights=(), base=True):
    bands = [(g.h - 0.72, 0.24, 0.31), (g.h - 0.24, 0.42, 0.57)]
    if base:
        bands.append((0, 0.62, 0.16))
    for z, h, d in bands + [(u - 0.16, 0.32, 0.38) for u in heights]:
        g.box(
            PLINTH if z == 0 else TRIM,
            w * 0.5,
            -d / 2 + 0.01,
            z,
            w + d * 0.36,
            d,
            h,
            "flrtu",
        )


def plate(g, shape=None):
    g.frame()
    shape = g.plan if shape is None else shape
    g.risers(LIME, shape, g.h, g.h + 0.18)
    g.surface(GRAY, shape, g.h + 0.18)


def hip(g, x, y, w, d, z, h, ix=None, iy=None):
    """Slate hip or truncated mansard with a standing seam cap."""
    ix = min(w, d) * 0.46 if ix is None else ix
    iy = min(w, d) * 0.46 if iy is None else iy
    assert 2 * ix < w and 2 * iy < d

    def ring(a, b, t):
        return [
            (x + i * a, y + j * b, t) for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ]

    bot = ring(w / 2, d / 2, z)
    top = ring(w / 2 - ix, d / 2 - iy, z + h)
    for i in range(4):
        g.face(SLATE, bot[i - 1], bot[i], top[i], top[i - 1])
    g.face(SLATE, *top)
    g.face(SLATE, *bot[::-1])
    if ix > w * 0.25 or iy > d * 0.25:
        g.box(STEEL, x, y, z + h, w - ix * 2 + 0.19, d - iy * 2 + 0.19, 0.12, "flrbt")


def gable(g, x, y, z, w, h, d=1.7, ornament=True):
    a, b = x - w / 2, x + w / 2
    for v, back in [(y, False), (y + d, True)]:
        tri = [(a, v, z), (b, v, z), (x, v, z + h)]
        g.face(LIME, *(tri[::-1] if back else tri))
    for i, j, u, v in [(a, x, z, z + h), (x, b, z + h, z)]:
        g.face(SLATE, (i, y, u), (j, y, v), (j, y + d, v), (i, y + d, u))
        for dz, off, th in (
            [(0, 0.5, 0.41), (-0.62, 0.24, 0.17)] if ornament else [(0, 0.18, 0.15)]
        ):
            # Offset rake mouldings have mitred ends at the apex.
            lo, hi = y - off, y + 0.035
            p = [
                (i, lo, u + dz),
                (j, lo, v + dz),
                (j, lo, v + dz + th),
                (i, lo, u + dz + th),
            ]
            g.face(TRIM, *p)
            g.face(TRIM, p[3], p[2], (j, hi, v + dz + th), (i, hi, u + dz + th))
            g.face(GRAY, p[1], p[0], (i, hi, u + dz), (j, hi, v + dz))
    if ornament:
        g.box(TRIM, x, y + d / 2 - 0.24, z - 0.53, w + 0.76, d + 0.58, 0.57)
        g.box(LIME, x, y + d / 2, z - 1.11, w - 0.4, d, 0.61)
        g.box(TRIM, x, y + d / 2 - 0.18, z - 1.42, w + 0.25, d + 0.42, 0.33)
        # Low-relief central rosette and paired foliate scrolls.
        for j in range(-6, 7):
            r = (1 - abs(j) / 9) * min(0.65, h * 0.122)
            u = x + j * w * 0.042
            t = z + h * 0.33 - abs(j) * h * 0.03
            for i in range(8):
                a, b = i * pi / 4, (i + 1) * pi / 4
                g.face(
                    TRIM,
                    (u, y - 0.23, t),
                    (u + r * cos(a), y - 0.014, t + r * sin(a)),
                    (u + r * cos(b), y - 0.014, t + r * sin(b)),
                )


def dormers(g, start, end, n, z, y=2.0, w=2.45):
    for x in np.linspace(start, end, n):
        g.box(LIME, x, y + 2, z, w, 4, 2.23, "flrt")
        g.box(CURTAIN, x, y - 0.04, z + 0.1, w * 0.57, 0.105, 1.93, "flr")
        g.box(TRIM, x, y - 0.15, z, w + 0.23, 0.43, 0.18, "flrt")
        g.box(EQUIP, x, y - 0.14, z + 0.15, 0.09, 0.12, 1.86, "flr")
        gable(g, x, y - 0.21, z + 2.21, w + 0.44, 0.73, 4.25, False)


def portal(g, x, w, depth=4.1, paired=True, archway=True):
    """A deep glazed entrance, full colonnade, steps, frieze and tympanum."""
    h = g.h
    _a, _b = x - w / 2, x + w / 2
    center = min(8, w * 0.32)
    g.strip(LIME, x - center / 2, x + center / 2, 0, 0, 1.05)
    for sign in [-1, 1]:
        u = x + sign * (w + center) * 0.25
        span = (w - center) * 0.5
        bays(
            g,
            u - span / 2,
            u + span / 2,
            2,
            [(1.48, 4.14, False), (5.08, h - 2.23, False)],
            ratio=0.37,
        )
    top = opening(g, x, center, 1.05, h - 2, LIME, archway, True, 0.24, CURTAIN)
    g.strip(LIME, x - center * 0.5, x + center * 0.5, 0, top, h)
    for j in [-1, 1]:
        g.box(STEEL, x + center * 0.26 * j, 0.135, 1.05, 0.12, 0.19, h - 6, "flr")
        g.box(TRIM, x + center * 0.42 * j, -0.32, 1.05, 0.38, 0.78, h - 6.2, "flr")
    g.box(TRIM, x, -0.22, 4.82, center + 0.8, 0.56, 0.42)
    g.box(GRAY, x, -depth / 2, 0, w + 0.65, depth + 0.05, 1.05)
    for i in range(7):
        g.box(
            PLINTH,
            x,
            -depth - 0.2 - 0.4 * i,
            0,
            w * 0.65 + 0.28 * i,
            0.41,
            1.05 - i * 0.15,
            "flrt",
        )
    g.box(TRIM, x, -depth / 2, h - 0.81, w + 0.64, depth + 0.1, 1.03)
    for sign in [-1, 1]:
        for offset in [0.235, 0.415] if paired else [0.155, 0.31, 0.443]:
            for delta in [-0.87, 0.87] if paired else [0]:
                shaft(
                    g,
                    x + sign * (offset * w + delta),
                    -depth + 1.14,
                    1.05,
                    h - 0.81,
                    0.68,
                    12,
                )
    gable(g, x, -depth - 0.16, h + 1.57, w + 1.1, w * 0.217, depth + 2.1)


def cupola(g, x, y, z, r, drum, spire, segments=24):
    """Drum with alternating glazing, raised ribs, oculi and lantern."""
    for m, a, b, h in [
        (TRIM, 1.11, 1.11, 0.48),
        (LIME, 1.11, 0.97, 0.44),
        (LIME, 0.97, 0.97, drum),
        (TRIM, 0.98, 1.06, 0.56),
        (LIME, 1.06, 1.06, 0.56),
        (TRIM, 1.09, 1.09, 0.34),
    ]:
        g.ring(m, x, y, z, a * r, b * r, h, segments)
        z += h
    g.ring(TRIM, x, y, z, 1.09 * r, 0, 0, segments)
    basis = g.basis
    for i in range(segments):
        t = (i + 0.5) * 2 * pi / segments
        c, s = cos(t), sin(t)
        g.frame(x + c * r * 0.966, y + s * r * 0.966, -s, c)
        u = r * pi / segments * 0.62
        g.box(GLASS, 0, -0.02, z - drum - 1.21, 2 * u, 0.12, drum - 0.65, "flr")
        g.box(TRIM, 0, -0.091, z - drum - 1.21, 0.095, 0.16, drum - 0.65, "flr")
        if i % 2 == 0:
            shaft(g, -u * 1.5, -0.22, z - drum - 1.44, z - 1.46, 0.28)
        g.basis = basis
    rise = r * 0.85
    for j in range(8):
        a, b = j * pi / 18, (j + 1) * pi / 18
        g.ring(
            SLATE,
            x,
            y,
            z + rise * sin(a),
            r * cos(a),
            r * cos(b),
            rise * (sin(b) - sin(a)),
            segments,
        )
        for i in range(0, segments, 2):
            t = i * 2 * pi / segments
            g.frame(x, y, cos(t), sin(t))
            g.face(
                GRAY,
                ((r + 0.12) * cos(a), -0.084, z + (rise + 0.12) * sin(a)),
                ((r + 0.12) * cos(a), 0.084, z + (rise + 0.12) * sin(a)),
                ((r + 0.12) * cos(b), 0.084, z + (rise + 0.12) * sin(b)),
                ((r + 0.12) * cos(b), -0.084, z + (rise + 0.12) * sin(b)),
            )
            g.basis = basis
    for i in range(1, segments, 2):
        t = i * 2 * pi / segments
        g.frame(x + r * 0.966 * cos(t), y + r * 0.966 * sin(t), -sin(t), cos(t))
        for j in range(10):

            def eye(k, d, off):
                a = k * pi / 5
                return d * cos(a), off + 0.34 * d * sin(a), z + rise * 0.29 + d * sin(a)

            g.face(
                TRIM,
                eye(j, 0.49, -0.14),
                eye(j, 0.71, -0.15),
                eye(j + 1, 0.71, -0.15),
                eye(j + 1, 0.49, -0.14),
            )
            g.face(
                CURTAIN,
                (0, -0.12, z + rise * 0.29),
                eye(j, 0.5, -0.13),
                eye(j + 1, 0.5, -0.13),
            )
        g.basis = basis
    z += rise * sin(8 * pi / 18)
    for mat, a, b, h in [
        (TRIM, 0.215, 0.21, 0.65),
        (GLASS, 0.166, 0.166, 2.1),
        (TRIM, 0.19, 0.19, 0.42),
        (SLATE, 0.19, 0.065, 1.5),
        (TRIM, 0.064, 0.025, 1.2),
        (STEEL, 0.019, 0, spire),
    ]:
        g.ring(mat, x, y, z, r * a, r * b, h, 12)
        if mat == GLASS:
            for i in range(8):
                g.ring(
                    TRIM,
                    x + r * a * cos(i * pi / 4),
                    y + r * a * sin(i * pi / 4),
                    z,
                    0.18,
                    0.18,
                    h,
                    6,
                )
        z += h


def arcade(g, a, b, h, n, depth=4):
    """An open gallery between wings. No wall or slab through the arches."""
    length = g.along(np.array(a) - g.center, np.array(b) - g.center)
    pitch = length / n
    radius = pitch * 0.5 - 0.56
    spring = h - radius - 1.6
    g.box(GRAY, length / 2, depth / 2, 0, length, depth, 0.75)
    g.box(TRIM, length / 2, depth / 2, h - 1.25, length, depth, 1.28)
    g.box(LIME, length / 2, depth / 2, h + 0.03, length, depth, 0.69)
    g.box(TRIM, length / 2, depth / 2, h + 0.72, length + 0.1, depth + 0.6, 0.24)
    for i in range(n + 1):
        x = i * pitch
        for y in [0.68, depth - 0.68]:
            g.box(LIME, x, y, 0.75, 1.62, 1.62, 1.1)
            shaft(g, x, y, 1.85, spring, 0.59)
    for i in range(n):
        x = (i + 0.5) * pitch
        for y in [0, depth - 0.48]:
            arch(g, x, y, spring, radius, 0.55, 0.48, 12)
            for j in range(12):

                def p(j, x=x, y=y):
                    t = pi * j / 12
                    return x + radius * cos(t), y + 0.13, spring + radius * sin(t)

                u, v = p(j), p(j + 1)
                g.face(LIME, v, u, (u[0], u[1], h - 1.24), (v[0], v[1], h - 1.24))

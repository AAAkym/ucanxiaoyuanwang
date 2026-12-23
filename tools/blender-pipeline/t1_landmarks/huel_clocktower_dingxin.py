"""Dingxin Innovation Center, HUEL Zhengdong. Metres in site ENU, Z up.

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/huel_clocktower_dingxin.py

-- --study skips baking and publishing. The Z18 ground outlines, including B's
open court, are authoritative. Facades, tower, stair and service volumes are
architectural reconstructions from clocktower.jpg and dingxin_official.jpg.
"""

import ctypes as ct
import json
import math
import struct
import subprocess
import sys
from itertools import pairwise
from math import cos, pi, radians, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
QA = ROOT / "tools/blender-pipeline/.qa/t1/huel_clocktower_dingxin"
QA.mkdir(parents=True, exist_ok=True)
# Use the pipeline venv for GEOS, as in common.py. No downloads at build time.
sys.path.append(
    str(Path(__file__).resolve().parents[1] / ".venv/lib/python3.13/site-packages")
)
from shapely import Polygon, multipoints, polygons, union_all

OUT = ROOT / "public/assets/models/landmarks"
PHOTO = ROOT / "private/campus-sources/huel-zhengdong/realphotos/clocktower.jpg"
AUDIT = ROOT / "public/verification/pos_audit/huel_dingxin_z18.png"
SITE = json.loads((ROOT / "data/spatial/campuses/huel-zhengdong.json").read_text())
EAST, WEST, SOUTH = ("huel-bldg-central-" + k for k in ("ne", "w", "se"))
BLDG = {b["building_id"]: b for b in SITE["buildings"]}
BUDGET = {EAST: (1_800_000, 18_000, 7), WEST: (1_500_000, 16_000, 6)}
DECK = 5.45
# Centre of the tower plan's local bounding rectangle. Local -Y points out.
TOWER = (96.5, 350.5)
BEARING = 315
DIAL_ANGLE = radians(180 - BEARING)
RED, IVORY, GREY, CREAM, GLASS, METAL, ROOF = range(7)


FINISH = [
    ("MAT_WALL_REDBRICK", "B2543B", 0.84, 0.0),
    ("MAT_TRIM_STONE", "F6F2EA", 0.76, 0.0),
    ("MAT_WALL_GRAY_STONE", "797B7D", 0.85, 0.0),
    ("MAT_WALL_CREAM_PLASTER", "E8E3D9", 0.8, 0.0),
    ("MAT_GLASS_CURTAIN", "446278", 0.12, 0.48),
    ("MAT_METAL_DARK", "353E47", 0.36, 0.74),
    ("MAT_ROOF_CONCRETE", "BCB9B3", 0.9, 0.0),
]
STUDY = "--study" in sys.argv
verts, faces, fmats, alpha = [], [], [], []
basis = (0, 0, 1, 0)


def frame(x=0, y=0, a=0):
    global basis
    basis = (x, y, cos(a), sin(a))


def xyz(x, y, z):
    a, b, c, s = basis
    return (a + c * x - s * y, b + s * x + c * y, z)


def face(m, *pts, opacity=1.0):
    faces.append(tuple(range(len(verts), len(verts) + len(pts))))
    verts.extend(xyz(*p) for p in pts)
    fmats.append(m)
    alpha.extend([opacity] * len(pts))


def panel(m, a, b, y, z, h, opacity=1.0):
    face(m, (a, y, z), (b, y, z), (b, y, h), (a, y, h), opacity=opacity)


def box(m, a, b, y, Y, z, Z, sides="flrbut"):
    assert b > a and Y > y and Z > z, (a, b, y, Y, z, Z)
    if "f" in sides:
        panel(m, a, b, y, z, Z)
    if "b" in sides:
        panel(m, b, a, Y, z, Z)
    if "l" in sides:
        face(m, (a, Y, z), (a, y, z), (a, y, Z), (a, Y, Z))
    if "r" in sides:
        face(m, (b, y, z), (b, Y, z), (b, Y, Z), (b, y, Z))
    if "t" in sides:
        face(m, (a, y, Z), (b, y, Z), (b, Y, Z), (a, Y, Z))
    if "u" in sides:
        face(m, (b, y, z), (a, y, z), (a, Y, z), (b, Y, z))


def prism(m, plan, z, Z, caps="tb"):
    # CCW plan. The top can be raked.
    lower = [(x, y, z) for x, y in plan]
    upper = [(x, y, Z if not callable(Z) else Z(x, y)) for x, y in plan]
    if "t" in caps:
        face(m, *upper)
    if "b" in caps:
        face(m, *reversed(lower))
    for i in range(len(plan)):
        face(m, lower[i - 1], lower[i], upper[i], upper[i - 1])


def stick(m, start, end, w, d=None, caps=False):
    p, q = Vector(start), Vector(end)
    v = (q - p).normalized()
    a = v.cross(Vector((0, 1, 0) if abs(v.y) < 0.95 else (1, 0, 0))).normalized()
    b = v.cross(a) * (d or w) * 0.5
    a *= w * 0.5
    s = [p - a - b, p + a - b, p + a + b, p - a + b]
    e = [i + q - p for i in s]
    for i in range(4):
        face(m, s[i - 1], s[i], e[i], e[i - 1])
    if caps:
        face(m, *e)
        face(m, *reversed(s))


def parapet(m, plan, z, h=0.48, w=0.19):
    for i, (x, y) in enumerate(plan):
        a, b = plan[i - 1]
        stick(m, (a, b, z + h * 0.5), (x, y, z + h * 0.5), h, w, True)


def railing(a, b, y, z):
    n = math.ceil((b - a) / 1.35)
    for x in np.linspace(a, b, n + 1):
        box(METAL, x - 0.023, x + 0.023, y - 0.026, y + 0.026, z, z + 0.98, "flrb")
    for x in np.linspace(a, b, n, endpoint=False):
        panel(GLASS, x + 0.038, x + (b - a) / n - 0.038, y, z + 0.12, z + 0.94, 0.25)
    box(METAL, a, b, y - 0.04, y + 0.04, z + 0.96, z + 1.016)
    box(METAL, a, b, y - 0.03, y + 0.03, z + 0.095, z + 0.13)


def curtain(a, b, y, z, Z, n, levels=(), door=False):
    """Captured mullion curtain wall, viewed toward local +Y."""
    panel(GLASS, a, b, y, z, Z)
    for x in np.linspace(a + 0.045, b - 0.045, n + 1):
        box(METAL, x - 0.035, x + 0.035, y - 0.10, y + 0.008, z, Z, "flr")
    for h in (z + 0.042, *levels, Z - 0.042):
        box(METAL, a, b, y - 0.105, y, h - 0.036, h + 0.036, "ftu")
    if door:
        c = (a + b) / 2
        for x in [c - 0.11, c + 0.11]:
            box(CREAM, x - 0.024, x + 0.024, y - 0.17, y - 0.108, z + 0.65, z + 1.5)
            for h in [z + 0.69, z + 1.46]:
                box(METAL, x - 0.024, x + 0.024, y - 0.12, y, h, h + 0.04)


def set_edge(p, q):
    """Frame along a counterclockwise edge, so +Y is always inward."""
    frame(*p, math.atan2(q[1] - p[1], q[0] - p[0]))
    return math.dist(p, q)


def ring(key):
    outline = BLDG[key]["footprint_enu"]
    assert outline[0] == outline[-1] and not Polygon(outline).exterior.is_ccw
    return outline[:-1]


def slab(m, plan, lo, hi):
    frame()
    prism(m, plan if Polygon(plan).exterior.is_ccw else plan[::-1], lo, hi)


def auditorium():
    nw, notch, up, ne, se, sw = ring(EAST)
    slab(GREY, ring(EAST), -0.30, 0.06)
    slab(CREAM, ring(EAST), 0.06, 0.48)
    inset = Polygon(ring(EAST)).buffer(-1.12, join_style="mitre")
    slab(CREAM, list(inset.exterior.coords)[:-1], 0.48, 4.84)
    slab(CREAM, ring(EAST), 4.84, DECK)
    for a, b in [(nw, sw), (up, notch)]:
        length = set_edge(a, b)
        panel(CREAM, 0, length, 0, 0.48, 4.84)
    length = set_edge(sw, se)
    panel(CREAM, 0, length, 0, 4.2, 4.84)
    start = 0
    for x in (10, 34, 58):
        box(CREAM, start, x, 0, 0.78, 0.48, 4.2, "flr")
        panel(CREAM, x, x + 4.8, 0, 0.48, 0.94)
        curtain(x, x + 4.8, 0.73, 0.94, 4.2, 4, [3.35])
        box(IVORY, x - 0.26, x + 5.06, 0.03, 0.81, 4.03, 4.2)
        box(IVORY, x, x + 4.8, 0.01, 0.75, 0.94, 1.05)
        start = x + 4.8
    box(CREAM, start, length, 0, 0.78, 0.48, 4.2, "flr")
    # The west comb splays back towards the NE at the north end. The slots
    # open onto the elevated foyer, in the direction of the plaza.
    frame(sw[0] + 1.15, sw[1] + 5.0, radians(-104))
    p, r = (xyz(u, 1.46, 0)[:2] for u in (-29, 0))

    rows = [
        (DECK, 9.84, [(-21.65, -4.43), (-4.43, -3.62), (-1.93, -1.15), (-26.4, -25.6)]),
        (
            9.84,
            13.72,
            [
                (-25, -24.2),
                (-22.5, -21.7),
                (-18.6, -17.84),
                (-7.22, -6.39),
                (-4.43, -3.62),
                (-1.93, -1.15),
            ],
        ),
        (
            13.72,
            17.46,
            [
                (-27.95, -27.18),
                (-23.15, -22.4),
                (-19.4, -18.58),
                (-16.0, -15.24),
                (-9.72, -7.6),
                (-6.35, -5.55),
                (-3.1, -2.32),
            ],
        ),
        (
            17.46,
            20.4,
            [
                (-25, -24.2),
                (-21.6, -20.8),
                (-17.4, -16.6),
                (-11.1, -10.24),
                (-7.56, -6.74),
                (-4.43, -3.62),
                (-1.93, -1.15),
            ],
        ),
    ]
    for row, (z, Z, gaps) in enumerate(rows):
        edge = -29
        for u, v in sorted(gaps) + [(0, 0)]:
            if u > edge:
                # A shallow taper at the outside arris on each projecting bay.
                if row == 1 and edge < -14.58 and u > -9.65:
                    # Cut the LED recess out of the wall; retain a deep sill.
                    for a, b, lo, hi in [
                        (edge, -14.58, z, Z),
                        (-9.65, u, z, Z),
                        (-14.58, -9.65, z, 10.14),
                        (-14.58, -9.65, 13.48, Z),
                    ]:
                        box(RED, a, b, 0.006, 1.47, lo, hi)
                else:
                    skew = 0.092 * ((row + round(u * 2)) % 3)
                    prism(
                        RED, [(edge, skew), (u, 0.002), (u, 1.47), (edge, 1.47)], z, Z
                    )
            if v > u:
                if v - u > 5:
                    curtain(u, v, 0.54, z, Z, 24, [z + 1.18, z + 3.91], True)
                    box(METAL, u, v, 0.14, 1.45, Z - 0.16, Z, "fu")
                else:
                    curtain(u, v, 0.96, z, Z, 2 if v - u > 1 else 1, [Z - 0.93])
                    if v - u > 1:
                        railing(u, v, 0.56, z)
            edge = v
    # Recessed LED cabinet with dark reveal, fine frame and sill.
    box(METAL, -14.58, -9.65, 0.163, 0.35, 10.14, 13.48)
    for u in [-14.58, -9.72]:
        box(METAL, u, u + 0.07, 0.026, 0.17, 10.14, 13.48)
    for z in [10.14, 13.41]:
        box(METAL, -14.58, -9.65, 0.026, 0.17, z, z + 0.07)
    # The auditorium volume steps down on the glazed sides. The roof plant
    # is kept well behind the parapet even on the narrow (west) end.
    main = [p, r, (r[0], 342.4), (170.75, 342.4), (170.75, p[1])]
    slab(RED, main, DECK, 20.12)
    slab(ROOF, main, 20.12, 20.31)
    parapet(RED, main, 20.31, 0.32)
    for x, y, w, d, h in [
        (116, 360, 5, 7, 1.65),
        (126, 348, 8, 5, 1.25),
        (146, 359, 7, 8, 1.8),
        (160, 347, 5, 5, 1.18),
    ]:
        box(RED, x, x + w, y, y + d, 20.3, 20.3 + h)
        box(ROOF, x - 0.13, x + w + 0.13, y - 0.13, y + d + 0.13, 20.3 + h, 20.47 + h)
        for j in range(5):
            box(
                METAL,
                x - 0.06,
                x,
                y + 0.64,
                y + d - 0.64,
                20.54 + j * 0.14,
                20.61 + j * 0.14,
                "ltu",
            )
    # Neutral service core between the clock and the raked terracotta bays.
    box(GREY, sw[0] + 0.24, 114, sw[1] + 0.25, 344.6, DECK, 19.35)
    box(ROOF, sw[0] + 0.24, 114, sw[1] + 0.25, 344.6, 19.35, 19.54)
    for y in (340.45, 342.35):
        for i in range(3):
            box(
                RED,
                sw[0] + 0.08,
                sw[0] + 0.25,
                y,
                y + 1.2,
                6.04 + 4.4 * i,
                9.85 + 4.4 * i,
            )
    # Narrow south service gallery, alternating deep red piers and glazing.
    length = set_edge(sw, se)
    curtain(12.25, length - 2.75, 0.85, DECK, 18.9, 42, [9.8, 13.6, 17.28])
    for x in np.linspace(12.28, length - 2.78, 18):
        box(RED, x - 1.02, x + 1.02, 0.18, 2.90, DECK, 19.05)
        box(CREAM, x - 0.76, x + 0.76, 0.035, 0.18, 6.21, 18.31, "flrtu")
    box(ROOF, 11.25, length - 0.92, 0.17, 2.93, 18.9, 19.13)
    # North screen and east return. A varying rake on the crests makes a
    # folded white edge over the dark, recessed full-height glass.
    for a, b, n in [(notch, nw, 36), (se, ne, 24)]:
        length = set_edge(a, b)
        low, high = (0.2, length - 4.02) if a == notch else (0.15, length - 0.16)
        if a == notch:
            panel(CREAM, high, length, 0, 0.48, 4.84)
            box(IVORY, high - 0.28, high, 0.04, 4.4, DECK, 13.0)
            # Closing the short return avoids a gap under the low ribs.
            box(GLASS, high - 0.40, high - 0.29, 0.45, 4.85, DECK, 12.94)
        curtain(0.10, length - 0.10, 0.72, 0.48, 4.84, n + 1, [3.75])
        curtain(low, high, 2.03, DECK, 18.67, n + 2, [9.84, 13.72, 17.46])
        for level in [9.84, 13.72, 17.46]:
            box(METAL, low, high, 1.43, 2.03, level - 0.052, level + 0.052, "ftu")
        box(ROOF, low, high, 1.86, 4.8, 18.66, 18.91)
        for i, x in enumerate(np.linspace(low + 0.43, high - 0.43, n)):
            peak = 20.22 - (7.15 * (i / (n - 1)) ** 2 if a == notch else 0)
            prism(
                IVORY,
                [
                    (x - 0.235, 0.04),
                    (x + 0.235, 0.04),
                    (x + 0.31, 1.50),
                    (x - 0.31, 1.50),
                ],
                DECK,
                lambda u, v, peak=peak: peak - 0.36 * v,
            )
            box(IVORY, x - 0.345, x + 0.345, 0.04, 0.75, 0.48, 4.84, "flr")
    # The small dogleg in the survey belongs to a separate stair core.
    frame()
    box(GREY, up[0], ne[0], 371.7, up[1] - 0.69, DECK, 19.24)
    box(ROOF, up[0], ne[0], 371.7, up[1], 19.24, 19.45)
    length = set_edge(ne, up)
    panel(GREY, 0, length, 0, 18.7, 19.24)
    start = 0
    for u in [1.0, 3.85, 6.7]:
        box(GREY, start, u, 0, 0.72, 0.48, 18.7, "flr")
        start = u + 1.5
        curtain(u, u + 1.5, 0.54, 0.48, 18.7, 2, [DECK, 9.8, 13.6, 17.46])
    box(GREY, start, length, 0, 0.72, 0.48, 18.7, "flr")
    frame()


def clock():
    # The five columns of cut limestone wrap a real circular opening.
    # Coordinates here are in the oblique wall plane, with dial at x=0.
    zc = 32.77
    lo, hi = zc - 2.21, zc + 2.21
    box(IVORY, -3.13, 2.84, 0, 4.22, DECK, lo)
    box(IVORY, -3.13, 2.84, 0, 4.22, hi, 37.55)
    box(IVORY, -3.13, 2.84, 0.3, 4.22, lo, hi, "blr")
    box(IVORY, -3.13, -2.21, 0, 0.3, lo, hi, "fl")
    box(IVORY, 2.21, 2.84, 0, 0.3, lo, hi, "fr")
    box(IVORY, -3.18, 2.9, -0.064, 4.24, 37.55, 37.67)

    def point(i, r, d):
        t = i * pi / 32
        return (r * cos(t), d, zc + r * sin(t))

    def corner(i):
        t = i * pi / 32
        return point(i, 2.21 / max(abs(cos(t)), abs(sin(t))), 0)

    # Stepped shadow reveal, brushed outer bezel, fine inlay, enamel face.
    profile = [
        (1.86, 0, IVORY),
        (1.86, 0.16, GREY),
        (1.80, 0.16, METAL),
        (1.80, -0.046, METAL),
        (1.744, -0.062, METAL),
        (1.734, -0.052, IVORY),
        (1.68, -0.047, IVORY),
        (1.65, -0.043, METAL),
        (1.52, -0.038, METAL),
        (1.49, 0.059, GREY),
    ]
    for i in range(64):
        last, nxt = corner(i), corner(i + 1)
        for j, (r, d, m) in enumerate(profile):
            p, q = point(i, r, d), point(i + 1, r, d)
            face(RED if j == 8 and i >= 32 else m, last, nxt, q, p)
            last, nxt = p, q
        face(IVORY, last, nxt, (0, 0.059, zc))
    for i in range(60):
        t = 2 * pi * i / 60

        def mark(r, y, t=t):
            return (r * sin(t), y, zc + r * cos(t))

        stick(IVORY, mark(1.57, -0.064), mark(1.62, -0.064), 0.031, 0.018)
        if i % 15:
            hour = i % 5 == 0
            stick(
                METAL,
                mark(1.01 if hour else 1.40, 0.038),
                mark(1.47, 0.038),
                0.065 if hour else 0.018,
                0.025,
            )

    # Stroke numerals stay legible without relying on fonts in the build host.
    def numeral(x, z, n):
        paths = {
            1: [(-0.68, 0.6), (0.04, 1), (0.04, -1), (-0.65, -1), (0.7, -1)],
            2: [
                (-0.7, 0.52),
                (-0.5, 0.87),
                (0.1, 1),
                (0.58, 0.82),
                (0.65, 0.4),
                (-0.7, -1),
                (0.72, -1),
            ],
            3: [
                (-0.65, 0.74),
                (-0.27, 1),
                (0.3, 0.94),
                (0.63, 0.56),
                (0.51, 0.19),
                (0, 0),
                (0.54, -0.22),
                (0.66, -0.62),
                (0.32, -1),
                (-0.4, -0.95),
                (-0.69, -0.72),
            ],
            6: [
                (0.6, 0.77),
                (0.12, 1),
                (-0.4, 0.75),
                (-0.63, 0.25),
                (-0.63, -0.65),
                (-0.28, -1),
                (0.33, -0.93),
                (0.65, -0.56),
                (0.57, -0.15),
                (0.18, 0.06),
                (-0.31, 0.04),
                (-0.63, -0.24),
            ],
        }
        path = paths[6 if n == 9 else n]
        f = -0.167 if n == 9 else 0.167
        points = [(x + f * a, -0.005, zc + z + f * b) for a, b in path]
        for p, q in pairwise(points):
            stick(METAL, p, q, 0.045, 0.05, True)

    for args in [
        (-0.134, 1.211, 1),
        (0.132, 1.211, 2),
        (1.224, 0, 3),
        (0, -1.225, 6),
        (-1.224, 0, 9),
    ]:
        numeral(*args)
    for angle, length, width, d, m in [
        (342, 0.71, 0.102, -0.072, METAL),
        (150, 1.18, 0.063, -0.148, METAL),
        (188, 1.32, 0.024, -0.21, RED),
    ]:
        t = radians(angle)
        stick(
            m,
            (-0.22 * sin(t), d, zc - 0.22 * cos(t)),
            (length * sin(t), d, zc + length * cos(t)),
            width,
            0.055,
            True,
        )
    for i in range(16):
        face(
            METAL,
            point(i * 4, 0.119, -0.26),
            point((i + 1) * 4, 0.119, -0.26),
            (0, -0.26, zc),
        )
    # Asymmetric folded clay blade, with a projecting arris and diagonal skirt.
    wing = [(-5.30, -0.93), (-4.93, -1.06), (-3.1, -0.025), (-3.1, 4.24), (-4.67, 4.24)]

    def rake(x, y):
        return 37.64 - 0.825 * (x + 3.1)

    prism(RED, wing, DECK, rake)
    stick(METAL, (-4.93, -1.06, 39.15), (-4.93, -1.06, 40.00), 0.036, caps=True)
    stick(RED, (-4.93, -1.06, 39.15), (-3.11, -0.025, 37.64), 0.105, 0.135, True)
    skirt = [
        (-2.18, -0.26),
        (3.05, -0.26),
        (3.05, 2.31),
        (2.83, 2.31),
        (2.83, -0.018),
        (-2.18, -0.018),
    ]
    prism(RED, skirt, DECK, lambda x, y: 17.47 + (x + 2.18) * 1.17)
    stick(RED, (-2.18, -0.26, 17.47), (3.05, -0.26, 23.59), 0.11, 0.18, True)
    frame()


def dial_frame():
    frame(*TOWER, DIAL_ANGLE)
    frame(*xyz(1.125, -1.59, 0)[:2], DIAL_ANGLE)


def plaza():
    """Splayed limestone flights from the NW forecourt to the bell terrace."""
    nw, *_, sw = ring(EAST)
    dial_frame()
    # A single continuous edge per tread, including the two deeper landings.
    runs = [0.58] * 6 + [1.6] + [1.28 if i in (9, 19) else 0.41 for i in range(30)]
    bottom = -3.65 - sum(runs)

    def bounds(v):
        t = (-3.65 - v) / (-3.65 - bottom)
        return -12.20 - 3.85 * t, 9 + 2.48 * t

    v = bottom
    for i, run in enumerate(runs):
        z = 0.07 + (DECK - 0.07) * (i + 1) / len(runs)
        left, right = bounds(v)
        a, b = bounds(v + run)
        prism(IVORY, [(left, v), (right, v), (b, v + run), (a, v + run)], -0.12, z, "t")
        box(CREAM, left, right, v - 0.028, v + 0.042, z - 0.048, z + 0.008, "flrtu")
        if i in (6, 16, 26):
            for x in [left + 0.38, -3.95 if i != 16 else 0.67]:
                box(CREAM, x, x + 3.8, v + 0.14, v + 1.01, z, z + 0.38)
                box(ROOF, x - 0.05, x + 3.85, v + 0.09, v + 1.06, z + 0.38, z + 0.46)
        if i >= 7:
            prism(
                IVORY,
                [(right, v), (right + 0.55, v), (b + 0.55, v + run), (b, v + run)],
                0.04,
                lambda u, y, z=z, v=v, run=run: z + 0.52 + 0.145 * (y - v) / run,
                "t",
            )
        v += run
    left, right = bounds(v)
    # The upper landing wraps round the blade to a covered passage beside B.
    # The wing stays structurally separate, with a clear path at grade.
    head_l, head_r, foot_l, back_r = (
        xyz(u, y, 0)[:2]
        for u, y in [
            (left, v),
            (right + 0.55, v),
            (bounds(bottom)[0], bottom),
            (right + 0.55, 4.6),
        ]
    )
    lobby = (97.3, 376.64)
    plan = [sw, nw, lobby, foot_l, head_l, head_r, back_r, (92.4, sw[1])]
    assert Polygon(plan).is_valid
    slab(CREAM, plan, -0.14, DECK)
    for p, q in [
        (nw, lobby),
        (lobby, foot_l),
        (foot_l, head_l),
        (back_r, plan[-1]),
        (plan[-1], sw),
    ]:
        length = set_edge(p, q)
        railing(0.05, length - 0.05, 0.115, DECK)
        if p == lobby:
            curtain(0.38, length - 0.38, -0.04, 0.1, 4.65, 7, [3.38], True)
            box(CREAM, 0, length, -0.54, 0, 4.65, DECK - 0.03)
            for u in [0, length - 0.4]:
                box(IVORY, u, u + 0.4, -0.53, 0, 0.08, 4.65)
    dial_frame()
    railing(-2.17, right + 0.55, -3.53, DECK)
    box(IVORY, 9.55, 17.22, v, 4.6, 4.86, DECK)
    box(CREAM, 16.78, 17.22, v, 4.6, 0.03, 4.86)
    for u in (9.56, 16.64):
        box(IVORY, u, u + 0.56, v, 0.24, 0.03, 4.87)
    curtain(10.12, 16.64, 0.12, 0.06, 4.86, 6, [3.64], True)
    railing(9.56, 17.20, v + 0.08, DECK)
    for u in (9.63, 17.14):
        stick(METAL, (u, v + 0.09, DECK + 1), (u, 4.55, DECK + 1), 0.072)
        for y in np.linspace(v + 0.09, 4.55, 7):
            box(METAL, u - 0.03, u + 0.03, y - 0.03, y + 0.03, DECK, DECK + 1, "flrb")
    railing(9.62, 17.12, 4.55, DECK)
    # At the foot of the stair, follow the curved forecourt in the design
    # view. Each band meets the next at the same radius without stacking.
    inner = 51.0
    radius = inner

    def arc(t, r):
        return (-2 + r * sin(t), bottom + inner - r * cos(t))

    for width, m in [
        (3.12, CREAM),
        (0.36, GREY),
        (1.47, CREAM),
        (0.36, GREY),
        (1.47, CREAM),
        (0.36, GREY),
        (1.62, CREAM),
    ]:
        for l, r in pairwise(np.linspace(-0.31, 0.32, 25)):
            y0 = bottom if radius == inner else arc(l, radius)[1]
            y1 = bottom if radius == inner else arc(r, radius)[1]
            face(
                m,
                (*arc(l, radius + width), 0.07),
                (*arc(r, radius + width), 0.07),
                (arc(r, radius)[0], y1, 0.07),
                (arc(l, radius)[0], y0, 0.07),
            )
            if width == 1.62:
                a, b = arc(l, radius + width), arc(r, radius + width)
                face(m, (*a, -0.06), (*b, -0.06), (*b, 0.07), (*a, 0.07))
        radius += width
    clock()


def bay(a, b, z, h, fin, flip):
    """A recessed opening, four stone returns and a projecting clay screen."""
    l, r = a + 0.32, b - 0.32
    panel(GREY, a, l, 0, z, h)
    panel(GREY, r, b, 0, z, h)
    # Recessed, squared-off stone jambs and deep sill.
    face(CREAM, (l, 0, z), (l, 0.76, z), (l, 0.76, h), (l, 0, h))
    face(CREAM, (r, 0.76, z), (r, 0, z), (r, 0, h), (r, 0.76, h))
    face(CREAM, (l, 0, z), (r, 0, z), (r, 0.76, z), (l, 0.76, z))
    face(GREY, (l, 0.76, h), (r, 0.76, h), (r, 0, h), (l, 0, h))
    panel(GLASS, l, r, 0.76, z, h)
    x = (l + r) / 2
    box(METAL, x - 0.045, x + 0.045, 0.665, 0.76, z, h, "flr")
    box(METAL, l, r, 0.65, 0.76, h - 0.74, h - 0.66, "ftu")
    if fin:
        x = l + 0.41 if flip else r - 0.41
        # Deep grooves between blades remain legible from the plaza.
        for dx in [-0.20, 0, 0.20]:
            box(RED, x + dx - 0.076, x + dx + 0.076, 0.018, 0.50, z, h, "flrb")


def portal(length):
    # The NW glazed foyer on the street. Recess the piers on the ground
    # floor so the portal can stand proud without crossing the ground outline.
    c = length * 0.51
    a, b = c - 12.55, c + 12.55
    curtain(a, b, 2.45, 0.28, 4.48, 16, [3.15, 4.1], True)
    for x, w in [(a, 1.08), (b - 2.92, 2.92)]:
        box(RED, x, x + w, 0, 2.5, 0.06, 3.54)
    box(RED, a, b, 0, 2.5, 3.54, 4.5)
    box(CREAM, a + 1.08, b - 2.92, 0.18, 2.45, 3.47, 3.54)
    for i in range(2):
        box(
            CREAM,
            a + 1.08,
            b - 2.92,
            0.06 + i * 0.42,
            2.5,
            0.06 + i * 0.11,
            0.17 + i * 0.11,
            "flrt",
        )
    for u, v in [(0, a), (b, length - 0.66)]:
        panel(CREAM, u, v, 0, 0.06, 0.41)
        panel(CREAM, u, v, 0, 3.69, 4.5)
        for x in np.linspace(u, v, 7, endpoint=False):
            w = (v - u) / 7
            box(CREAM, x, x + 0.53 * w, 0, 0.56, 0.41, 3.69, "fr" if x == 0 else "flr")
            panel(GLASS, x + 0.53 * w, x + w, 0.51, 0.41, 3.69)
            box(METAL, x + 0.53 * w, x + w, 0.42, 0.51, 2.97, 3.06, "ftu")
            face(
                CREAM,
                (x + 0.53 * w, 0, 0.41),
                (x + w, 0, 0.41),
                (x + w, 0.52, 0.41),
                (x + 0.53 * w, 0.52, 0.41),
            )
            face(
                CREAM,
                (x + 0.53 * w, 0.52, 3.69),
                (x + w, 0.52, 3.69),
                (x + w, 0, 3.69),
                (x + 0.53 * w, 0, 3.69),
            )
    panel(CREAM, length - 0.66, length, 0, 0.06, 4.5)
    box(CREAM, length - 0.66, length - 0.59, 0, 0.55, 0.41, 3.69, "l")


def training():
    outline = ring(WEST)
    slab(GREY, outline, -0.30, 0.06)
    slab(ROOF, outline, 19.72, 19.94)
    # Mitred parapet entirely inside the measured wall line, including both
    # re-entrant corners of the court. Do not span the open centre with a roof.
    inside = list(Polygon(outline).buffer(-0.25, join_style="mitre").exterior.coords)[
        :-1
    ]
    assert len(inside) == len(outline)
    for i, (p, q) in enumerate(pairwise(outline + [outline[0]])):
        a, b = inside[i], inside[(i + 1) % len(outline)]
        slab(GREY, [p, a, b, q], 19.94, 20.49)
        length = set_edge(q, p)
        n = round(length / 4.94)
        # Four grey storeys above the pale podium. A glazed landing strip
        # breaks up the long public elevations like the official perspective.
        land = i in (0, 6, 7)
        pitch = (length - 1.42 - (2.38 if land else 0)) / n
        if land:
            x = 0.71 + pitch * 2
            curtain(x, x + 2.38, 0.32, 4.5, 19.72, 2, [8.3, 12.1, 15.9])
            for u in (x, x + 2.30):
                box(GREY, u, u + 0.08, 0, 0.33, 4.5, 19.72, "flr")
        for k in range(4):
            lo = 4.5 + k * 3.805
            hi = lo + 3.805
            z, h = lo + 0.51, hi - 0.40
            for u, v in [(0, x), (x + 2.38, length)] if land else [(0, length)]:
                panel(GREY, u, v, 0, lo, z)
                panel(GREY, u, v, 0, h, hi)
            panel(GREY, 0, 0.71, 0, z, h)
            panel(GREY, length - 0.71, length, 0, z, h)
            for j in range(n):
                start = 0.71 + j * pitch + (2.38 if land and j >= 2 else 0)
                bay(
                    start,
                    start + pitch,
                    z,
                    h,
                    i in (0, 1, 6, 7),
                    k == 3 or (i == 7 and j % 3 == 0),
                )
        if i == 7:
            portal(length)
        else:
            # A continuous pale lintel and a more open arcade in the court.
            panel(CREAM, 0, length, 0, 0.06, 0.53)
            panel(CREAM, 0, length, 0, 3.83, 4.5)
            panel(CREAM, 0, 0.66, 0, 0.53, 3.83)
            panel(CREAM, length - 0.66, length, 0, 0.53, 3.83)
            face(
                CREAM,
                (length - 0.66, 0.58, 0.53),
                (length - 0.66, 0, 0.53),
                (length - 0.66, 0, 3.83),
                (length - 0.66, 0.58, 3.83),
            )
            for j in range(n):
                u = 0.66 + (length - 1.32) * j / n
                v = 0.66 + (length - 1.32) * (j + 1) / n
                w = (v - u) * (0.34 if i in (2, 3, 4) else 0.56)
                box(CREAM, u, u + w, 0, 0.58, 0.53, 3.83, "flr")
                panel(GLASS, u + w, v, 0.54, 0.53, 3.83)
                box(METAL, u + w, v, 0.4, 0.54, 3.07, 3.15, "ftu")
                face(
                    CREAM,
                    (u + w, 0, 0.53),
                    (v, 0, 0.53),
                    (v, 0.58, 0.53),
                    (u + w, 0.58, 0.53),
                )
                face(
                    CREAM,
                    (u + w, 0.58, 3.83),
                    (v, 0.58, 3.83),
                    (v, 0, 3.83),
                    (u + w, 0, 3.83),
                )
    # Serial ridge lights on the far arm, with blue pitched glass facing NW.
    set_edge(outline[7], outline[6])
    box(GREY, 7.7, 44.4, 5.58, 13.4, 19.94, 20.32)
    for x in np.linspace(8, 39.6, 8):
        face(CREAM, (x, 5.76, 20.32), (x + 4.1, 5.76, 20.32), (x + 1.85, 5.76, 21.84))
        face(CREAM, (x + 4.1, 13.2, 20.32), (x, 13.2, 20.32), (x + 1.85, 13.2, 21.84))
        for m, a, b, z, h in [
            (GLASS, x, x + 1.85, 20.32, 21.84),
            (ROOF, x + 1.85, x + 4.1, 21.84, 20.32),
        ]:
            face(m, (a, 5.76, z), (b, 5.76, h), (b, 13.2, h), (a, 13.2, z))
            for y in np.linspace(5.76, 13.2, 5):
                stick(CREAM, (a, y, z), (b, y, h), 0.085)
        box(CREAM, x + 1.77, x + 1.93, 5.7, 13.25, 21.82, 21.95)
    set_edge(outline[1], outline[0])
    for x in (5, 34):
        box(GREY, x, x + 6, 6, 10, 19.94, 21.08)
        box(ROOF, x - 0.08, x + 6.08, 5.92, 10.08, 21.08, 21.23)
    frame()


def rgb(code):
    return ((np.array(list(bytes.fromhex(code))) / 255.0 + 0.055) / 1.055) ** 2.4


def materials(keys, use_rail):
    result = []
    for i in keys:
        name, color, rough, metal = FINISH[i]
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*rgb(color), 1)
        m.roughness = rough
        m.metallic = metal
        nt = m.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = m.diffuse_color
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if i == GLASS and use_rail:
            m.surface_render_method = "BLENDED"
            rgba = nt.nodes.new("ShaderNodeVertexColor")
            rgba.layer_name = "Rail"
            nt.links.new(rgba.outputs["Color"], bsdf.inputs["Base Color"])
            nt.links.new(rgba.outputs["Alpha"], bsdf.inputs["Alpha"])
        result.append(m)
    return result


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
        if d.use:
            print("OPTIX", d.name, flush=True)
    assert any(d.use for d in prefs.devices)
    scene.cycles.device = "GPU"
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 4
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.world = bpy.data.worlds.new("Jiangnan daylight")
    nt = scene.world.node_tree
    sky = nt.nodes.new("ShaderNodeTexEnvironment")
    sky.image = bpy.data.images.load(
        str(ROOT / "public/assets/textures/jiangnan_sky_day_2k.hdr")
    )
    bg = nt.nodes.get("Background")
    nt.links.new(sky.outputs["Color"], bg.inputs[0])
    bg.inputs[1].default_value = 0.88
    sun = bpy.data.lights.new("Morning", "SUN")
    sun.energy = 3.65
    sun.color = (1, 0.943, 0.86)
    sun.angle = radians(4)
    light = bpy.data.objects.new("Sun", sun)
    scene.collection.objects.link(light)
    light.rotation_euler = (
        Vector((0.57, -0.82, -1.11)).to_track_quat("-Z", "Y").to_euler()
    )
    return scene


def build(scene, key):
    for buf in (verts, faces, fmats, alpha):
        buf.clear()
    frame()
    if key == EAST:
        auditorium()
    else:
        training()
    wall = Polygon(ring(key)).buffer(0.0001)
    outside = multipoints(np.array(verts)[:, :2]).difference(wall)
    assert outside.is_empty, (key, outside.bounds)
    if key == EAST:
        plaza()
    center = (*BLDG[key]["centroid_enu"], 0)
    mesh = bpy.data.meshes.new("GEO__" + key)
    mesh.from_pydata((np.array(verts) - center).tolist(), [], faces)
    keys = sorted(set(fmats))
    for mat in materials(keys, key == EAST):
        mesh.materials.append(mat)
    mesh.polygons.foreach_set(
        "material_index", np.array([keys.index(k) for k in fmats], np.int32)
    )
    if key == EAST:
        attr = mesh.color_attributes.new(
            name="Rail", type="FLOAT_COLOR", domain="CORNER"
        )
        rgba = np.ones((len(verts), 4), np.float32)
        for m, indices in zip(fmats, faces, strict=True):
            if m == GLASS:
                x, y, z = verts[indices[0]]
                tint = rgb("A7C9D2") if alpha[indices[0]] < 1 else rgb("547488")
                rgba[indices[0] : indices[-1] + 1, :3] = tint * (
                    1 + 0.11 * sin(3 * x + 2 * y + z)
                )
        rgba[:, 3] = alpha
        attr.data.foreach_set("color", rgba.ravel())
    mesh.update()
    obj = bpy.data.objects.new("BLDG__" + key, mesh)
    scene.collection.objects.link(obj)
    obj.location = center
    obj["buildingId"] = key
    obj["siteId"] = "site-huel-zhengdong"
    obj["category"] = BLDG[key]["category"]
    obj["isHeroLandmark"] = True
    print(key, len(mesh.loop_triangles), "tris", keys, flush=True)
    unwrap(mesh)
    cladding(mesh, keys)
    return obj, keys


def projection(obj):
    mesh = obj.data
    xy = np.empty((len(mesh.vertices), 3), np.float32)
    mesh.vertices.foreach_get("co", xy.ravel())
    xy = xy[:, :2] + np.array(obj.location[:2])
    indices = np.empty((len(mesh.loop_triangles), 3), np.int32)
    mesh.loop_triangles.foreach_get("vertices", indices.ravel())
    tri = polygons(xy[indices])
    return union_all([t for t in tri if t.area > 1e-8], grid_size=0.0001)


def check_site(objects):
    east, west = (projection(obj) for obj, _ in objects)
    south = Polygon(ring(SOUTH))
    gaps = {
        "A and stairs to B": east.distance(west),
        "A to SE": east.distance(south),
        "B to SE": west.distance(south),
    }
    print("Clearance (m)", gaps, flush=True)
    assert min(gaps.values()) > 0
    assert Polygon(ring(EAST)).difference(east).area < 0.02
    assert Polygon(ring(WEST)).symmetric_difference(west).area < 0.02
    return gaps


def render(scene, name):
    scene.render.filepath = str(QA / name)
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}


def magick(*args):
    subprocess.run(["magick", *map(str, args)], check=True, cwd=QA)


def overlay(source, view, name):
    magick(
        source,
        "(",
        view,
        "-channel",
        "A",
        "-evaluate",
        "Multiply",
        "0.5",
        "+channel",
        ")",
        "-compose",
        "Over",
        "-composite",
        name,
    )


def preview(scene):
    data = bpy.data.cameras.new("Site survey")
    cam = bpy.data.objects.new("Camera", data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    data.type = "ORTHO"
    data.sensor_fit = "HORIZONTAL"
    # Fit image pixels to ground control at the red audit corners. The PNG
    # is a 2x enlargement of the original Esri crop, with north at the top.
    pixels = {
        EAST: [(536, 179), (796, 176), (796, 155), (836, 155), (836, 330), (536, 330)],
        WEST: [
            (287, 227),
            (454, 339),
            (413, 401),
            (290, 319),
            (232, 411),
            (365, 497),
            (326, 564),
            (144, 443),
        ],
        SOUTH: [(548, 356), (830, 356), (830, 434), (548, 434)],
    }
    x, y, u, v = np.array(
        [
            (*p, *uv)
            for key in pixels
            for p, uv in zip(ring(key), pixels[key], strict=True)
        ]
    ).T
    sx, dx = np.polyfit(x, u, 1)
    sy, dy = np.polyfit(y, v, 1)
    error = max(abs(x * sx + dx - u).max(), abs(y * sy + dy - v).max())
    print(
        f"Audit scale: {sx:.4f}, {sy:.4f} px/m. Max red control residual {error:.3f} px"
    )
    assert error < 1.5
    scene.render.resolution_x = 1020
    scene.render.resolution_y = 778
    scene.render.pixel_aspect_x = -sy / sx
    scene.render.pixel_aspect_y = 1
    cam.location = ((510 - dx) / sx, (389 - dy) / sy, 180)
    cam.rotation_euler = (0, 0, 0)
    data.ortho_scale = 1020 / sx
    scene.render.film_transparent = True
    scene.cycles.samples = 4 if STUDY else 24
    render(scene, "z18_ortho.png")
    overlay(AUDIT, "z18_ortho.png", "z18_aligned_preview.png")
    scene.render.pixel_aspect_x = 1
    data.type = "PERSP"
    # Street view in the clock plane, preserving architectural verticals.
    dial_frame()
    cam.location = xyz(5.5, -42, 1.9)
    cam.rotation_euler = (pi / 2, 0, DIAL_ANGLE + radians(23.2))
    data.lens = 39.48
    data.shift_y = 0.556
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1199
    render(scene, "photo_view.png")
    overlay(PHOTO, "photo_view.png", "overlay_50pct.png")
    magick(
        "photo_view.png",
        "-background",
        "#86c9f8",
        "-alpha",
        "remove",
        "-alpha",
        "off",
        "elevation.png",
    )
    # Ground is for the combined perspective only and is never exported.
    bpy.ops.mesh.primitive_plane_add(size=1200, location=(90, 350, 0.012))
    mat = bpy.data.materials.new("QA stone")
    mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (
        0.47,
        0.495,
        0.52,
        1,
    )
    bpy.context.object.data.materials.append(mat)
    scene.render.film_transparent = False
    scene.render.resolution_x = 1200 if STUDY else 1920
    scene.render.resolution_y = 675 if STUDY else 1080
    data.shift_y = 0
    data.lens = 22
    cam.location = (36, 460, 36)
    cam.rotation_euler = (
        (Vector((86, 346, 10)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    )
    render(scene, "nw_plaza.png")
    data.lens = 26
    cam.location = (45, 408, 15)
    cam.rotation_euler = (
        (Vector((89, 352, 13)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    )
    render(scene, "plaza_detail.png")
    data.type = "ORTHO"
    data.ortho_scale = 222
    center = Vector((88, 338, 10))
    scene.render.resolution_x = 1152
    scene.render.resolution_y = 648
    scene.cycles.samples = 4 if STUDY else 12
    for name, offset in [("se_court", (128, -165, 92)), ("roof", (-37, 86, 220))]:
        cam.location = center + Vector(offset)
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        render(scene, name + ".png")
    magick(
        "(",
        "nw_plaza.png",
        "plaza_detail.png",
        "-resize",
        "1152x648",
        "+append",
        ")",
        "(",
        "se_court.png",
        "roof.png",
        "+append",
        ")",
        "-append",
        "preview_sheet.png",
    )


SIZE = 1024


def unwrap(mesh):
    """Metric planar UV0. Pack each flat panel into its own padded UV1 cell.

    Use a minimum width for mullions, markers and copings, which would
    otherwise be sub-texel features. Sort by short side for shelf packing.
    """
    normal = np.empty(3 * len(faces), np.float32)
    mesh.polygons.foreach_get("normal", normal)
    normal = normal.reshape(-1, 3)
    count = np.array(list(map(len, faces)))
    starts = np.cumsum(count) - count
    pts = np.array(verts)
    axis = np.cross([0, 0, 1], normal)
    axis[np.abs(normal[:, 2]) > 0.999] = (1, 0, 0)
    axis /= np.linalg.norm(axis, axis=1)[:, None]
    vertical = np.cross(normal, axis)
    local = np.stack([axis, vertical], axis=1)
    coord = np.einsum("ijk,ik->ij", np.repeat(local, count, axis=0), pts)
    # Continuous cladding coordinates for planar partitions and reveals.
    scale = np.array(
        [
            (6.0, 7.2),
            (6.2, 7.6),
            (5.76, 5.76),
            (5.76, 4.8),
            (3.0, 3.0),
            (4.0, 4.0),
            (6.0, 6.0),
        ]
    )
    uv = coord / np.repeat(scale[fmats], count, axis=0)
    layer = mesh.uv_layers.new(name="UVMap", do_init=False)
    layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
    origin = np.minimum.reduceat(coord, starts)
    span = np.maximum.reduceat(coord, starts) - origin
    assert np.isfinite(span).all() and span.min() > 1e-6
    unit = (coord - np.repeat(origin, count, axis=0)) / np.repeat(span, count, axis=0)
    turn = span[:, 0] < span[:, 1]
    unit[np.repeat(turn, count)] = unit[np.repeat(turn, count), ::-1]
    span[turn] = span[turn, ::-1]

    def pack(density):
        dims = np.maximum(2, np.ceil(span * density)).astype(int) + 4
        order = np.lexsort((-dims[:, 0], -dims[:, 1]))
        pos = np.empty_like(dims)
        x = y = row = 0
        for i in order:
            w, h = dims[i]
            if x + w > SIZE:
                x = 0
                y += row
                row = 0
            if y + h > SIZE or w > SIZE:
                return None
            pos[i] = x, y
            x += w
            row = max(row, h)
        return pos, dims

    low, high = 0, 12
    for _ in range(14):
        probe = (low + high) * 0.5
        if pack(probe) is None:
            high = probe
        else:
            low = probe
    pos, dims = pack(low)
    # All islands are unique, including the buried surfaces and underside of the site.
    uv = (
        np.repeat(pos + 2, count, axis=0) + unit * np.repeat(dims - 4, count, axis=0)
    ) / SIZE
    assert np.isfinite(uv).all() and 0 < uv.min() < uv.max() < 1
    mesh.uv_layers.new(name="AO_UV", do_init=False).data.foreach_set(
        "uv", uv.astype(np.float32).ravel()
    )
    print(f"AO_UV: {low:.2f} px/m, {len(dims)} disjoint cells", flush=True)


def oidn(source):
    """Filter the baked pass itself. Blender's render denoiser excludes bakes."""
    lib = ct.CDLL(
        str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so.2")
    )
    ptr, sz = ct.c_void_p, ct.c_size_t

    def bind(name, args, ret=None):
        fn = getattr(lib, "oidn" + name)
        fn.argtypes = args
        fn.restype = ret
        return fn

    device = bind("NewDevice", [ct.c_int], ptr)(1)  # CPU denoiser
    bind("CommitDevice", [ptr])(device)
    filt = bind("NewFilter", [ptr, ct.c_char_p], ptr)(device, b"RT")
    shared = bind(
        "SetSharedFilterImage", [ptr, ct.c_char_p, ptr, ct.c_int, sz, sz, sz, sz, sz]
    )
    filtered = np.empty_like(source)
    for key, buf in [(b"color", source), (b"output", filtered)]:
        shared(filt, key, buf.ctypes.data, 3, SIZE, SIZE, 0, 0, 0)  # OIDN_FORMAT_FLOAT3
    bind("SetFilterBool", [ptr, ct.c_char_p, ct.c_bool])(filt, b"srgb", False)
    bind("CommitFilter", [ptr])(filt)
    bind("ExecuteFilter", [ptr])(filt)
    reason = ct.c_char_p()
    err = bind("GetDeviceError", [ptr, ct.POINTER(ct.c_char_p)], ct.c_int)(
        device, ct.byref(reason)
    )
    bind("ReleaseFilter", [ptr])(filt)
    bind("ReleaseDevice", [ptr])(device)
    if err:
        raise RuntimeError(reason.value)
    assert np.isfinite(filtered).all() and filtered.std() > 0.03
    print(
        "OPENIMAGEDENOISE pass",
        filtered.min(),
        filtered.mean(),
        filtered.max(),
        flush=True,
    )
    return filtered


def texture(name, data, linear=False):
    """Write unlit texture data in its native colour space and reload for export."""
    h, w, _ = data.shape
    image = bpy.data.images.new(name, width=w, height=h, alpha=False)
    image.colorspace_settings.name = "Non-Color" if linear else "sRGB"
    rgba = np.ones((h, w, 4), np.float32)
    rgba[:, :, :3] = np.clip(data, 0, 1)
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.file_format = "PNG"
    image.filepath_raw = str(QA / (name + ".png"))
    image.save()
    path = image.filepath_raw
    bpy.data.images.remove(image)
    out = bpy.data.images.load(path)
    out.colorspace_settings.name = "Non-Color" if linear else "sRGB"
    return out


def image_node(nt, image, uv="UVMap"):
    source = nt.nodes.new("ShaderNodeUVMap")
    source.uv_map = uv
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = image
    nt.links.new(source.outputs["UV"], node.inputs["Vector"])
    return node


def bake(scene, obj):
    mesh = obj.data
    mesh.uv_layers.active_index = 1
    mesh.uv_layers[1].active_render = True
    scene.cycles.samples = 40
    scene.world.light_settings.distance = 2.15
    target = bpy.data.images.new(
        "Bake_AO", width=SIZE, height=SIZE, alpha=False, float_buffer=True
    )
    target.colorspace_settings.name = "Non-Color"
    for mat in mesh.materials:
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = target
        nt.nodes.active = node
    print("Cycles OPTIX AO bake 1024 x 1024, 40 spp", flush=True)
    assert bpy.ops.object.bake(
        type="AO", margin=2, margin_type="EXTEND", uv_layer="AO_UV", use_clear=True
    ) == {"FINISHED"}
    for mat in mesh.materials:
        nt = mat.node_tree
        nt.nodes.remove(nt.nodes.active)
    buf = np.empty(SIZE * SIZE * 4, np.float32)
    target.pixels.foreach_get(buf)
    raw = buf.reshape(SIZE, SIZE, 4)[:, :, :3].copy()
    # Limit contact darkening in the packed atlas. No directional lighting
    # belongs in the albedo, nor do we multiply this into the Cycles preview.
    result = 0.24 + 0.76 * np.clip(oidn(raw), 0, 1)
    image = texture(obj["buildingId"] + "_AO", result, linear=True)
    bpy.data.images.remove(target)
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    settings = bpy.data.node_groups.get("glTF Material Output")
    if settings is None:
        settings = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        settings.interface.new_socket(
            name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
        )
    for mat in mesh.materials:
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeGroup")
        node.node_tree = settings
        tex = image_node(nt, image, "AO_UV")
        nt.links.new(tex.outputs["Color"], node.inputs["Occlusion"])


def cladding(mesh, keys):
    # Actual scale joint patterns on the wall, stair and roof surfaces. All
    # tone variation here comes from stone grain and panel-to-panel variation.
    rng = np.random.default_rng(1785)
    specs = [
        (RED, 5, 4, 0.011, 0.014, 0.081),
        (GREY, 10, 32, 0.034, 0.043, 0.092),
        (IVORY, 5, 2, 0.012, 0.013, 0.147),
        (CREAM, 6, 8, 0.017, 0.018, 0.143),
        (ROOF, 4, 4, 0.015, 0.02, 0.095),
    ]
    for m, nx, ny, sigma, noise, joint in specs:
        if m not in keys:
            continue
        pixels = 512 if m != GREY else 768
        v, u = np.indices((pixels, pixels), dtype=np.float32) / pixels
        v *= ny
        u *= nx
        if m == GREY:
            u += (v.astype(int) % 2) * 0.5
        grid = rng.normal(0, sigma, (ny, nx))
        variation = grid[v.astype(int), u.astype(int) % nx]
        dist = (
            np.minimum(np.abs(u - np.round(u)) / nx, np.abs(v - np.round(v)) / ny)
            * pixels
        )
        grout = np.clip((2.1 if m != GREY else 1.55) - dist, 0, 1)
        grain = rng.normal(0, noise, (pixels, pixels))
        value = 1 + variation + grain - joint * grout
        srgb = np.asarray(list(bytes.fromhex(FINISH[m][1]))) / 255
        tile = texture(FINISH[m][0], value[:, :, None] * srgb)
        nt = mesh.materials[keys.index(m)].node_tree
        shader = nt.nodes.get("Principled BSDF")
        nt.links.new(image_node(nt, tile).outputs["Color"], shader.inputs["Base Color"])
        if m == GREY:
            dy, dx = np.gradient(grout * 0.25 - grain)
            vec = np.stack([dx, dy, np.ones_like(dx)], axis=-1)
            vec /= np.linalg.norm(vec, axis=-1)[:, :, None]
            relief = texture("Ashlar_normal", vec * 0.5 + 0.5, linear=True)
            normal = nt.nodes.new("ShaderNodeNormalMap")
            normal.uv_map = "UVMap"
            normal.inputs["Strength"].default_value = 0.68
            nt.links.new(
                image_node(nt, relief).outputs["Color"], normal.inputs["Color"]
            )
            nt.links.new(normal.outputs["Normal"], shader.inputs["Normal"])


def export(scene, obj, keys):
    key = obj["buildingId"]
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bake(scene, obj)
    for slot, i in zip(obj.data.materials, keys, strict=True):
        slot.name = FINISH[i][0]
    path = QA / (key + ".glb")
    assert bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_extras=True,
        export_texcoords=True,
        export_yup=True,
        export_animations=False,
        export_image_format="WEBP",
        export_image_quality=92,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=19,
        export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=19,
    ) == {"FINISHED"}
    for slot in obj.data.materials:
        slot.name = key + "_" + slot.name
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + length])
    prim = doc["meshes"][0]["primitives"]
    mats = doc["materials"]
    (root,) = doc["nodes"]
    tris = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in prim)
    print(root, flush=True)
    print(
        f"{key}: {len(data)} bytes, {tris} triangles, {len(mats)} materials", flush=True
    )
    assert root["name"] == obj.name and root["extras"] == {
        "buildingId": key,
        "siteId": "site-huel-zhengdong",
        "category": BLDG[key]["category"],
        "isHeroLandmark": True,
    }
    cx, cy = BLDG[key]["centroid_enu"]
    assert np.allclose(root["translation"], [cx, 0, -cy], rtol=0, atol=0.00003)
    assert {m["name"] for m in mats} == {FINISH[i][0] for i in keys}
    assert all(m["occlusionTexture"]["texCoord"] == 1 for m in mats)
    if key == EAST:
        pane = next(
            p for p in prim if mats[p["material"]]["name"] == "MAT_GLASS_CURTAIN"
        )
        assert "COLOR_0" in pane["attributes"] and "COLOR_1" not in pane["attributes"]
    assert all(
        {"TEXCOORD_0", "TEXCOORD_1"} <= set(p["attributes"])
        and "KHR_draco_mesh_compression" in p["extensions"]
        for p in prim
    )
    size, faces_max, slots = BUDGET[key]
    assert (
        len(data) <= size and 0 < tris <= faces_max and len(prim) == len(mats) <= slots
    )
    return path


def main():
    scene = setup()
    objects = [build(scene, k) for k in (EAST, WEST)]
    check_site(objects)
    staged = [] if STUDY else [export(scene, *pair) for pair in objects]
    preview(scene)
    OUT.mkdir(parents=True, exist_ok=True)
    for path in staged:
        path.replace(OUT / path.name)
    print("DINGXIN_OK", flush=True)


if __name__ == "__main__":
    main()

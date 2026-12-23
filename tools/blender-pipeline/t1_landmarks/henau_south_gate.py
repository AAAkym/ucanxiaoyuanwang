"""HENAU Longzihu south gate. Run from the repository root with

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/henau_south_gate.py

Add -- --draft to inspect the geometry without baking or replacing the asset.
Optional private QA reference: henau_ref.jpg from
https://mek.henau.edu.cn/index.php?c=show&id=86 (1000 x 660). Never exported.
"""

import ctypes as ct
import itertools
import json
import struct
import subprocess
import sys
import traceback
from math import ceil, cos, dist, pi, radians, sin
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

PIPELINE = Path(__file__).resolve().parents[1]
ROOT = PIPELINE.parents[1]
QA = PIPELINE / ".qa/t1/henau_south_gate"
ID = "henau-bldg-1079770665"
SITE = "henau-longzihu"
OUTPUT = ROOT / "public/assets/models/landmarks" / (ID + ".glb")
DRAFT = "--draft" in sys.argv
SIZE = 1024
SAMPLES = 40
DATA = json.loads((ROOT / f"data/spatial/campuses/{SITE}.json").read_text())
BUILDING = next(b for b in DATA["buildings"] if b["building_id"] == ID)
CENTER = np.asarray(BUILDING["centroid_enu"])
SE, SW, NW, NE = np.array(BUILDING["footprint_enu"][:4]) - CENTER
W = (dist(SW, SE) + dist(NW, NE)) / 2
D = (dist(NW, SW) + dist(NE, SE)) / 2
EXTRAS = {"buildingId": ID, "siteId": "site-" + SITE, "category": "gate", "isHeroLandmark": True}
LIME, TRIM, GRAY, BASE, GLASS, METAL, ROOF = range(7)
PALETTE = {
    "MAT_WALL_LIMESTONE": ("E0D5C3", 0.82, 0),
    "MAT_TRIM_STONE": ("F2EADC", 0.74, 0),
    "MAT_WALL_GRAY_STONE": ("CEC7B9", 0.8, 0),
    "MAT_PLINTH_DARK": ("655F5A", 0.65, 0.03),
    "MAT_GLASS_CURTAIN": ("395C74", 0.105, 0.45),
    "MAT_METAL_DARK": ("493F35", 0.31, 0.8),
    "MAT_ROOF_CONCRETE": ("B8B7B2", 0.9, 0),
}
# Facade plane, soffit spring, cornice bed, outer pier edge (metres).
Y, SPRING, BED, EDGE = 5.14, 4.24, 6.97, 13.57
ARCHES = [(-7.65, 2.10), (0, 2.20), (7.65, 2.10)]
PIERS = [(-EDGE, -9.75), (-5.55, -2.20), (2.20, 5.55), (9.75, EDGE)]


def fit_survey(points):
    """Bilinear map preserves the slight taper of the measured ENU quad."""
    x, y, z = np.asarray(points).T
    u, v = x[:, None] / W + 0.5, y[:, None] / D + 0.5
    assert min(u.min(), v.min()) >= -1e-6 and max(u.max(), v.max()) <= 1.000001
    xy = (1 - v) * ((1 - u) * SW + u * SE) + v * ((1 - u) * NW + u * NE)
    return np.column_stack((xy, z))


class Masonry:
    """Quad patches with independent material UVs and metric lightmap charts."""

    def __init__(self):
        self.points, self.faces, self.slots, self.smooth = [], [], [], []
        self.uv, self.charts = [], []

    def patch(self, mat, rows, smooth=False, closed=False, reverse=False, uv=None):
        # A strip follows the profile along V. Keep the last UV split at a seam.
        n, m = len(rows[0]), len(rows)
        indices = []
        for row in rows:
            start = len(self.points)
            self.points.extend(row[:-1] if closed else row)
            ids = list(range(start, len(self.points)))
            indices.append(ids + [start] if closed else ids)
        a = [0.0]
        b = [0.0]
        for i in range(n - 1):
            a.append(a[-1] + max(dist(r[i], r[i + 1]) for r in rows))
        for r, s in itertools.pairwise(rows):
            b.append(b[-1] + max(map(dist, r, s)))
        start = len(self.uv)
        local = []
        for j in range(m - 1):
            for i in range(n - 1):
                corners = [(j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i)]
                if reverse:
                    corners.reverse()
                self.faces.append([indices[k][l] for k, l in corners])
                self.slots.append(mat)
                self.smooth.append(smooth)
                for k, l in corners:
                    local.append((a[l], b[k]))
                    st = uv[k][l] if uv else (a[l] / 4.8, b[k] / 4.8)
                    # Reserve the lower strip of the grey stone atlas for the tablet.
                    if mat == GRAY:
                        st = (0.50 + 0.11 * st[0], 0.70 + 0.112 * st[1])
                    self.uv.append(st)
        self.charts.append((start, a[-1], b[-1], local))

    @staticmethod
    def stone_v(z):
        # Five courses below and five above the impost. Register the horizontal
        # grout on the uninterrupted spandrels to the real bed joints in the piers.
        if z < SPRING:
            return (z - 1.48) / (SPRING - 1.48) * 5 / 8
        if z < BED:
            return (1 + (z - SPRING) / (BED - SPRING)) * 5 / 8
        return 10 / 8 + (z - BED) / 4.8

    def quad(self, mat, a, b, c, d, uv=None):
        # World-aligned stone joints around the jambs and horizontal bands.
        if uv is None:
            normal = (Vector(b) - Vector(a)).cross(Vector(d) - Vector(a))
            axis = max(range(3), key=lambda i: abs(normal[i]))
            u, v = [(1, 2), (0, 2), (0, 1)][axis]
            uv = [
                (p[u] / 4.8, self.stone_v(p[v]) if mat == LIME and v == 2 else p[v] / 4.8)
                for p in (a, b, c, d)
            ]
        self.patch(mat, [[a, b], [d, c]], uv=[uv[:2], uv[3:1:-1]])

    def box(self, mat, x, y, bottom, w, depth, top, sides="fblrut"):
        x0, x1 = x - w / 2, x + w / 2
        y0, y1 = y - depth / 2, y + depth / 2
        ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        low = [(u, v, bottom) for u, v in ring]
        high = [(u, v, top) for u, v in ring]
        for i, side in enumerate("frbl"):
            if side in sides:
                j = (i + 1) % 4
                self.quad(mat, low[i], low[j], high[j], high[i])
        if "t" in sides:
            self.quad(mat, *high)
        if "u" in sides:
            self.quad(mat, *reversed(low))

    def stack(self, x, y, courses):
        """Stepped ledges with no coplanar, hidden decks between courses."""
        for i, (mat, z, t, w, d) in enumerate(courses):
            self.box(mat, x, y, z, w, d, t, "fblr")
            if i == 0:
                self.box(mat, x, y, z, w, d, t, "u")
            if i == len(courses) - 1:
                self.box(mat, x, y, z, w, d, t, "t")
                continue
            upper, base, _, w2, d2 = courses[i + 1]
            assert abs(t - base) < 0.0001

            def rect(width, depth, t=t):
                return [
                    (x + sx * width / 2, y + sy * depth / 2, t)
                    for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
                ]

            a, b = rect(w, d), rect(w2, d2)
            for k in range(4):
                self.quad(mat if w > w2 else upper, a[k], a[k + 1], b[k + 1], b[k])

    def finish(self, materials):
        mesh = bpy.data.meshes.new("GEO__" + ID)
        mesh.from_pydata(fit_survey(self.points).tolist(), [], self.faces)
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.array(self.slots, np.int32))
        mesh.polygons.foreach_set("use_smooth", np.array(self.smooth, bool))
        mesh.update()
        assert not mesh.validate() and min(p.area for p in mesh.polygons) > 1e-7
        print("Triangles:", len(mesh.loop_triangles), "charts:", len(self.charts), flush=True)
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(self.uv, np.float32).ravel())
        uv = mesh.uv_layers.new(name="AO_UV", do_init=False)
        uv.data.foreach_set("uv", self.pack().ravel())
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True
        obj = bpy.data.objects.new("BLDG__" + ID, mesh)
        obj.location = (*CENTER, 0)
        for key, value in EXTRAS.items():
            obj[key] = value
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        return obj

    def pack(self):
        # First-fit shelves, with two clear texels on every side of each patch.
        # Clamping small mouldings to two pixels avoids sub-texel AO charts.
        def layout(scale):
            rects = [(max(2, ceil(w * scale)), max(2, ceil(h * scale))) for _, w, h, _ in self.charts]
            order = sorted(range(len(rects)), key=lambda i: sorted(rects[i]), reverse=True)
            shelves, packed, height = [], [], 0
            for i in order:
                w, h = rects[i]
                dx, dy = max(w, h) + 4, min(w, h) + 4
                if dx > SIZE:
                    return None
                shelf = next((s for s in shelves if s[0] + dx <= SIZE), None)
                if shelf is None:
                    if height + dy > SIZE:
                        return None
                    shelf = [0, height]
                    shelves.append(shelf)
                    height += dy
                packed.append((i, shelf[0] + 2, shelf[1] + 2, w, h))
                shelf[0] += dx
            return packed

        lo, hi = 0, 32
        for _ in range(12):
            scale = (lo + hi) / 2
            if layout(scale):
                lo = scale
            else:
                hi = scale
        print("AO density:", lo, "px/m", flush=True)
        out = np.empty((len(self.uv), 2), np.float32)
        for i, x, y, w, h in layout(lo):
            start, a, b, pts = self.charts[i]
            values = np.array(pts) * [w / a, h / b]
            if h > w:
                values = values[:, ::-1]
            out[start : start + len(pts)] = (values + [x, y]) / SIZE
        return out


def column(g, x, y):
    """A torus and scotia base, twelve flutes, entasis and a foliate bell."""

    def turn(profile, n=16, flute=False):
        rows = []
        for z, r in profile:
            row = []
            for i in range(n + 1):
                t = i * 2 * pi / n
                radius = r * (0.90 if flute and i % 3 == 1 else 1)
                row.append((x + radius * cos(t), y + radius * sin(t), z))
            rows.append(row)
        g.patch(TRIM, rows, smooth=not flute, closed=True)

    g.box(TRIM, x, y, 1.49, 1.13, 1.13, 1.63, "fblrt")
    turn([(1.629, 0.51), (1.70, 0.55), (1.79, 0.50), (1.82, 0.43), (1.89, 0.48), (1.96, 0.409)])
    turn([(1.95, 0.415), (3.10, 0.421), (5.10, 0.385), (5.84, 0.365)], 36, True)
    turn([(5.81, 0.37), (5.88, 0.434), (5.95, 0.39), (6.27, 0.48), (6.58, 0.61), (6.68, 0.585)])
    # Alternating pointed acanthus leaves catch light at the top of the bell.
    for k in range(10):
        angle = 2 * pi * k / 10

        def leaf(r, t, z, angle=angle):
            return (x + r * cos(angle) - t * sin(angle), y + r * sin(angle) + t * cos(angle), z)

        levels = [(5.96, 0.401, 0.06), (6.26, 0.57, 0.139), (6.38 + 0.13 * (k % 2), 0.635, 0.023)]
        rows = [[leaf(r, -t, z), leaf(r + 0.052, 0, z + 0.045), leaf(r, t, z)] for z, r, t in levels]
        g.patch(TRIM, rows, smooth=True)
    g.box(TRIM, x, y, 6.65, 1.23, 1.23, 6.76)
    g.box(TRIM, x, y, 6.76, 1.29, 1.35, 6.90, "fblru")
    g.box(GRAY, x, y, 6.89, 1.29, 1.40, BED, "fblru")


def pier(g, left, right):
    x, w = (left + right) / 2, right - left
    g.box(GRAY, x, 0, 1.45, w - 0.025, 2 * Y - 0.055, BED, "fblr")
    # Quoins wrap into the passages. Fine recessed joints are physical gaps.
    for z0, z1, n in [(1.48, SPRING, 5), (SPRING, BED, 5)]:
        for i in range(n):
            a = z0 + (z1 - z0) * i / n
            b = z0 + (z1 - z0) * (i + 1) / n
            g.box(LIME, x, 0, a + 0.013, w, 2 * Y, b - 0.013, "fblr")
            # Narrow reveals at bed joints wrap all the way into the arch.
            for side in (-1, 1):
                g.box(LIME, x, side * (Y - 0.019), a + 0.013, w, 0.038, b - 0.013, "ut")
                g.box(
                    LIME, x + side * (w / 2 - 0.011), 0, a + 0.013, 0.022, 2 * Y - 0.076, b - 0.013, "ut"
                )
    for m, z, t, p in [
        (BASE, -0.30, 0.28, 0.20),
        (GRAY, 0.28, 0.40, 0.17),
        (LIME, 0.40, 1.22, 0.06),
        (TRIM, 1.22, 1.32, 0.14),
        (GRAY, 1.32, 1.40, 0.19),
        (TRIM, 1.40, 1.49, 0.23),
        (TRIM, 3.95, 4.05, 0.085),
        (GRAY, 4.05, 4.18, 0.122),
        (TRIM, 4.18, SPRING, 0.20),
    ]:
        g.box(m, x, 0, z, w + 2 * p, 2 * (Y + p), t, "fblr")
        for side in (-1, 1):
            g.box(m, x, side * (Y + (p - 0.02) / 2), z, w + 2 * p, p + 0.02, t, "ut")
            g.box(m, x + side * (w / 2 + (p - 0.02) / 2), 0, z, p + 0.02, 2 * Y - 0.04, t, "ut")
    g.box(BASE, x, 0, -0.30, w - 0.04, 2 * Y - 0.04, 0.27, "u")
    for sign in (-1, 1):
        # One shared projecting podium per column pair, articulated plinth courses.
        for m, z, t, width, depth in [
            (BASE, -0.30, 0.23, 3.12, 1.61),
            (BASE, 0.23, 0.33, 3.04, 1.56),
            (BASE, 0.33, 0.43, 3.11, 1.59),
            (LIME, 0.43, 1.19, 2.83, 1.47),
            (GRAY, 1.19, 1.28, 2.94, 1.51),
            (TRIM, 1.28, 1.39, 3.01, 1.56),
            (TRIM, 1.39, 1.50, 3.10, 1.60),
        ]:
            g.box(m, x, sign * (Y + 0.74), z, width, depth, t, "fblrt")
        for delta in (-0.647, 0.647):
            g.box(TRIM, x + delta, sign * (Y + 1.49), 0.5, 1.14, 0.07, 1.11)
            column(g, x + delta, sign * (Y + 0.76))


def arch(g, x, r):
    """Exact half-circle with continuous smooth intrados between the imposts."""
    angles = [pi * i / 24 for i in range(25)]

    def pt(t, radius, y):
        return (x + radius * cos(t), y, SPRING + radius * sin(t))

    def band(mat, profile, reverse=False):
        rows = [[pt(t, radius, y) for t in angles] for radius, y in profile]
        g.patch(mat, rows, smooth=True, reverse=reverse)

    band(TRIM, [(r, -Y), (r, Y)])
    # Transverse ribs divide the deep vault into recessed bays.
    for y in (-3.65, 0, 3.65):
        band(
            GRAY,
            [(r + 0.01, y - 0.17), (r - 0.078, y - 0.105), (r - 0.078, y + 0.105), (r + 0.01, y + 0.17)],
        )
        for side in (-1, 1):
            g.box(TRIM, x + side * (r - 0.03), y, 1.38, 0.14, 0.31, 4.12)
    for sign in (-1, 1):
        yy = sign * Y
        inside = [pt(t, r, yy) for t in angles]
        upper = [(a, b, BED) for a, b, _ in inside]
        g.patch(
            LIME,
            [inside, upper],
            reverse=sign == -1,
            uv=[[(a / 4.8, g.stone_v(z)) for a, b, z in row] for row in (inside, upper)],
        )
        # Two proud lips and a sunken channel with individual radial voussoirs.
        for m, profile in [
            (TRIM, [(0, 0), (0, 0.19), (0.065, 0.23), (0.11, 0.19), (0.11, 0.102)]),
            (GRAY, [(0.11, 0.102), (0.325, 0.102)]),
            (TRIM, [(0.325, 0.102), (0.325, 0.19), (0.39, 0.22), (0.44, 0.16), (0.44, -0.01)]),
        ]:
            band(m, [(r + u, yy + sign * v) for u, v in profile], reverse=sign < 0)
        for i in range(25):
            key = i == 12
            a, b = (i + 0.046) * pi / 25, (i + 0.954) * pi / 25
            levels = [(-0.04, 0.32), (0.45, 0.39)] if key else [(0.132, 0.15), (0.30, 0.15)]
            rows = []
            for u, v in levels:
                rows.append(
                    [
                        pt(t, r + u, yy + sign * d)
                        for t, d in [(a, 0.098), (a + 0.005, v), (b - 0.005, v), (b, 0.098)]
                    ]
                )
            g.patch(TRIM, rows, reverse=sign == -1)
            if key:
                g.quad(TRIM, *rows[0][::-sign])
                g.quad(TRIM, *rows[1][::sign])
                for offset in (-0.072, 0, 0.072):
                    g.box(
                        TRIM,
                        x + offset,
                        yy + sign * 0.374,
                        SPRING + r + 0.14,
                        0.044,
                        0.09,
                        SPRING + r + 0.425,
                    )
        for side in (-1, 1):
            for z, t, w, depth in [
                (3.89, 3.99, 0.53, 0.33),
                (3.99, 4.18, 0.60, 0.39),
                (4.18, SPRING, 0.74, 0.51),
            ]:
                g.box(TRIM, x + side * (r + 0.16), yy, z, w, depth, t)


def entablature(g):
    # Continuous architrave, recessed frieze, corona and projecting drip edge.
    g.stack(
        0,
        0,
        [
            (TRIM, BED, 7.10, 27.67, 11.46),
            (TRIM, 7.10, 7.28, 27.86, 11.56),
            (GRAY, 7.28, 7.37, 27.95, 11.68),
            (TRIM, 7.37, 7.49, 28.03, 11.82),
            (LIME, 7.49, 8.03, 27.70, 11.57),
            (TRIM, 8.03, 8.14, 27.98, 11.84),
            (TRIM, 8.14, 8.29, 28.25, 12.16),
            (GRAY, 8.29, 8.41, 28.52, 12.38),
            (TRIM, 8.41, 8.52, 28.85, 12.65),
            (TRIM, 8.52, 8.63, 29.06, 12.78),
        ],
    )
    # Shallow flat roof enclosed by a real parapet with stone copings and returns.
    g.box(ROOF, 0, 0, 8.626, 26.99, 10.60, 8.76, "fblrt")
    for sign in (-1, 1):
        for i in range(-42, 43):
            g.box(TRIM, i * 0.33, sign * 5.913, 7.89, 0.163, 0.31, 8.065, "fbrlu")
        for i in range(-17, 18):
            g.box(TRIM, sign * 13.95, i * 0.33, 7.89, 0.31, 0.163, 8.065, "fbrlu")
        for m, z, t, p in [(GRAY, 8.63, 8.81, 0.11), (LIME, 8.81, 9.54, 0), (TRIM, 9.54, 9.69, 0.090)]:
            g.box(m, 0, sign * 5.34, z, 2 * (EDGE + p), 0.49 + 2 * p, t)
            g.box(m, sign * (EDGE - 0.25), 0, z, 0.50 + 2 * p, 10.22, t)
        # Project the entablature forward over each pair of capitals.
        for a, b in PIERS:
            x = (a + b) / 2
            for m, z, t, w, d in [
                (TRIM, 6.96, 7.16, 3.10, 6.62),
                (GRAY, 7.16, 7.25, 3.23, 6.65),
                (TRIM, 7.25, 7.40, 3.40, 6.70),
                (TRIM, 7.40, 7.52, 3.51, 6.78),
                (LIME, 7.52, 8.11, 2.96, 6.48),
                (TRIM, 8.11, 8.24, 3.18, 6.55),
                (TRIM, 8.24, 8.37, 3.38, 6.66),
                (GRAY, 8.37, 8.49, 3.54, 6.72),
                (TRIM, 8.49, 8.67, 3.69, D / 2),
            ]:
                g.box(m, x, sign * (d + 5.56) / 2, z, w, d - 5.56, t)
            # Recessed limestone panels and a second step at the inner crowns.
            inner = abs(x) < 6
            h = 10.50 if inner else 9.97
            for m, z, t, w, d in [
                (GRAY, 8.67, 8.79, 3.06, 6.43),
                (LIME, 8.79, 9.23, 2.97, 6.37),
                (TRIM, 9.23, 9.32, 3.01, 6.40),
                (LIME, 9.32, h - 0.13, 2.57, 6.12),
                (TRIM, h - 0.13, h, 2.68, 6.19),
            ]:
                g.box(m, x, sign * (d + 4.85) / 2, z, w, d - 4.85, t)
            for k in range(-4, 5):
                g.box(TRIM, x + 0.333 * k, sign * 6.52, 7.96, 0.15, 0.23, 8.116, "fbrlu")
        # Frame stands proud of the flat central inscription field.
        g.box(LIME, 0, sign * 5.60, 8.77, 5.70, 1.04, 10.07)
        g.box(TRIM, 0, sign * 5.61, 10.07, 5.75, 1.19, 10.18)
        for z in (8.90, 9.925):
            g.box(TRIM, 0, sign * 6.162, z, 5.41, 0.17, z + 0.12)
        for x in (-2.625, 2.625):
            g.box(TRIM, x, sign * 6.162, 9.02, 0.16, 0.17, 9.925)
        y = sign * 6.132
        a = -sign * 2.55
        g.quad(
            GRAY,
            (-a, y, 8.99),
            (a, y, 8.99),
            (a, y, 9.95),
            (-a, y, 9.95),
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
        )
        g.uv[-4:] = [(0.002, 0.005), (0.998, 0.005), (0.998, 0.49), (0.002, 0.49)]


def pavilion(g, side):
    """Set-back glazing and iron gates sit outside the three clear passages."""
    x = side * (W / 2 - 1.87)
    y = D / 2 - 3.78
    g.stack(
        x,
        y,
        [
            (BASE, -0.30, 0.24, 3.62, 7.34),
            (GRAY, 0.24, 0.34, 3.57, 7.30),
            (LIME, 0.34, 0.88, 3.47, 7.22),
            (TRIM, 0.88, 0.98, 3.57, 7.30),
            (GLASS, 0.98, 3.02, 3.17, 6.86),
            (METAL, 3.02, 3.12, 3.35, 7.04),
            (TRIM, 3.12, 3.28, 3.64, 7.36),
            (LIME, 3.28, 3.89, 3.50, 7.22),
            (TRIM, 3.89, 4.06, 3.74, 7.56),
            (ROOF, 4.06, 4.135, 3.34, 7.11),
        ],
    )
    for s in (-1, 1):
        for end in (-1, 1):
            g.box(TRIM, x + s * 1.555, y + end * 3.386, 0.965, 0.37, 0.42, 3.125, "fblr")
        for k in range(-1, 2):
            g.box(METAL, x + 0.69 * k, y + s * 3.46, 0.975, 0.066, 0.14, 3.026, "fblr")
        for k in range(-3, 4):
            g.box(METAL, x + s * 1.606, y + k * 0.815, 0.975, 0.132, 0.063, 3.025, "fblr")
        for z in (1.01, 2.47, 2.956):
            g.box(METAL, x, y + s * 3.455, z, 2.87, 0.145, z + 0.065)
            g.box(METAL, x + s * 1.611, y, z, 0.143, 6.49, z + 0.065)
    # The pedestrian door has a solid bronze frame and a pull handle.
    g.box(METAL, x - side * 1.646, y + 0.405, 0.06, 0.24, 0.866, 2.47)
    g.box(GLASS, x - side * 1.773, y + 0.405, 0.18, 0.035, 0.715, 2.319)
    g.box(METAL, x - side * 1.819, y + 0.155, 0.93, 0.07, 0.045, 1.47)

    gy = -Y + 0.18
    for off in (13.99, W / 2 - 0.29):
        g.box(BASE, side * off, gy, -0.30, 0.52, 0.58, 0.31)
        g.box(LIME, side * off, gy, 0.31, 0.44, 0.46, 2.01)
        g.box(TRIM, side * off, gy, 2.01, 0.58, 0.62, 2.14)
        g.box(GRAY, side * off, gy, 2.14, 0.43, 0.43, 2.24)
    mid = side * (13.99 + W / 2 - 0.29) / 2
    span = W / 2 - 0.29 - 13.99 - 0.46
    g.box(BASE, mid, gy, -0.30, span + 0.04, 0.33, 0.053)
    for z in (0.145, 0.32, 1.41, 1.64):
        g.box(METAL, mid, gy, z, span, 0.103, z + 0.075)
    for k in range(-10, 11):
        u = mid + k * (span - 0.116) / 20
        w = 0.094 if k % 5 == 0 else 0.037
        g.box(METAL, u, gy, 0.073, w, w, 1.77)
        if k % 2 == 0:
            g.patch(
                METAL,
                [
                    [
                        (u - a, gy, z),
                        (u, gy - 0.052, z),
                        (u + a, gy, z),
                        (u, gy + 0.052, z),
                        (u - a, gy, z),
                    ]
                    for a, z in [(0.016, 1.75), (0.072, 1.826), (0.006, 1.97)]
                ],
                closed=True,
            )


def materials():
    mats = []
    for name, (hexcode, rough, metallic) in PALETTE.items():
        mat = bpy.data.materials.new(name)
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        rgb = np.array(list(bytes.fromhex(hexcode))) / 255
        bsdf.inputs["Base Color"].default_value = (*(((rgb + 0.055) / 1.055) ** 2.4), 1)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
        mats.append(mat)
    return mats


def texture(tree, image, channel):
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = channel
    tree.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    return tex


def image_data(name, pixels, data=False):
    h, w = pixels.shape[:2]
    out = bpy.data.images.new(name, width=w, height=h, alpha=False, is_data=data)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[:, :, :3] = (
        pixels
        if data
        else np.where(pixels < 0.0031308, 12.92 * pixels, 1.055 * pixels ** (1 / 2.4) - 0.055)
    )
    out.pixels.foreach_set(rgba.ravel())
    out.update()
    out.pack()
    return out


def stone(mats):
    """Local procedural stone PBR maps. No light or occlusion in the albedo."""
    rng = np.random.default_rng(1079770665)
    y, x = np.indices((SIZE, SIZE))

    def noise(n):
        # Periodic, bilinearly interpolated mineral inclusions at several scales.
        grid = rng.normal(size=(n, n)).astype(np.float32)
        i, u = np.divmod(x * n, SIZE)
        j, v = np.divmod(y * n, SIZE)
        u, v = u / SIZE, v / SIZE
        return ((1 - u) * grid[j, i] + u * grid[j, (i + 1) % n]) * (1 - v) + (
            (1 - u) * grid[(j + 1) % n, i] + u * grid[(j + 1) % n, (i + 1) % n]
        ) * v

    fine = rng.standard_normal(x.shape)
    veins = noise(12) * 0.028 + noise(38) * 0.025 + noise(110) * 0.022
    grain = fine * 0.048 + veins
    # Four ashlar headers by eight rows per 4.8 m repeat.
    horizontal = np.minimum(y % 128, 128 - y % 128)
    dx = (x + 128 * ((y // 128) % 2)) % 256
    vertical = np.minimum(dx, 256 - dx)
    seam = np.clip((2.5 - np.minimum(horizontal, vertical)) / 2.5, 0, 1)
    panels = rng.uniform(-0.047, 0.047, (8, 4))[y // 128, ((x + 128 * ((y // 128) % 2)) // 256) % 4]
    for slot, title, variation in [
        (LIME, "Ashlar", grain + panels - 0.38 * seam),
        (TRIM, "Cut stone", grain * 0.66),
        (BASE, "Flamed granite", grain[:512, :512] * 3.5),
        (GRAY, "Tablet", grain[:512, :] * 0.5),
    ]:
        tree = mats[slot].node_tree
        shader = tree.nodes.get("Principled BSDF")
        color = shader.inputs["Base Color"]
        rgb = np.asarray(color.default_value[:3]) * (1 + variation[:, :, None])
        if slot == GRAY:
            # Neutral, low-contrast carved inscription on the recessed front field.
            result = subprocess.run(
                [
                    "magick",
                    "-size",
                    "1024x256",
                    "xc:black",
                    "-gravity",
                    "center",
                    "-font",
                    "/usr/share/fonts/adobe-source-han-serif/SourceHanSerifCN-Bold.otf",
                    "-fill",
                    "white",
                    "-pointsize",
                    "127",
                    "-kerning",
                    "21",
                    "-annotate",
                    "+0+0",
                    "河南农业大学",
                    "-depth",
                    "8",
                    "gray:-",
                ],
                capture_output=True,
                check=True,
            )
            mask = np.frombuffer(result.stdout, np.uint8).reshape(256, 1024)[::-1] / 255
            rgb[:256] *= 1 - 0.55 * mask[:, :, None]
        tex = texture(tree, image_data(title, np.clip(rgb, 0, 1)), "UVMap")
        tree.links.new(tex.outputs["Color"], color)
        if slot == LIME:
            bump = 0.07 * fine + 0.14 * veins - 1.08 * seam
            du = np.roll(bump, 1, axis=1) - np.roll(bump, -1, axis=1)
            dv = np.roll(bump, 1, axis=0) - np.roll(bump, -1, axis=0)
            normal = np.stack((du, dv, np.ones_like(du)), axis=-1)
            normal = normal / np.linalg.norm(normal, axis=-1, keepdims=True) * 0.5 + 0.5
            base = texture(tree, image_data("Limestone joints", normal, True), "UVMap")
            normal_map = tree.nodes.new("ShaderNodeNormalMap")
            normal_map.uv_map = "UVMap"
            normal_map.inputs["Strength"].default_value = 0.46
            tree.links.new(base.outputs["Color"], normal_map.inputs["Color"])
            tree.links.new(normal_map.outputs["Normal"], shader.inputs["Normal"])


def denoise(pixels):
    """Cycles bake does not run its film denoiser. Filter the float bake via OIDN 2."""
    lib = ct.CDLL(str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so.2"))
    ptr, integer, size, string = ct.c_void_p, ct.c_int, ct.c_size_t, ct.c_char_p

    def call(name, result, *types):
        f = getattr(lib, "oidn" + name)
        f.argtypes, f.restype = types, result
        return f

    device = call("NewDevice", ptr, integer)(1)  # OIDN_DEVICE_TYPE_CPU
    call("CommitDevice", None, ptr)(device)
    handle = call("NewFilter", ptr, ptr, string)(device, b"RT")
    bind = call("SetSharedFilterImage", None, ptr, string, ptr, integer, size, size, size, size, size)
    inp = np.ascontiguousarray(pixels, dtype=np.float32)
    out = np.empty_like(inp)
    for name, array in [(b"color", inp), (b"output", out)]:
        bind(handle, name, array.ctypes.data, 3, SIZE, SIZE, 0, 0, 0)  # OIDN_FORMAT_FLOAT3
    call("CommitFilter", None, ptr)(handle)
    call("ExecuteFilter", None, ptr)(handle)
    msg = string()
    err = call("GetDeviceError", integer, ptr, ct.POINTER(string))(device, ct.byref(msg))
    call("ReleaseFilter", None, ptr)(handle)
    call("ReleaseDevice", None, ptr)(device)
    if err:
        raise RuntimeError(msg.value)
    assert np.isfinite(out).all()
    print("OpenImageDenoise RT OK, mean abs delta:", np.abs(out - inp).mean(), flush=True)
    return np.clip(out, 0, 1)


def bake(scene, obj, mats):
    target = bpy.data.images.new("Raw AO", width=SIZE, height=SIZE, float_buffer=True, is_data=True)
    nodes = []
    obj.data.uv_layers.active_index = 1
    obj.data.uv_layers[1].active_render = True
    for mat in mats:
        tree = mat.node_tree
        tex = texture(tree, target, "AO_UV")
        tree.nodes.active = tex
        tex.select = True
        nodes.append(tex)
    print("Baking AO", scene.cycles.device, scene.cycles.samples, flush=True)
    result = bpy.ops.object.bake(
        type="AO", margin=2, margin_type="EXTEND", uv_layer="AO_UV", use_clear=True
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    raw = np.empty(SIZE * SIZE * 4, dtype=np.float32)
    target.pixels.foreach_get(raw)
    raw = raw.reshape(SIZE, SIZE, 4)
    assert raw[:, :, 0].std() > 0.04
    clean = denoise(raw[:, :, :3])
    # Preserve some ambient bounce light in the deep vaults.
    img = image_data("South Gate AO", 0.30 + 0.70 * clean, True)
    img.filepath_raw = str(QA / "AO.png")
    img.file_format = "PNG"
    img.save()
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    group.nodes.new("NodeGroupInput")
    group.nodes.new("NodeGroupOutput")
    for mat, tex in zip(mats, nodes):
        tex.image = img
        tree = mat.node_tree
        output = tree.nodes.new("ShaderNodeGroup")
        output.node_tree = group
        tree.links.new(tex.outputs["Color"], output.inputs["Occlusion"])
    obj.data.uv_layers.active_index = 0
    obj.data.uv_layers[0].active_render = True


def export(obj):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = QA / (ID + ".glb")
    status = bpy.ops.export_scene.gltf(
        filepath=str(temp),
        export_format="GLB",
        export_yup=True,
        export_extras=True,
        use_selection=True,
        export_animations=False,
        export_cameras=False,
        export_image_format="WEBP",
        export_image_quality=93,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=18,
        export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=16,
    )
    if status != {"FINISHED"}:
        raise RuntimeError(status)
    content = temp.read_bytes()
    n = struct.unpack_from("<I", content, 12)[0]
    doc = json.loads(content[20 : 20 + n])
    (node,) = doc["nodes"]
    assert node["name"] == obj.name and node["extras"] == EXTRAS
    assert np.allclose(node["translation"], [CENTER[0], 0, -CENTER[1]], rtol=0, atol=0.00003)
    mats = doc["materials"]
    assert {m["name"] for m in mats} == set(PALETTE)
    assert all(m["occlusionTexture"]["texCoord"] == 1 for m in mats)
    # Blender emits one texture record per material even when the image is shared.
    occlusion_sources = {
        doc["textures"][m["occlusionTexture"]["index"]]["extensions"]["EXT_texture_webp"]["source"]
        for m in mats
    }
    assert len(occlusion_sources) == 1
    assert all(img["mimeType"] == "image/webp" for img in doc["images"])
    primitives = doc["meshes"][node["mesh"]]["primitives"]
    for p in primitives:
        assert "KHR_draco_mesh_compression" in p["extensions"]
        assert {"TEXCOORD_0", "TEXCOORD_1"} <= p["attributes"].keys()
    triangles = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives)
    print("GLB", len(content), "bytes", triangles, "triangles", flush=True)
    assert 10000 <= triangles <= 28000 and 800000 <= len(content) <= 2800000
    stats = {
        "bytes": len(content),
        "triangles": triangles,
        "materials": [m["name"] for m in mats],
        "node": node,
        "primitives": len(primitives),
        "ao": {
            "size": SIZE,
            "samples": SAMPLES,
            "device": "OPTIX",
            "denoiser": "OPENIMAGEDENOISE",
            "texCoord": 1,
        },
        "photo": "https://mek.henau.edu.cn/index.php?c=show&id=86",
    }
    (QA / "report.json").write_text(json.dumps(stats, indent=2) + "\n")
    temp.replace(OUTPUT)


def configure():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
    selected = [d.name for d in prefs.devices if d.use]
    if not selected:
        raise RuntimeError("OptiX device unavailable")
    print("OPTIX", selected, flush=True)
    scene.cycles.device = "GPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    return scene


def preview(scene, gate):
    # Everything added here belongs only to the QA scene (after export).
    scene.world = bpy.data.worlds.new("Daylight")
    tree = scene.world.node_tree
    env = tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(ROOT / "public/assets/textures/jiangnan_sky_day_2k.hdr"))
    bg = tree.nodes.get("Background")
    tree.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.57
    dir_sun = Vector((sin(radians(145)), cos(radians(145)), 1.11))
    bpy.ops.object.light_add(type="SUN")
    light = bpy.context.object
    light.rotation_euler = (-dir_sun).to_track_quat("-Z", "Y").to_euler()
    light.data.energy = 3.5
    light.data.color = (1, 0.95, 0.87)
    light.data.angle = radians(3.0)
    bpy.ops.mesh.primitive_plane_add(size=3000, location=gate.location)
    floor = bpy.context.object
    paving = bpy.data.materials.new("QA only")
    paving.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (
        0.46,
        0.44,
        0.398,
        1,
    )
    floor.data.materials.append(paving)
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    scene.camera = cam
    cam.data.clip_end = 4000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.cycles.samples = 6 if DRAFT else 18
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    focus = Vector((0, 0, 4.73))

    def place(eye, aim):
        cam.location = gate.location + Vector(eye)
        cam.rotation_euler = (Vector(aim) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()

    def render(name, w, h):
        scene.render.resolution_x, scene.render.resolution_y = w, h
        scene.render.filepath = str(QA / (name + ".png"))
        if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
            raise RuntimeError(name)

    views = [
        ("south_elevation", (0, -70, 4.73), focus, 42.4),
        ("south_three_quarter", (28, -49, 15.5), focus, 45),
        ("north_west", (-34, 48, 21.5), focus, 43),
        ("south_detail", (-11, -24, 2.3), (-3, -5, 4.77), 30),
    ]
    files = []
    for name, eye, aim, lens in views[: 2 if DRAFT else 4]:
        place(eye, aim)
        if name == "south_elevation":
            cam.data.type = "ORTHO"
            cam.data.ortho_scale = lens
        else:
            cam.data.type = "PERSP"
            cam.data.lens = lens
        render(name, 1200 if DRAFT else 1600, 600 if DRAFT else 800)
        files.append(str(QA / (name + ".png")))
    if not DRAFT:
        subprocess.run(
            [
                "magick",
                "montage",
                *files,
                "-background",
                "#f9f7f4",
                "-tile",
                "2x2",
                "-geometry",
                "1050x525+5+5",
                "-depth",
                "8",
                str(QA / "preview_sheet.png"),
            ],
            check=True,
        )

    ref = QA / "henau_ref.jpg"
    if ref.is_file():
        scene.render.film_transparent = True
        floor.hide_render = True
        cam.data.type = "PERSP"
        cam.data.lens = 43.2
        place((0, -58.55, 1.75), (0, 0, 5.99))
        render("photo_match", 1000, 660)
        subprocess.run(
            [
                "magick",
                str(ref),
                "(",
                str(QA / "photo_match.png"),
                "-channel",
                "A",
                "-evaluate",
                "multiply",
                ".5",
                "+channel",
                ")",
                "-compose",
                "over",
                "-composite",
                str(QA / "overlay_50.png"),
            ],
            check=True,
        )


def main():
    QA.mkdir(parents=True, exist_ok=True)
    scene = configure()
    g = Masonry()
    for left, right in PIERS:
        pier(g, left, right)
    for x, r in ARCHES:
        arch(g, x, r)
    entablature(g)
    for sign in (-1, 1):
        pavilion(g, sign)
    mats = materials()
    stone(mats)
    obj = g.finish(mats)
    if not DRAFT:
        bake(scene, obj, mats)
        export(obj)
    preview(scene, obj)
    print("SOUTH GATE OK", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - propagate any build failure to the shell.
        traceback.print_exc()
        sys.exit(1)

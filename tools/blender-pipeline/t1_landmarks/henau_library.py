"""HENAU Longzihu library. Run from repo root with

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/henau_library.py

-- --clay builds the photo check only. -- --qa-glb verifies the published file.
No network access during build.
Optional QA photo can be saved under QA with its original file name:
https://lib.henau.edu.cn/upload/image/43717B42B30EC31721A766C3B40F0FA9.jpg
Also checked against https://www.henau.edu.cn/info/1002/1539.htm .
Observed south elevation takes precedence over the concept render. The hidden
entrance, side/rear finishes, monitor and plant details are schematic (细节待核).
"""

import itertools
import json
import math
import struct
import subprocess
import sys
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

PIPE = Path(__file__).resolve().parents[1]
ROOT = PIPE.parents[1]
QA = PIPE / ".qa/t1/henau_library"
ID = "henau-bldg-574091420"
TARGET = ROOT / f"public/assets/models/landmarks/{ID}.glb"
TEX = ROOT / "public/assets/textures"
PHOTO = QA / "43717B42B30EC31721A766C3B40F0FA9.jpg"
CAMPUS = json.loads((ROOT / "data/spatial/campuses/henau-longzihu.json").read_text())
SOURCE = next(b for b in CAMPUS["buildings"] if b["building_id"] == ID)
CX, CY = SOURCE["centroid_enu"]
CUES = json.loads((ROOT / "private/campus-sources/henau-longzihu/data/campus_data.json").read_text())[
    "heroLandmarks"
]["library_palace"]
EXTRAS = {
    "buildingId": ID,
    "siteId": "site-henau-longzihu",
    "category": SOURCE["category"],
    "isHeroLandmark": SOURCE["is_hero_landmark"],
}
# Design coordinates in metres. Bilinear transfer preserves all four OSM corners,
# including the slightly different north/south edge lengths.
W, D = 111.24, 47.30
assert SOURCE["body_height_m"] == 22 and SOURCE["levels"] == 5
CORNERS = np.array(SOURCE["footprint_enu"][:4]) - [CX, CY]
NW, NE, SE, SW = CORNERS
YAW = math.atan2(*(SE - SW)[::-1])
N = 2048

PALETTE = {
    "MAT_WALL_LIMESTONE": ("DCCEB9", 0.83, 0),
    "MAT_TRIM_STONE": ("F4EDDE", 0.73, 0),
    "MAT_WALL_REDBRICK": ("AA6147", 0.87, 0),
    "MAT_WALL_GRAY_STONE": ("BBB9B2", 0.81, 0),
    "MAT_PLINTH_DARK": ("555657", 0.76, 0.03),
    "MAT_GLASS_CURTAIN": ("39536B", 0.09, 0.44),
    "MAT_GLASS_WINDOW": ("394654", 0.115, 0.37),
    "MAT_METAL_DARK": ("42434A", 0.38, 0.68),
    "MAT_ROOF_CONCRETE": ("ABA89F", 0.89, 0),
}
STONE, TRIM, BRICK, GREY, GRANITE, GLASS, PANE, METAL, ROOF = range(9)
# Dark, non-metallic linings share the granite draw call using a vertex tint.
MAT_INTERIOR_DARK = 9


class Builder:
    """Single drawable. Frames use +x right, +y into the wall, +z up."""

    def __init__(self):
        self.v, self.f, self.m, self.normals, self.colors = [], [], [], [], []
        self.frame()

    def frame(self, x=0, y=0, a=0):
        self.transform = x, y, cos(a), sin(a)

    def face(self, mat, *pts, normals=None, tint=(1, 1, 1)):
        x, y, c, s = self.transform
        i = len(self.v)
        self.v.extend((x + c * u - s * v, y + s * u + c * v, z) for u, v, z in pts)
        self.f.append(tuple(range(i, i + len(pts))))
        if mat == MAT_INTERIOR_DARK:
            mat, tint = GRANITE, (0.13, 0.155, 0.20)
        self.colors.extend([(*tint, 1)] * len(pts))
        self.m.append(mat)
        if normals is None:
            self.normals.extend([(0, 0, 0)] * len(pts))
        else:
            self.normals.extend((c * u - s * v, s * u + c * v, z) for u, v, z in normals)

    def wall(self, m, x1, x2, y, z, top, **kw):
        self.face(m, (x1, y, z), (x2, y, z), (x2, y, top), (x1, y, top), **kw)

    def slab(self, m, x, y, z, w, d, h, show="flrbt"):
        a, b, l, r, t = x - w / 2, x + w / 2, y - d / 2, y + d / 2, z + h
        if "f" in show:
            self.wall(m, a, b, l, z, t)
        if "b" in show:
            self.wall(m, b, a, r, z, t)
        if "l" in show:
            self.face(m, (a, r, z), (a, l, z), (a, l, t), (a, r, t))
        if "r" in show:
            self.face(m, (b, l, z), (b, r, z), (b, r, t), (b, l, t))
        if "t" in show:
            self.face(m, (a, l, t), (b, l, t), (b, r, t), (a, r, t))
        if "u" in show:
            self.face(m, (a, r, z), (b, r, z), (b, l, z), (a, l, z))

    def beam(self, m, p, q, w, d=None, show="flrb"):
        # Tangent-aligned solid section, also used for the sloped handrails.
        p, q = Vector(p), Vector(q)
        axis = (q - p).normalized()
        u = axis.cross(Vector((0, 1, 0)))
        if u.length < 0.001:
            u = axis.cross(Vector((0, 0, 1)))
        u = u.normalized() * w / 2
        v = axis.cross(u).normalized() * (d or w) / 2
        corners = [-u - v, u - v, u + v, v - u]
        for i, ch in enumerate("flrb"):
            if ch in show:
                a, b = corners[i - 1], corners[i]
                self.face(m, p + a, p + b, q + b, q + a)

    def turn(self, x, y, profile, n=12, offset=0):
        """Surface of revolution, radially smooth with sharp moulding breaks."""
        for (z, r, _), (Z, R, m) in itertools.pairwise(profile):
            dr, dz = r - R, Z - z
            for j in range(n):
                a, b = tau * j / n + offset, tau * (j + 1) / n + offset
                pts, ns = [], []
                for radius, theta, height in [(r, a, z), (r, b, z), (R, b, Z), (R, a, Z)]:
                    if radius == 0 and theta == a:
                        continue
                    pts.append((x + radius * cos(theta), y + radius * sin(theta), height))
                    ns.append(Vector((dz * cos(theta), dz * sin(theta), dr)).normalized())
                self.face(m, *pts, normals=ns)

    def finish(self, materials):
        xyz = np.array(self.v)
        u, v = xyz[:, :1] / W + 0.5, xyz[:, 1:2] / D + 0.5
        assert min(u.min(), v.min()) >= -1e-6 and max(u.max(), v.max()) <= 1.000001, xyz[
            np.argmax(np.abs(xyz[:, :2] / (W, D)).max(axis=1))
        ]
        xyz[:, :2] = (1 - v) * ((1 - u) * SW + u * SE) + v * ((1 - u) * NW + u * NE)
        mesh = bpy.data.meshes.new("GEO__" + ID)
        mesh.from_pydata(xyz.tolist(), [], self.f)
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.asarray(self.m, np.int32))
        mesh.polygons.foreach_set("use_smooth", np.ones(len(self.f), bool))
        mesh.update()
        normals = np.array(self.normals)
        normals[:, :2] = normals[:, :2] @ [[cos(YAW), sin(YAW)], [-sin(YAW), cos(YAW)]]
        mesh.normals_split_custom_set_from_vertices(normals.tolist())
        col = mesh.color_attributes.new(name="StoneAndGlass", type="BYTE_COLOR", domain="POINT")
        col.data.foreach_set("color", np.array(self.colors, dtype=np.float32).ravel())
        # Tile masonry in the building frame, independent of the light-map charts.
        points = np.array(self.v)
        uv = np.zeros((len(points), 2))
        for face in self.f:
            a, b, c = (points[i] for i in face[:3])
            axis = abs(np.cross(b - a, c - a)).argmax()
            uv[list(face)] = points[list(face)][:, [(1, 2), (0, 2), (0, 1)][axis]]
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.float32(uv / 4.8).ravel())
        obj = bpy.data.objects.new("BLDG__" + ID, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = CX, CY, 0
        for key, value in EXTRAS.items():
            obj[key] = value
        print("Library triangles:", sum(len(f) - 2 for f in self.f), flush=True)
        return obj


def terrace(g):
    # Full ENU footprint along the bottom. Cut the south tread run into the podium.
    b = g.slab
    b(GRANITE, 0, 0, -0.30, W, D, 0.32, "flrbtu")
    b(GRANITE, 0, 2.25, 0.02, W, D - 4.5, 1.22)
    b(GREY, 0, 2.25, 1.24, W, D - 4.5, 0.26)
    for side in (-1, 1):
        span = W / 2 - 17
        x = side * (17 + span / 2)
        b(GRANITE, x, -21.4, 0.02, span, 4.5, 1.22, "flrt")
        b(GREY, x, -21.4, 1.24, span, 4.5, 0.26, "flrt")
        b(TRIM, x, -23.52, 1.11, span, 0.26, 0.12, "flr")
        # Balustrades. Copings, square posts, and intermediate stone balusters.
        for i in range(11):
            p = side * (17.48 + i * 3.72)
            b(STONE, p, -22.98, 1.5, 0.49, 0.54, 1.03, "flrb")
            b(TRIM, p, -22.98, 2.53, 0.59, 0.64, 0.14)
        for i in range(60):
            p = side * (17.48 + (i + 0.5) * 0.62)
            b(STONE, p, -22.98, 1.65, 0.16, 0.19, 0.72, "flrb")
        for z, w, h in [(1.5, 0.39, 0.16), (2.36, 0.35, 0.16)]:
            b(TRIM, side * 36.08, -22.98, z, 37.2, w, h)
        # Paired granite flower troughs, open top with a recessed soil bed.
        for x0 in [side * 8.6, side * 16.35]:
            for i in range(3):
                y, z = -22.9 + 1.5 * i, 0.48 + i * 0.5
                b(GREY, x0, y, z - 0.46, 1.28, 1.49, 0.95)
                b(TRIM, x0, y, z + 0.49, 1.38, 1.5, 0.12)
                b(MAT_INTERIOR_DARK, x0, y, z + 0.61, 1.12, 1.27, 0.01, "t")
                for s in (-1, 1):
                    b(STONE, x0 + s * 0.63, y, z + 0.61, 0.14, 1.5, 0.12)
                    b(STONE, x0, y + s * 0.69, z + 0.61, 1.13, 0.12, 0.12)
        for i in range(4):
            y = -23.37 + i * 1.31
            b(METAL, side * 15.47, y, 0.15 + i * 0.45, 0.075, 0.075, 0.98, "flrb")
        g.beam(METAL, (side * 15.47, -23.46, 1.08), (side * 15.47, -19.16, 2.56), 0.10)
    for i in range(10):
        y, z = -23.65 + 0.45 * i, 0.15 * (i + 1)
        b(GREY, 0, y + 0.225, z - 0.15, 34, 0.45, 0.15, "ft")
        b(TRIM, 0, y + 0.028, z - 0.048, 34, 0.056, 0.048, "f")


def column(g, x, y, z, top, r, sections=12):
    # Base, tapered shaft, neck, echinus and abacus.
    g.slab(STONE, x, y, z, r * 2.46, r * 2.46, 0.26)
    g.turn(
        x,
        y,
        [
            (z + 0.26, 1.18 * r, None),
            (z + 0.45, 1.18 * r, TRIM),
            (z + 0.63, r, TRIM),
            (top - 0.68, 0.88 * r, TRIM),
            (top - 0.54, 1.01 * r, STONE),
            (top - 0.43, 0.99 * r, TRIM),
            (top - 0.25, 1.18 * r, TRIM),
        ],
        sections,
    )
    g.slab(TRIM, x, y, top - 0.25, 2.46 * r, 2.46 * r, 0.25, "flrbu")


def pediment(g, x, y, z, w, h, depth, large=False):
    # Raking cornice with nested stone fillets around a recessed tympanum.
    l, r = x - w / 2, x + w / 2
    pts = [(l, y, z), (r, y, z), (x, y, z + h)]
    g.face(STONE, *pts)
    g.face(STONE, *[(u, v + depth, t) for u, v, t in reversed(pts)])
    for end in [l, r]:
        a, b = ((end, z), (x, z + h)) if end == l else ((x, z + h), (end, z))
        g.face(METAL, (a[0], y, a[1]), (b[0], y, b[1]), (b[0], y + depth, b[1]), (a[0], y + depth, a[1]))
        for size, height, mat, dy in [
            (w * 0.02, 0, TRIM, 0.06),
            (w * 0.009, -w * 0.021, TRIM, 0.05),
            (w * 0.008, w * 0.012, GREY, 0.08),
        ]:
            g.beam(mat, (end, y - dy, z + height), (x, y - dy, z + h + height), size, 0.36)
    g.slab(TRIM, x, y + 0.08, z - 0.22, w + 0.42, 0.9, 0.27, "flrtu")
    if w > 4:
        acanthus(g, x, y, z, w, h, large)


def acanthus(g, x, y, z, w, h, large):
    """Mirrored moulded sprays. Control points measured in the south photo,
    relative to the pediment centre and its bottom cornice (1000 x 250 units).
    The two sloping faces of each stroke meet at a tapered raised arris.
    """
    strokes = [
        (0, 62, 61, 62, 29, 182, 4, 157),
        (0, 43, 85, 18, 116, 137, 159, 88),
        (159, 88, 175, 59, 136, 54, 147, 74),
        (5, 32, 40, 80, 4, 68, 0, 56),
        (32, 41, 111, 62, 149, 3, 91, 27),
        (118, 81, 176, 121, 190, 11, 256, 51),
        (181, 56, 232, 12, 225, 97, 242, 75),
        (205, 52, 262, 36, 305, 55, 353, 21),
    ]
    if large:
        strokes += [
            (0, 171, 7, 207, 27, 172, 16, 163),
            (2, 168, 48, 212, 78, 87, 34, 94),
            (23, 75, 68, 113, 48, 138, 86, 142),
            (86, 142, 107, 125, 66, 113, 82, 131),
            (73, 66, 89, 95, 131, 75, 109, 62),
            (38, 42, 61, 27, 46, 6, 31, 23),
            (9, 38, 29, 66, 63, 64, 51, 48),
            (63, 45, 89, 36, 82, 18, 62, 22),
            (84, 78, 136, 170, 114, 93, 105, 97),
            (109, 96, 140, 109, 141, 132, 116, 120),
            (136, 98, 210, 120, 120, -3, 139, 38),
            (159, 83, 207, 86, 169, 41, 147, 55),
            (190, 51, 205, 87, 227, 66, 217, 59),
            (219, 42, 231, 1, 274, 29, 257, 48),
            (244, 47, 259, 99, 277, 53, 268, 58),
            (249, 43, 273, 43, 305, 8, 282, 22),
            (302, 36, 313, 1, 333, 45, 303, 29),
            (306, 25, 294, 77, 276, 26, 302, 36),
        ]
    for side in (-1, 1):
        for i, coords in enumerate(strokes):
            P = np.array(coords, dtype=float).reshape(4, 2)
            P[:, 0] *= side * w / 1000
            P[:, 1] *= h / 250
            prev = None
            for t in np.linspace(0, 1, 9 if large else 5):
                u = 1 - t
                centre = np.array([u**3, 3 * u * u * t, 3 * u * t * t, t**3]) @ P
                vel = np.array([u * u, 2 * u * t, t * t]) @ np.diff(P, axis=0)
                f = 0.27 + 0.73 * math.sin(t * pi) ** 0.68
                n = np.array([-vel[1], vel[0]]) / np.linalg.norm(vel) * f * w * 0.0036
                rail = []
                for j in (-1, 0, 1):
                    a, c = centre + n * j
                    rail.append(
                        (x + a, y - 0.006 - (0.0029 * f + 0.00016 * (i % 3)) * w * (1 - abs(j)), z + c)
                    )
                if prev:
                    for k in (0, 1):
                        g.face(TRIM, prev[k], rail[k], rail[k + 1], prev[k + 1])
                prev = rail


def arched_light(g, x, y, z, top, w, steps=10):
    """Stone spandrel and 0.35 m deep intrados, with a recessed glazed fanlight."""
    r = w / 2
    spring = top - r
    gl = y + 0.35
    left, right = x - r, x + r
    g.wall(MAT_INTERIOR_DARK, left, right, gl + 0.07, z, top)
    g.wall(PANE, left, right, gl, z, spring)
    pivot = (x, gl, spring)
    for i in range(steps):
        a, b = pi * i / steps, pi * (i + 1) / steps

        def arch(t, rad=r, dy=0):
            return (x + rad * cos(t), y + dy, spring + rad * sin(t))

        g.face(PANE, pivot, arch(a, dy=0.35), arch(b, dy=0.35))
        g.face(STONE, arch(a), arch(b), arch(b, dy=0.35), arch(a, dy=0.35))
        g.face(
            TRIM, arch(a, r + 0.11, -0.03), arch(b, r + 0.11, -0.03), arch(b, dy=-0.03), arch(a, dy=-0.03)
        )
        g.face(STONE, arch(a), (arch(a)[0], y, top + 0.18), (arch(b)[0], y, top + 0.18), arch(b))
    for s in (-1, 1):
        a = x + s * r
        g.face(STONE, (a, y, z), (a, gl, z), (a, gl, spring), (a, y, spring)) if s < 0 else g.face(
            STONE, (a, gl, z), (a, y, z), (a, y, spring), (a, gl, spring)
        )
        g.slab(METAL, a - s * 0.038, gl - 0.022, z, 0.075, 0.07, spring - z, "flr")
    g.slab(TRIM, x, y + 0.07, z - 0.16, w + 0.28, 0.66, 0.16, "flrt")
    g.slab(METAL, x, gl - 0.038, z, 0.065, 0.085, top - z, "flr")
    for t in (z + (spring - z) * 0.39, z + (spring - z) * 0.74, spring):
        g.slab(METAL, x, gl - 0.035, t - 0.065, w, 0.08, 0.13, "ftu")


def hipped(g, x, y, z, w, d, height, inset):
    low = [(x - w / 2, y - d / 2), (x + w / 2, y - d / 2), (x + w / 2, y + d / 2), (x - w / 2, y + d / 2)]
    high = [(x + (u - x) * (1 - 2 * inset / w), y + (v - y) * (1 - 2 * inset / d)) for u, v in low]
    for i in range(4):
        g.face(METAL, (*low[i - 1], z), (*low[i], z), (*high[i], z + height), (*high[i - 1], z + height))
        g.beam(GRANITE, (*low[i], z), (*high[i], z + height), 0.115)
        if height > 2:
            for t in np.linspace(0.05, 0.95, 14):
                a = [(1 - t) * l + t * r for l, r in zip(low[i - 1], low[i])]
                c = [(1 - t) * l + t * r for l, r in zip(high[i - 1], high[i])]
                g.beam(GRANITE, (*a, z + 0.02), (*c, z + height + 0.02), 0.041, 0.043, "flr")
    g.slab(GRANITE, x, y, z + height, w - 2 * inset + 0.22, d - 2 * inset + 0.22, 0.18)


def hall(g):
    b = g.slab
    # Recessed curtain screen and two full-height stone returns.
    b(MAT_INTERIOR_DARK, 0, 2.74, 1.5, 27.8, 33.7, 16.4, "flr")
    y = -14.25
    g.wall(GLASS, -13.9, 13.9, y, 1.5, 17.92)
    for i in range(19):
        x = (i - 9) * 1.535
        b(METAL, x, y - 0.103, 1.5, 0.105, 0.25, 16.45, "flr")
    for row in range(1, 9):
        z = 1.48 + row * 1.82
        b(METAL, 0, y - 0.115, z, 27.8, 0.25, 0.12, "ftu")
        if row % 2 == 0:
            b(PANE, 0, y - 0.022, z - 0.36, 27.8, 0.09, 0.37, "f")
    for i in range(7):
        x = (i - 3) * 1.13
        b(METAL, x, y - 0.24, 1.51, 0.08, 0.14, 2.89, "flr")
    b(GRANITE, 0, y - 0.24, 4.4, 7, 0.18, 0.38)
    # Masonry surrounds in front of the recessed glass match the portico arches.
    for i in range(-3, 4):
        x = i * 3.73
        for s in (-1, 1):
            start = 5.55 if abs(x + s * 1.63) < 5.36 else 1.5
            b(STONE, x + s * 1.63, y - 0.37, start, 0.47, 0.31, 15.72 - start, "flr")
            if start == 1.5:
                b(GREY, x + s * 1.63, y - 0.395, 1.5, 0.49, 0.4, 0.55, "flrt")
        for j in range(10):

            def edge(k, d=0, x=x):
                a = k * pi / 10
                return x + 1.40 * cos(a), y - 0.53 + d, 14.1 + 1.40 * sin(a)

            a, c = edge(j), edge(j + 1)
            g.face(STONE, a, (a[0], a[1], 15.77), (c[0], c[1], 15.77), c)
            g.face(TRIM, a, c, edge(j + 1, 0.3), edge(j, 0.3))
    for s in (-1, 1):
        b(STONE, s * 11.47, -13.24, 18.84, 1.88, 1.4, 1.05)
        b(PANE, s * 11.47, -13.99, 18.91, 0.93, 0.18, 0.76)
        pediment(g, s * 11.47, -14.18, 19.81, 2.15, 0.68, 1.74)
    for side in (-1, 1):
        for x in (12.15, 13.52):
            b(STONE, side * x, -15.39, 1.5, 0.82, 2.8, 16.4, "flr")
            b(TRIM, side * x, -15.47, 1.5, 1.1, 3, 0.74)
            b(TRIM, side * x, -15.47, 17.1, 1.1, 3, 0.4)
    # Six-column temple front; the two central shafts have wider spacing.
    for x in (-10.86, -6.56, -2.26, 2.26, 6.56, 10.86):
        b(STONE, x, -17.58, 1.5, 1.64, 1.64, 1.25)
        column(g, x, -17.58, 2.75, 15.55, 0.67)
    b(STONE, 0, -15.51, 15.55, 23.74, 6.15, 1.43, "flrbu")
    for z, w, d, h, m in [
        (15.55, 24.2, 6.31, 0.28, TRIM),
        (16.7, 24.54, 6.7, 0.3, TRIM),
        (17, 24.75, 6.99, 0.31, STONE),
        (17.31, 25.1, 7.25, 0.28, TRIM),
    ]:
        b(m, 0, -15.5, z, w, d, h, "flrtu")
    # Shadow line and dentil course immediately above the column capitals.
    b(TRIM, 0, -18.62, 15.92, 23.8, 0.16, 0.12, "ftu")
    for u in np.linspace(-11.69, 11.69, 79):
        b(STONE, u, -18.63, 16.13, 0.125, 0.15, 0.52, "flr")
    pediment(g, 0, -19, 17.53, 24.95, 6.16, 6.1, True)
    # Glass canopy cantilevered into the portico, anchored back to the mullions.
    b(GLASS, 0, -15.69, 5.45, 11.5, 2.8, 0.11, "flrbtu")
    for i in range(-5, 6):
        b(METAL, i * 1.11, -15.69, 5.3, 0.089, 2.9, 0.22, "flrbu")
    b(METAL, 0, -17.14, 5.31, 11.67, 0.16, 0.28, "flrbu")
    for s in (-1, 1):
        for x in (1.54, 4.6):
            g.beam(METAL, (x * s, -14.39, 7.46), (x * s, -17.13, 5.55), 0.082)
    # Central stepped parapet, an inset roof and its dark sloping apron.
    b(STONE, 0, 3.17, 17.87, 28.3, 33.2, 1.06)
    b(TRIM, 0, 3.17, 18.93, 28.87, 33.72, 0.27)
    hipped(g, 0, 3.17, 19.2, 28.66, 33.4, 0.89, 1.8)


def gallery(g, w, y, z, top, n):
    """Tall south windows separated by stone reveals and projecting sills."""
    pitch = w / n
    r = pitch * 0.295
    for j in range(n):
        x = (j + 0.5) * pitch - w / 2
        arched_light(g, x, y, z, top, r * 2, 8)
        for s in (-1, 1):
            a, c = sorted((x + s * r, x + s * pitch * 0.5))
            g.wall(STONE, a, c, y, z, top + 0.18)
        if j:
            column(g, x - pitch / 2, y - 0.31, z - 0.10, top + 0.41, 0.32, 8)
        # Recessed arcade basement and belt course.
        arched_light(g, x, y - 0.12, 1.95, z - 0.52, 1.37, 6)
        for s in (-1, 1):
            a, c = sorted((x + s * 0.685, x + s * pitch * 0.5))
            g.wall(STONE, a, c, y - 0.12, 1.95, z - 0.34)
    g.slab(GREY, 0, y + 0.1, 1.5, w, 1, 0.45, "ft")
    g.slab(TRIM, 0, y + 0.07, z - 0.34, w, 1.2, 0.34, "ftu")
    g.slab(STONE, 0, y, top + 0.18, w, 1.35, 0.56, "ftu")
    g.slab(TRIM, 0, y - 0.1, top + 0.74, w, 1.75, 0.27, "ftu")


def panel_run(g, w, top, count, brick=True):
    # Unverified returns: neutral vertical bays without speculative room layouts.
    b = g.slab
    pitch = w / count
    b(GREY, 0, 0.22, 1.5, w, 0.8, 0.62, "ft")
    b(STONE, 0, 0.2, top - 0.6, w, 0.73, 0.6, "ftu")
    for j in range(count):
        x = -w / 2 + pitch * (j + 0.5)
        p = pitch * 0.34
        g.wall(MAT_INTERIOR_DARK, x - p, x + p, 0.45, 2.05, top - 0.47)
        g.wall(PANE, x - p + 0.06, x + p - 0.06, 0.35, 2.12, top - 0.6)
        for side in (-1, 1):
            a, c = sorted((x + side * p, x + side * pitch * 0.5))
            b(STONE, (a + c) / 2, 0.2, 2.1, c - a, 0.4, top - 2.7, "flr")
        if j:
            b(BRICK if brick else TRIM, x - pitch / 2, -0.083, 2.1, pitch * 0.21, 0.2, top - 2.7, "flr")
        b(METAL, x, 0.293, 2.12, 0.09, 0.135, top - 2.72, "flr")
        for z in np.arange(5.35, top - 1, 3.51):
            b(GREY if brick else METAL, x, 0.19, z, p * 2, 0.37, 0.39 if brick else 0.17, "ftu")
        b(TRIM, x, 0.05, 2.08, 2 * p + 0.16, 0.65, 0.15, "ftu")


def pavilion(g, x, outer):
    b = g.slab
    width, y, back = (9.1, -18, 20) if outer else (9.4, -17.96, 20)
    top = 13.54 if outer else 17.55
    mid = (back + y) / 2
    # Two rectangular pilasters and a tall arch, at each of the four risalits.
    b(
        STONE,
        x,
        mid + 0.3,
        1.5,
        width,
        back - y - 0.6,
        top - 1.5,
        ("l" if x > 0 else "r") if outer else "lr",
    )
    b(STONE, x, y + 0.17, 1.5, width, 0.83, 4.32, "flrt")
    b(GREY, x, y, 1.5, width, 0.98, 0.71)
    b(TRIM, x, y, 5.67, width + 0.34, 1.46, 0.3)
    w = 2.52 if outer else 2.75
    arched_light(g, x, y, 5.97, top - 2.10, w, 12)
    for s in (-1, 1):
        a, c = sorted((x + s * w / 2, x + s * width / 2))
        g.wall(STONE, a, c, y, 5.97, top - 1.92)
        column(g, x + s * 2.86, y - 0.4, 5.97, top - 1.56, 0.59)
        b(STONE, x + s * (width / 2 - 0.39), y - 0.09, 5.97, 0.78, 0.38, top - 7.61, "flr")
        b(TRIM, x + s * (width / 2 - 0.39), y - 0.09, top - 1.94, 0.91, 0.6, 0.3)
    b(STONE, x, y - 0.05, top - 1.92, width, 0.88, 1.79)
    b(TRIM, x, y - 0.34, top - 1.5, width + 0.39, 1.44, 0.2)
    b(TRIM, x, mid, top - 0.33, width + 0.55, back - y + 1.24, 0.36)
    pediment(g, x, y - 0.98, top, width + 0.13, 2.13, 1.64)
    z = top + 0.03
    rise = 3.89 if not outer else 3.68
    b(STONE, x, mid + 0.62, z, width - 0.32, back - y - 1.36, rise)
    for sign in [-1, 1]:
        b(TRIM, x + sign * (width * 0.5 - 0.49), y + 1.15, z, 0.42, 0.52, rise - 0.48, "flr")
        b(GREY, x + sign * (width * 0.5 - 1.05), y + 1.25, z + 0.21, 0.093, 0.27, rise - 0.95, "flr")
        g.beam(
            GREY, (x, y + 1.11, z + 2.4), (x + sign * (width * 0.5 - 1.05), y + 1.11, z + 1), 0.11, 0.10
        )
    b(GREY, x, y + 1.12, z + rise - 0.76, width - 2.06, 0.28, 0.093, "flru")
    b(GREY, x, mid + 0.62, z + rise - 0.48, width + 0.02, back - y - 1.07, 0.34)
    b(TRIM, x, mid + 0.62, z + rise - 0.14, width + 0.47, back - y - 0.69, 0.19)
    if outer:
        for i in range(4):
            hipped(g, x, -12.16 + 9 * i, z + rise + 0.05, width - 0.16, 9, 4.83 - 0.46 * i, 1.61)
    else:
        b(ROOF, x, mid + 0.62, z + rise + 0.05, width - 0.34, back - y - 1.4, 0.04)
        for s in (-1, 1):
            b(STONE, x + s * 4.25, mid + 0.62, z + rise, 0.35, back - y - 1.73, 0.44)
            b(TRIM, x + s * 4.25, mid + 0.62, z + rise + 0.44, 0.48, back - y - 1.66, 0.12)


def skylight(g, x, y):
    # Paired monitor roofs over the two reading rooms.
    z = 14.2
    b = g.slab
    b(GRANITE, x, y, z, 19.7, 10.6, 0.63)
    for s in (-1, 1):
        a, c = y + s * 5.08, y
        pts = [
            (x - 9.66, a, z + 0.63),
            (x + 9.66, a, z + 0.63),
            (x + 9.66, c, z + 3.16),
            (x - 9.66, c, z + 3.16),
        ]
        g.face(GLASS, *(pts if s < 0 else pts[::-1]))
        for i in range(-7, 8):
            u = x + 1.38 * i
            g.beam(METAL, (u, a, z + 0.64), (u, c, z + 3.17), 0.12)
        for i in range(1, 4):
            b(METAL, x, y + s * 5.08 * (1 - i / 4), z + 0.6 + 2.53 * i / 4, 19.34, 0.1, 0.125)
        edge = x + s * 9.66
        pts = [(edge, y - 5.08, z + 0.63), (edge, y + 5.08, z + 0.63), (edge, c, z + 3.16)]
        g.face(PANE, *(pts if s > 0 else pts[::-1]))
    b(GREY, x, y, z + 3.14, 19.58, 0.31, 0.21)
    b(ROOF, x, y + 10.24, z, 15, 4.11, 1.94)
    for s in (-1, 1):
        for i in range(5):
            b(GRANITE, x, y + 10.24 + s * 2.1, z + 0.32 + i * 0.28, 14.3, 0.16, 0.155, "ftu")
    b(GREY, x, y + 10.24, z + 1.94, 15.32, 4.25, 0.26)


def wings(g):
    for s in (-1, 1):
        x = s * 34.34
        g.frame(x, 0)
        g.slab(STONE, 0, 2.61, 1.5, 22.7, 32.84, 12.2, "lrt")
        gallery(g, 22.7, -14.42, 5.98, 12.36, 8)
        g.slab(TRIM, 0, 2.42, 13.37, 22.75, 34.68, 0.47, "flrbt")
        g.slab(ROOF, 0, 2.35, 13.84, 22.7, 34.4, 0.36)
        # Steep slate apron and a recessed flat roof behind it.
        g.face(
            METAL,
            (-11.35, -14.92, 13.90),
            (11.35, -14.92, 13.90),
            (11.35, -10.92, 17.16),
            (-11.35, -10.92, 17.16),
        )
        g.slab(GRANITE, 0, -10.91, 14.17, 22.7, 0.17, 3.07)
        for u in np.linspace(-11.2, 11.2, 56):
            g.beam(GRANITE, (u, -14.92, 13.92), (u, -10.92, 17.18), 0.048, 0.05, "flr")
        g.slab(TRIM, 0, 19.41, 14.2, 22.7, 0.38, 0.9)
        g.slab(GREY, 0, 19.41, 15.1, 22.7, 0.51, 0.16)
        skylight(g, 0, 0)
        g.frame()
        pavilion(g, s * 18.32, False)
        pavilion(g, s * 50.24, True)
        g.frame(s * 54.79, 1, s * pi / 2)
        panel_run(g, 38, 13.22, 9)
        g.frame(x, 19.04, pi)
        panel_run(g, 22.7, 13.37, 6)
        for j, w, h in [(18.32, 9.4, 17.22), (50.24, 9.1, 13.21)]:
            g.frame(j * s, 20, pi)
            panel_run(g, w, h, 3, False)
    g.frame(0, 19.63, pi)
    panel_run(g, 27.6, 17.9, 7, False)
    g.frame()


def drum(g):
    # The supplied 12.8 m radius is the lower glazed rotunda. The narrower
    # exposed stone lantern above it is measured from the frontal photograph.
    r = CUES["dome"]["radius"]
    g.turn(
        0,
        0,
        [
            (19.75, r, None),
            (20.14, r, TRIM),
            (20.14, r - 0.56, TRIM),
            (21.11, r - 0.56, GLASS),
            (21.11, r + 0.06, GREY),
            (21.36, r + 0.06, TRIM),
            (21.50, 6.16, METAL),
        ],
        48,
    )
    for i in range(24):
        a = i * tau / 24
        g.frame(r * cos(a), r * sin(a), a + pi / 2)
        for s in [-1, 1]:
            g.slab(STONE, 0.21 * s, 0.31, 20.14, 0.27, 0.81, 0.97, "flr")
        g.slab(TRIM, 0, 0.27, 20.93, 0.94, 0.95, 0.17, "flr")
    g.frame()
    g.turn(
        0,
        0,
        [
            (21.50, 6.18, None),
            (23.34, 6.18, STONE),
            (23.34, 5.9, TRIM),
            (23.6, 5.9, TRIM),
            (23.6, 5.41, GREY),
            (26.58, 5.41, PANE),
            (26.58, 5.84, TRIM),
            (26.75, 5.84, STONE),
            (26.89, 5.99, TRIM),
            (27.11, 5.99, TRIM),
            (27.11, 5.58, GREY),
        ],
        32,
    )
    for i in range(16):
        a = i * tau / 16
        g.frame(5.61 * cos(a), 5.61 * sin(a), a + pi / 2)
        g.slab(STONE, 0, 0.13, 23.58, 1.46, 0.58, 3.02, "flr")
        g.slab(STONE, 1.07, 0.19, 26.08, 0.84, 0.52, 0.52, "flru")
        g.slab(TRIM, 1.07, 0.18, 26.12, 0.97, 0.63, 0.1, "ftu")
        g.slab(TRIM, 0, -0.14, 23.68, 0.35, 0.34, 2.72, "flr")
        g.slab(TRIM, 0, -0.13, 23.56, 0.59, 0.47, 0.26, "flr")
        g.slab(TRIM, 0, -0.13, 26.33, 0.57, 0.47, 0.24, "flr")
        # The visible lantern has narrow round-headed stone clerestories.
        mid = a + pi / 16
        g.frame(5.60 * cos(mid), 5.60 * sin(mid), mid + pi / 2)
        for k in range(8):

            def head(idx, r=0.323):
                t = idx * pi / 8
                return r * cos(t), -0.02, 25.68 + r * sin(t)

            l, r = head(k), head(k + 1)
            g.face(STONE, l, (l[0], -0.02, 26.13), (r[0], -0.02, 26.13), r)
            g.face(TRIM, head(k, 0.389), head(k + 1, 0.389), r, l)
        for sign in (-1, 1):
            g.slab(TRIM, sign * 0.357, 0.06, 23.61, 0.074, 0.25, 2.07, "flr")
        g.slab(METAL, 0, 0.135, 25.02, 0.70, 0.15, 0.07, "ft")
    g.frame()


def dome(g):
    # Continuous 32 x 12 spheroid up to the lantern curb. True normals for
    # the reflective glass, and separate raised bronze ribs on the meridians.
    r, h, z = 5.66, 7.51, 27.11

    def point(a, t, offset=0, width=0):
        rr = (r + offset) * cos(t)
        return (rr * cos(a) - width * sin(a), rr * sin(a) + width * cos(a), z + (h + offset) * sin(t))

    def normal(a, t):
        return Vector((cos(t) * cos(a) / r, cos(t) * sin(a) / r, sin(t) / h)).normalized()

    for j in range(12):
        p, q = j * 1.362 / 12, (j + 1) * 1.362 / 12
        for i in range(32):
            a, b = tau * i / 32, tau * (i + 1) / 32
            uv = [(a, p), (b, p), (b, q), (a, q)]
            g.face(
                PANE,
                *[point(*t) for t in uv],
                normals=[normal(*t) for t in uv],
                tint=(0.96, 0.68, 0.59) if i % 2 else (1, 0.74, 0.65),
            )
            edges = [(-0.015, -0.069), (0.114, -0.046), (0.114, 0.046), (-0.015, 0.069)]
            for j0, j1 in itertools.pairwise(edges):
                g.face(METAL, point(a, p, *j0), point(a, p, *j1), point(a, q, *j1), point(a, q, *j0))
            if j in (1, 3, 5, 7, 9):
                g.face(
                    METAL,
                    point(a, p - 0.006, 0.045),
                    point(b, p - 0.006, 0.045),
                    point(b, p + 0.006, 0.045),
                    point(a, p + 0.006, 0.045),
                )
    # Alternating elongated octagonal oculi and carved keystones.
    for i in range(16):
        a = (2 * i + 1) * tau / 32

        def rim(k, scale, offset, a=a):
            t = tau * k / 8 + pi / 8
            return point(a, 0.393 + scale * 0.108 * sin(t), offset, 0.345 * scale * cos(t))

        for j in range(8):
            g.face(TRIM, rim(j, 1, 0.14), rim(j + 1, 1, 0.14), rim(j + 1, 0.66, 0.14), rim(j, 0.66, 0.14))
            g.face(GREY, rim(j, 1, 0.01), rim(j + 1, 1, 0.01), rim(j + 1, 1, 0.14), rim(j, 1, 0.14))
            g.face(PANE, point(a, 0.393, 0.12), rim(j, 0.66, 0.12), rim(j + 1, 0.66, 0.12))
        for t in (0.259, 0.525):
            g.face(
                TRIM,
                point(a, t - 0.034, 0.118),
                point(a, t, 0.119, 0.155),
                point(a, t + 0.034, 0.118),
                point(a, t, 0.119, -0.155),
            )
    g.turn(
        0,
        0,
        [
            (34.31, 1.36, None),
            (34.65, 1.36, TRIM),
            (34.87, 1.07, STONE),
            (35.06, 1.07, TRIM),
            (35.06, 0.76, TRIM),
            (36.85, 0.76, PANE),
            (36.85, 1.12, TRIM),
            (37, 1.12, TRIM),
            (37.14, 1.23, STONE),
            (37.27, 1.23, TRIM),
            (37.27, 1.03, METAL),
            (37.75, 0.93, METAL),
            (38.21, 0.62, METAL),
            (38.6, 0.17, METAL),
            (38.86, 0.17, TRIM),
            (39.10, 0.092, METAL),
            (40.84, 0.055, METAL),
            (41, 0.15, TRIM),
            (41.19, 0.049, TRIM),
            (43.35, 0, METAL),
        ],
        16,
    )
    for i in range(8):
        a = tau * i / 8
        g.frame(0.9 * cos(a), 0.9 * sin(a), a + pi / 2)
        g.slab(TRIM, 0, 0, 35.04, 0.24, 0.34, 1.83, "flrb")
    g.frame()


def configure():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == "OPTIX"
    gpu = [d.name for d in prefs.devices if d.use]
    if not gpu:
        raise RuntimeError("OptiX device required")
    scene.cycles.device = "GPU"
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.use_adaptive_sampling = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    print("CYCLES OPTIX", gpu, scene.cycles.denoiser, flush=True)
    return scene


def materials(clay):
    mats = []
    for i, (name, (rgb, rough, metal)) in enumerate(PALETTE.items()):
        m = bpy.data.materials.new(name)
        m.use_backface_culling = False
        tree = m.node_tree
        shader = tree.nodes.get("Principled BSDF")
        color = np.array(list(bytes.fromhex(rgb))) / 255
        base = tuple(((color + 0.055) / 1.055) ** 2.4)
        if clay:
            base = (0.23,) * 3 if i in [GLASS, PANE] else (0.52,) * 3
            rough, metal = 0.9, 0
        m.diffuse_color = (*base, 1)
        shader.inputs["Base Color"].default_value = m.diffuse_color
        shader.inputs["Roughness"].default_value = rough
        shader.inputs["Metallic"].default_value = metal
        mats.append(m)
    return mats


def camera_scene(scene, clay):
    scene.world = bpy.data.worlds.new("Daylight")
    tree = scene.world.node_tree
    bg = tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.56, 0.68, 0.93, 1)
    bg.inputs["Strength"].default_value = 0.60
    if not clay:
        env = tree.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(TEX / "jiangnan_sky_day_2k.hdr"))
        tree.links.new(env.outputs[0], bg.inputs[0])
        bg.inputs[1].default_value = 0.68
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.rotation_euler = Vector((0.68, -0.84, 0.59)).to_track_quat("Z", "Y").to_euler()
    sun.data.energy = 3.6
    sun.data.color = (1, 0.914, 0.799)
    sun.data.angle = 0.055
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.camera.data.clip_end = 1500
    scene.render.film_transparent = clay


def render(scene, name, eye, aim, lens, width, height, samples, ortho=False):
    cam = scene.camera

    def pos(x, y, z):
        return Vector((CX + cos(YAW) * x - sin(YAW) * y, CY + sin(YAW) * x + cos(YAW) * y, z))

    cam.location = pos(*eye)
    cam.rotation_euler = (pos(*aim) - cam.location).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = lens
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.cycles.samples = samples
    scene.render.filepath = str(QA / name)
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise RuntimeError("Render failed: " + name)


def clay_check(scene):
    camera_scene(scene, True)
    render(scene, "clay.png", (0, -400, 26.02), (0, 0, 26.02), 133.1, 1800, 1200, 10, True)
    if PHOTO.exists():
        subprocess.run(
            [
                "magick",
                str(PHOTO),
                "-resize",
                "1800x1200!",
                "(",
                str(QA / "clay.png"),
                "-channel",
                "A",
                "-evaluate",
                "multiply",
                "0.5",
                "+channel",
                ")",
                "-compose",
                "Over",
                "-composite",
                "-crop",
                "1660x680+70+306",
                "+repage",
                str(QA / "overlay_50.png"),
            ],
            check=True,
        )
    render(scene, "clay_lakeside.png", (-91, -191, 30), (0, 0, 16), 57, 1500, 760, 10)


def build():
    QA.mkdir(parents=True, exist_ok=True)
    scene = configure()
    if "--qa-glb" in sys.argv:
        result = bpy.ops.import_scene.gltf(filepath=str(TARGET))
        if result != {"FINISHED"}:
            raise RuntimeError(result)
        obj = bpy.data.objects["BLDG__" + ID]
        assert len(obj.data.uv_layers) == 2 and len(obj.data.materials) == 9
        print("Readback", obj.name, tuple(obj.location), len(obj.data.polygons), "tris", flush=True)
        preview(scene)
        return
    clay = "--clay" in sys.argv
    mats = materials(clay)
    g = Builder()
    for fn in [terrace, hall, wings, drum, dome]:
        fn(g)
        print(fn.__name__, sum(len(f) - 2 for f in g.f))
    obj = g.finish(mats)
    if clay:
        clay_check(scene)
    else:
        publish(scene, obj, mats)


def lightmap(mesh):
    """Deterministic texture-space packing with separate gutters for each facet."""
    faces = list(mesh.polygons)
    starts = np.array([p.loop_start for p in faces])
    index = np.repeat(np.arange(len(faces)), [p.loop_total for p in faces])
    verts = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", verts)
    pts = verts.reshape(-1, 3).astype(float)
    # Vertices are private to their face. The local X axis follows the first edge.
    axis = pts[starts + 1] - pts[starts]
    axis /= np.linalg.norm(axis, axis=1)[:, None]
    up = np.cross([tuple(p.normal) for p in faces], axis)
    uv = np.stack(((pts * axis[index]).sum(1), (pts * up[index]).sum(1)), axis=1)
    uv -= np.minimum.reduceat(uv, starts)[index]
    dims = np.maximum.reduceat(uv, starts)
    assert np.isfinite(dims).all() and dims.min() > 1e-6, "Degenerate AO chart"
    uv /= dims[index]
    rotate = dims[:, 1] > dims[:, 0]
    dims[rotate] = dims[rotate, ::-1]
    rotated = rotate[index]
    uv[rotated] = np.column_stack((uv[rotated, 1], 1 - uv[rotated, 0]))
    # Reserve three texels on each edge. Downweight concealed decks, keep
    # narrow mullions above the minimum texel footprint even at a grazing angle.
    dims *= np.minimum(1, 12 / np.maximum(1, dims[:, 0]))[:, None] ** 0.55

    def pack(density):
        sizes = np.maximum(3, np.ceil(dims * density).astype(int))
        order = np.lexsort((-sizes[:, 0], -sizes[:, 1]))
        offsets = np.empty_like(sizes)
        x = y = row = 0
        for i in order:
            w, h = sizes[i] + 6
            if x + w > N:
                y += row
                x = row = 0
            if y + h > N or w > N:
                return None
            offsets[i] = (x + 3, y + 3)
            x += w
            row = max(row, h)
        return (offsets[index] + sizes[index] * uv) / N

    lo, hi = 0, 24
    for _ in range(10):
        mid = (lo + hi) / 2
        if pack(mid) is None:
            hi = mid
        else:
            lo = mid
    print("AO charts", len(faces), "density", lo, flush=True)
    channel = mesh.uv_layers.new(name="AO_UV", do_init=False)
    channel.data.foreach_set("uv", np.float32(pack(lo)).ravel())
    mesh.uv_layers.active_index = 1
    channel.active_render = True


def denoise_ao(pixels):
    """Denoise the scalar AO pass using Blender's bundled OIDN RT filter.

    Bake passes do not consistently inherit the render denoiser. Run the
    image filter explicitly on linear data, before attaching the UV1 texture.
    """
    import ctypes as c

    oidn = c.CDLL(str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so"))
    ptr = c.c_void_p
    size = c.c_size_t

    def bind(name, params, result=None):
        fn = getattr(oidn, "oidn" + name)
        fn.argtypes = params
        fn.restype = result
        return fn

    device = bind("NewDevice", [c.c_int], ptr)(1)
    if not device:
        raise RuntimeError("Unable to create OIDN CPU device")
    bind("CommitDevice", [ptr])(device)
    f = bind("NewFilter", [ptr, c.c_char_p], ptr)(device, b"RT")
    try:
        image = bind(
            "SetSharedFilterImage", [ptr, c.c_char_p, ptr, c.c_int, size, size, size, size, size]
        )
        src = np.ascontiguousarray(pixels[:, :, :3])
        dst = np.empty_like(src)
        for name, buf in ((b"color", src), (b"output", dst)):
            image(f, name, buf.ctypes.data, 3, N, N, 0, 0, 0)
        bind("CommitFilter", [ptr])(f)
        bind("ExecuteFilter", [ptr])(f)
        msg = c.c_char_p()
        if bind("GetDeviceError", [ptr, c.POINTER(c.c_char_p)], c.c_int)(device, c.byref(msg)):
            raise RuntimeError(msg.value)
        pixels[:, :, :3] = np.clip(dst.mean(axis=2, keepdims=True), 0, 1)
        pixels[:, :, 3] = 1
        print("OIDN RT AO", pixels[:, :, 0].mean(), pixels[:, :, 0].std(), flush=True)
    finally:
        bind("ReleaseFilter", [ptr])(f)
        bind("ReleaseDevice", [ptr])(device)


def bake(scene, obj, mats):
    lightmap(obj.data)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    ao = bpy.data.images.new("HENAU_Library_AO", width=N, height=N, alpha=False, float_buffer=True)
    ao.colorspace_settings.name = "Non-Color"
    nodes = []
    for m in mats:
        tree = m.node_tree
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = ao
        tree.nodes.active = node
        nodes.append(node)
    scene.cycles.samples = 40
    scene.world = bpy.data.worlds.new("AO")
    scene.world.light_settings.distance = 2.35
    print("Baking AO 2048 / 40 spp", flush=True)
    result = bpy.ops.object.bake(
        type="AO", margin=3, margin_type="EXTEND", use_clear=True, uv_layer="AO_UV"
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    pixels = np.empty(N * N * 4, dtype=np.float32)
    ao.pixels.foreach_get(pixels)
    data = pixels.reshape(N, N, 4)
    assert np.isfinite(data).all() and data[:, :, 0].std() > 0.02
    denoise_ao(data)
    ao.pixels.foreach_set(pixels)
    ao.update()
    ao.filepath_raw = str(QA / "ao.png")
    ao.file_format = "PNG"
    ao.save()
    # glTF's Occlusion socket is distinct from the material's base colour.
    obj.data.uv_layers.active_index = 0
    obj.data.uv_layers[0].active_render = True
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    group.nodes.new("NodeGroupInput")
    group.nodes.new("NodeGroupOutput")
    for m, img in zip(mats, nodes):
        tree = m.node_tree
        coord = tree.nodes.new("ShaderNodeUVMap")
        coord.uv_map = "AO_UV"
        tree.links.new(coord.outputs[0], img.inputs["Vector"])
        out = tree.nodes.new("ShaderNodeGroup")
        out.node_tree = group
        tree.links.new(img.outputs["Color"], out.inputs["Occlusion"])


def masonry(mats):
    """UV0 stone coursing with matching material-space normals and no lighting."""
    rng = np.random.default_rng(574091420)
    for i, size, cols, rows in [(STONE, 1024, 4, 8), (BRICK, 512, 14, 32), (GREY, 512, 6, 10)]:
        m = mats[i]
        tree = m.node_tree
        shader = tree.nodes.get("Principled BSDF")
        y, x = np.indices((size, size), dtype=np.float32) / size
        v = y * rows
        u = x * cols + (np.floor(v) % 2) * 0.5
        grout = np.minimum(np.abs((u + 0.5) % 1 - 0.5) / cols, np.abs((v + 0.5) % 1 - 0.5) / rows) * 4.8
        joint = np.clip(1 - grout / (0.017 if i != BRICK else 0.013), 0, 1)
        grain = rng.normal(0, 0.018, (size, size))
        salt = rng.normal(0, 0.024 if i != BRICK else 0.105, (rows, cols))
        var = salt[v.astype(int), u.astype(int) % cols] + grain
        value = 1 + var - 0.23 * joint
        albedo = np.clip(value[:, :, None] * np.array(m.diffuse_color[:3]), 0, 1)
        surface = 0.27 * var - 0.78 * joint
        du, dv = [np.roll(surface, 1, axis=k) - np.roll(surface, -1, axis=k) for k in (1, 0)]
        normal = np.stack((du, dv, np.ones_like(du)), axis=-1)
        normal = normal / np.linalg.norm(normal, axis=-1)[:, :, None] * 0.5 + 0.5
        for channel, rgb in (("albedo", albedo), ("normal", normal)):
            img = bpy.data.images.new(m.name + "_" + channel, width=size, height=size, alpha=False)
            if channel == "normal":
                img.colorspace_settings.name = "Non-Color"
            rgba = np.ones((size, size, 4), dtype=np.float32)
            # Byte-buffer images take encoded RGB. Normals always stay linear.
            rgba[:, :, :3] = (
                rgb if channel == "normal" else np.clip(1.055 * rgb ** (1 / 2.4) - 0.055, 0, 1)
            )
            img.pixels.foreach_set(rgba.ravel())
            img.update()
            img.pack()
            sampler = tree.nodes.new("ShaderNodeTexImage")
            sampler.image = img
            uv = tree.nodes.new("ShaderNodeUVMap")
            uv.uv_map = "UVMap"
            tree.links.new(uv.outputs[0], sampler.inputs[0])
            if channel == "normal":
                mapping = tree.nodes.new("ShaderNodeNormalMap")
                mapping.inputs["Strength"].default_value = 0.52
                tree.links.new(sampler.outputs[0], mapping.inputs["Color"])
                tree.links.new(mapping.outputs[0], shader.inputs["Normal"])
            else:
                tree.links.new(sampler.outputs[0], shader.inputs["Base Color"])


def preview_vertex_tint(mats):
    # glTF multiplies COLOR_0 by baseColorFactor automatically. Mirror that
    # operation in Cycles only after the exporter has read the constant factors.
    for i in (GRANITE, PANE):
        m = mats[i]
        tree = m.node_tree
        shader = tree.nodes.get("Principled BSDF")
        tint = tree.nodes.new("ShaderNodeVertexColor")
        tint.layer_name = "StoneAndGlass"
        mix = tree.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.inputs[1].default_value = m.diffuse_color
        tree.links.new(tint.outputs[0], mix.inputs[2])
        tree.links.new(mix.outputs[0], shader.inputs["Base Color"])


def export(obj):
    path = QA / (ID + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    result = bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_yup=True,
        export_extras=True,
        export_animations=False,
        use_selection=True,
        export_image_format="WEBP",
        export_image_quality=95,
        export_vertex_color="ACTIVE",
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=19,
        export_draco_normal_quantization=12,
        export_draco_texcoord_quantization=19,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    buf = path.read_bytes()
    gltf = json.loads(buf[20 : 20 + struct.unpack_from("<I", buf, 12)[0]])
    assert len(gltf["nodes"]) == 1
    root = gltf["nodes"][0]
    assert root["name"] == "BLDG__" + ID and root["extras"] == EXTRAS
    assert np.allclose(root["translation"], [CX, 0, -CY])
    mats = gltf["materials"]
    assert {m["name"] for m in mats} == set(PALETTE)
    assert {m["occlusionTexture"]["texCoord"] for m in mats} == {1}
    # Blender may write several texture records pointing to the same image.
    ao_images = {
        gltf["textures"][m["occlusionTexture"]["index"]]["extensions"]["EXT_texture_webp"]["source"]
        for m in mats
    }
    assert len(ao_images) == 1
    for m in mats:
        if m["name"] in ("MAT_PLINTH_DARK", "MAT_GLASS_WINDOW"):
            assert max(m["pbrMetallicRoughness"]["baseColorFactor"][:3]) < 0.3
    prim = gltf["meshes"][0]["primitives"]
    assert len(prim) <= 9 and all("KHR_draco_mesh_compression" in p["extensions"] for p in prim)
    assert all({"TEXCOORD_0", "TEXCOORD_1"} <= p["attributes"].keys() for p in prim)
    tris = sum(gltf["accessors"][p["indices"]]["count"] // 3 for p in prim)
    assert 15000 <= tris <= 35000
    print("GLB", len(buf), tris, [m["name"] for m in mats], flush=True)
    assert 1_200_000 <= len(buf) <= 3_500_000
    TARGET.parent.mkdir(exist_ok=True, parents=True)
    path.replace(TARGET)
    return tris


def publish(scene, obj, mats):
    bake(scene, obj, mats)
    masonry(mats)
    export(obj)
    preview_vertex_tint(mats)
    preview(scene)


def lakeside_context():
    """QA only. Cut a lake and a stone edge at the surveyed north shore."""
    from mathutils.geometry import tessellate_polygon

    lake = next(v for v in CAMPUS["waterbodies"] if v["name"] == "中心湖")
    outline = lake["footprint_enu"][:-1]
    island = lake["holes_enu"][0][:-1]
    outer = [(CX - 470, CY - 350), (CX + 470, CY - 350), (CX + 470, CY + 60), (CX - 470, CY + 60)]

    def surface(name, loops, z, color):
        rings = [[Vector((x, y, z)) for x, y in loop] for loop in loops]
        points = [p for ring in rings for p in ring]
        faces = tessellate_polygon(rings)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        mat = bpy.data.materials.new(name)
        mesh.materials.append(mat)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        shader = mat.node_tree.nodes.get("Principled BSDF")
        shader.inputs["Base Color"].default_value = (*color, 1)
        shader.inputs["Roughness"].default_value = 0.82
        return mat.node_tree, shader

    surface("QA lawn", [outer, outline[::-1]], -0.04, (0.148, 0.206, 0.087))
    surface("QA island", [island], -0.04, (0.148, 0.206, 0.087))
    bank = [p for p in outline if 0 < p[0] - CX + 64.0 < 127 and p[1] > CY - 64]
    bank = [(CX - 64, CY - 45.2), *bank, (CX + 64, CY - 45)]
    apron = [(CX + 64, CY + 29), (CX - 64, CY + 29), *bank]
    surface("QA plaza", [apron], 0, (0.443, 0.422, 0.387))
    chain = []
    for p, q in itertools.pairwise(outline + [outline[0]]):
        chain.extend([(*p, 0), (*q, 0), (*q, -1.25), (*p, -1.25)])
    mesh = bpy.data.meshes.new("QA bank")
    mesh.from_pydata(chain, [], [tuple(range(i, i + 4)) for i in range(0, len(chain), 4)])
    obj = bpy.data.objects.new("QA bank", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mesh.materials.append(bpy.data.materials["MAT_PLINTH_DARK"])
    tree, shader = surface("QA water", [outline, island[::-1]], -1.2, (0.045, 0.16, 0.176))
    shader.inputs["Roughness"].default_value = 0.13
    shader.inputs["Metallic"].default_value = 0.31
    tex = tree.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 2.8
    tex.inputs["Detail"].default_value = 2
    coord = tree.nodes.new("ShaderNodeTexCoord")
    tree.links.new(coord.outputs["Object"], tex.inputs["Vector"])
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.032
    tree.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])


def preview(scene):
    camera_scene(scene, False)
    lakeside_context()
    views = [
        ("lakeside.png", (-91, -191, 26), (0, 0, 12.6), 57),
        ("portico.png", (23, -83, 11), (0, -12, 13), 47),
        ("northeast.png", (135, 155, 84), (0, 0, 12), 54),
        ("roof.png", (-71, -78, 97), (0, 0, 20), 53),
    ]
    for name, eye, aim, lens in views:
        render(scene, name, eye, aim, lens, 1800, 1000, 18)
    subprocess.run(
        [
            "magick",
            "montage",
            *[str(QA / v[0]) for v in views],
            "-tile",
            "2x2",
            "-background",
            "#e6e6e1",
            "-geometry",
            "1200x667+3+3",
            str(QA / "preview_sheet.png"),
        ],
        check=True,
    )


build()

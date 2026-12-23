"""知行楼 • HUEL Zhengdong. From the project root:

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/huel_zhixing.py

Uses the Stage 1 Shapely venv, Fandol Kai and ImageMagick. Add -- --proof
to check the west elevation and its registration before baking and export.
"""

import ctypes as ct
import json
import math
import struct
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

PIPE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPE))
from common import ROOT, Model, node
from materials import linear
from shapely import Polygon, orient_polygons

ID = "huel-bldg-574058101"
SITE = "site-huel-zhengdong"
QA = PIPE / ".qa/t1/huel_zhixing"
OUT = ROOT / f"public/assets/models/landmarks/{ID}.glb"
PHOTO = ROOT / "private/campus-sources/huel-zhengdong/realphotos/zhixing.jpg"
QA.mkdir(parents=True, exist_ok=True)
CAMPUS = json.loads((ROOT / "data/spatial/campuses/huel-zhengdong.json").read_text())
SOURCE = next(b for b in CAMPUS["buildings"] if b["building_id"] == ID)
CENTER = np.array(SOURCE["centroid_enu"])
ENU = np.array(SOURCE["footprint_enu"]) - CENTER
assert len(ENU) == 17 and np.array_equal(ENU[0], ENU[-1])
assert SOURCE["levels"] == 6 and SOURCE["height_m"] == 26
# West plaza frontage, looking east. Station zero is the name tower's north
# arris. In this orthonormal frame x runs south and y runs into the building.
RIGHT = ENU[11] - ENU[12]
RIGHT /= np.linalg.norm(RIGHT)
INWARD = np.array([-RIGHT[1], RIGHT[0]])
ROT = np.stack((RIGHT, INWARD), axis=1)
ORIGIN = ENU[12] + RIGHT * 47.80
P = (ENU - ORIGIN) @ ROT
PLAN = Polygon(P)
assert abs(PLAN.area - SOURCE["area_m2"]) < 0.01
BASE = -0.30
TOP = 23.50
LOW = 19.32
START, END = P[12, 0], P[11, 0]
LEFT = P[5, 0]
BACK = P[5, 1] + (-LEFT) * (P[6, 1] - P[5, 1]) / (P[6, 0] - LEFT)
PORTAL = -18.32
PALETTE = {
    "MAT_WALL_REDBRICK": ("B66247", 0.84, 0),
    "MAT_WALL_GRAY_STONE": ("ABA79F", 0.86, 0),
    "MAT_PLINTH_DARK": ("6B6764", 0.81, 0),
    "MAT_WALL_LIMESTONE": ("DCD4C5", 0.82, 0),
    "MAT_TRIM_STONE": ("F7F3EA", 0.72, 0),
    "MAT_GLASS_WINDOW": ("42647D", 0.13, 0.38),
    "MAT_GLASS_CURTAIN": ("223A4D", 0.095, 0.45),
    "MAT_METAL_DARK": ("333B42", 0.39, 0.72),
    "MAT_ROOF_CONCRETE": ("B9B8B0", 0.9, 0),
}
RED, GREY, BASEMENT, LIME, STONE, GLASS, CURTAIN, METAL, ROOF = range(9)


class Shell(Model):
    """Keep sharp arrises; each face receives its own lightmap chart."""

    def __init__(self):
        self.points, self.faces, self.slots = [], [], []
        self.frame()

    def face(self, mat, *pts):
        a, b, c, s, h = self.basis
        offset = len(self.points)
        self.points.extend((a + c * x - s * y, b + s * x + c * y, h + z) for x, y, z in pts)
        self.faces.append(tuple(range(offset, offset + len(pts))))
        self.slots.append(mat)

    def along(self, a, b):
        dx, dy = np.subtract(b, a)
        length = math.hypot(dx, dy)
        self.frame(*a, dx / length, dy / length)
        return length

    def side(self, m, x, y, Y, z, Z):
        self.face(m, (x, y, z), (x, Y, z), (x, Y, Z), (x, y, Z))

    def strip(self, m, x, X, y, z, Z):
        if X - x > 1e-6 and Z - z > 1e-6:
            self.plane(m, x, X, y, z, Z)

    def finish(self, materials):
        mesh = bpy.data.meshes.new(f"GEO__{ID}")
        vertices = np.array(self.points)
        vertices[:, :2] = vertices[:, :2] @ ROT.T + ORIGIN
        mesh.from_pydata(vertices.tolist(), [], self.faces)
        for mat in materials:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.array(self.slots, dtype=np.int32))
        mesh.update()
        extras = {"buildingId": ID, "siteId": SITE, "category": "lab", "isHeroLandmark": True}
        obj = node("BLDG__" + ID, (*CENTER, 0), extras, mesh)
        print("Zhixing:", len(mesh.loop_triangles), "triangles", flush=True)
        return obj


def windows(g, wall, x, X, z, Z, bays, rows, style="lab", y=0):
    """Cut through the wall: continuous pier faces, spandrels, four
    return faces and glazing at the back of each 28 cm deep opening."""
    detailed = style in ("stair", "bridge", "end", "lobby", "slit")
    depth = y + (0.32 if detailed else 0.28)
    prev = x
    for center, width in bays:
        a, b = center - width / 2, center + width / 2
        assert a >= prev - 0.0001 and b <= X + 0.0001
        g.strip(wall, prev, a, y, z, Z)
        floor = z
        for lo, hi in rows:
            g.strip(wall, a, b, y, floor, lo)
            g.side(wall, a, y, depth, lo, hi)
            g.side(wall, b, depth, y, lo, hi)
            g.deck(BASEMENT if style == "slit" else LIME, a, b, y, depth, lo)
            g.deck(wall, b, a, y, depth, hi)
            g.plane(CURTAIN if style == "lobby" else GLASS, a, b, depth, lo, hi)
            fy = depth - 0.065
            if detailed:
                for u in (a + 0.028, b - 0.028):
                    g.plane(METAL, u - 0.028, u + 0.028, fy, lo, hi)
                for h in (lo, hi - 0.057):
                    g.plane(METAL, a + 0.056, b - 0.056, fy, h, h + 0.057)
            count = {"slit": 1, "bridge": 3, "lobby": 4}.get(style, 2)
            for j in range(1, count):
                u = a + j * (b - a) / count
                g.box(METAL, u, depth - 0.04, lo, 0.066, 0.08, hi - lo, "flr")
            heights = (0.34, 0.67) if style in ("stair", "bridge") else (0.66,)
            if style == "slit":
                heights = (0.50,)
            for f in heights:
                h = lo + (hi - lo) * f
                if detailed:
                    g.box(METAL, center, fy - 0.03, h - 0.031, width, 0.063, 0.062, "ftu")
                else:
                    g.box(METAL, center, fy - 0.018, h - 0.035, width, 0.047, 0.07, "ftu")
            if style == "end":
                g.box(RED, center, y - 0.006, lo - 0.52, width, 0.012, 0.52, "flrtu")
                for k in range(4):
                    h = lo - 0.47 + k * 0.12
                    g.plane(BASEMENT, a, b, y - 0.018, h, h + 0.018)
            floor = hi
        g.strip(wall, a, b, y, floor, Z)
        prev = b
    g.strip(wall, prev, X, y, z, Z)


def sign(g):
    # Use the silhouettes of real Kai calligraphy in relief. No billboard,
    # alpha channel, external font or run-time text shaping in the GLB.
    font = bpy.data.fonts.load(str(Path.home() / ".local/share/fonts/fandol/FandolKai-Regular.otf"))
    for letter, height in zip("知行楼", (20.38, 19.05, 17.72)):
        curve = bpy.data.curves.new("Kai", "FONT")
        curve.font = font
        curve.body = letter
        curve.resolution_u = 2
        curve.extrude = 0.025
        obj = node("Kai", (0, 0, 0), {}, curve)
        bpy.context.view_layer.update()
        src = obj.to_mesh()
        coords = np.array([v.co[:] for v in src.vertices])
        mid = (coords.max(axis=0) + coords.min(axis=0)) / 2
        coords = (coords - mid) * (1.19 / np.ptp(coords[:, :2], axis=0).max())
        for face in src.polygons:
            if face.normal.z < -0.99:
                continue
            g.face(
                STONE, *[(5.46 + u, -0.043 - w, height + v) for u, v, w in coords[list(face.vertices)]]
            )
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)


def entrance(g):
    # Stone landing and a shallow four-riser stair, undercut by the loggia.
    x, X = PORTAL, 0
    g.plane(BASEMENT, x, X, 0, BASE, -0.01)
    g.box(LIME, (x + X) / 2, 1.06, -0.01, X - x, 4.58, 0.45, "flrt")
    for k in range(3):
        g.box(LIME, (x + X) / 2, -2.105 + k * 0.35, -0.01, X - x, 0.35, 0.12 + 0.11 * k, "flrt")
    for u in (x + 0.17, -0.17):
        for k in range(5):
            g.box(METAL, u, -2.15 + k * 0.54, 0.11 * min(k + 1, 4), 0.045, 0.045, 0.84, "flrbt")
        for h in (0.56, 0.95):
            g.face(
                STONE,
                (u - 0.034, -2.22, h),
                (u + 0.034, -2.22, h),
                (u + 0.034, -1.01, h + 0.33),
                (u - 0.034, -1.01, h + 0.33),
            )
            g.box(STONE, u, -0.43, h + 0.30, 0.068, 1.16, 0.06)
    g.side(LIME, x, 0, 3.34, 0.44, 3.57)
    g.side(GREY, 0, 3.34, 0, 0.44, 3.57)
    g.deck(LIME, 0, x, 0, 3.34, 3.57)
    g.plane(LIME, x, x + 4.54, 3.34, 0.44, 3.57)
    g.plane(LIME, -1.2, 0, 3.34, 0.44, 3.57)
    for a, b, n in ((x + 4.54, -1.20, 12), (x + 0.31, x + 1.65, 2)):
        g.plane(CURTAIN, a, b, 3.315, 0.44, 3.57)
        for k in range(n + 1):
            u = a + k * (b - a) / n
            g.box(METAL, u, 3.25, 0.44, 0.082, 0.15, 3.13, "flr")
            if 0 < k < n and k % 2:
                for d in (-0.095, 0.095):
                    g.box(STONE, u + d, 3.148, 1.24, 0.022, 0.052, 0.46, "flrbt")
        g.box(METAL, (a + b) / 2, 3.2, 2.77, b - a, 0.12, 0.106, "ftu")
    for u in (-10.64, -5.5):
        g.ring(STONE, u, 0.0, 0.53, 0.355, 0.355, 2.89, 20)
        g.ring(BASEMENT, u, 0.0, 0.44, 0.38, 0.38, 0.09, 20)
        g.ring(BASEMENT, u, 0.0, 0.53, 0.38, 0.355, 0, 20)
        g.ring(STONE, u, 0.0, 3.42, 0.355, 0.415, 0.15, 20)

    # The photograph shows a shallow ogee in plan at the lip. Sweep the
    # entire two-storey screen, its soffit, top flashing and bottom return.
    def curve(t):
        return x * (1 - t), -0.45 + 0.49 * math.sin(2 * math.pi * t) * math.sin(math.pi * t)

    for j in range(36):
        a, b = curve(j / 36), curve((j + 1) / 36)
        width = g.along(a, b)
        g.plane(RED, 0, width, 0, 3.73, 11.33)
        g.plane(BASEMENT, 0, width, 0, 3.68, 3.73)
        g.plane(RED, 0, width, 0, 3.57, 3.68)
        g.frame()
        for mat, h, up in ((LIME, 3.57, False), (RED, 11.33, True)):
            pts = [(*a, h), (*b, h), (b[0], 0, h), (a[0], 0, h)]
            g.face(mat, *(pts if up else pts[::-1]))
    g.side(RED, x, 0, -0.45, 3.57, 11.33)
    g.side(RED, 0, -0.45, 0, 3.57, 11.33)
    # A narrow downpipe and collars alongside the tower.
    g.ring(LIME, 0.17, -0.049, 0.44, 0.052, 0.052, 10.89, 8)
    for z in (4.2, 7.7, 11.2):
        g.ring(STONE, 0.17, -0.067, z, 0.069, 0.069, 0.066, 8)


def west_elevation(g):
    g.frame()
    g.plane(BASEMENT, START, PORTAL, 0, BASE, 0.49)
    g.plane(BASEMENT, 0, END, 0, BASE, 0.22)
    # North return tower, with a dark glazed corner bay.
    stair = [(1.1 + i * 3.68, 3.1 + i * 3.68) for i in range(6)]
    windows(
        g,
        GREY,
        START,
        LEFT,
        0.49,
        24.72,
        [(START + 1.15, 1.62), (-42.92, 1.32), (-38.26, 1.32)],
        stair,
        "end",
    )
    # Four rows over the lobby on this lower link; the two banks have
    # slightly different lintels and spacing in the reference.
    g.plane(GREY, LEFT, 0, 0, 17.64, LOW - 0.08)
    # Fine brick grille on the stair return, echoing the courtyard brick bond.
    for i in range(7):
        g.box(RED, START + 0.37 + i * 0.26, -0.043, 0.65, 0.064, 0.086, 21.15, "flrtu")
    for i in range(77):
        g.box(RED, START + 1.15, -0.117, 0.65 + i * 0.277, 1.63, 0.062, 0.063)
    # Glazed corner lantern, only the top is visible beyond the north stair.
    g.box(BASEMENT, START + 1.44, 1.91, 23.8, 2.35, 3.15, 1.0, "flrbt")
    g.box(GLASS, START + 1.36, 1.85, 24.8, 2.43, 3.2, 1.15, "flrbt")
    for j in range(4):
        g.box(METAL, START + 0.145 + 0.81 * j, 0.227, 24.8, 0.067, 0.07, 1.18, "flrt")
    for j in range(5):
        g.box(METAL, START + 2.597, 0.25 + 0.8 * j, 24.8, 0.061, 0.062, 1.18, "frbt")
    for h in (24.81, 25.32, 25.89):
        g.box(METAL, START + 1.36, 1.85, h, 2.57, 3.32, 0.071, "flrb")
    g.plane(BASEMENT, LEFT, PORTAL, 0, 3.71, 3.89)
    windows(
        g,
        GREY,
        LEFT,
        PORTAL,
        0.49,
        3.71,
        [(u, 3.72) for u in (-33.85, -29.37, -24.89, -20.41)],
        [(1.03, 3.56)],
        "lobby",
    )
    rows = [(4.14 + 3.47 * k, 7.09 + 3.47 * k) for k in range(4)]
    windows(
        g, RED, LEFT, PORTAL, 3.89, 17.64, [(-33.89 + 1.80 * i, 0.92) for i in range(9)], rows, "slit"
    )
    windows(
        g,
        RED,
        PORTAL,
        -15.22,
        11.33,
        17.64,
        [(-17.73, 0.92), (-15.96, 0.92)],
        [(11.33, 14.05), (14.56, 17.58)],
        "slit",
    )
    windows(
        g,
        RED,
        -15.22,
        0,
        11.33,
        14.0,
        [(-14.48 + 1.65 * i, 0.82) for i in range(8)],
        [(11.4, 13.70)],
        "slit",
    )
    windows(
        g,
        RED,
        -15.22,
        0,
        14.0,
        17.64,
        [(-14.55 + 1.66 * i, 0.82) for i in range(9)],
        [(14.49, 16.89)],
        "slit",
    )
    entrance(g)
    windows(
        g,
        GREY,
        0,
        8.46,
        0.22,
        25.92,
        [(1.56, 1.65)],
        [(0.26, 3.46), (4.12, 7.21), (7.88, 10.68), (11.36, 14.11), (14.84, 17.55), (18.22, 20.94)],
        "stair",
    )
    # Keep the transient red LED case unlettered. Inlaid stone joint detail
    # below it is part of the tower, not additional signage.
    g.box(METAL, 5.72, -0.046, 3.43, 7.88, 0.092, 0.69)
    g.box(RED, 5.72, -0.095, 3.48, 7.74, 0.008, 0.59, "flrtu")
    for k in range(10):
        for u in (3.33, 4.42, 5.51, 6.60, 7.69):
            g.box(LIME, u, -0.006, 0.89 + k * 0.25, 0.28, 0.012, 0.04, "flrtu")
    sign(g)
    g.side(GREY, 8.46, 0, 0.78, 0.22, 22.61)
    g.side(GREY, 11.03, 0.78, 0, 0.22, 22.61)
    windows(
        g,
        BASEMENT,
        8.46,
        11.03,
        0.22,
        22.61,
        [(9.745, 2.55)],
        [(0.47 + i * 3.57, 3.1 + i * 3.57) for i in range(6)],
        "bridge",
        0.78,
    )
    g.deck(BASEMENT, 8.46, 11.03, 0, 0.78, 0.22)
    windows(g, GREY, 11.03, END, 0.22, 24.14, [(17.95, 1.51), (21.97, 1.51)], stair, "end")


def elevation(g, a, b, h, wall, n=6):
    width = g.along(a, b)
    g.plane(BASEMENT, 0, width, 0, BASE, 0.56)
    storey = (h - 1.16) / n
    rows = [(0.91 + j * storey, storey * (j + 1) - 0.39) for j in range(n)]
    g.plane(GREY, 0, width, 0, h - 1.38, h - 0.08)
    g.box(LIME, width / 2, -0.028, 0.56, width, 0.056, 0.123, "ftu")

    def gallery(u, v, m, bay):
        count = max(1, round((v - u - 0.7) / bay))
        stride = (v - u - 0.70) / count
        openings = [(u + 0.35 + stride * (i + 0.5), min(stride * 0.56, 2.61)) for i in range(count)]
        windows(g, m, u, v, 0.56, h - 1.38, openings, rows)

    if width > 30:
        # Deliberately restrained return elevations. Brick fields are bookended
        # by stone stair bays, with fewer windows on short return walls.
        w = 5.65 if width > 45 else 4.42
        gallery(0, w, GREY, 4.8)
        gallery(w, width - w, wall, 3.80 if wall == RED else 4.38)
        gallery(width - w, width, GREY, 4.8)
        for x in [w - 0.12, width - w + 0.12]:
            g.box(LIME, x, -0.052, 0.68, 0.15, 0.104, h - 2.06, "flrtu")
    elif width < 6:
        g.plane(GREY, 0, width, 0, 0.56, h - 1.38)
    else:
        gallery(0, width, wall, 5.1)


def roof(g, poly, h):
    poly = orient_polygons(poly)
    inset = poly.buffer(-0.23, join_style="mitre")
    g.frame()
    g.surface(ROOF, inset, h - 1.0)
    g.surface(LIME, poly.difference(inset), h)
    for a, b in pairwise(poly.exterior.coords):
        w = g.along(a, b)
        g.plane(LIME, 0, w, 0, h - 0.08, h)
    for a, b in pairwise(orient_polygons(inset, exterior_cw=True).exterior.coords):
        w = g.along(a, b)
        g.plane(GREY, 0, w, 0, h - 1, h - 0.08)
        g.plane(LIME, 0, w, 0, h - 0.08, h)


def steps(g, a, b, h, H):
    # a -> b is an exposed edge of the higher roof.
    w = g.along(a, b)
    g.plane(GREY, 0, w, 0, h, H - 0.08)


def plant(g, station, y, angle, kind):
    g.frame(station, y, math.cos(angle), math.sin(angle), TOP - 1)
    if kind == "stair":
        g.box(GREY, 0, 0, 0, 5.4, 4.3, 2.14, "flrb")
        g.box(BASEMENT, 0, 0, 2.14, 5.54, 4.44, 0.115, "flrbu")
        g.box(LIME, 0, 0, 2.255, 5.69, 4.59, 0.115)
        g.box(METAL, -1.21, -2.18, 0.01, 1.06, 0.075, 2.03, "flrt")
        g.box(LIME, -1.21, -2.47, 2.07, 1.64, 0.81, 0.115)
        for j in range(7):
            g.box(METAL, 1, -2.18, 1.06 + j * 0.105, 2.08, 0.082, 0.067, "ft")
    else:
        for x in (-1.5, 1.5):
            for t in (-0.54, 0.54):
                g.box(BASEMENT, x, t, 0, 2.24, 0.19, 0.19)
            g.box(LIME, x, 0, 0.19, 2.05, 1.43, 1.01, "flrbt")
            g.box(METAL, x, 0, 1.2, 2.09, 1.45, 0.055, "flrbt")
            for u in (x - 0.5, x + 0.5):
                g.ring(ROOF, u, 0, 1.255, 0.45, 0.45, 0.065, 12)
                g.ring(BASEMENT, u, 0, 1.32, 0.45, 0, 0, 12)
            for k in range(5):
                g.box(METAL, x, -0.728, 0.36 + 0.141 * k, 1.66, 0.037, 0.071, "ft")


def architecture():
    g = Shell()
    g.surface(BASEMENT, PLAN, BASE, down=True)
    west_elevation(g)

    # Do not rectangularize this irregular outline. Interpolate split points
    # along the actual ENU edges, preserving all 16 source corners.
    def at_y(a, b, y):
        return a + (b - a) * ((y - a[1]) / (b[1] - a[1]))

    north = at_y(P[12], P[13], P[5, 1])
    south = at_y(P[11], P[10], 9.8)
    q = (0, BACK)
    for i in range(16):
        if i not in (5, 10, 11, 12):
            elevation(g, P[i + 1], P[i], TOP, RED if i in (0, 1, 4, 6, 14) else GREY)
    elevation(g, P[6], q, TOP, GREY)
    elevation(g, q, P[5], LOW, RED, 5)
    elevation(g, P[11], south, 24.22, GREY)
    elevation(g, south, P[10], TOP, RED)
    elevation(g, P[13], north, TOP, GREY)
    elevation(g, north, P[12], 24.80, GREY)
    roof(g, Polygon([P[12], (LEFT, 0), P[5], north]), 24.80)
    roof(g, Polygon([(LEFT, 0), (0, 0), q, P[5]]), LOW)
    roof(g, Polygon([(0, 0), (8.46, 0), (8.46, 9.8), (0, 9.8)]), 26)
    roof(g, Polygon([(8.46, 0.78), (11.03, 0.78), (11.03, 9.8), (8.46, 9.8)]), 22.69)
    roof(g, Polygon([(11.03, 0), P[11], south, (11.03, 9.8)]), 24.22)
    roof(g, Polygon([*P[:6], north, P[13], P[14], P[15]]), TOP)
    roof(g, Polygon([q, P[6], *P[7:11], south, (0, 9.8)]), TOP)
    steps(g, P[5], north, TOP, 24.8)
    steps(g, (LEFT, 0), P[5], LOW, 24.8)
    steps(g, q, (0, 9.8), LOW, TOP)
    steps(g, (0, 9.8), (0, 0), LOW, 26)
    steps(g, (8.46, 0), (8.46, 9.8), 22.69, 26)
    steps(g, (8.46, 9.8), (0, 9.8), TOP, 26)
    steps(g, (8.46, 9.8), (11.03, 9.8), 22.69, TOP)
    steps(g, (11.03, 9.8), (11.03, 0), 22.69, 24.22)
    steps(g, south, (11.03, 9.8), TOP, 24.22)
    for x, y, angle, kind in [
        (13, 60, 0, "stair"),
        (8, 36, 0, "fan"),
        (8, 39, 0, "fan"),
        (17, 20, 0, "fan"),
        (-42, 46, 0, "stair"),
        (-42, 33, 0, "fan"),
        (-42, 30, 0, "fan"),
        (-91, 37, 1.25, "stair"),
        (-79, 71, 1.25, "fan"),
        (-78, 74, 1.25, "fan"),
        (-62, 70, -0.32, "stair"),
        (-53, 67, -0.32, "fan"),
    ]:
        assert PLAN.contains(
            Polygon([(x + i, y + j) for i, j in [(-3, -3), (3, -3), (3, 3), (-3, 3)]])
        ), (x, y)
        plant(g, x, y, angle, kind)
    return g


def materials():
    mats = []
    for name, (color, rough, metallic) in PALETTE.items():
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*linear(color), 1)
        mat.metallic = metallic
        mat.roughness = rough
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
        mats.append(mat)
    return mats


def cycles():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    print("OptiX:", [d.name for d in prefs.devices if d.use], flush=True)
    assert any(d.use for d in prefs.devices)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "GPU"
    sc.cycles.samples = 40
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 4
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    return sc


def light(sc):
    sc.world = bpy.data.worlds.new("Daylight")
    nt = sc.world.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(ROOT / "public/assets/textures/jiangnan_sky_day_2k.hdr"))
    bg = nt.nodes.get("Background")
    sky = nt.nodes.new("ShaderNodeMixRGB")
    sky.blend_type = "ADD"
    sky.inputs[0].default_value = 1.0
    sky.inputs[2].default_value = (0.55, 0.50, 0.43, 1)
    nt.links.new(env.outputs["Color"], sky.inputs[1])
    nt.links.new(sky.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1
    sun = bpy.data.lights.new("Morning", "SUN")
    sun.energy = 2.4
    sun.angle = 0.15
    sun.color = (1, 0.94, 0.84)
    light = node("Morning", (0, 0, 0), {}, sun)
    light.rotation_euler = Vector((-0.384, 0.548, -0.743)).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(size=600, location=(*CENTER, -0.006))
    floor = bpy.context.object
    floor.data.materials.append(bpy.data.materials["MAT_WALL_LIMESTONE"])
    cam = node("Camera", (0, 0, 0), {}, bpy.data.cameras.new("Camera"))
    sc.camera = cam
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36
    return cam


def render(sc, name, width, height):
    sc.render.resolution_x = width
    sc.render.resolution_y = height
    sc.render.filepath = str(QA / name)
    assert bpy.ops.render.render(write_still=True) == {"FINISHED"}


def street(sc, cam):
    # Perspective resection in the original 900 x 1199 image. Calibrated from
    # the tower roof and feet, lobby span and the two ends of the lower coping.
    az, tilt, roll = -0.75372128, 0.33538855, 0.00922737
    d = np.array([math.sin(az) * math.cos(tilt), math.cos(az) * math.cos(tilt), math.sin(tilt)])
    r = np.array([math.cos(az), -math.sin(az), 0])
    u = np.cross(r, d)
    axes = np.stack(
        (math.cos(roll) * r + math.sin(roll) * u, math.cos(roll) * u - math.sin(roll) * r, -d), axis=1
    )
    axes[:2] = ROT @ axes[:2]
    cam.rotation_euler = Matrix(axes).to_euler()
    cam.location = (*(CENTER + ORIGIN + ROT @ [19.018005, -25.785158]), 1.28503)
    cam.data.lens = 40.39405
    render(sc, "street.png", 900, 1199)
    subprocess.run(
        [
            "magick",
            str(PHOTO),
            str(QA / "street.png"),
            "-compose",
            "blend",
            "-define",
            "compose:args=50,50",
            "-composite",
            str(QA / "overlay_50pct.png"),
        ],
        check=True,
    )


SIZE = 1024


def uv_maps(mesh):
    # Metric UV0 for the courses, independent of the lightmap. Use the
    # horizontal tangent of each wall. Across the undulating screen, retain
    # the lobby baseline so that the tile joints do not slide at every facet.
    count = len(mesh.loops)
    points = np.empty((len(mesh.vertices), 3), np.float32)
    mesh.vertices.foreach_get("co", points.ravel())
    points = points.astype(float)
    points[:, :2] = (points[:, :2] - ORIGIN) @ ROT
    indices = np.empty(count, np.int32)
    mesh.loops.foreach_get("vertex_index", indices)
    xyz = points[indices]
    norms = np.empty((len(mesh.polygons), 3), np.float32)
    mesh.polygons.foreach_get("normal", norms.ravel())
    norms = norms.astype(float)
    norms[:, :2] = norms[:, :2] @ ROT
    starts = np.array([p.loop_start for p in mesh.polygons])
    face_id = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, count]))
    n = norms[face_id]
    tangent = np.stack((-n[:, 1], n[:, 0], np.zeros(count)), axis=1)
    tangent[np.abs(n[:, 2]) > 0.99] = [1.0, 0.0, 0.0]
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    vertical = np.cross(n, tangent)
    uv = np.stack([(xyz * tangent).sum(1), (xyz * vertical).sum(1)], axis=1)
    tiled = uv.copy()
    tiled[n[:, 1] < -0.98, 0] = xyz[n[:, 1] < -0.98, 0]
    tiled[np.abs(n[:, 2]) > 0.99] = xyz[np.abs(n[:, 2]) > 0.99, :2]
    layer = mesh.uv_layers.new(name="UVMap", do_init=False)
    layer.data.foreach_set("uv", (tiled / 3.2).astype(np.float32).ravel())
    # Independent charts (including the tiny metal returns) sorted into
    # horizontal shelves. Snap the padded extents to whole pixels, leaving
    # one pixel on each side for Cycles' dilation. No overlapping UV1 islands.
    uv -= np.minimum.reduceat(uv, starts, axis=0)[face_id]
    dims = np.maximum.reduceat(uv, starts, axis=0)
    assert dims.min() > 1e-8, np.where(dims.min(axis=1) < 1e-8)
    rotate = dims[:, 0] < dims[:, 1]
    dims[rotate] = dims[rotate, ::-1]
    mask = rotate[face_id]
    uv[mask] = uv[mask, ::-1]
    uv /= dims[face_id]
    for density in np.arange(5.2, 1.0, -0.1):
        sizes = np.ceil(density * dims).astype(int) + 2
        pos = np.empty_like(sizes)
        x = y = height = 0
        for idx in np.lexsort((-sizes[:, 0], -sizes[:, 1])):
            w, h = sizes[idx]
            if x + w > SIZE:
                x = 0
                y += height
                height = 0
            height = max(height, h)
            pos[idx] = (x, y)
            x += w
        if y + height <= SIZE:
            break
    assert y + height <= SIZE
    uv = (pos[face_id] + 1 + uv * (sizes[face_id] - 2)) / SIZE
    assert np.isfinite(uv).all() and uv.min() > 0 and uv.max() < 1
    ao = mesh.uv_layers.new(name="AO_UV", do_init=False)
    ao.data.foreach_set("uv", uv.astype(np.float32).ravel())
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    mesh.update()
    print(f"{len(starts)} charts at {density:.1f} px/m, shelf height {y + height}", flush=True)


def texture(nt, img, layer):
    uv = nt.nodes.new("ShaderNodeUVMap")
    uv.uv_map = layer
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    return tex


def save_texture(name, rgb, data=True):
    import OpenImageIO as oiio

    path = str(QA / (name + ".png"))
    dest = oiio.ImageOutput.create(path)
    pixels = np.ascontiguousarray(np.clip(rgb * 255 + 0.5, 0, 255), np.uint8)
    assert dest.open(path, oiio.ImageSpec(SIZE, SIZE, 3, oiio.UINT8))
    assert dest.write_image(pixels)
    assert dest.close()
    image = bpy.data.images.load(path)
    if data:
        image.colorspace_settings.name = "Non-Color"
    return image


def finishes(mats):
    # Clean material maps only; no irradiance, photo fragments or AO in
    # base colour. Clay tiles run vertically and grey brick in stretcher bond.
    rng = np.random.default_rng(574058101)
    yy, xx = np.indices((SIZE, SIZE))
    for slot, name, cols, rows, grout in [
        (GREY, "grey_brick", 13, 40, 0.12),
        (RED, "terracotta", 42, 13, 0.067),
        (ROOF, "deck", 3, 3, 0.12),
    ]:
        v = (yy + 0.5) * rows / SIZE
        u = (xx + 0.5) * cols / SIZE
        if slot == GREY:
            u += 0.5 * (np.floor(v) % 2)
        dx = np.abs((u + 0.5) % 1 - 0.5) * SIZE / cols
        dy = np.abs((v + 0.5) % 1 - 0.5) * SIZE / rows
        seam = np.clip(2.1 - np.minimum(dx, dy), 0, 1)
        blocks = rng.uniform(0.923, 1.0, (rows, cols))[v.astype(int), u.astype(int) % cols]
        grain = rng.normal(0, 0.018, (SIZE, SIZE))
        tint = blocks - grout * seam + grain
        img = save_texture(name, np.repeat(tint[:, :, None], 3, axis=2), False)
        nt = mats[slot].node_tree
        tex = texture(nt, img, "UVMap")
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.inputs[6].default_value = mats[slot].diffuse_color
        nt.links.new(tex.outputs["Color"], mix.inputs[7])
        bsdf = nt.nodes.get("Principled BSDF")
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        relief = 0.6 * seam + grain * 0.88
        slope = np.stack(
            [
                np.roll(relief, -1, 1) - np.roll(relief, 1, 1),
                np.roll(relief, 1, 0) - np.roll(relief, -1, 0),
                np.full_like(seam, 1.75),
            ],
            axis=-1,
        )
        normal = slope / np.linalg.norm(slope, axis=-1, keepdims=True)
        bump = texture(nt, save_texture(name + "_normal", normal * 0.5 + 0.5), "UVMap")
        conv = nt.nodes.new("ShaderNodeNormalMap")
        conv.uv_map = "UVMap"
        conv.inputs["Strength"].default_value = 0.62
        nt.links.new(bump.outputs["Color"], conv.inputs["Color"])
        nt.links.new(conv.outputs["Normal"], bsdf.inputs["Normal"])


def lightmap_denoise(rgb):
    # Cycles' final-frame denoiser does not by itself guarantee denoising
    # of object.bake. Run the bundled OIDN 2 RT filter on the linear AO atlas explicitly.
    lib = ct.CDLL(str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so.2"))
    ptr = ct.c_void_p

    def call(name, ret, *args):
        fn = getattr(lib, "oidn" + name)
        fn.argtypes = args
        fn.restype = ret
        return fn

    device = call("NewDevice", ptr, ct.c_int)(1)  # CPU, shared host buffers
    assert device
    call("CommitDevice", None, ptr)(device)
    flt = call("NewFilter", ptr, ptr, ct.c_char_p)(device, b"RT")
    assert flt
    try:
        output = np.empty_like(rgb)
        bind = call("SetSharedFilterImage", None, ptr, ct.c_char_p, ptr, ct.c_int, *([ct.c_size_t] * 5))
        for name, buf in [(b"color", rgb), (b"output", output)]:
            bind(flt, name, buf.ctypes.data, 3, SIZE, SIZE, 0, 0, 0)  # OIDN_FORMAT_FLOAT3
        call("CommitFilter", None, ptr)(flt)
        call("ExecuteFilter", None, ptr)(flt)
        msg = ct.c_char_p()
        error = call("GetDeviceError", ct.c_int, ptr, ct.POINTER(ct.c_char_p))(device, ct.byref(msg))
        if error:
            raise RuntimeError(msg.value)
        assert np.isfinite(output).all()
        print("OIDN RT mean absolute change", np.abs(output - rgb).mean(), flush=True)
        return np.clip(output, 0, 1)
    finally:
        call("ReleaseFilter", None, ptr)(flt)
        call("ReleaseDevice", None, ptr)(device)


def bake(sc, obj, mats):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    atlas = bpy.data.images.new("Occlusion", SIZE, SIZE, alpha=True, float_buffer=True, is_data=True)
    targets = []
    for mat in mats:
        nt = mat.node_tree
        tex = texture(nt, atlas, "AO_UV")
        nt.nodes.active = tex
        tex.select = True
        targets.append(tex)
    sc.cycles.use_adaptive_sampling = False
    print("Baking", sc.cycles.samples, "spp", flush=True)
    assert bpy.ops.object.bake(
        type="AO", uv_layer="AO_UV", margin=1, margin_type="EXTEND", use_clear=True
    ) == {"FINISHED"}
    pix = np.empty((SIZE, SIZE, 4), np.float32)
    atlas.pixels.foreach_get(pix.ravel())
    raw = np.ascontiguousarray(pix[::-1, :, :3])
    print("AO percentiles", np.percentile(raw, [10, 25, 50, 75, 90]), flush=True)
    assert raw.max() > 0.5 and raw.std() > 0.025
    # Avoid black halos in distant mips from unused texels around roof triangles.
    raw[pix[::-1, :, 3] == 0] = 1
    clean = lightmap_denoise(raw)
    assert clean.std() > 0.025
    final = save_texture("ao_1024", clean)
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    group.nodes.new("NodeGroupInput")
    group.nodes.new("NodeGroupOutput")
    for mat, tex in zip(mats, targets):
        tex.image = final
        nt = mat.node_tree
        out = nt.nodes.new("ShaderNodeGroup")
        out.node_tree = group
        nt.links.new(tex.outputs["Color"], out.inputs["Occlusion"])
    sc.cycles.use_adaptive_sampling = True
    obj.data.uv_layers.active_index = 0
    obj.data.uv_layers[0].active_render = True


def export(obj):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    path = QA / (ID + ".glb")
    result = bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_yup=True,
        export_extras=True,
        use_selection=True,
        export_animations=False,
        export_cameras=False,
        export_image_format="WEBP",
        export_image_quality=92,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=20,
        export_draco_texcoord_quantization=20,
        export_draco_normal_quantization=13,
    )
    assert result == {"FINISHED"}
    data = path.read_bytes()
    meta = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
    (QA / "export.json").write_text(json.dumps(meta, indent=2))
    assert len(meta["nodes"]) == 1 and meta["nodes"][0]["name"] == obj.name
    assert meta["nodes"][0]["extras"] == {**dict(obj.items()), "isHeroLandmark": True}
    assert {m["name"] for m in meta["materials"]} == set(PALETTE)
    assert all(m["occlusionTexture"]["texCoord"] == 1 for m in meta["materials"])
    for mat in meta["materials"]:
        expected = linear(PALETTE[mat["name"]][0])
        actual = mat["pbrMetallicRoughness"]["baseColorFactor"]
        assert np.allclose(actual[:3], expected), mat["name"]
    prim = meta["meshes"][0]["primitives"]
    assert all("KHR_draco_mesh_compression" in p["extensions"] for p in prim)
    assert all({"TEXCOORD_0", "TEXCOORD_1"}.issubset(p["attributes"]) for p in prim)
    tris = sum(meta["accessors"][p["indices"]]["count"] // 3 for p in prim)
    print(f"Checked: {len(data):,} bytes, {tris} triangles, {len(prim)} primitives", flush=True)
    assert 12000 <= tris <= 32000 and 1000000 <= len(data) <= 3200000
    path.replace(OUT)


def sheet(sc, cam):
    views = [(-0.85, -0.43, 0.46), (0.38, -0.94, 0.54), (-0.58, 0.79, 0.59), (0.89, 0.51, 0.82)]
    cam.data.type = "ORTHO"
    files = []
    for i, eye in enumerate(views):
        d = Vector(eye).normalized()
        track = (-d).to_track_quat("-Z", "Y")
        cam.rotation_euler = track.to_euler()
        inv = track.inverted()
        bounds = np.array([inv @ Vector((x, y, z)) for x, y in ENU for z in (0, 26)])
        center = (bounds.min(0) + bounds.max(0)) * 0.5
        w, h, _ = np.ptp(bounds, axis=0)
        cam.data.ortho_scale = max(w, h * 1.25) * 1.115
        cam.location = Vector((*CENTER, 0)) + track @ Vector(center) + d * 225
        name = f"view_{i + 1}.png"
        render(sc, name, 1100, 880)
        files.append(str(QA / name))
    subprocess.run(
        [
            "magick",
            "montage",
            *files,
            "-tile",
            "2x2",
            "-geometry",
            "+4+4",
            "-background",
            "white",
            str(QA / "preview_sheet.png"),
        ],
        check=True,
    )


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = cycles()
    mats = materials()
    obj = architecture().finish(mats)
    uv_maps(obj.data)
    proof = "--proof" in sys.argv
    if not proof:
        bake(sc, obj, mats)
    finishes(mats)
    if not proof:
        export(obj)
    cam = light(sc)
    sc.cycles.samples = 8 if proof else 32
    street(sc, cam)
    sheet(sc, cam)
    print("ZHIXING_QA_OK")


if __name__ == "__main__":
    main()

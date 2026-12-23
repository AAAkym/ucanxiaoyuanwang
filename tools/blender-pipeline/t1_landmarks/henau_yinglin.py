"""英林讲堂 | Standalone T1 auditorium. Run from the workspace root with

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/henau_yinglin.py

Append -- --draft to render without baking or replacing the production GLB.
The surveyed footprint determines the plinth. Elevations are interpretations
of the auditorium brief and the private heroLandmarks dimensions.
"""

import ctypes as ct
import itertools
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

PIPE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPE))
sys.dont_write_bytecode = True

from common import ROOT, Model, init, node
from materials import (
    BRICK,
    CURTAIN,
    GLASS,
    GRAY,
    LIME,
    PLINTH,
    ROOF,
    STEEL,
    SWATCHES,
    TRIM,
)
from materials import DARK as INTERIOR
from shapely import Polygon

ID = "henau-bldg-574392449"
QA = PIPE / ".qa/t1/henau_yinglin"
OUT = ROOT / "public/assets/models/landmarks" / (ID + ".glb")
TEXTURES = ROOT / "public/assets/textures"
CAMPUS = json.loads((ROOT / "data/spatial/campuses/henau-longzihu.json").read_text())
BLDG = next(b for b in CAMPUS["buildings"] if b["building_id"] == ID)
SPEC = json.loads(
    (ROOT / "private/campus-sources/henau-longzihu/data/campus_data.json").read_text()
)["heroLandmarks"]["yinglin_auditorium"]
CX, CY = BLDG["centroid_enu"]
FOOT = np.array(BLDG["footprint_enu"][:-1]) - [CX, CY]
EXTRAS = {
    "buildingId": ID,
    "siteId": "site-" + CAMPUS["site_id"],
    "category": BLDG["category"],
    "isHeroLandmark": True,
}
PORT = SPEC["portico_south"]
HW, DEPTH = PORT["width"] * 0.5, PORT["depth"]
STAGE = np.array(SPEC["stage_tower"]) - [CX, CY, CX, CY]
TEXELS = 1024
SPRING = 16.5
FRONT = -56.65
FOYER = FRONT + DEPTH
NORTH = STAGE[1]
DRAFT = "--draft" in sys.argv


class Hall(Model):
    """Reuse the campus facade frame and keep continuous charts for turned surfaces."""

    def __init__(self):
        super().__init__()
        self.charts = {}

    def strip(self, mat, pts, uv, normals, chart):
        self.charts[len(self.bm.faces)] = (uv, normals, chart)
        self.face(mat, *pts)

    def beam(self, mat, a, b, width, depth):
        """Extrude a symmetric section along any member in the facade XZ plane."""
        dx, _, dz = np.subtract(b, a)
        scale = width / (2 * math.hypot(dx, dz))
        side = np.array([-dz * scale, 0, dx * scale])
        front = np.array([0, -depth * 0.5, 0])
        p, q = (np.array(v) for v in [a, b])
        ring = [p - side + front, q - side + front, q + side + front, p + side + front]
        back = [v - 2 * front for v in ring]
        self.face(mat, *ring)
        self.face(mat, *back[::-1])
        for i in range(4):
            self.face(mat, ring[i - 1], back[i - 1], back[i], ring[i])

    def finish_hall(self):
        obj = self.finish("BLDG__" + ID, (CX, CY, 0), EXTRAS)
        mesh = obj.data
        mesh.uv_layers[0].name = "UVMap"
        n = len(mesh.loops)
        uv = np.empty((n, 2), np.float32)
        mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
        normals = np.zeros((n, 3), np.float32)
        groups = np.empty(n, dtype=int)
        plinth_charts = {}
        for f in mesh.polygons:
            sl = slice(f.loop_start, f.loop_start + f.loop_total)
            if f.index in self.charts:
                coords, normal, chart = self.charts[f.index]
                groups[sl] = chart
                uv[sl] = np.asarray(coords) * 0.25
                normals[sl] = normal
                f.use_smooth = True
            elif f.material_index == PLINTH and abs(f.normal.z) > 0.9999:
                groups[sl] = plinth_charts.setdefault(round(f.center.z, 2), f.index)
            else:
                groups[sl] = f.index
        mesh.normals_split_custom_set(normals)
        mesh.uv_layers[0].data.foreach_set("uv", uv.ravel())
        if not DRAFT:
            pack_ao(mesh, uv * 4, groups)
        mesh.calc_loop_triangles()
        print("YINGLIN triangles", len(mesh.loop_triangles), flush=True)
        return obj


def foundation(g):
    # OSM's 16 vertices run clockwise, including the two short stair cheeks.
    assert len(FOOT) == 16 and FOOT[10, 1] == FOOT[:, 1].min()
    stair = [
        (FOOT[11] * (1 - t) + FOOT[12] * t, FOOT[10] * (1 - t) + FOOT[9] * t)
        for t in np.linspace(0, 0.60, 11)
    ]
    upper = Polygon([*FOOT[:10], *stair[-1][::-1], *FOOT[12:]])

    # Cut back the north porte-cochere for a second, narrower flight.
    def rear(x):
        a, b = FOOT[2], FOOT[3]
        return (x, a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))

    west, east = rear(-10.30), rear(10.30)
    upper = upper.difference(
        Polygon([(-10.30, 55.70), (10.30, 55.70), (10.30, 61), (-10.30, 61)])
    )
    for i in range(10):
        z = i * 0.16
        l, r = (np.array((x, 55.70)) for x in (10.30, -10.30))
        a, b = (
            np.array(start) * (1 - i / 10) + end * i / 10
            for start, end in [(east, l), (west, r)]
        )
        c, d = (
            np.array(start) * (1 - (i + 1) / 10) + end * (i + 1) / 10
            for start, end in [(east, l), (west, r)]
        )
        g.face(
            PLINTH,
            (*a, z if i else -0.30),
            (*b, z if i else -0.30),
            (*b, z + 0.16),
            (*a, z + 0.16),
        )
        g.face(GRAY, (*a, z + 0.16), (*b, z + 0.16), (*d, z + 0.16), (*c, z + 0.16))
    g.surface(PLINTH, Polygon(FOOT), -0.30, down=True)
    g.surface(PLINTH, upper, 1.6)
    for a, b in itertools.pairwise(upper.exterior.coords):
        if (a[1] < -56 and b[1] < -56) or a[1] == b[1] == 55.70:
            continue
        # Interior stair cheek walls sit on the first tread, not below grade.
        z = 0.16 if a[1] == 55.70 or b[1] == 55.70 else -0.30
        g.face(PLINTH, (*b, z), (*a, z), (*a, 1.60), (*b, 1.60))
    for i, ((l, r), (a, b)) in enumerate(itertools.pairwise(stair)):
        h = 0.16 * (i + 1)
        z = 0.16 * i if i else -0.3
        g.face(PLINTH, (*l, z), (*r, z), (*r, h), (*l, h))
        g.face(GRAY, (*l, h), (*r, h), (*b, h), (*a, h))
        g.face(PLINTH, (*a, -0.3), (*l, -0.3), (*l, h), (*a, h))
        g.face(PLINTH, (*r, -0.3), (*b, -0.3), (*b, h), (*r, h))


def column(g, x):
    y = FRONT + 1.90
    g.box(TRIM, x, y, 1.6, 2.26, 2.26, 0.33, "flrbt")
    g.box(LIME, x, y, 1.93, 2.03, 2.03, 0.37, "flrbt")
    # Torus, scotia, lightly tapered shaft, necking, echinus and square abacus.
    profile = [
        (2.30, 0.96),
        (2.39, 1.01),
        (2.49, 0.97),
        (2.56, 0.86),
        (2.69, 0.84),
        (2.79, 0.89),
        (2.89, 0.82),
        (12.20, 0.70),
        (12.28, 0.77),
        (12.38, 0.77),
        (12.43, 0.71),
        (12.64, 0.72),
        (12.80, 0.94),
        (12.94, 1.00),
    ]
    n = 20
    chart = len(g.bm.faces)
    path = 0.0
    for k, ((z, r), (top, radius)) in enumerate(itertools.pairwise(profile)):
        length = math.hypot(top - z, radius - r)
        for i in range(n):
            pts, normals, uv = [], [], []
            for j, h, rad, v in (
                (i, z, r, path),
                (i + 1, z, r, path),
                (i + 1, top, radius, path + length),
                (i, top, radius, path + length),
            ):
                a = math.tau * j / n
                c, s = math.cos(a), math.sin(a)
                pts.append((x + rad * c, y + rad * s, h))
                normals.append(
                    (
                        c * (top - z) / length,
                        s * (top - z) / length,
                        (r - radius) / length,
                    )
                )
                uv.append((a * 0.86, v))
            g.strip(LIME if k in (6, 10) else TRIM, pts, uv, normals, chart)
        path += length
    g.box(TRIM, x, y, 12.94, 2.12, 2.12, 0.26, "flrbu")
    g.box(GRAY, x, y, 13.20, 2.28, 2.28, 0.18, "flrbu")


def canopy(g, width, y, z, n, projection):
    g.box(CURTAIN, 0, y - projection / 2, z, width, projection, 0.13)
    g.box(GRAY, 0, y - projection - 0.07, z - 0.13, width + 0.34, 0.25, 0.29)
    g.box(STEEL, 0, y - projection - 0.08, z + 0.16, width + 0.38, 0.27, 0.075)
    for i in range(n + 1):
        x = width * (i / n - 0.5)
        g.box(STEEL, x, y - projection * 0.5, z - 0.20, 0.13, projection, 0.37)
        if i % 2 == 0:
            # Tension rods span the depth of the canopy, not the entrance width.
            for sign in (-1, 1):
                l, r = x - 0.046, x + 0.046
                a, b = y - 0.93 * projection, y
                t, u = z + 0.15 + sign * 0.05, z + 1.92 + sign * 0.05
                pts = [(l, a, t), (r, a, t), (r, b, u), (l, b, u)]
                g.face(STEEL, *(pts if sign == 1 else pts[::-1]))


def pediment(g):
    back = FOYER
    for z, height, inset, mat in [
        (13.38, 0.30, 0.24, TRIM),
        (13.68, 0.16, 0.43, GRAY),
        (13.84, 0.97, 0.56, LIME),
        (14.81, 0.13, 0.31, TRIM),
        (14.94, 0.24, 0.22, GRAY),
        (15.18, 0.28, 0, TRIM),
    ]:
        g.box(
            mat,
            0,
            (FRONT + inset + back) * 0.5,
            z,
            2 * (HW - inset),
            DEPTH - inset,
            height,
        )
    for x in np.linspace(-25.25, 25.25, 57):
        g.box(TRIM, x, FRONT + 0.17, 14.88, 0.35, 0.34, 0.30, "flr")
    # Stone tympanum, metal weathering cap, raking cornice and inset rosette.
    face = FRONT + 0.45
    w, z, top = HW - 0.47, 15.46, 19.92
    g.face(LIME, (-w, face, z), (w, face, z), (0, face, top))
    g.face(GRAY, (w, back, z), (-w, back, z), (0, back, top))
    for side in (-1, 1):
        p = [(side * w, face, z), (0, face, top), (0, back, top), (side * w, back, z)]
        g.face(ROOF, *(p if side == -1 else p[::-1]))
        for dy, dz, thick, depth, mat in [
            (-0.12, -0.31, 0.18, 0.32, GRAY),
            (-0.22, 0, 0.45, 0.73, TRIM),
            (-0.25, 0.28, 0.12, 0.82, STEEL),
        ]:
            g.beam(
                mat,
                (side * w, face + dy, z + dz),
                (0, face + dy, top + dz),
                thick,
                depth,
            )
    center = 17.35

    def rose(i, r, d):
        a = math.tau * i / 36
        return (r * math.cos(a), face - d, center + r * math.sin(a))

    for i in range(36):
        for r, R, d, D, mat in [
            (1.28, 1.38, 0.26, 0, GRAY),
            (1.15, 1.28, 0.26, 0.26, TRIM),
            (1.06, 1.15, 0.06, 0.26, TRIM),
        ]:
            g.face(
                mat, rose(i, r, d), rose(i, R, D), rose(i + 1, R, D), rose(i + 1, r, d)
            )
        g.face(
            CURTAIN,
            (0, face - 0.06, center),
            rose(i, 1.06, 0.06),
            rose(i + 1, 1.06, 0.06),
        )
        if i % 3 == 0:
            g.beam(TRIM, rose(i, 0.03, 0.13), rose(i, 1.10, 0.13), 0.075, 0.10)


def portico(g):
    for x in np.linspace(-22.9, 22.9, 10):
        column(g, x)
    pediment(g)
    g.plane(CURTAIN, -23.0, 23.0, FOYER, 1.6, SPRING)
    for x in np.linspace(-23, 23, 19):
        g.box(STEEL, x, FOYER - 0.12, 1.6, 0.18, 0.29, SPRING - 1.6, "flr")
    for z in (1.71, 5.18, 8.35, 11.72, 14.88):
        g.box(STEEL, 0, FOYER - 0.08, z, 46.0, 0.18, 0.16, "fut")
    for x in np.linspace(-23, 23, 10)[2:-2]:
        g.box(TRIM, x, FOYER - 0.22, 1.6, 0.22, 0.46, 3.84, "flr")
    for x in np.linspace(-23, 23, 19)[5:14]:
        g.box(STEEL, x + 1.27, FOYER - 0.17, 1.6, 0.10, 0.18, 3.58, "flr")
    canopy(g, 25.6, FOYER, 5.34, 10, 4.8)


def vault(g):
    # 36 chords of a compressed half-circle with the analytic normal at each seam.
    radius, rise = 24.0, SPEC["height"] - SPRING
    n = 36
    arch = np.linspace(0.0, math.pi, n + 1)
    x, z = -radius * np.cos(arch), rise * np.sin(arch)
    arc = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(z)))]
    normals = [
        Vector((u / radius**2, 0, v / rise**2)).normalized() for u, v in zip(x, z)
    ]

    def p(i, y, offset=0):
        return Vector((x[i], y, SPRING + z[i])) + offset * normals[i]

    def skin(a, b, offset, mat):
        chart = len(g.bm.faces)
        for i in range(n):
            js = (i, i + 1, i + 1, i)
            corners = list(zip(js, (a, a, b, b)))
            g.strip(
                mat(i),
                [p(j, y, offset) for j, y in corners],
                [(arc[j], y - a) for j, y in corners],
                [normals[j] for j in js],
                chart,
            )

    def panel(i):
        return CURTAIN if i in (8, 9, 26, 27) else ROOF

    skin(FOYER, NORTH, 0, panel)
    for i in (8, 9, 10, 26, 27, 28):
        for j in (-1, 1):
            g.face(
                STEEL,
                p(i, FOYER, 0.085),
                p(i, NORTH, 0.085),
                p(i, NORTH, 0) + Vector((0.078 * j, 0, 0)),
                p(i, FOYER, 0) + Vector((0.078 * j, 0, 0)),
            )
    for k, y in enumerate(np.linspace(FOYER, NORTH, 11)):
        end = k in (0, 10)
        a = 0.34 if end else (0.14 if k % 2 == 0 else 0.08)
        height = 0.52 if end else (0.27 if k % 2 == 0 else 0.14)
        skin(y - a, y + a, height, lambda i, end=end: TRIM if end else STEEL)
        for i in range(n):
            for sign in (1, -1):
                u = y + sign * a
                quad = [p(i, u), p(i + 1, u), p(i + 1, u, height), p(i, u, height)]
                g.face(GRAY if end else STEEL, *(quad if sign == -1 else quad[::-1]))
    for x0 in (-24, 24):
        g.box(TRIM, x0, (FOYER + NORTH) * 0.5, 16.22, 1.36, NORTH - FOYER + 0.92, 0.42)
    for side, y in [(-1, FOYER), (1, NORTH)]:
        # A continuous glazed fan with a broad outer rim and narrow concentric muntin.
        center = Vector((0, y, SPRING))

        def point(j, f, y=y, center=center, side=side):
            return center + (p(j, y) - center) * f + Vector((0, side * 0.167, 0))

        chart = len(g.bm.faces)
        for i in range(n):
            a, b = p(i, y), p(i + 1, y)
            pts = [center, a, b] if side == 1 else [center, b, a]
            g.strip(CURTAIN, pts, [(v.x, v.z) for v in pts], [(0, side, 0)] * 3, chart)

            if i % 2 == 0 and i:
                g.beam(STEEL, point(i, 0.01), point(i, 1), 0.17, 0.28)
            for frac in (0.48, 0.985):
                g.beam(STEEL, point(i, frac), point(i + 1, frac), 0.19, 0.22)
        g.box(STEEL, 0, y + 0.15 * side, SPRING, 48.0, 0.38, 0.25)


def facade(g, width, bays):
    """Four glass tiers sitting behind the face of the masonry, in local facade space."""
    step = (width - 2) / bays
    g.plane(INTERIOR, -width / 2, width / 2, 0.58, 1.60, 15.86)
    for z, h, d, mat in [
        (1.60, 0.47, 0.36, PLINTH),
        (2.07, 0.20, 0.48, TRIM),
        (8.51, 0.15, 0.15, TRIM),
        (15.35, 0.38, 0.31, LIME),
        (15.73, 0.18, 0.47, GRAY),
        (15.91, 0.31, 0.62, TRIM),
    ]:
        g.box(mat, 0, (0.60 - d) * 0.5, z, width, 0.60 + d, h, "flrtu")
    for i in range(bays + 1):
        x = (i - bays * 0.5) * step
        pier = 1.24 if i not in (0, bays) else 2.0
        g.box(LIME, x, 0.315, 2.27, pier, 0.63, 13.08, "flr")
        g.box(TRIM, x, -0.14, 2.27, 0.89, 0.37, 13.16, "flr")
        g.box(GRAY, x, -0.13, 2.27, 1.18, 0.62, 0.56, "flrt")
        g.box(TRIM, x, -0.13, 2.83, 1.10, 0.55, 0.16, "flrt")
        g.box(TRIM, x, -0.16, 14.86, 1.28, 0.58, 0.49, "flru")
        if i == bays:
            continue
        x += step / 2
        w = step - 1.24
        for j in range(BLDG["levels"]):
            z = 2.27 + j * 3.27
            # Reveal depth 35 cm, with a dark 8 cm shadow line around the glass.
            g.plane(GLASS, x - w / 2 + 0.08, x + w / 2 - 0.08, 0.35, z + 0.08, z + 2.40)
            for dx in (-0.25, 0, 0.25):
                g.box(STEEL, x + w * dx, 0.29, z + 0.02, 0.092, 0.18, 2.46, "flr")
            g.box(STEEL, x, 0.29, z + 1.69, w, 0.14, 0.10, "ftu")
            g.box(TRIM, x, 0.175, z, w, 0.58, 0.11, "ftu")
            g.box(BRICK if j < 3 else GRAY, x, 0.26, z + 2.48, w, 0.49, 0.79, "ftu")
            g.box(TRIM, x, 0.18, z + 2.42, w, 0.50, 0.12, "ftu")


def envelope(g):
    # Recessed wings wrap around the projecting foyer and rear service entrance.
    g.box(GRAY, 0, 3.4, 1.6, 70.0, 98.6, 14.25, "lr")
    g.box(ROOF, 0, 3.5, 15.95, 71.0, 100.4, 0.255, "flrbt")
    g.box(ROOF, 0, 53.96, 15.95, 45.0, 0.52, 0.255, "flrbt")
    g.box(TRIM, 0, FOYER, 16.15, 48.0, 0.78, 0.36)
    g.box(TRIM, 0, NORTH, 16.15, 48.0, 0.78, 0.36)
    for side in (-1, 1):
        g.frame(35.7 * side, 3.5, 0, side)
        facade(g, 100.8, 14)
        g.box(GRAY, 0, 0.33, 16.22, 100.8, 0.82, 0.42)
        g.box(TRIM, 0, 0.33, 16.64, 100.9, 1.02, 0.13)
        g.frame(29.35 * side, -46.9)
        facade(g, 12.7, 2)
        g.frame(29.10 * side, 53.9, -1, 0)
        facade(g, 13.2, 2)
        g.frame(side * 22.5, 56.25, 0, side)
        facade(g, 5.7, 1)
        g.frame()
        # Flanking limestone entrance pavilions with slit windows and solid quoins.
        g.box(LIME, 26.05 * side, -49.35, 1.60, 6.48, 7.48, 14.50, "flrt")
        g.box(TRIM, 26.05 * side, -49.35, 15.98, 6.96, 7.99, 0.54)
        for dx in (-2.78, 2.78):
            g.box(TRIM, 26.05 * side + dx, -53.17, 1.60, 0.77, 0.51, 14.38, "flr")
        for dx in (-1.38, 0, 1.38):
            g.box(GLASS, 26.05 * side + dx, -53.16, 3.05, 0.96, 0.22, 11.63, "flr")
            for z in (3.01, 6.1, 9.55, 12.86, 14.68):
                g.box(TRIM, 26.05 * side + dx, -53.22, z, 1.06, 0.30, 0.16, "ftu")
        g.box(TRIM, 29.35 * side, 3.5, 16.22, 0.54, 100.95, 0.22)
        for y in np.linspace(-44.6, 51.6, 15):
            g.box(GRAY, 29.58 * side, y, 16.22, 11.10, 0.17, 0.095, "flrbt")
        for y in (-46.6, 53.39):
            g.box(GRAY, 29.2 * side, y, 16.22, 13.0, 0.56, 0.35)
        g.box(ROOF, 16.40 * side, 56.66, 15.95, 12.2, 4.88, 0.255, "flrbt")
        g.frame(16.40 * side, 59.1, -1, 0)
        facade(g, 12.2, 2)
        g.box(GRAY, 0, 0.25, 16.22, 12.2, 0.64, 0.44)
        g.box(TRIM, 0, 0.25, 16.66, 12.4, 0.80, 0.15)
        g.frame(10.30 * side, 56.5, 0, -side)
        facade(g, 5.22, 1)
    g.frame(0, 54.22, -1, 0)
    facade(g, 20.60, 3)
    g.box(GRAY, 0, 0.25, 16.22, 20.6, 0.64, 0.44)
    g.box(TRIM, 0, 0.25, 16.66, 20.8, 0.80, 0.15)
    g.box(LIME, 0, -0.39, 1.60, 18.7, 0.56, 4.35, "flr")
    for x in (-5.9, 0, 5.9):
        g.box(CURTAIN, x, -0.69, 1.6, 4.46, 0.12, 3.8, "flr")
        g.box(STEEL, x, -0.78, 1.6, 0.16, 0.22, 3.8, "flr")
    canopy(g, 19.4, -0.58, 5.82, 8, 2.75)
    g.frame()


def fly_tower(g):
    x0, y0, x1, y1 = STAGE
    x = (x0 + x1) / 2
    peak = BLDG["height_m"]
    for z, top, front, rear, w, mat in [
        (16.22, 18.54, y0, y1, x1 - x0, GRAY),
        (18.54, 22.02, y0 + 9.3, y1 - 1.8, 41.2, LIME),
        (22.02, peak - 0.90, y0 + 14.5, y1 - 4.1, 37.0, GRAY),
    ]:
        middle, d = (rear + front) / 2, rear - front
        g.box(mat, x, middle, z, w, d, top - z, "flrb")
        g.box(TRIM, x, middle, top - 0.29, w + 0.94, d + 0.94, 0.26, "flrbu")
        g.box(ROOF, x, middle, top - 0.03, w + 0.62, d + 0.62, 0.03, "flrbt")
        for cx, cy, c, s, span, n in [
            (x, front, 1, 0, w, 7),
            (x, rear, -1, 0, w, 7),
            (x + w / 2, middle, 0, 1, d, 5),
            (x - w / 2, middle, 0, -1, d, 5),
        ]:
            g.frame(cx, cy, c, s)
            if mat == GRAY and z > 21:
                g.box(GRAY, 0, 0.09, top, span + 0.32, 0.52, 0.66)
                g.box(TRIM, 0, 0.09, top + 0.66, span + 0.69, 0.87, 0.24)
            if z < 18:
                continue
            step = (span - 1.6) / n
            for i in range(n + 1):
                u = step * (i - n * 0.5)
                g.box(TRIM, u, -0.17, z, 0.78, 0.48, top - z - 0.29, "flr")
                if i == n or (z < 21 and i % 2):
                    continue
                u += step * 0.5
                h, width = top - z - 1.87, step - 1.70
                g.box(INTERIOR, u, -0.07, z + 0.77, width, 0.16, h, "flrtu")
                for v in np.linspace(z + 0.84, z + 0.64 + h, 8 if z > 21 else 4):
                    g.box(STEEL, u, -0.235, v, width + 0.09, 0.25, 0.129, "ftu")
                g.box(TRIM, u, -0.18, z + 0.57, width + 0.39, 0.47, 0.20, "ftu")
        g.frame()


def cycles(scene):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    gpu = [d.name for d in prefs.devices if d.use]
    assert gpu, "No OptiX accelerator"
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = 40
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_use_gpu = True
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 4
    print("YINGLIN OptiX", gpu, scene.cycles.denoiser, flush=True)
    scene.world = bpy.data.worlds.new("Studio")


def render(scene):
    scene.render.resolution_x, scene.render.resolution_y = 1440, 960
    scene.render.resolution_percentage = 60 if DRAFT else 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.cycles.samples = 6 if DRAFT else 24
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    world = scene.world.node_tree
    env = world.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(TEXTURES / "jiangnan_sky_day_2k.hdr"))
    bg = world.nodes.get("Background")
    world.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.74
    sun = node("Sun", (0, 0, 0), {}, bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 3.1
    sun.data.angle = math.radians(4.0)
    sun.data.color = (1, 0.94, 0.84)
    sun.rotation_euler = (
        Vector((-0.57, 0.82, -1.11)).to_track_quat("-Z", "Y").to_euler()
    )
    bpy.ops.mesh.primitive_plane_add(size=4000, location=(CX, CY, 0))
    ground = bpy.data.materials.new("Studio floor")
    ground.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (
        0.36,
        0.425,
        0.48,
        1.0,
    )
    bpy.context.object.data.materials.append(ground)
    cam = node("Review", (CX, CY, 0), {}, bpy.data.cameras.new("Review"))
    cam.data.clip_end = 3000
    scene.camera = cam
    views = [
        ("south_east", (95, -161, 54), (0, -9, 10), 51),
        ("aerial", (-101, -145, 161), (0, 0, 12), 40),
        ("south", (0, -144, 19), (0, -50, 11), 40),
        ("north_east", (144, 130, 78), (0, 8, 12), 47),
    ]
    files = []
    for name, eye, target, lens in views:
        cam.location = Vector((CX, CY, 0)) + Vector(eye)
        cam.rotation_euler = (
            (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        )
        cam.data.lens = lens
        path = QA / (("draft_" if DRAFT else "") + name + ".png")
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        files.append(str(path))
    sheet = QA / ("draft_sheet.png" if DRAFT else "preview_sheet.png")
    subprocess.run(
        [
            "magick",
            "montage",
            *files,
            "-tile",
            "2x2",
            "-geometry",
            "+5+5",
            "-background",
            "#fafaf8",
            str(sheet),
        ],
        check=True,
    )


def main():
    QA.mkdir(exist_ok=True, parents=True)
    OUT.parent.mkdir(exist_ok=True, parents=True)
    init()
    scene = bpy.context.scene
    cycles(scene)
    g = Hall()
    for fn in (foundation, portico, vault, envelope, fly_tower):
        fn(g)
        print(fn.__name__, len(g.bm.faces), flush=True)
    obj = g.finish_hall()
    if not DRAFT:
        bake_and_export(scene, obj)
    render(scene)
    print("YINGLIN finished")


def pack_ao(mesh, coords, groups):
    """Pixel-aligned, disjoint UV charts with two texels of dilation on each side."""
    _, groups = np.unique(groups, return_inverse=True)
    groups = groups.ravel()
    n = groups.max() + 1
    low, high = np.full((n, 2), np.inf), np.full((n, 2), -np.inf)
    np.minimum.at(low, groups, coords)
    np.maximum.at(high, groups, coords)
    ext = high - low
    assert ext.min() > 1e-6
    # Rotate long thin islands to minimise offcuts on shelves.
    local = (coords - low[groups]) / ext[groups]
    turn = ext[:, 0] < ext[:, 1]
    ext[turn] = ext[turn, ::-1]
    local[turn[groups]] = local[turn[groups], ::-1]

    # Allocate the texel budget primarily to exposed surfaces. Four metres
    # of stone underground should not cost as much atlas space as an entrance.
    for f in mesh.polygons:
        i = groups[f.loop_start]
        if f.center.z < -0.29 or f.material_index == INTERIOR:
            ext[i] = np.minimum(ext[i], (4, 3))
        elif f.material_index == PLINTH and f.normal.z > 0.99:
            ext[i] = np.minimum(ext[i], (45, 30))
        elif f.material_index == STEEL and f.area < 2:
            ext[i] = np.minimum(ext[i], (5, 0.75))

    def fit(scale):
        sizes = np.maximum(2, np.ceil(ext * scale)).astype(int) + 4
        order = np.lexsort((-sizes[:, 0], -sizes[:, 1]))
        origin = np.zeros_like(sizes)
        x = y = h = 0
        for i in order:
            w, d = sizes[i]
            if x + w > TEXELS:
                x, y, h = 0, y + h, 0
            if y + d > TEXELS or w > TEXELS:
                return None
            origin[i] = (x + 2, y + 2)
            x += w
            h = max(h, d)
        return origin, sizes - 4

    lo, hi = 0.0, 8.0
    for _ in range(12):
        mid = (lo + hi) * 0.5
        if fit(mid) is None:
            hi = mid
        else:
            lo = mid
    origin, size = fit(lo)
    uv = (origin[groups] + local * size[groups]) / TEXELS
    assert 0 < uv.min() < uv.max() < 1
    layer = mesh.uv_layers.new(name="AO_UV", do_init=False)
    layer.data.foreach_set("uv", uv.astype("f").ravel())
    print(f"YINGLIN AO atlas {n} charts, {lo:.3f} texels/m, 2 px margin", flush=True)


def denoise_atlas(pixels):
    """Denoise the actual baked float pass with the bundled OIDN RT filter."""
    lib = ct.CDLL(
        str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so.2")
    )
    handle = ct.c_void_p
    lib.oidnNewDevice.restype = lib.oidnNewFilter.restype = handle
    lib.oidnSetSharedFilterImage.argtypes = [
        handle,
        ct.c_char_p,
        handle,
        ct.c_int,
        *([ct.c_size_t] * 5),
    ]
    device = handle(lib.oidnNewDevice(1))  # CPU filter, separate from OptiX tracing
    if not device:
        raise RuntimeError("Cannot initialize OIDN")
    lib.oidnCommitDevice(device)
    filt = handle(lib.oidnNewFilter(device, b"RT"))
    rgb = np.ascontiguousarray(pixels[:, :3])
    clean = np.empty_like(rgb)
    try:
        if not filt:
            raise RuntimeError("Missing OIDN RT filter")
        for key, data in [(b"color", rgb), (b"output", clean)]:
            lib.oidnSetSharedFilterImage(
                filt, key, data.ctypes.data, 3, TEXELS, TEXELS, 0, 0, 0
            )
        lib.oidnCommitFilter(filt)
        lib.oidnExecuteFilter(filt)
        message = ct.c_char_p()
        if lib.oidnGetDeviceError(device, ct.byref(message)):
            raise RuntimeError(message.value)
        delta = np.abs(rgb - clean).mean()
        assert np.isfinite(clean).all() and 0 < delta < 0.25
        print("YINGLIN OIDN RT mean change", delta, flush=True)
        # Keep a diffuse floor for the recessed foyer under the deep portico.
        pixels[:, :3] = 0.32 + 0.68 * np.clip(clean.mean(axis=1, keepdims=True), 0, 1)
    finally:
        if filt:
            lib.oidnReleaseFilter(filt)
        lib.oidnReleaseDevice(device)


def bake_and_export(scene, obj):
    mesh = obj.data
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    colors = mesh.color_attributes.new(
        name="Interior", type="BYTE_COLOR", domain="CORNER"
    )
    colors.data.foreach_set("color", np.ones(len(mesh.loops) * 4, np.float32))
    # The dark stone material serves both window backing and exposed podium.
    tint = np.array(mesh.materials[INTERIOR].diffuse_color) / np.array(
        mesh.materials[PLINTH].diffuse_color
    )
    for f in mesh.polygons:
        if f.material_index == INTERIOR:
            f.material_index = PLINTH
            for index in f.loop_indices:
                colors.data[index].color = tint
    bpy.ops.object.material_slot_remove_unused()
    materials = list(mesh.materials)
    assert len(materials) == 9
    target = bpy.data.images.new(
        "Yinglin_AO", TEXELS, TEXELS, alpha=False, float_buffer=True
    )
    target.colorspace_settings.name = "Non-Color"
    target.generated_color = (1, 1, 1, 1)
    targets = []
    for mat in materials:
        tree = mat.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = target
        tree.nodes.active = tex
        targets.append(tex)
    mesh.uv_layers.active_index = 1
    mesh.uv_layers[1].active_render = True
    print("YINGLIN Cycles AO", scene.cycles.samples, "spp", flush=True)
    result = bpy.ops.object.bake(
        type="AO", margin=2, margin_type="EXTEND", use_clear=False, uv_layer="AO_UV"
    )
    assert result == {"FINISHED"}
    px = np.empty(TEXELS * TEXELS * 4, np.float32)
    target.pixels.foreach_get(px)
    ao = px[::4]
    print("AO range, mean, std", ao.min(), ao.max(), ao.mean(), ao.std(), flush=True)
    assert ao.std() > 0.05 and 0.1 < ao.mean() < 0.995
    denoise_atlas(px.reshape(-1, 4))
    target.pixels.foreach_set(px)
    target.update()
    target.filepath_raw = str(QA / "Yinglin_AO.png")
    target.file_format = "PNG"
    target.save()
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket(
        name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
    )
    for mat, tex in zip(materials, targets):
        tree = mat.node_tree
        uv = tree.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "AO_UV"
        tree.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        output = tree.nodes.new("ShaderNodeGroup")
        output.node_tree = group
        tree.links.new(tex.outputs["Color"], output.inputs["Occlusion"])
        pbr(mat)
    output = QA / OUT.name
    result = bpy.ops.export_scene.gltf(
        filepath=str(output),
        export_format="GLB",
        use_selection=True,
        export_animations=False,
        export_extras=True,
        export_yup=True,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_draco_position_quantization=20,
        export_draco_normal_quantization=14,
        export_draco_texcoord_quantization=19,
        export_image_format="WEBP",
        export_vertex_color="ACTIVE",
        export_all_vertex_colors=False,
        export_image_quality=95,
    )
    assert result == {"FINISHED"}
    verify(output)
    output.replace(OUT)
    # Blender only evaluates vertex colours through a shader node. glTF
    # performs the multiplication automatically through COLOR_0.
    mat = bpy.data.materials["MAT_PLINTH_DARK"]
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    vc = tree.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Interior"
    mix = tree.nodes.new("ShaderNodeMixRGB")
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    mix.inputs[1].default_value = mat.diffuse_color
    tree.links.new(vc.outputs["Color"], mix.inputs[2])
    tree.links.new(mix.outputs[0], bsdf.inputs["Base Color"])


def pbr(mat):
    """Use the local texture library. UV0 repeats every four metres."""
    tree = mat.node_tree
    bsdf = tree.nodes.get("Principled BSDF")
    sources = {
        "MAT_WALL_LIMESTONE": ("white_plaster", 0.42, 1024),
        "MAT_WALL_REDBRICK": ("bluestone_paving", 0.55, 1024),
        "MAT_WALL_GRAY_STONE": ("indoor_kiln_brick", 0.30, 512),
        "MAT_ROOF_CONCRETE": ("white_plaster", 0.29, 512),
    }
    if mat.name not in sources:
        return
    src, strength, side = sources[mat.name]
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    for channel in ("albedo", "normal"):
        path = QA / f"{mat.name}_{channel}.webp"
        args = [
            "magick",
            str(TEXTURES / f"{src}_{channel}.webp"),
            "-resize",
            f"{side}x{side}",
        ]
        if channel == "albedo":
            args += [
                "-colorspace",
                "Gray",
                "-colorspace",
                "sRGB",
                "-fill",
                "#" + SWATCHES[mat.name][0],
                "-colorize",
                "78%",
            ]
        subprocess.run([*args, "-quality", "96", str(path)], check=True)
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(path))
        tree.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        if channel == "albedo":
            tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            tex.image.colorspace_settings.name = "Non-Color"
            nm = tree.nodes.new("ShaderNodeNormalMap")
            nm.uv_map = "UVMap"
            nm.inputs["Strength"].default_value = strength
            tree.links.new(tex.outputs["Color"], nm.inputs["Color"])
            tree.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


def verify(path):
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + length])
    (root,) = gltf["nodes"]
    assert root["name"] == "BLDG__" + ID and root["extras"] == EXTRAS
    assert np.allclose(root["translation"], (CX, 0, -CY), rtol=0, atol=0.00005)
    prims = gltf["meshes"][0]["primitives"]
    mats = gltf["materials"]
    count = sum(gltf["accessors"][p["indices"]]["count"] // 3 for p in prims)
    assert len(mats) == len(prims) == 9
    assert all(m["occlusionTexture"]["texCoord"] == 1 for m in mats)
    # Blender may create distinct texture records pointing at the same WebP.
    ids = {
        gltf["textures"][m["occlusionTexture"]["index"]]["extensions"][
            "EXT_texture_webp"
        ]["source"]
        for m in mats
    }
    assert len(ids) == 1 and gltf["images"][ids.pop()]["name"] == "Yinglin_AO"
    for p in prims:
        assert "KHR_draco_mesh_compression" in p["extensions"]
        assert {"TEXCOORD_0", "TEXCOORD_1", "NORMAL", "POSITION"} <= p[
            "attributes"
        ].keys()
        if mats[p["material"]]["name"] == "MAT_PLINTH_DARK":
            assert "COLOR_0" in p["attributes"]
    assert 12000 <= count <= 32000
    assert 1_000_000 <= len(raw) <= 3_200_000
    assert all("uri" not in im for im in gltf["images"])
    positions = [gltf["accessors"][p["attributes"]["POSITION"]] for p in prims]
    low = np.min([p["min"] for p in positions], axis=0)
    high = np.max([p["max"] for p in positions], axis=0)
    assert np.allclose([low[1], high[1]], [-0.30, BLDG["height_m"]])
    report = {
        "bytes": len(raw),
        "triangles": count,
        "materials": [m["name"] for m in mats],
        "node": root,
        "bounds": [low.tolist(), high.tolist()],
        "uv": ["UVMap", "AO_UV"],
        "ao": {
            "texCoord": 1,
            "size": TEXELS,
            "samples": 40,
            "device": "OPTIX",
            "denoiser": "OPENIMAGEDENOISE",
            "filter": "RT",
        },
        "extensions": gltf["extensionsUsed"],
    }
    print("YINGLIN", report, flush=True)
    (QA / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

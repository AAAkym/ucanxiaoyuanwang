"""Henan University of Economics and Law, Zhengdong library.

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/huel_library.py
Pass -- --match for just the matched clay render and photographic overlay.
Requires Blender 5.3 with OptiX, OIDN, Draco and the system ImageMagick CLI.
"""

import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

PIPE = Path(__file__).resolve().parents[1]
ROOT = PIPE.parents[1]
QA = PIPE / ".qa/t1/huel_library"
SOURCE = ROOT / "private/campus-sources/huel-zhengdong"
TEXTURES = ROOT / "public/assets/textures"
ID = "huel-bldg-574058103"
OUT = ROOT / "public/assets/models/landmarks" / (ID + ".glb")
CAMPUS = json.loads((ROOT / "data/spatial/campuses/huel-zhengdong.json").read_text())
B = next(b for b in CAMPUS["buildings"] if b["building_id"] == ID)
CX, CY = B["centroid_enu"]
RING = [(x - CX, y - CY) for x, y in B["footprint_enu"][:-1]]
# ENU survey is a five-vertex polygon with a short extra segment on the south.
ANGLE = math.atan2(RING[1][1] - RING[0][1], RING[1][0] - RING[0][0])
AZIMUTH = Matrix.Rotation(ANGLE, 3, "Z")
EXTRAS = {
    "buildingId": ID,
    "siteId": "site-huel-zhengdong",
    "category": B["category"],
    "isHeroLandmark": B["is_hero_landmark"],
}
SIZE = 2048
LIME, GRAY, BASE, TRIM, GLASS, DARK, ROOF, INK = range(8)
SWATCHES = {
    "MAT_WALL_LIMESTONE": ("DFDAD0", 0.82, 0),
    "MAT_WALL_GRAY_STONE": ("C6CBCE", 0.79, 0),
    "MAT_PLINTH_DARK": ("606971", 0.82, 0),
    "MAT_TRIM_STONE": ("F1EEE6", 0.74, 0),
    "MAT_GLASS_CURTAIN": ("506576", 0.125, 0.43),
    "MAT_METAL_DARK": ("303941", 0.36, 0.72),
    "MAT_ROOF_CONCRETE": ("B8B8B4", 0.88, 0),
    "MAT_SIGN_LIBRARY": ("262E2F", 0.43, 0.38),
}


def magick(*args):
    subprocess.run(["magick", *map(str, args)], check=True)


def surface(name, rgb, roughness, metal):
    mat = bpy.data.materials.new(name)
    rgb = tuple(((c / 255 + 0.055) / 1.055) ** 2.4 for c in bytes.fromhex(rgb))
    mat.diffuse_color = (*rgb, 1)
    mat.roughness = roughness
    mat.metallic = metal
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    for socket, value in [("Base Color", mat.diffuse_color), ("Roughness", roughness), ("Metallic", metal)]:
        bsdf.inputs[socket].default_value = value
    return mat


def image_node(mat, img, uv):
    tree = mat.node_tree
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = img
    layer = tree.nodes.new("ShaderNodeUVMap")
    layer.uv_map = uv
    tree.links.new(layer.outputs["UV"], texture.inputs["Vector"])
    return texture


class Library:
    """Right-handed facade frames: x across, y inward from wall, z above grade."""

    def __init__(self):
        self.vertices, self.faces, self.materials, self.uv, self.charts = [], [], [], [], []
        self.frame(0, 0)

    def frame(self, quarter, setback):
        self.rotation = Matrix.Rotation(quarter * math.pi / 2, 3, "Z")
        self.origin = Vector((0, -setback, 0))

    def face(self, mat, *points):
        pts = [self.rotation @ (Vector(p) + self.origin) for p in points]
        origin = pts[0]
        u = (pts[1] - origin).normalized()
        n = u.cross(pts[-1] - origin).normalized()
        v = n.cross(u)
        assert n.length > 0.99
        # Keep long stone courses continuous across separate quads.
        chart = [(p.dot(u), p.dot(v)) for p in pts]
        start = len(self.vertices)
        self.vertices.extend(pts)
        self.faces.append(tuple(range(start, start + len(pts))))
        self.materials.append(mat)
        self.charts.append(chart)
        if mat == INK:
            self.uv.extend([(0.053, 0.123), (0.947, 0.123), (0.947, 0.877), (0.053, 0.877)])
        else:
            self.uv.extend([(x * 0.25, y * 0.25) for x, y in chart])

    def panel(self, mat, a, b, y, z, t):
        self.face(mat, (a, y, z), (b, y, z), (b, y, t), (a, y, t))

    def box(self, mat, a, b, y, d, z, t, sides="flrbut"):
        """Ranges rather than centers. Skip internal faces on flush parts."""
        assert b > a and d > y and t > z, (a, b, y, d, z, t)
        if "f" in sides:
            self.panel(mat, a, b, y, z, t)
        if "b" in sides:
            self.panel(mat, b, a, d, z, t)
        if "l" in sides:
            self.face(mat, (a, d, z), (a, y, z), (a, y, t), (a, d, t))
        if "r" in sides:
            self.face(mat, (b, y, z), (b, d, z), (b, d, t), (b, y, t))
        if "t" in sides:
            self.face(mat, (a, y, t), (b, y, t), (b, d, t), (a, d, t))
        if "u" in sides:
            self.face(mat, (b, y, z), (a, y, z), (a, d, z), (b, d, z))

    def post(self, mat, x, w, y, d, z, t, sides="flrt"):
        self.box(mat, x - w / 2, x + w / 2, y, d, z, t, sides)

    def bar(self, mat, a, b, y, d, z, h):
        self.box(mat, a, b, y, d, z, z + h, "fut")

    def beam(self, mat, a, b, width, height):
        # A rectangular member between two arbitrary points, e.g. a hip rafter.
        a, b = Vector(a), Vector(b)
        axis = (b - a).normalized()
        u = axis.cross(Vector((0, 0, 1))).normalized() * width * 0.5
        v = axis.cross(u).normalized() * height * 0.5
        offsets = [u + v, -u + v, -u - v, u - v]
        for i, p in enumerate(offsets):
            q = offsets[(i + 1) % 4]
            self.face(mat, a + p, a + q, b + q, b + p)
        self.face(mat, *[b + p for p in offsets])
        self.face(mat, *[a + p for p in reversed(offsets)])

    def object(self, mats):
        mesh = bpy.data.meshes.new("GEO__" + ID)
        mesh.from_pydata([AZIMUTH @ p for p in self.vertices], [], self.faces)
        for mat in mats:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.array(self.materials, dtype=np.int32))
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", np.array(self.uv, np.float32).ravel())
        mesh.update()
        obj = bpy.data.objects.new("BLDG__" + ID, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = (CX, CY, 0)
        for key, value in EXTRAS.items():
            obj[key] = value
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        print("TRIANGLES", len(mesh.loops) - 2 * len(mesh.polygons), flush=True)
        return obj


def foundation(m):
    # Preserve every original survey point, undoing only the facade rotation.
    inv = AZIMUTH.transposed()
    ring = [tuple((inv @ Vector((x, y, 0)))[:2]) for x, y in RING]
    for i, (x, y) in enumerate(ring):
        a, b = ring[i - 1]
        m.face(BASE, (x, y, -0.30), (a, b, -0.30), (a, b, 0.54), (x, y, 0.54))
    m.face(BASE, *[(x, y, -0.3) for x, y in ring])
    m.face(GRAY, *[(x, y, 0.54) for x, y in reversed(ring)])
    m.box(GRAY, -30.9, 30.9, -31.9, 31.9, 0.53, 48.52, "flrbt")


def main_elevation(m, south):
    m.frame(0 if south else 2, 35.23)
    # Nine reading-room registers between the first-floor terrace and attic.
    levels = [3.66 + i * 4.62 for i in range(9)]
    for side in (-1, 1):

        def span(a, b, side=side):
            return sorted([side * a, side * b])

        # Pier widths and five narrow vertical light slots per return match lib_front2.
        a, b = span(17.23, 31)
        m.box(GLASS, a, b, 0.51, 3.7, 0.54, 47.66, "flrt")
        slots = [18.8 + i * 2.46 for i in range(5)]
        ends = [17.23] + [x + 0.47 for x in slots]
        for j, (p, q) in enumerate(zip(ends, [x - 0.47 for x in slots] + [31])):
            c, e = span(p, q)
            m.box(LIME, c, e, 0.015, 3.61 if j in (0, 5) else 0.54, 0.54, 47.7, "flrt")
            m.box(TRIM, c, e, -0.012, 0.54, 47.62, 47.77, "flrt")
        m.bar(GRAY, a, b, -0.025, 0.55, 3.08, 1.15)
        for j, z in enumerate(levels + [45.64]):
            hi = min(47.62, z + 4.61)
            m.bar(DARK, a, b, 0.45, 0.53, z + 0.44, min(0.95, hi - z - 0.46))
            for h in (1.87, 3.61):
                if z + h < hi:
                    m.bar(DARK, a, b, 0.418, 0.52, z + h, 0.09)
            if j % 2 == 0 and j < 8:
                m.bar(GRAY, a, b, 0.19, 0.55, z - 0.1, 0.18)
        # Tall louvred expansion bays on either side of the curtain wall.
        c, e = span(12.07, 17.24)
        m.box(DARK, c, e, 1.48, 3.61, 0.54, 42.59, "flrt")
        for x in (13.73, 15.49, 16.98):
            m.post(DARK, x * side, 0.095, 1.28, 1.49, 4.17, 41.36, "flr")
        for z in levels:
            m.bar(DARK, c, e, 1.055, 1.5, z - 0.1, 0.89)
            for j in range(1, 11):
                h = z + 0.82 + j * 0.331
                m.face(DARK, (c, 1.29, h), (e, 1.29, h), (e, 1.48, h + 0.125), (c, 1.48, h + 0.125))
        m.box(LIME, c, e, 0.49, 3.37, 0.54, 4.15, "flrt")
        m.bar(TRIM, c, e, 0.39, 1.55, 4.13, 0.2)
        # Glazed shoulders around the recessed upper gallery.
        c, e = span(11.37, 17.24)
        m.box(GLASS, c, e, 0.69, 3.38, 42.17, 48.1, "flrt")
        for x in np.linspace(c, e, 6):
            m.post(DARK, x, 0.082, 0.585, 0.7, 42.4, 48.14, "flr")
        for h in (43.75, 44.71, 45.83, 47.78):
            m.bar(DARK, c, e, 0.56, 0.7, h, 0.106)
    # Four bays with a second, finer vertical order which stops at the portal.
    m.box(GLASS, -12.11, 12.11, 1.63, 3.42, 0.54, 42.28, "flrt")
    m.box(GLASS, -11.4, 11.4, 2.56, 3.39, 42.33, 49.88, "flrt")
    m.bar(DARK, -11.4, 11.4, 2.46, 2.58, 46.53, 2.79)
    for x in np.linspace(-11.4, 11.4, 21):
        m.post(DARK, x, 0.078, 2.39, 2.6, 42.4, 49.78, "flr")
    for z in (43.6, 44.45, 45.88, 47.05, 48.42):
        m.bar(DARK, -11.4, 11.4, 2.36, 2.58, z, 0.091)
    for j, z in enumerate(levels):
        m.bar(DARK, -12.1, 12.1, 1.41, 1.65, z - 0.15, 0.99)
        m.bar(DARK, -12.1, 12.1, 1.265, 1.57, z + 0.01, 0.14)
        for h in (1.76, 3.04, 3.67):
            if z + h < 41.17:
                m.bar(DARK, -12.1, 12.1, 1.515, 1.64, z + h, 0.081)
    for i in range(-2, 3):
        x = i * 6.06
        bottom = 13.25 if south and abs(i) < 2 else 0.54
        m.post(TRIM, x, 0.93, 0.46, 1.68, bottom, 42.94 if i % 2 else 42.82, "flrt")
        if i == 2:
            continue
        for k in range(1, 4):
            u = x + k * 1.515
            bottom = 13.23 if south and abs(u) < 10.26 else 0.54
            m.post(GRAY, u, 0.247, 1.105, 1.66, bottom, 40.68, "flr")
            m.post(TRIM, u, 0.132, 1.062, 1.12, bottom, 40.68, "flr")
    m.bar(LIME, -17.23, 17.23, 0.605, 3.43, 41.12, 1.32)
    m.bar(DARK, -17.23, 17.23, 0.667, 3.42, 40.67, 0.45)
    m.box(GLASS, -30.87, 30.87, 2.76, 3.56, 47.7, 49.83, "flrt")
    for x in np.linspace(-30.77, 30.77, 43):
        m.post(DARK, x, 0.074, 2.65, 2.77, 47.8, 49.77, "flr")
    if south:
        entrance(m)
    else:
        # No north orthophoto. Retain the axial structure, omit the inscribed portal.
        m.box(BASE, -12.58, 12.58, 0.295, 1.75, 0.54, 4.02, "flrt")
        m.box(LIME, -12.73, 12.73, 0.14, 1.77, 3.99, 4.29, "flrtu")


def flank(m, quarter):
    m.frame(quarter, 37.31)
    # Side colonnade, blue return bays and high-level paired slit windows.
    m.box(GLASS, -24.38, 24.38, 0.995, 6.65, 0.54, 43.05, "flrt")
    for side in (-1, 1):
        m.post(LIME, side * 24.38, 1.58, 0.035, 6.54, 0.54, 43.62)
        a, b = sorted((side * 25.12, side * 28.16))
        m.box(GLASS, a, b, 0.328, 6.57, 0.54, 46.32, "flrt")
        for j in range(11):
            z = 1 + j * 4.061
            m.bar(DARK, a, b, 0.217, 0.39, z, 0.63)
            for h in (1.6, 2.71, 3.76):
                m.bar(DARK, a, b, 0.091, 0.41, z + h, 0.112)
            for h in (0, 1.6, 2.71, 3.76):
                m.box(
                    DARK,
                    a if side < 0 else b - 0.07,
                    a + 0.07 if side < 0 else b,
                    0.092,
                    6.54,
                    z + h,
                    z + h + 0.116,
                    "flrtu",
                )
        m.post(DARK, (a + b) * 0.5, 0.073, 0.188, 0.4, 0.55, 45.69, "flr")
        for u in (1.96, 3.62, 5.24):
            c = a if side < 0 else b
            m.post(DARK, c, 0.096, u - 0.044, u + 0.044, 0.54, 45.73, "flrb")
        m.box(GRAY, a, b, 0.165, 6.53, 45.72, 46.42, "flrbt")
        m.post(GRAY, side * 24.68, 1.05, 0.125, 6.54, 43.57, 46.4, "flrbt")
    for j, x in enumerate(np.linspace(-23.7, 23.7, 11)):
        m.post(TRIM, x, 0.61, 0.09, 1.11, 0.54, 43.27)
        m.post(GRAY, x, 0.81, 0.025, 1.12, 0.55, 1.12)
        if j == 10:
            continue
        for u in (1.58, 3.16):
            m.post(DARK, x + u, 0.14, 0.732, 1.04, 1.21, 41.82, "flr")
            m.post(GRAY, x + u, 0.155, 0.625, 0.77, 7.84, 41.82, "flr")
    for j in range(10):
        z = 0.94 + 4.095 * j
        m.bar(DARK, -23.77, 23.77, 0.82, 1.04, z, 0.92)
        m.bar(BASE, -23.77, 23.77, 0.55, 1.07, z + 0.16, 0.3)
        if j in (2, 5, 8):
            m.bar(GRAY, -23.77, 23.77, 0.41, 1.1, z + 0.51, 0.28)
        for h in (1.91, 3.54):
            m.bar(DARK, -23.77, 23.77, 0.883, 1.07, z + h, 0.072)
    m.bar(LIME, -23.74, 23.74, 0.38, 3.01, 41.75, 1.21)
    # Deep stone sill and exposed short rail across the upper setback.
    m.box(ROOF, -24.67, 24.67, 0.49, 6.14, 42.96, 43.12, "flrbt")
    m.bar(TRIM, -24.67, 24.67, 0.375, 0.86, 43.11, 0.135)
    for x in np.linspace(-23.7, 23.7, 11):
        m.post(GRAY, x, 0.12, 0.51, 0.69, 43.23, 43.93, "flr")
    m.bar(DARK, -23.77, 23.77, 0.53, 0.66, 43.91, 0.101)
    m.box(LIME, -28.12, 28.12, 5.89, 6.65, 42.69, 47.73, "flrbt")
    for x in np.linspace(-26.3, 26.3, 14):
        for q in (-0.67, 0.67):
            m.post(GLASS, x + q, 0.74, 5.85, 5.91, 43.19, 46.35)
            m.post(GRAY, x + q, 1.05, 5.71, 5.91, 43.12, 43.24)
    m.box(GLASS, -32.48, 32.48, 6.24, 6.66, 47.68, 49.93, "flrt")
    for x in np.linspace(-32.28, 32.28, 41):
        m.post(DARK, x, 0.09, 6.106, 6.26, 47.76, 49.86, "flr")


def entrance(m):
    for s in (-1, 1):
        # Stone portal with three narrow charcoal reveals down each jamb.
        m.post(TRIM, 9.29 * s, 2.36, -2.21, 1.67, 4.11, 11.31, "flrb")
        for q in (8.48, 9.115, 9.75):
            m.post(DARK, q * s, 0.231, -2.248, -2.19, 4.12, 11.31, "flr")
        corners = [
            (8.11 * s, -2.21, 4.11),
            (5.52 * s, 1.2, 4.11),
            (5.52 * s, 1.2, 10.24),
            (8.11 * s, -2.21, 11.31),
        ]
        m.face(LIME, *(corners if s > 0 else corners[::-1]))
        a, b = sorted([5.48 * s, 9.26 * s])
        m.panel(LIME, a, b, 1.2, 4.1, 11.31)
        m.post(TRIM, 6.04 * s, 1.8, 1.13, 1.68, 10.24, 11.31, "flr")
    m.box(TRIM, -10.47, 10.47, -2.21, 1.77, 11.31, 13.47)
    m.face(GRAY, (-8.11, -2.21, 11.31), (-5.52, 1.2, 10.24), (5.52, 1.2, 10.24), (8.11, -2.21, 11.31))
    m.panel(INK, -6.09, 6.09, -2.233, 11.337, 13.448)
    m.box(GLASS, -5.52, 5.52, 1.192, 1.69, 4.1, 10.3, "flr")
    for x in np.linspace(-5.5, 5.5, 9):
        m.post(DARK, x, 0.075, 1.104, 1.22, 4.12, 10.29, "flr")
    for z in (5.38, 6.88, 8.74, 10.16):
        m.bar(DARK, -5.5, 5.5, 1.09, 1.25, z, 0.082)
    m.box(DARK, -2.69, 2.69, 0.95, 1.21, 4.12, 6.97)
    for x in (-1.842, -0.636, 0.636, 1.842):
        m.post(GLASS, x, 1.094, 0.895, 0.956, 4.17, 6.714)
        m.post(GRAY, x + math.copysign(0.446, -x), 0.044, 0.82, 0.91, 4.94, 5.76)
    m.box(GLASS, -4.07, 4.07, -1.41, 1.21, 8.29, 8.412)
    for x in np.linspace(-3.974, 3.974, 7):
        m.post(DARK, x, 0.108, -1.46, 1.22, 8.14, 8.301)
    for j in range(4):
        y = -1.51 + j * 0.69
        m.box(DARK, -4.1, 4.1, y, y + 0.092, 8.179, 8.431)
    # Broad ceremonial stair, intermediate rest and parallel stainless handrails.
    m.box(GRAY, -17.19, 17.19, -4.04, 1.62, 0.06, 4.14, "flrt")
    count = 24
    run = 0.411
    rise = 4.14 / count

    def edge(i):
        return -4.04 - run * i - (1.28 if i > 12 else 0)

    for i in range(1, count + 1):
        top = (count - i + 1) * rise
        m.box(GRAY, -16.42, 16.42, edge(i), edge(i - 1), -0.047, top, "flrt")
        m.bar(TRIM, -16.42, 16.42, edge(i) - 0.024, edge(i) + 0.046, top - 0.045, 0.039)
    for s in (-1, 1):
        for rail in (11.49, 16.66):
            x = rail * s
            for start, stop in [(0, 12), (12, 24)]:
                y0 = edge(start) - (1.28 if start else 0)
                y1 = edge(stop)
                z0, z1 = (count - start) * rise, (count - stop) * rise
                if start:
                    for h in (0.54, 1):
                        m.box(GRAY, x - 0.042, x + 0.042, y0, y0 + 1.28, z0 + h - 0.04, z0 + h + 0.04)
                if rail > 16:
                    m.beam(LIME, (x, y0, z0 + 0.125), (x, y1, z1 + 0.125), 0.64, 0.42)
                    for a in (x - 0.305, x + 0.305):
                        pts = [(a, y1, -0.047), (a, y0, -0.047), (a, y0, z0 + 0.11), (a, y1, z1 + 0.11)]
                        m.face(GRAY, *(pts if a > x else pts[::-1]))
                    if start:
                        m.post(LIME, x, 0.64, y0, y0 + 1.29, 0.02, z0 + 0.345)
                for h in (0.54, 1):
                    m.beam(GRAY, (x, y0, z0 + h), (x, y1, z1 + h), 0.084, 0.085)
                for j in range(0, 13, 3):
                    m.post(
                        GRAY,
                        x,
                        0.076,
                        y0 - run * j - 0.038,
                        y0 - run * j + 0.038,
                        z0 - rise * j - 0.03,
                        z0 - rise * j + 1,
                    )
        m.post(LIME, 16.69 * s, 0.69, -4.14, 0.43, 4.115, 4.48)
        m.post(GRAY, 16.68 * s, 0.093, -4.039, 0.43, 5.08, 5.169)
        for y in (-2.74, -1.41, 0.24):
            m.post(GRAY, 16.68 * s, 0.09, y - 0.044, y + 0.044, 4.48, 5.1)
        # Front guard continues round the corner of the top landing.
        for x in (12.11, 13.63, 15.17):
            m.post(GRAY, x * s, 0.061, -3.94, -3.861, 4.11, 5.14)
        for z in (4.66, 5.09):
            a, b = sorted((11.46 * s, 16.69 * s))
            m.box(GRAY, a, b, -3.96, -3.874, z, z + 0.07)


def eaves(m):
    # Section of the overhanging lantern, measured from the photograph.
    # Successive rings give the narrow reveal below and the detached knife edge.
    for side in range(4):
        m.frame(side, 0)

        def ring(mat, a, b, z, A, B, t, side=side):
            # On the long elevations the hip opens out past the return glazing.
            a += 0.46 * max(0, min(1, (z - 51.1) / 4.48))
            A += 0.46 * max(0, min(1, (t - 51.1) / 4.48))
            if side % 2:
                a, b, A, B = b, a, B, A
            m.face(mat, (-a, -b, z), (a, -b, z), (A, -B, t), (-A, -B, t))

        ring(GRAY, 30.77, 32.2, 49.29, 31.31, 34.54, 49.29)
        ring(BASE, 31.31, 34.54, 49.29, 31.31, 34.54, 49.66)
        ring(TRIM, 31.31, 34.54, 49.66, 31.73, 34.92, 51.07)
        ring(DARK, 31.73, 34.92, 51.07, 30.97, 34.16, 51.09)
        ring(DARK, 30.97, 34.16, 51.09, 34.31, 37.26, 54.92)
        # Individual horizontal slats on the inclined faces, including the corners.
        for j in range(9):
            f = j / 9
            a, b, z = 31.58 + 3.22 * f, 34.85 + 2.79 * f, 51.07 + 3.21 * f
            ring(DARK, a - 0.43, b - 0.43, z + 0.06, a, b, z + 0.152)
            ring(BASE, a, b, z + 0.152, a + 0.039, b + 0.039, z + 0.241)
            ring(DARK, a + 0.039, b + 0.039, z + 0.241, a - 0.32, b - 0.32, z + 0.313)
        ring(GRAY, 34.3, 37.25, 54.9, 35.31, 38.2, 54.39)
        ring(TRIM, 35.31, 38.2, 54.39, 35.77, 38.62, 55.55)
        ring(GRAY, 35.77, 38.62, 55.55, 36.67, 39.41, 55.55)
        ring(LIME, 36.67, 39.41, 55.55, 36.67, 39.41, 56.04)
        ring(BASE, 36.67, 39.41, 56.04, 36.42, 39.18, 56.1)
        ring(GRAY, 36.42, 39.18, 56.1, 36.43, 39.19, 56.87)
        ring(TRIM, 36.43, 39.19, 56.87, 37.01, 39.72, 56.87)
        ring(TRIM, 37.01, 39.72, 56.87, 37.01, 39.72, 57.51)
        ring(GRAY, 37.01, 39.72, 57.51, 36.51, 39.21, 57.51)
        ring(GRAY, 36.51, 39.21, 57.51, 36.51, 39.21, 56.972)
        # Diagonals exposed at the hip and nine tapered intermediate outriggers.
        a, b, A, B2 = (31.36, 34.75, 35.47, 38.38) if not side % 2 else (34.75, 31.36, 38.38, 35.47)
        if side % 2:
            B2 += 0.43
        else:
            A += 0.43
        m.beam(TRIM, (a, -b, 50.01), (A, -B2, 55.31), 0.91, 0.81)
        if not side % 2:
            for sign in (-1, 1):
                m.beam(TRIM, (sign * 31, -34.54, 50.11), (sign * 34.36, -38.24, 55.24), 0.481, 0.631)
        spacing = [0, 5.92, 11.76, 20.71, 28.69] if not side % 2 else [0, 6.38, 12.72, 19.06, 25.4, 31.27]
        for x in [-v for v in spacing[1:]] + spacing:
            m.beam(LIME, (x * 0.986, -b + 0.145, 50.17), (x * 1.03, -B2 + 0.19, 55.14), 0.747, 0.729)
        # Secondary support spanning the open edge of the soffit.
        m.beam(GRAY, (-A + 0.39, -B2 + 0.53, 53.91), (A - 0.39, -B2 + 0.53, 53.91), 0.784, 0.276)
    m.frame(0, 0)
    m.box(ROOF, -36.97, 36.97, -39.21, 39.21, 56.83, 56.972, "t")
    # Roof plan from library_aerial. Low central rooflight and two pairs of lift cores.
    m.box(GRAY, -13.91, 13.91, -14.89, 14.89, 56.963, 57.52, "flrbt")
    m.box(GLASS, -13.5, 13.5, -14.49, 14.49, 57.51, 57.71, "flrbt")
    for x in np.linspace(-13.44, 13.44, 19):
        m.post(GRAY, x, 0.101, -14.5, 14.5, 57.693, 57.835, "lrt")
    for y in np.linspace(-14.44, 14.44, 13):
        m.box(GRAY, -13.51, 13.51, y - 0.055, y + 0.055, 57.7, 57.894, "fbt")
    for s in (-1, 1):
        m.post(GRAY, s * 14.26, 0.32, -15.38, 15.38, 56.964, 57.21)
        m.box(GRAY, -14.43, 14.43, s * 15.25 - 0.16, s * 15.25 + 0.16, 56.964, 57.191)
        for q in (-1, 1):
            x, y = 17.66 * s, 24.61 * q
            m.post(LIME, x, 9.92, y - 4.41, y + 4.41, 56.964, 59.72, "flrbt")
            m.post(TRIM, x, 10.32, y - 4.59, y + 4.59, 59.69, B["height_m"] - 0.128, "flrbtu")
            for u in (-4.82, 4.82):
                m.post(GRAY, x + u, 0.21, y - 4.37, y + 4.37, 59.86, B["height_m"], "flrbt")
            for v in (-0.87, 0.87):
                m.post(DARK, x + v, 1.23, y - 4.464, y - 4.397, 57.65, 58.67)
                for j in range(4):
                    m.post(
                        BASE, x + v, 1.27, y - 4.54, y - 4.457, 57.77 + 0.219 * j, 57.838 + 0.219 * j, "ftu"
                    )
        for i in range(3):
            y = (i - 1) * 3.89
            m.post(GRAY, s * 26.88, 3.36, y - 1.62, y + 1.62, 56.955, 58.05)
            m.post(BASE, s * 26.88, 2.86, y - 1.38, y + 1.38, 58.045, 58.15)
            for j in range(6):
                m.post(GRAY, s * 26.88, 2.85, y - 1.33 + 0.5 * j, y - 1.24 + 0.5 * j, 58.12, 58.24, "fbt")


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    QA.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    devices = bpy.context.preferences.addons["cycles"].preferences
    devices.compute_device_type = "OPTIX"
    devices.refresh_devices()
    for dev in devices.devices:
        dev.use = dev.type == "OPTIX"
    gpu = [d.name for d in devices.devices if d.use]
    if not gpu:
        raise RuntimeError("No available OptiX device")
    scene.cycles.device = "GPU"
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.sample_clamp_indirect = 4
    print("CYCLES", gpu, scene.cycles.denoiser, flush=True)
    scene.world = bpy.data.worlds.new("Daylight")
    assert scene.world.node_tree
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    return scene


def build():
    mats = [surface(name, *params) for name, params in SWATCHES.items()]
    # Preserve the calligraphy exactly, cropping only the transparent margins.
    magick(SOURCE / "tex_refs/sign_library.png", "-crop", "840x200+180+0", "+repage", QA / "sign.png")
    mat = mats[INK]
    tex = image_node(mat, bpy.data.images.load(str(QA / "sign.png")), "UVMap")
    tree = mat.node_tree
    tree.links.new(tex.outputs["Alpha"], tree.nodes["Principled BSDF"].inputs["Alpha"])
    model = Library()
    foundation(model)
    main_elevation(model, True)
    main_elevation(model, False)
    for quarter in (1, 3):
        flank(model, quarter)
    eaves(model)
    return model, model.object(mats)


def render(scene, camera, filename, width, height, samples):
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.cycles.samples = samples
    scene.render.filepath = str(QA / filename)
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise RuntimeError("Render failed")


def camera():
    cam = bpy.data.objects.new("Lens", bpy.data.cameras.new("Lens"))
    bpy.context.collection.objects.link(cam)
    cam.data.clip_end = 900
    cam.data.sensor_fit = "HORIZONTAL"
    return cam


def sun(energy):
    key = bpy.data.lights.new("Key", "SUN")
    key.energy = energy
    key.angle = 0.103
    light = bpy.data.objects.new("Key", key)
    bpy.context.collection.objects.link(light)
    light.rotation_euler = Vector((-0.385, 0.548, -0.743)).to_track_quat("-Z", "Y").to_euler()
    return light


def local(p):
    return AZIMUTH @ Vector(p) + Vector((CX, CY, 0))


def match(scene, obj):
    cam = camera()
    cam.location = local((-3.13, -99.55, 1.883))
    pitch = math.atan(950 / 2200)
    cam.rotation_euler = (math.pi / 2 + pitch, 0, ANGLE - 0.006)
    cam.data.lens = 36 * 950 / 900
    cam.data.shift_x = 0.0376
    key = sun(3.4)
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.692, 0.692, 0.692, 1)
    original = list(obj.data.materials)
    for slot, lum in enumerate(["C5", "BB", "74", "D9", "81", "52", "AB", "36"]):
        clay = surface("Clay" + str(slot), lum * 3, 0.74, 0)
        if slot == INK:
            tex = image_node(clay, bpy.data.images["sign.png"], "UVMap")
            clay.node_tree.links.new(
                tex.outputs["Alpha"], clay.node_tree.nodes["Principled BSDF"].inputs["Alpha"]
            )
        obj.data.materials[slot] = clay
    render(scene, cam, "south_gray.png", 900, 822, 10)
    for i, mat in enumerate(original):
        obj.data.materials[i] = mat
    magick(
        SOURCE / "realphotos/lib_front2.jpg",
        "(",
        QA / "south_gray.png",
        "-channel",
        "Alpha",
        "-evaluate",
        "multiply",
        "0.5",
        "+channel",
        ")",
        "-compose",
        "over",
        "-composite",
        QA / "overlay_50pct.png",
    )
    for ob in [key, cam]:
        bpy.data.objects.remove(ob, do_unlink=True)


def atlas_uv(mesh, charts):
    # Orthogonal metric projection per face. Pack the bounding rectangles on
    # shelves, preserving three full texels of dilation on every island edge.
    pad = 3
    normalized, dimensions = [], []
    for points in charts:
        uv = np.array(points)
        size = np.ptp(uv, axis=0)
        if size[1] > size[0]:
            uv = np.column_stack((uv[:, 1], -uv[:, 0]))
            size = size[::-1]
        normalized.append((uv - uv.min(axis=0)) / size)
        dimensions.append(size)

    def pack(density):
        dims = np.maximum(3, np.ceil(np.array(dimensions) * density)).astype(int)
        positions = [None] * len(charts)
        order = np.lexsort((np.array([p.material_index for p in mesh.polygons]), -dims[:, 0], -dims[:, 1]))
        shelves = []
        top = 0
        for i in order:
            w, h = dims[i] + pad * 2
            shelf = next((s for s in reversed(shelves) if s[0] + w <= SIZE), None)
            if shelf is None:
                if top + h > SIZE or w > SIZE:
                    return None
                shelf = [0, top]
                shelves.append(shelf)
                top += h
            positions[i] = shelf[0] + pad, shelf[1] + pad
            shelf[0] += w
        return dims, positions

    for scale in np.arange(12, 1, -0.25):
        result = pack(scale)
        if result:
            break
    dims, positions = result
    check = np.zeros((SIZE, SIZE), dtype=bool)
    uv = []
    for shape, (w, h), (x, y) in zip(normalized, dims, positions):
        region = check[y - pad : y + h + pad, x - pad : x + w + pad]
        assert region.shape == (h + 2 * pad, w + 2 * pad) and not region.any()
        region[:] = True
        uv.append((shape * (w, h) + (x, y)) / SIZE)
    layer = mesh.uv_layers.new(name="AO_UV", do_init=False)
    layer.data.foreach_set("uv", np.concatenate(uv).astype(np.float32).ravel())
    mesh.uv_layers.active_index = 1
    layer.active_render = True
    print(
        "AO_UV",
        len(charts),
        "disjoint charts",
        scale,
        "texels/m",
        round(check.mean(), 3),
        "occupancy",
        flush=True,
    )
    return scale


def denoise_ao(pixels):
    # Bake denoising can be disabled by the active Cycles pass. Explicitly run
    # the bundled OIDN RT filter on linear data, before WebP encoding.
    import ctypes as ct

    oidn = ct.CDLL(str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so.2"))
    ptr, st, uint = ct.c_void_p, ct.c_char_p, ct.c_size_t

    def api(name, restype, *types):
        fn = getattr(oidn, "oidn" + name)
        fn.restype, fn.argtypes = restype, types
        return fn

    dev = api("NewDevice", ptr, ct.c_int)(1)  # CPU, keep VRAM available for Cycles
    api("CommitDevice", None, ptr)(dev)

    def check():
        msg = st()
        if api("GetDeviceError", ct.c_int, ptr, ct.POINTER(st))(dev, ct.byref(msg)):
            raise RuntimeError(msg.value)

    check()
    filt = api("NewFilter", ptr, ptr, st)(dev, b"RT")
    check()
    source = np.ascontiguousarray(pixels[:, :, :3], dtype=np.float32)
    dest = np.empty_like(source)
    bind = api("SetSharedFilterImage", None, ptr, st, ptr, ct.c_int, uint, uint, uint, uint, uint)
    for key, arr in [(b"color", source), (b"output", dest)]:
        bind(filt, key, arr.ctypes.data, 3, SIZE, SIZE, 0, 0, 0)  # OIDN_FORMAT_FLOAT3
    api("SetFilterBool", None, ptr, st, ct.c_bool)(filt, b"srgb", False)
    api("CommitFilter", None, ptr)(filt)
    check()
    api("ExecuteFilter", None, ptr)(filt)
    check()
    api("ReleaseFilter", None, ptr)(filt)
    api("ReleaseDevice", None, ptr)(dev)
    assert np.isfinite(dest).all() and np.ptp(dest) > 0.6
    print("OIDN RT", np.mean(np.abs(dest - source)), flush=True)
    return dest[:, :, 0].clip(0, 1)


def webp(path, rgb, quality):
    h, w, channels = rgb.shape
    assert channels == 3
    subprocess.run(
        ["magick", "-size", f"{w}x{h}", "-depth", "8", "rgb:-", "-quality", str(quality), str(path)],
        input=rgb.clip(0, 255).astype(np.uint8).tobytes(),
        check=True,
    )


def bake(scene, obj, model):
    mesh = obj.data
    density = atlas_uv(mesh, model.charts)
    target = bpy.data.images.new("Lightmap", SIZE, SIZE, alpha=False, float_buffer=True)
    target.colorspace_settings.name = "Non-Color"
    nodes = []
    for mat in mesh.materials:
        tex = image_node(mat, target, "AO_UV")
        mat.node_tree.nodes.active = tex
        tex.select = True
        nodes.append(tex)
    scene.world.light_settings.distance = 2.65
    scene.cycles.samples = 40
    scene.cycles.bake_type = "AO"
    scene.cycles.use_adaptive_sampling = False
    print("BAKE", scene.cycles.bake_type, scene.cycles.samples, "spp", flush=True)
    result = bpy.ops.object.bake(type="AO", uv_layer="AO_UV", margin=3, margin_type="EXTEND", use_clear=True)
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    pixels = np.empty((SIZE, SIZE, 4), np.float32)
    target.pixels.foreach_get(pixels.ravel())
    # Leave a little bounced fill in the deep recesses under the projecting deck.
    ao = 0.22 + 0.78 * denoise_ao(pixels)
    file = QA / "library_ao.webp"
    for quality in (72, 62, 52, 45, 38, 32, 26, 20):
        webp(file, np.repeat(ao[::-1, :, None] * 255, 3, axis=2), quality)
        if file.stat().st_size < 395000:
            break
    assert file.stat().st_size < 400000
    image = bpy.data.images.load(str(file))
    image.colorspace_settings.name = "Non-Color"
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    for mat, tex in zip(mesh.materials, nodes):
        tex.image = image
        output = mat.node_tree.nodes.new("ShaderNodeGroup")
        output.node_tree = group
        mat.node_tree.links.new(tex.outputs["Color"], output.inputs["Occlusion"])
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    scene.cycles.use_adaptive_sampling = True
    return density


def ashlar(obj):
    """One 4 m tile shared by the ashlar finishes. No directional shading.
    The global granite_relief and plaza_granite tiles are carved floral stone
    and mosaic paving. Clad the library in honed panels with matching joints.
    """
    rng = np.random.default_rng(574058103)
    v, u = np.indices((1024, 1024))
    du, dv = ((u + 0.5) % 256 - 128), ((v + 0.5) % 256 - 128)
    distance = np.minimum(128 - abs(du), 128 - abs(dv))
    joint = np.maximum(0, 1 - distance / 3.15)
    grain = rng.standard_normal((1024, 1024))
    cloud = sum((np.roll(grain, i, axis=0) + np.roll(grain, i, axis=1)) for i in (-2, -1, 1, 2))
    panels = rng.normal(0, 2.65, (4, 4))[v // 256, u // 256]
    tone = 204 + panels + grain * 6 + cloud * 1.8 - 94 * joint
    rgb = np.stack((tone + 1.6, tone, tone - 3.1), axis=-1)
    height = 0.071 * grain + 0.021 * cloud - 2.67 * joint
    normal = np.stack(
        [
            np.roll(height, 1, 1) - np.roll(height, -1, 1),
            np.roll(height, -1, 0) - np.roll(height, 1, 0),
            np.ones_like(tone) * 2,
        ],
        axis=-1,
    )
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    webp(QA / "ashlar.webp", rgb, 96)
    webp(QA / "ashlar_normal.webp", (normal + 1) * 127.5, 97)
    albedo = bpy.data.images.load(str(QA / "ashlar.webp"))
    relief = bpy.data.images.load(str(QA / "ashlar_normal.webp"))
    relief.colorspace_settings.name = "Non-Color"
    for i in (LIME, GRAY, TRIM, BASE, ROOF):
        mat = obj.data.materials[i]
        tree = mat.node_tree
        bsdf = tree.nodes["Principled BSDF"]
        # Keep the original silver and beige tints as glTF material factors.
        mult = tree.nodes.new("ShaderNodeMix")
        mult.data_type = "RGBA"
        mult.blend_type = "MULTIPLY"
        mult.inputs[0].default_value = 1
        mult.inputs[7].default_value = mat.diffuse_color
        tree.links.new(image_node(mat, albedo, "UVMap").outputs["Color"], mult.inputs[6])
        tree.links.new(mult.outputs[2], bsdf.inputs["Base Color"])
        normal_node = tree.nodes.new("ShaderNodeNormalMap")
        normal_node.uv_map = "UVMap"
        normal_node.inputs["Strength"].default_value = 0.42
        tree.links.new(image_node(mat, relief, "UVMap").outputs["Color"], normal_node.inputs["Color"])
        tree.links.new(normal_node.outputs[0], bsdf.inputs["Normal"])


def export(obj, density):
    OUT.parent.mkdir(exist_ok=True, parents=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(OUT),
        export_format="GLB",
        export_extras=True,
        export_yup=True,
        use_selection=True,
        export_image_format="WEBP",
        export_image_quality=90,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=20,
        export_draco_texcoord_quantization=20,
        export_draco_normal_quantization=13,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    buf = OUT.read_bytes()
    doc = json.loads(buf[20 : 20 + struct.unpack_from("<I", buf, 12)[0]])
    (QA / "gltf.json").write_text(json.dumps(doc, indent=2))
    (node,) = doc["nodes"]
    assert node["name"] == "BLDG__" + ID and node["extras"] == EXTRAS
    assert np.allclose(node["translation"], [CX, 0, -CY])
    prims = doc["meshes"][0]["primitives"]
    assert all("KHR_draco_mesh_compression" in p["extensions"] for p in prims)
    assert all({"TEXCOORD_0", "TEXCOORD_1"} <= p["attributes"].keys() for p in prims)
    tris = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in prims)
    assert 12000 <= tris <= 35000
    assert {mat["name"] for mat in doc["materials"]} == SWATCHES.keys()
    assert all(m["occlusionTexture"].get("texCoord") == 1 for m in doc["materials"])
    assert all("baseColorFactor" in m["pbrMetallicRoughness"] for m in doc["materials"])
    textures = {im["name"]: doc["bufferViews"][im["bufferView"]]["byteLength"] for im in doc["images"]}
    report = {
        "node": node,
        "bytes": len(buf),
        "triangles": tris,
        "materials": list(SWATCHES),
        "textures": textures,
        "ao": {
            "texCoord": 1,
            "resolution": SIZE,
            "texelsPerMeter": density,
            "samples": 40,
            "device": "OPTIX",
            "denoiser": "OIDN RT",
        },
    }
    print(json.dumps(report, indent=2), flush=True)
    (QA / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    assert len(buf) < 3500000 and textures["library_ao"] <= 400000


def preview(scene):
    bg = scene.world.node_tree.nodes["Background"]
    sky = scene.world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    sky.image = bpy.data.images.load(str(TEXTURES / "jiangnan_sky_day_2k.hdr"))
    scene.world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.85
    sun(3.7)
    scene.view_settings.exposure = 0.55
    bpy.ops.mesh.primitive_plane_add(size=1800, location=(0, 0, -0.001))
    floor = bpy.context.object
    floor.data.materials.append(surface("QA plaza", "CFD3D4", 0.88, 0))
    cam = camera()
    views = [
        ("south", (0, -171, 11), (0, 0, 27.7), 54),
        ("lake", (-117, -139, 60), (0, 0, 28), 52),
        ("roof", (111, 134, 139), (0, 0, 26), 49),
        ("portal", (12, -82, 6.5), (0, -34, 8.5), 35),
    ]
    width, height = 1080, 894
    for name, eye, look, lens in views:
        cam.location = local(eye)
        cam.rotation_euler = (local(look) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens
        render(scene, cam, name + ".png", width, height, 20)
        magick(
            "-size",
            f"{width}x{height}",
            "gradient:#91bfdf-#eff7fe",
            QA / (name + ".png"),
            "-compose",
            "over",
            "-composite",
            QA / (name + ".png"),
        )
    magick(
        "montage",
        *[QA / (v[0] + ".png") for v in views],
        "-tile",
        "2x2",
        "-background",
        "#f7fafb",
        "-geometry",
        "+4+4",
        QA / "preview_sheet.png",
    )


def main():
    scene = setup()
    model, obj = build()
    match(scene, obj)
    if "--match" not in sys.argv:
        if "--draft" not in sys.argv:
            density = bake(scene, obj, model)
            ashlar(obj)
            export(obj, density)
        else:
            ashlar(obj)
        preview(scene)


if __name__ == "__main__":
    main()

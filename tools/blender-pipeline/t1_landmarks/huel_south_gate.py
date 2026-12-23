"""HUEL Zhengdong south entrance. Run from the repository with

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/t1_landmarks/huel_south_gate.py

Append -- --proof to register the mesh against the Z18 crop and front photo
without exporting. The asset origin is the west building centroid. The towers,
wing tips and island are independent controls in the same campus ENU frame.
"""

import ctypes as ct
import itertools
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

PIPE = Path(__file__).resolve().parents[1]
ROOT = PIPE.parents[1]
QA = PIPE / ".qa/t1/huel_south_gate"
ASSETS = ROOT / "public/assets"
SOURCE = ROOT / "private/campus-sources/huel-zhengdong"
PHOTO = SOURCE / "realphotos/south_gate.jpg"
AUDIT = ROOT / "public/verification/pos_audit/huel_southgate_z18.png"
TILES = json.loads((ROOT / "private/georef-cache/esri_z18_huel.json").read_text())
ID = "huel-bldg-south-w"
DEST = ASSETS / f"models/landmarks/{ID}.glb"
SITE = json.loads((ROOT / "data/spatial/campuses/huel-zhengdong.json").read_text())
WEST = next(b for b in SITE["buildings"] if b["building_id"] == ID)
EAST = next(g for g in SITE["gates"] if g["name"] == "南门东侧")
CX, CY = WEST["centroid_enu"]
SHAFT = WEST["body_height_m"]


def z18_enu(u, v):
    """Native mosaic pixels -> inverse XYZ -> the Stage 0 WGS84 tangent plane."""
    n, tile = 2 ** TILES["zoom"], TILES["tile_size"]
    lon = (TILES["x_min"] + u / tile) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (TILES["y_min"] + v / tile) / n))))
    lon0, lat0 = SITE["wgs84_origin"]
    a, e2, phi = 6378137.0, 0.00669437999014, math.radians(lat0)
    w = 1 - e2 * math.sin(phi) ** 2
    return (
        math.radians(lon - lon0) * a * math.cos(phi) / math.sqrt(w),
        math.radians(lat - lat0) * a * (1 - e2) / w**1.5,
    )


def midpoint(p, q):
    return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)


# Audit is a 2x Lanczos enlargement of (1184,2963)-(1551,3178). Use the
# unobscured mosaic for the two roof centers, clear of the NW shadows.
W, E = WEST["footprint_enu"], EAST["footprint_enu"]
assert math.dist(z18_enu(1334, 3061), W[2]) < 0.001
assert math.dist(z18_enu(1425, 3061), E[1]) < 0.001
TOWERS = {-1: z18_enu(1340.5, 3069.5), 1: z18_enu(1418.5, 3069.5)}
AXIS, GATE_Y = midpoint(*TOWERS.values())
TIPS = {-1: midpoint(W[0], W[6]), 1: midpoint(E[3], E[4])}
STELE_Y = z18_enu(1379.5, 3135.5)[1]
ISLAND_Y = z18_enu(1379.5, 3137)[1]
LAWN_RX, LAWN_RY = 9.72, 3.92
SLAB_WIDTH, SLAB_DEPTH, SLAB_HEIGHT = 13.55, 1.72, 1.83
# The original 12 m template includes a further 2.76 m of crown. At the
# measured spacing the photo gives a 6.6 m roof and 11.7 m to the crown.
# Keep the X and Z scales equal so the crown bores remain circular.
TOWER_SCALE = (0.79, 1.0, 0.79)
MATERIALS = {
    "MAT_PLINTH_DARK": ("42494A", 0.84, 0),
    "MAT_WALL_GRAY_STONE": ("465050", 0.86, 0),
    "MAT_WALL_LIMESTONE": ("CFBFA6", 0.82, 0),
    "MAT_WALL_REDBRICK": ("A44B37", 0.83, 0),
    "MAT_GLASS_CURTAIN": ("385968", 0.12, 0.42),
    "MAT_METAL_DARK": ("354145", 0.36, 0.74),
    "MAT_TRIM_STONE": ("DFD6C1", 0.79, 0),
    "MAT_SIGN_GATE_S": ("CFBFA6", 0.84, 0),
}
PLINTH, ASHLAR, LIME, RED, GLASS, METAL, TRIM, SIGN = range(8)


def cycle_settings():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    devices = [d.name for d in prefs.devices if d.use]
    if not devices:
        raise RuntimeError("An OptiX device is required")
    sc.cycles.device = "GPU"
    sc.cycles.samples = 40
    sc.cycles.use_adaptive_sampling = False
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.denoising_use_gpu = False
    sc.cycles.max_bounces = 4
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    print("OptiX", devices, "denoiser", sc.cycles.denoiser, flush=True)
    return sc


def rgb(hexcode):
    return np.array(list(bytes.fromhex(hexcode)), dtype=np.float32) / 255


def linear(c):
    return np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)


def surface_image(name, pixels, data=False):
    height, width, _ = pixels.shape
    image = bpy.data.images.new(name, width, height, alpha=False)
    if data:
        image.colorspace_settings.name = "Non-Color"
    rgba = np.ones((height, width, 4), dtype=np.float32)
    rgba[:, :, :3] = pixels
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def load_pixels(path, width, height):
    src = bpy.data.images.load(str(path))
    src.scale(width, height)
    pixels = np.empty((height, width, 4), dtype=np.float32)
    src.pixels.foreach_get(pixels.ravel())
    bpy.data.images.remove(src)
    return pixels


def masonry():
    """Staggered 90 x 45 cm ashlar. Use periodic noise and a separate relief map."""
    n = 1024
    y, x = np.mgrid[:n, :n].astype(np.float32)
    rng = np.random.default_rng(1221)

    def noise(period):
        grid = rng.standard_normal((n // period, n // period), dtype=np.float32)
        i, j = (x / period).astype(int), (y / period).astype(int)
        u, v = x / period - i, y / period - j
        a = grid[j, i]
        b = grid[j, (i + 1) % len(grid)]
        c = grid[(j + 1) % len(grid), i]
        d = grid[(j + 1) % len(grid), (i + 1) % len(grid)]
        return ((1 - v) * ((1 - u) * a + u * b) + v * ((1 - u) * c + u * d)).astype(np.float32)

    grit, fleck, mottling, cloud = (noise(k) for k in (1, 4, 16, 64))
    row = (y // 64).astype(int)
    sx = (x + (row % 2) * 64) % n
    block = rng.uniform(-1, 1, (16, 8))[row, (sx // 128).astype(int)]
    dist = np.minimum(64 - abs(sx % 128 - 64), 32 - abs(y % 64 - 32))
    joint = np.clip((3.0 - dist + 0.42 * fleck) / 2.4, 0, 1)
    grain = 10 * grit + 9 * fleck + 7 * mottling + 4 * cloud
    # The generated byte images use encoded sRGB pixels. Only literal BSDF
    # socket values above require conversion to scene-linear RGB.
    gray = (0.73 * grain + 11 * block - joint * 21) / 255
    stone = surface_image("South_ashlar", np.clip(rgb("465050") + gray[..., None], 0.04, 0.8))
    relief = 0.042 * grit + 0.064 * fleck + 0.24 * mottling + 0.36 * block - 1.35 * joint
    normal = np.stack(
        [np.roll(relief, 1, axis=k) - np.roll(relief, -1, axis=k) for k in (1, 0)]
        + [np.full_like(x, 2.3)],
        axis=-1,
    )
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = surface_image("South_ashlar_normal", 0.5 + normal * 0.5, True)
    sediment = (grit * 5 + fleck * 2 + mottling * 1.8 + cloud * 3.4) / 255
    buff = np.clip(rgb("CFBFA6") + sediment[..., None], 0.08, 1)
    limestone = surface_image("South_limestone", buff)

    # Preserve the source brush strokes and bake their alpha over unlit limestone.
    ink = load_pixels(SOURCE / "tex_refs/sign_gate_s.png", n, 166)
    sign = buff[:166] * (1 - ink[..., 3:]) + ink[..., :3]
    lettering = surface_image("sign_gate_s", sign)
    # Trim and turf share an atlas. The narrow bottom strip is coping stone.
    lawn = load_pixels(ASSETS / "textures/jiangnan_lawn_albedo.webp", n, n)[..., :3]
    lawn *= 1 + 0.07 * grit[:, :, None] + 0.06 * fleck[:, :, None]
    lawn[:120] = buff[:120] * 1.08
    trim = surface_image("South_coping_and_turf", lawn)
    return {ASHLAR: stone, LIME: limestone, TRIM: trim, SIGN: lettering}, normal


def sample(tree, image, uv):
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    coord = tree.nodes.new("ShaderNodeUVMap")
    coord.uv_map = uv
    tree.links.new(coord.outputs["UV"], node.inputs["Vector"])
    return node


def materials():
    textures, normal = masonry()
    result = []
    for index, (name, (color, rough, metal)) in enumerate(MATERIALS.items()):
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*linear(rgb(color)), 1)
        mat.roughness, mat.metallic = rough, metal
        tree = mat.node_tree
        bsdf = tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if index in textures:
            base = sample(tree, textures[index], "UVMap")
            tree.links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
        if index == ASHLAR:
            bump = tree.nodes.new("ShaderNodeNormalMap")
            bump.uv_map = "UVMap"
            tree.links.new(sample(tree, normal, "UVMap").outputs["Color"], bump.inputs["Color"])
            tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        result.append(mat)
    return result


class Gate:
    """Place each template in ENU, then subtract the sole exported node origin."""

    def __init__(self):
        self.bm = bmesh.new()
        self.origin = (0, 0)
        self.angle = 0
        self.side = 1
        self.scale = (1, 1, 1)

    def vertex(self, x, y, z):
        a, b = self.origin
        x *= self.scale[0]
        y *= self.scale[1]
        if z > 0:
            z *= self.scale[2]
        c, s = math.cos(self.angle), math.sin(self.angle)
        return self.bm.verts.new((a - CX + self.side * (c * x - s * y), b - CY + s * x + c * y, z))

    def face(self, mat, verts):
        self.bm.faces.new(verts).material_index = mat

    def bridge(self, mat, lo, hi):
        for i in range(len(lo)):
            self.face(mat, (lo[i - 1], lo[i], hi[i], hi[i - 1]))

    def extrusion(self, mat, rings):
        sections = [[self.vertex(*p) for p in ring] for ring in rings]
        self.face(mat, sections[0][::-1])
        for lo, hi in itertools.pairwise(sections):
            self.bridge(mat, lo, hi)
        self.face(mat, sections[-1])

    def block(self, mat, x, y, z, width, depth, height, bevel=0, top=None):
        """Prism with optional offset/taper and small stone arrises."""
        low = x, y, width, depth
        high = top or low

        def ring(t, inset):
            a, b, w, d = (u * (1 - t) + v * t for u, v in zip(low, high))
            w, d = w / 2 - inset, d / 2 - inset
            k = bevel * (1 if inset else 1.55)
            path = [(-w, -d), (w, -d), (w, d), (-w, d)]
            if k:
                path = [
                    (-w + k, -d),
                    (w - k, -d),
                    (w, -d + k),
                    (w, d - k),
                    (w - k, d),
                    (-w + k, d),
                    (-w, d - k),
                    (-w, -d + k),
                ]
            return [(a + u, b + v, z + t * height) for u, v in path]

        steps = [ring(0, bevel)]
        if bevel:
            steps += [ring(bevel / height, 0), ring(1 - bevel / height, 0)]
        self.extrusion(mat, steps + [ring(1, bevel)])

    def pole(self, mat, x, y, profile, sides=12):
        angles = [i * math.tau / sides for i in range(sides)]
        self.extrusion(
            mat,
            [[(x + math.cos(a) * r, y + math.sin(a) * r, z) for a in angles] for z, r in profile],
        )

    def crown(self, y, upper, width, radius):
        """True circular aperture with a small splayed reveal on both faces."""
        z = SHAFT + 0.16 + radius
        rings = []
        for depth, inset in [(-0.31, 0.033), (-0.277, 0), (0.277, 0), (0.31, 0.033)]:
            outer, bore = [], []
            for i in range(64):
                a = math.tau * i / 64
                u, v = math.cos(a), math.sin(a)
                scale = (width / 2 - inset) / max(abs(u), abs(v))
                outer.append(self.vertex(u * scale, y + depth, upper - width / 2 + v * scale))
                bore.append(self.vertex((radius + inset) * u, y + depth, z + (radius + inset) * v))
            rings.append((outer, bore))
        for a, b in itertools.pairwise(rings):
            self.bridge(RED, a[0], b[0])
            self.bridge(RED, b[1], a[1])
        for outer, bore in (rings[0], rings[-1]):
            self.bridge(RED, outer, bore)

    def booth(self, x, y, w, d, h, bays):
        """Recess glass behind raised jambs, stepped sill, transoms and doors."""
        self.block(PLINTH, x, y, -0.30, w + 0.18, d + 0.18, 0.47, 0.025)
        self.block(GLASS, x, y, 0.17, w - 0.10, d - 0.10, h - 0.17)
        for hand in (-1, 1):
            front = y + hand * (d / 2 - 0.012)
            for i in range(bays + 1):
                self.block(METAL, x - w / 2 + i * w / bays, front, 0.15, 0.092, 0.13, h - 0.15)
            for i in range(1, 4):
                self.block(
                    METAL, x + hand * w / 2, y - d / 2 + i * d / 4, 0.15, 0.105, 0.083, h - 0.15
                )
            for z in (0.18, 1.55, 2.72, h - 0.14):
                self.block(METAL, x, front, z, w, 0.13, 0.106)
                self.block(METAL, x + hand * w / 2, y, z, 0.105, d, 0.106)
            for s in (-1, 1):
                a = x + s * (w / 2 - 0.12)
                self.block(LIME, a, front, 0.14, 0.24, 0.22, h - 0.14)
                if bays == 4:
                    self.block(METAL, x + s * 0.115, front + hand * 0.103, 0.93, 0.038, 0.055, 0.46)
                    for z in (0.96, 1.36):
                        self.block(
                            METAL, x + s * 0.115, front + hand * 0.026, z, 0.038, 0.164, 0.038
                        )
            if bays == 2:
                # Low stone parapets on the front and back leave side access.
                self.block(METAL, x + hand * (w / 2 + 0.09), y - 0.14, 0.93, 0.046, 0.041, 0.46)
                for z in (0.96, 1.36):
                    self.block(METAL, x + hand * (w / 2 + 0.014), y - 0.14, z, 0.17, 0.04, 0.038)
        self.block(METAL, x, y, h, w + 0.34, d + 0.34, 0.145, 0.018)
        self.block(TRIM, x, y, h + 0.145, w + 0.16, d + 0.16, 0.11)

    def tower(self):
        h = SHAFT
        # Four raked granite legs carry the head of the arch on both axes.
        for u in (-1, 1):
            for v in (-1, 1):
                foot = (3.405 * u, 2.535 * v, 3.67, 1.97)
                cap = (2.685 * u, 2.28 * v, 3.64, 1.77)
                self.block(ASHLAR, *foot[:2], 0.16, *foot[2:], 8.55 - 0.16, 0.035, cap)
                self.block(PLINTH, *foot[:2], -0.3, 3.83, 2.13, 0.56, 0.028)

            # End lintels follow the rake of the battered facade.
            self.block(
                ASHLAR,
                0,
                2.28 * u,
                8.55,
                9.01,
                1.77,
                h - 8.55,
                0.035,
                top=(0, 2.17 * u, 8.41, 1.68),
            )
            self.block(
                ASHLAR,
                3.57 * u,
                0,
                10.68,
                1.50,
                2.76,
                h - 10.68,
                0.022,
                top=(3.47 * u, 0, 1.47, 2.71),
            )
            for z, y in [(8.52, 3.17), (11.20, 3.05)]:
                self.block(PLINTH, 0, u * y, z, 0.78, 0.145, 0.80)
                self.block(RED, 0, u * (y + 0.055), z, 0.62, 0.16, 0.74, 0.025)
        self.block(PLINTH, 0, 0, 11.72, 6.34, 3.08, 0.20)
        self.block(ASHLAR, 0, 0, 11.88, 6.1, 2.93, 0.155, 0.028)
        for y in (-2.49, 2.14):
            self.block(RED, 0, y, 11.97, 4.02, 0.90, 0.135, 0.025)
        self.crown(-2.49, 14.76, 3.89, 0.94)
        self.crown(2.14, 14.44, 3.83, 0.82)
        for s in (-1, 1):
            self.block(RED, s * 1.55, -0.17, 11.98, 0.57, 4.25, 0.42, 0.034)
        self.pole(METAL, 0, -2.49, [(14.73, 0.045), (14.84, 0.035), (15.92, 0.013)])
        self.booth(0, 0, 3.16, 3.15, 4.05, 4)
        self.block(LIME, 0, 0, 4.305, 3.15, 3.56, 1.74, 0.028)
        self.block(METAL, 0, 0, 6.045, 3.28, 3.62, 0.09)

    def wings(self):
        # Inner cantilever with slanted soffit ends, return pier and dark coping.
        tx, ty = TOWERS[self.side]
        self.origin = (tx, ty - 0.92)
        self.scale = (TOWER_SCALE[0], 0.80, TOWER_SCALE[2])
        self.angle = math.radians(8)
        self.block(LIME, -8.51, 0, 4.25, 8.07, 3.95, 1.78, 0.041, (-8.71, 0, 8.47, 4.13))
        self.block(METAL, -8.63, 0, 6.03, 8.30, 3.96, 0.082)
        self.block(TRIM, -8.61, 0, 6.112, 8.25, 3.89, 0.069)
        self.block(LIME, -10.88, 0, -0.30, 1.63, 3.28, 4.55, 0.043)
        self.block(PLINTH, -10.88, 0, -0.30, 1.75, 3.4, 0.56, 0.023)
        self.booth(-6.13, 0, 1.93, 3.39, 3.995, 2)
        for side in (-1, 1):
            self.block(LIME, -6.13, side * 1.72, 0.16, 2.03, 0.18, 1.32, 0.022)
            self.block(TRIM, -6.13, side * 1.72, 1.48, 2.08, 0.24, 0.096)
        # Follow each traced wall between its two edge midpoints. The two
        # wings have different lengths and do not mirror about ENU x=0.
        self.origin = midpoint(W[1], W[5]) if self.side < 0 else midpoint(E[2], E[5])
        tip = TIPS[self.side]
        length = math.dist(self.origin, tip)
        self.angle = math.atan2(tip[1] - self.origin[1], abs(tip[0] - self.origin[0]))
        self.scale = (1, 1, 1)
        self.block(LIME, 2.02, 0.37, -0.30, 3.00, 3.82, 5.30, 0.03)
        bay = (length - 3.5) / 6
        for i in range(6):
            x = 3.5 + bay * (i + 0.5)
            self.block(ASHLAR, x, 0, -0.30, bay - 0.01, 5.15, 6.86, 0.04)
            self.block(PLINTH, x, 0, -0.30, bay, 5.25, 0.57, 0.02)
            self.block(PLINTH, x, 0, 6.56, bay - 0.01, 5.17, 0.14)
        self.angle = 0
        self.origin = (tx, ty)
        self.scale = TOWER_SCALE
        # Narrow protection posts from the foreground of the reference.
        for x in (-5.5, -3.75, 3.75, 5.5):
            self.pole(
                METAL,
                x,
                -4.52,
                [
                    (-0.30, 0.142),
                    (0.09, 0.142),
                    (0.14, 0.104),
                    (0.56, 0.091),
                    (0.58, 0.115),
                    (0.66, 0.115),
                    (0.70, 0.07),
                ],
            )

    def island(self):
        self.side = 1
        self.origin = (AXIS, ISLAND_Y)
        self.scale = (1, 1, 1)

        # Gently domed lawn within a segmented ellipse of dressed granite curb.
        def arc(a, r, z):
            return (LAWN_RX * r * math.cos(a), LAWN_RY * r * math.sin(a), z)

        self.extrusion(
            TRIM,
            [
                [arc(math.tau * i / 96, r, z) for i in range(96)]
                for r, z in [
                    (0.995, -0.3),
                    (0.995, 0.14),
                    (0.92, 0.20),
                    (0.76, 0.245),
                    (0.42, 0.30),
                ]
            ],
        )
        for i in range(72):
            a, b = i * math.tau / 72 + 0.00045, (i + 1) * math.tau / 72 - 0.00045
            self.extrusion(
                PLINTH,
                [
                    [arc(a, inner, z), arc(a, outer, z), arc(b, outer, z), arc(b, inner, z)]
                    for inner, outer, z in [
                        (0.983, 1.015, -0.3),
                        (0.983, 1.015, 0.19),
                        (0.986, 1.012, 0.216),
                    ]
                ],
            )
        # The slab sits slightly north of the oval's center, leaving lawn
        # and room for the row of lights in front of the lettering.
        self.origin = (AXIS, STELE_Y)
        self.block(PLINTH, 0, 0, -0.30, SLAB_WIDTH + 0.18, SLAB_DEPTH + 0.14, 0.59, 0.023)
        self.block(LIME, 0, 0, 0.28, SLAB_WIDTH, SLAB_DEPTH, SLAB_HEIGHT, 0.045)
        # This large beveled slab face alone carries the writing, with no decal.
        for f in self.bm.faces:
            if f.material_index == LIME and all(
                abs(v.co.y + CY - STELE_Y + SLAB_DEPTH / 2) < 0.001 for v in f.verts
            ):
                f.material_index = SIGN
        for i in range(10):
            a = (i - 4.5) * SLAB_WIDTH / 10
            self.block(METAL, a, -1.27, 0.20, 0.25, 0.22, 0.15, 0.016)
            self.block(TRIM, a, -1.24, 0.35, 0.19, 0.13, 0.019)

    def finish(self, mats):
        for self.side in (-1, 1):
            self.origin = TOWERS[self.side]
            self.scale = TOWER_SCALE
            self.tower()
            self.wings()
        self.island()
        bmesh.ops.recalc_face_normals(self.bm, faces=list(self.bm.faces))
        mesh = bpy.data.meshes.new("GEO__" + ID)
        for mat in mats:
            mesh.materials.append(mat)
        assert all(e.is_manifold for e in self.bm.edges)
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.update()
        obj = bpy.data.objects.new("BLDG__" + ID, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = (CX, CY, 0)
        obj["buildingId"] = ID
        obj["siteId"] = "site-" + SITE["site_id"]
        obj["category"] = WEST["category"]
        obj["isHeroLandmark"] = True
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        self.uv0(mesh)
        print("Geometry", len(mesh.loop_triangles), "triangles", flush=True)
        return obj

    @staticmethod
    def uv0(mesh):
        uv = mesh.uv_layers.new(name="UVMap", do_init=False)
        for f in mesh.polygons:
            axis = max(range(3), key=lambda i: abs(f.normal[i]))
            lawn = f.material_index == TRIM and f.center.y + CY < ISLAND_Y + 5 and f.center.z < 0.32
            for i in f.loop_indices:
                x, y, z = mesh.vertices[mesh.loops[i].vertex_index].co
                x += CX - AXIS
                y += CY
                u, v = (y if axis == 0 else x), (y if axis == 2 else z)
                if f.material_index == SIGN:
                    st = (
                        0.5 + x / (SLAB_WIDTH * 1.015),
                        0.50 + (z - 0.28 - SLAB_HEIGHT / 2) / (SLAB_HEIGHT * 1.06),
                    )
                elif lawn:
                    st = (0.5 + x / (2.05 * LAWN_RX), 0.56 + (y - ISLAND_Y) / (2.4 * LAWN_RY))
                elif f.material_index == TRIM:
                    if axis == 2:
                        v = y - (STELE_Y if y < ISLAND_Y + 5 else GATE_Y)
                    st = (u * 0.2, 0.057 + v * 0.006)
                else:
                    size = 7.2 if f.material_index == ASHLAR else 6
                    st = (u / size, v / size)
                uv.data[i].uv = st


def denoise_occlusion(rgba):
    """Cycles can skip denoising non-beauty passes. Filter the actual UV bake
    explicitly with the OpenImageDenoise library bundled with Blender 5.3.
    """
    oidn = ct.CDLL(str(Path(bpy.app.binary_path).parent / "lib/libOpenImageDenoise.so"))
    ptr, size = ct.c_void_p, ct.c_size_t
    oidn.oidnNewDevice.restype = ptr
    oidn.oidnNewFilter.restype = ptr
    oidn.oidnSetSharedFilterImage.argtypes = [ptr, ct.c_char_p, ptr, ct.c_int, *([size] * 5)]
    device = ptr(oidn.oidnNewDevice(1))  # OIDN_DEVICE_TYPE_CPU
    oidn.oidnCommitDevice(device)
    filt = ptr(oidn.oidnNewFilter(device, b"RT"))
    try:
        source = np.ascontiguousarray(rgba[:, :, :3])
        result = np.empty_like(source)
        for name, pixels in ((b"color", source), (b"output", result)):
            # OIDN_FORMAT_FLOAT3 with tightly packed rows.
            oidn.oidnSetSharedFilterImage(
                filt, name, pixels.ctypes.data, 3, pixels.shape[1], pixels.shape[0], 0, 0, 0
            )
        oidn.oidnCommitFilter(filt)
        oidn.oidnExecuteFilter(filt)
        error = ct.c_char_p()
        if oidn.oidnGetDeviceError(device, ct.byref(error)):
            raise RuntimeError(error.value)
        assert np.isfinite(result).all()
        print("OIDN filtered AO, RMS change", np.sqrt(np.mean((source - result) ** 2)), flush=True)
        rgba[..., :3] = np.clip(result[..., :1], 0, 1)
    finally:
        oidn.oidnReleaseFilter(filt)
        oidn.oidnReleaseDevice(device)


def bake(sc, gate, mats):
    mesh = gate.data
    ao_uv = mesh.uv_layers.new(name="AO_UV")
    mesh.uv_layers.active_index = 1
    print("Unwrapping", ao_uv.name, flush=True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(58),
        island_margin=0.00165,
        margin_method="FRACTION",
        correct_aspect=False,
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.uv_layers[1].active_render = True
    coords = np.empty(len(mesh.loops) * 2, dtype=np.float32)
    mesh.uv_layers[1].data.foreach_get("uv", coords)
    assert coords.min() >= -1e-5 and coords.max() <= 1.00001

    atlas = bpy.data.images.new("South_gate_AO", 1024, 1024, alpha=False, float_buffer=True)
    atlas.colorspace_settings.name = "Non-Color"
    atlas.generated_color = (1, 1, 1, 1)
    targets = []
    for mat in mats:
        tree = mat.node_tree
        target = sample(tree, atlas, "AO_UV")
        tree.nodes.active = target
        target.select = True
        targets.append(target)
    sc.world = bpy.data.worlds.new("Occlusion")
    sc.world.light_settings.distance = 2.8
    print("Baking 1024 AO, samples", sc.cycles.samples, flush=True)
    result = bpy.ops.object.bake(
        type="AO", uv_layer="AO_UV", use_clear=False, margin=3, margin_type="EXTEND"
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    rgba = np.empty((1024, 1024, 4), dtype=np.float32)
    atlas.pixels.foreach_get(rgba.ravel())
    print("AO range", rgba[..., 0].min(), rgba[..., 0].max(), flush=True)
    assert np.isfinite(rgba).all() and np.ptp(rgba[..., 0]) > 0.6
    denoise_occlusion(rgba)
    atlas.pixels.foreach_set(rgba.ravel())
    atlas.update()
    atlas.filepath_raw = str(QA / "ao.png")
    atlas.file_format = "PNG"
    atlas.save()
    atlas.pack()
    group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    group.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    for mat, target in zip(mats, targets):
        tree = mat.node_tree
        settings = tree.nodes.new("ShaderNodeGroup")
        settings.node_tree = group
        tree.links.new(target.outputs["Color"], settings.inputs["Occlusion"])
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True


def export(gate):
    DEST.parent.mkdir(exist_ok=True, parents=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(DEST),
        export_format="GLB",
        export_image_format="WEBP",
        export_image_quality=91,
        export_yup=True,
        export_extras=True,
        export_animations=False,
        export_lights=False,
        export_cameras=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=6,
        export_draco_position_quantization=20,
        export_draco_texcoord_quantization=18,
        export_draco_normal_quantization=12,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    data = DEST.read_bytes()
    doc = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
    (node,) = doc["nodes"]
    assert node["name"] == gate.name and node["extras"] == dict(gate.items())
    assert np.allclose(node["translation"], [CX, 0, -CY])
    assert {mat["name"] for mat in doc["materials"]} == MATERIALS.keys()
    assert all(mat["occlusionTexture"]["texCoord"] == 1 for mat in doc["materials"])
    primitives = doc["meshes"][0]["primitives"]
    assert all("KHR_draco_mesh_compression" in p["extensions"] for p in primitives)
    assert all({"TEXCOORD_0", "TEXCOORD_1"} <= p["attributes"].keys() for p in primitives)
    tris = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives)
    report = {
        "node": node,
        "controls_enu_m": {
            "west_tower": TOWERS[-1],
            "east_tower": TOWERS[1],
            "west_wing_tip": TIPS[-1],
            "east_wing_tip": TIPS[1],
            "stele": [AXIS, STELE_Y],
            "island": [AXIS, ISLAND_Y],
        },
        "triangles": tris,
        "bytes": len(data),
        "materials": list(MATERIALS),
        "textures": {
            im["name"]: doc["bufferViews"][im["bufferView"]]["byteLength"] for im in doc["images"]
        },
    }
    print(json.dumps(report, indent=2), flush=True)
    (QA / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    assert tris == len(gate.data.loop_triangles) and 8000 <= tris <= 25000
    assert 800000 <= len(data) <= 1800000
    assert all(im["mimeType"] == "image/webp" for im in doc["images"])


def illuminate(sc):
    sc.view_settings.exposure = 0.45
    sc.world = bpy.data.worlds.new("Daylight")
    tree = sc.world.node_tree
    bg = tree.nodes.get("Background")
    environment = tree.nodes.new("ShaderNodeTexEnvironment")
    environment.image = bpy.data.images.load(str(ASSETS / "textures/jiangnan_sky_day_2k.hdr"))
    tree.links.new(environment.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.69
    sun = bpy.data.lights.new("Morning", type="SUN")
    sun.energy = 2.4
    sun.color = (1, 0.954, 0.88)
    sun.angle = math.radians(6)
    source = bpy.data.objects.new("Morning", sun)
    sc.collection.objects.link(source)
    source.rotation_euler = Vector((-0.384, 0.548, -0.743)).to_track_quat("-Z", "Y").to_euler()
    cam = bpy.data.cameras.new("View")
    sc.camera = bpy.data.objects.new("View", cam)
    sc.collection.objects.link(sc.camera)
    cam.sensor_fit = "HORIZONTAL"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.film_transparent = True
    sc.render.resolution_percentage = 100
    sc.render.use_persistent_data = True


def render(sc, name, size, eye, aim, focal, shift=(0, 0)):
    cam = sc.camera
    cam.location = Vector(eye) + Vector((AXIS, GATE_Y, 0))
    cam.rotation_euler = (Vector(aim) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = focal
    cam.data.shift_x, cam.data.shift_y = shift
    sc.render.resolution_x, sc.render.resolution_y = size
    path = QA / (name + ".png")
    sc.render.filepath = str(path)
    if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
        raise RuntimeError(name)
    return str(path)


def overlay(reference, layer, output):
    subprocess.run(
        [
            "magick",
            str(reference),
            "(",
            layer,
            "-channel",
            "A",
            "-evaluate",
            "multiply",
            "0.50",
            "+channel",
            ")",
            "-compose",
            "over",
            "-composite",
            str(QA / output),
        ],
        check=True,
    )


def registration(sc):
    sc.cycles.samples = 16
    # Mask the buried footing in the same way the campus terrain would.
    bpy.ops.mesh.primitive_plane_add(size=350, location=(AXIS, GATE_Y, -0.006))
    plane = bpy.context.object
    plane.is_holdout = True
    plane.visible_glossy = False

    # Match the actual crop bounds, including the small difference in metres
    # per pixel between east and north under the campus ENU projection.
    west, north = z18_enu(1184, 2963)
    east, south = z18_enu(1551, 3178)
    size = (734, 430)
    x, y = (west + east) / 2 - AXIS, (north + south) / 2 - GATE_Y
    cam = sc.camera.data
    cam.type = "ORTHO"
    cam.ortho_scale = east - west
    sc.render.pixel_aspect_x = (east - west) * size[1] / ((north - south) * size[0])
    top = render(sc, "z18_top", size, (x, y, 100), (x, y, 0), 50)
    overlay(AUDIT, top, "z18_aligned_top.png")
    sc.render.pixel_aspect_x = 1
    cam.type = "PERSP"

    # Fit one perspective to the 696 px tower span and the nearer 381 px
    # slab. Both are rendered in the same shot with no image-space warping.
    front = render(
        sc,
        "front",
        (900, 599),
        (-0.58, -88.45, 2.65),
        (-0.58, 0, 2.65),
        62.1,
        (7.1 / 900, 86.8 / 900),
    )
    overlay(PHOTO, front, "overlay_50pct.png")
    bpy.data.objects.remove(plane, do_unlink=True)


def preview(sc):
    # The neutral paving, lighting and cameras are created after export.
    bpy.ops.mesh.primitive_plane_add(size=1800, location=(0, CY, -0.006))
    ground = bpy.context.object
    mat = bpy.data.materials.new("QA paving")
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        0.51,
        0.50,
        0.465,
        1,
    )
    ground.data.materials.append(mat)
    sc.cycles.samples = 16
    sc.render.film_transparent = False
    views = [
        ("south", (0, -94, 6.7), (0, 0, 4.1), 31.6),
        ("southwest", (-49, -86, 51), (-4, -10, 4.7), 31),
        ("east_tower", (7, -29, 10), (18, 0, 5.7), 30),
        ("north", (35, 75, 28), (5, -1, 3.5), 34),
    ]
    paths = [render(sc, name, (1280, 640), eye, aim, focal) for name, eye, aim, focal in views]
    subprocess.run(
        [
            "magick",
            "montage",
            *paths,
            "-tile",
            "2x2",
            "-geometry",
            "+3+3",
            "-background",
            "#f6f6f3",
            str(QA / "preview_sheet.png"),
        ],
        check=True,
    )


def main():
    QA.mkdir(parents=True, exist_ok=True)
    sc = cycle_settings()
    mats = materials()
    gate = Gate().finish(mats)
    proof = "--proof" in sys.argv
    if not proof:
        bake(sc, gate, mats)
        export(gate)
    illuminate(sc)
    registration(sc)
    if not proof:
        preview(sc)
    print("SOUTH_GATE_OK", flush=True)


if __name__ == "__main__":
    main()

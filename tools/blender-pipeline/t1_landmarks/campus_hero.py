"""Shared ENU and Cycles pipeline for the six photograph-indexed HUEL facades.

Run each entry in a fresh Blender process. Reuse Zhixing's geometry, chart
packing, OptiX, OIDN and render functions without modifying the reference.
"""

import json
import struct
import subprocess
import sys
from pathlib import Path

import bpy
import huel_zhixing as zx
import numpy as np
from mathutils import Vector
from photo_audit import QA, SRC, audit
from shapely import Polygon, maximum_inscribed_circle, orient_polygons

from common import ROOT, node

PALETTE = {
    "MAT_WALL_GRAY_STONE": ("929191", 0.84, 0),
    "MAT_WALL_LIMESTONE": ("C2BFB7", 0.82, 0),
    "MAT_TRIM_STONE": ("F3F0E6", 0.73, 0),
    "MAT_WALL_REDBRICK": ("A96249", 0.83, 0),
    "MAT_PLINTH_DARK": ("555455", 0.8, 0),
    "MAT_METAL_DARK": ("373D41", 0.34, 0.72),
    "MAT_ROOF_EQUIP": ("DAD9D5", 0.43, 0.28),
    "MAT_ROOF_CONCRETE": ("B7B7B2", 0.9, 0),
    "MAT_GLASS_WINDOW": ("466478", 0.10, 0.36),
    "MAT_GLASS_CURTAIN": ("223C50", 0.07, 0.48),
    "MAT_INTERIOR_DARK": ("20252B", 0.91, 0),
    "MAT_INTERIOR_WALL": ("E4CA91", 0.45, 0.36),
}
GRAY, LIME, TRIM, BRICK, PLINTH, STEEL, EQUIP, ROOF, GLASS, CURTAIN, DARK, GOLD = range(
    len(PALETTE)
)


class Hero(zx.Shell):
    def __init__(self, row, photo, qa):
        super().__init__()
        self.row, self.photo, self.qa = row, photo, qa
        self.id = row["building_id"]
        self.center = np.array(row["centroid_enu"])
        self.p = np.array(row["footprint_enu"][:-1]) - self.center
        holes = [np.array(r) - self.center for r in row.get("holes_enu", ())]
        self.plan = Polygon(self.p, holes)
        assert self.plan.is_valid and abs(self.plan.area - row["area_m2"]) < 0.01
        self.h, self.n = row["height_m"], int(row["levels"])
        self.signs = {}
        self.cam = None
        self.surface(PLINTH, self.plan, 0, down=True)

    def edge(self, i):
        a, b = self.p[i], self.p[(i + 1) % len(self.p)]
        return self.along(a, b) if self.plan.exterior.is_ccw else self.along(b, a)

    def camera(self, eye, aim, lens, shift_x=0, shift_y=0):
        a, b, c, s, h = self.basis

        def world(x, y, z):
            return Vector(
                (
                    self.center[0] + a + c * x - s * y,
                    self.center[1] + b + s * x + c * y,
                    h + z,
                )
            )

        self.cam = (world(*eye), world(*aim), lens, shift_x, shift_y)
        self.facing = Vector((s, -c, 0))

    def windows(self, a, b, z, Z, cols, rows, wall=GRAY, rich=False):
        """Build structural jambs, sills, lintels and recessed glazing."""
        dx, dz = (b - a) / cols, (Z - z) / rows
        prev = a
        for j in range(cols):
            u = a + (j + 0.5) * dx
            w = min(dx * (0.76 if rich else 0.68), dx - 0.48)
            l, r = u - w / 2, u + w / 2
            self.strip(wall, prev, l, 0, z, Z)
            bottom = z
            for i in range(rows):
                lo, hi = z + (i + 0.24) * dz, z + (i + 0.83) * dz
                self.strip(wall, l, r, 0, bottom, lo)
                self.side(wall, l, 0, 0.21, lo, hi)
                self.side(wall, r, 0.21, 0, lo, hi)
                self.deck(LIME, l, r, 0, 0.21, lo)
                self.deck(wall, r, l, 0, 0.21, hi)
                self.plane(GLASS, l, r, 0.21, lo, hi)
                self.box(STEEL, u, 0.175, lo, 0.073, 0.07, hi - lo, "flr")
                self.plane(STEEL, l, r, 0.131, hi - 0.61, hi - 0.54)
                if rich:
                    for x in (l + 0.048, r - 0.048):
                        self.box(EQUIP, x, 0.172, lo, 0.095, 0.076, hi - lo, "flr")
                    self.box(LIME, u, -0.055, lo - 0.11, w + 0.14, 0.14, 0.11, "ftu")
                bottom = hi
            self.strip(wall, l, r, 0, bottom, Z)
            prev = r
        self.strip(wall, prev, b, 0, z, Z)

    def text(self, label, x, y, z, width, height, vertical=True, mat=TRIM):
        """Extrude Kai outlines with their backs flush against the wall."""
        font = bpy.data.fonts.load(
            str(Path.home() / ".local/share/fonts/fandol/FandolKai-Regular.otf"),
            check_existing=True,
        )
        step = (height if vertical else width) / len(label)
        for j, letter in enumerate(label):
            curve = bpy.data.curves.new("Kai", "FONT")
            curve.font, curve.body, curve.resolution_u, curve.extrude = (
                font,
                letter,
                1,
                0.023,
            )
            obj = node("Kai", (0, 0, 0), {}, curve)
            bpy.context.view_layer.update()
            mesh = obj.to_mesh()
            pts = np.array([v.co[:] for v in mesh.vertices])
            pts -= (pts.max(0) + pts.min(0)) / 2
            pts[:, :2] *= min(
                (width if vertical else 0.87 * step) / np.ptp(pts[:, 0]),
                (0.87 * step if vertical else height) / np.ptp(pts[:, 1]),
            )
            pts[:, 2] -= pts[:, 2].min()
            offset = step * (j - (len(label) - 1) * 0.5)
            for poly in mesh.polygons:
                if poly.normal.z < -0.99 or poly.area < 1e-10:
                    continue
                self.face(
                    mat,
                    *[
                        (
                            x + u + (0 if vertical else offset),
                            y - w,
                            z + v - (offset if vertical else 0),
                        )
                        for u, v, w in pts[list(poly.vertices)]
                    ],
                )
            obj.to_mesh_clear()
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.curves.remove(curve)

    def sign(self, file, x, y, z, width, height):
        slot = self.signs.setdefault(file, len(PALETTE) + len(self.signs))
        self.plane(
            slot, x - width / 2, x + width / 2, y, z - height / 2, z + height / 2
        )

    def roof(self):
        self.frame()
        shape = orient_polygons(getattr(self, "roof_shape", self.plan))
        z = self.h
        self.surface(ROOF, shape, z + 0.18)
        self.risers(PLINTH, shape, z, z + 0.18)
        # Offset the whole polygon, preserving atria and bevels at sharp turns.
        for mat, a, b, lo, hi in [
            (GRAY, 0, 0.29, 0.18, 0.98),
            (TRIM, -0.16, 0.36, 0.98, 1.12),
        ]:
            band = shape.buffer(-a, join_style="mitre").difference(
                shape.buffer(-b, join_style="mitre")
            )
            self.risers(mat, band, z + lo, z + hi)
            self.surface(mat, band, z + hi)
            if a < 0:
                self.surface(mat, band, z + lo, True)
        # Keep plant on the actual usable roof, including the courtyard case.
        point = maximum_inscribed_circle(shape, tolerance=0.10).coords[0]
        self.frame(*point, z=z + 0.18)
        self.box(LIME, 0, 0, 0, 5.8, 3.7, 2.52, "flrbt")
        self.box(TRIM, 0, 0, 2.52, 6.16, 4.08, 0.18)
        self.box(PLINTH, 0, -1.89, 0, 1.8, 0.12, 2.18, "flrt")
        for k in range(9):
            self.box(EQUIP, 0, -1.98, 1.0 + 0.11 * k, 1.56, 0.11, 0.055, "ft")
        for j in (-1, 1):
            for i in (-1, 1):
                x, y = i * 4.35, j * 1.1
                self.box(PLINTH, x, y, 0, 1.74, 1.74, 0.19, "flrbt")
                self.box(EQUIP, x, y, 0.19, 1.6, 1.6, 0.98, "flrbt")
                self.ring(STEEL, x, y, 1.17, 0.65, 0.65, 0.10, 12)
                self.ring(DARK, x, y, 1.27, 0.65, 0, 0, 12)
                for k in range(-2, 3):
                    self.box(
                        EQUIP,
                        x + 0.19 * k,
                        y,
                        1.27,
                        0.04,
                        1 - 0.057 * k * k,
                        0.05,
                        "flt",
                    )
        self.frame()

    def object(self):
        mesh = bpy.data.meshes.new("GEO__" + self.id)
        mesh.from_pydata(self.points, [], self.faces)
        mats = zx.materials()
        for file in self.signs:
            mat = bpy.data.materials.new("MAT_" + Path(file).stem.upper())
            mats.append(mat)
        for mat in mats:
            mesh.materials.append(mat)
        mesh.polygons.foreach_set("material_index", np.array(self.slots, np.int32))
        mesh.update()
        obj = node(
            "BLDG__" + self.id,
            (*self.center, 0),
            {
                "buildingId": self.id,
                "siteId": zx.SITE,
                "isHeroLandmark": True,
                "category": self.row["category"],
                "campusAO": True,
            },
            mesh,
        )
        if hasattr(self, "entrance"):
            obj["entranceENU"] = self.entrance
        print(self.id, len(mesh.loop_triangles), "triangles", flush=True)
        zx.uv_maps(mesh)
        for file, index in self.signs.items():
            for poly in mesh.polygons:
                if poly.material_index == index:
                    for k, uv in zip(
                        poly.loop_indices, [(0, 0), (1, 0), (1, 1), (0, 1)]
                    ):
                        mesh.uv_layers[0].data[k].uv = uv
            nt = mats[index].node_tree
            tex = zx.texture(
                nt, bpy.data.images.load(str(SRC / "tex_refs" / file)), "UVMap"
            )
            shader = nt.nodes["Principled BSDF"]
            nt.links.new(tex.outputs["Alpha"], shader.inputs["Alpha"])
            nt.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
        return obj, mats


def preview(g, sc, obj, proof):
    cam = zx.light(sc)
    bpy.data.objects["Plane"].hide_render = True
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    sc.cycles.samples = 6 if proof else 16
    eye, aim, lens, sx, sy = g.cam
    cam.location = eye
    cam.rotation_euler = (aim - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens, cam.data.shift_x, cam.data.shift_y = lens, sx, sy
    w, h = bpy.data.images.load(str(g.photo)).size[:]
    zx.render(sc, "facade.png", w, h)
    subprocess.run(
        [
            "magick",
            g.photo,
            "(",
            g.qa / "facade.png",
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
            g.qa / "overlay_50pct.png",
        ],
        check=True,
    )
    sc.render.film_transparent = False
    sc.render.image_settings.color_mode = "RGB"
    bpy.data.objects["Plane"].hide_render = False
    cam.data.type = "ORTHO"
    cam.data.shift_x = cam.data.shift_y = 0
    x, y, _ = g.facing
    files = []
    for label, v in [
        ("front", (x, y, 0.18)),
        ("back", (-x, -y, 0.18)),
        ("left", (y, -x, 0.21)),
        ("right", (-y, x, 0.21)),
        ("roof", (0, 0, 1)),
    ]:
        d = Vector(v).normalized()
        track = (-d).to_track_quat("-Z", "Y")
        cam.rotation_euler = track.to_euler()
        inv = track.inverted()
        bounds = np.array([inv @ Vector(p) for p in g.points])
        center = (bounds.min(0) + bounds.max(0)) * 0.5
        width, height, _ = np.ptp(bounds, axis=0)
        cam.data.ortho_scale = max(width, height * 1.6) * 1.11
        cam.location = obj.location + track @ Vector(center) + d * 225
        name = label + ".png"
        zx.render(sc, name, 640 if proof else 1056, 400 if proof else 660)
        files.append(g.qa / name)
    subprocess.run(
        [
            "magick",
            "montage",
            *files,
            g.qa / "overlay_50pct.png",
            "-tile",
            "2x3",
            "-geometry",
            "1000x625+4+4",
            "-background",
            "white",
            g.qa / "preview_sheet.png",
        ],
        check=True,
    )


def export(g, obj):
    path = g.qa / (g.id + ".glb")
    for quality in [78, 68, 56, 44]:
        assert bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            export_yup=True,
            export_extras=True,
            use_selection=True,
            export_animations=False,
            export_image_format="WEBP",
            export_image_quality=quality,
            export_cameras=False,
            export_draco_mesh_compression_enable=True,
            export_draco_mesh_compression_level=7,
            export_draco_position_quantization=20,
            export_draco_texcoord_quantization=20,
            export_draco_normal_quantization=13,
        ) == {"FINISHED"}
        buf = path.read_bytes()
        size = struct.unpack_from("<I", buf, 12)[0]
        doc = json.loads(buf[20 : 20 + size])
        indices = set()
        for mat in doc["materials"]:
            assert mat["name"] in PALETTE or mat["name"].startswith("MAT_SIGN_CANTEEN")
            occ = mat["occlusionTexture"]
            assert occ["texCoord"] == 1
            indices.add(
                doc["textures"][occ["index"]]["extensions"]["EXT_texture_webp"][
                    "source"
                ]
            )
            if mat["name"].startswith("MAT_SIGN_"):
                mat.update(alphaMode="MASK", alphaCutoff=0.45)
        (i,) = indices
        img = doc["images"][i]
        view = doc["bufferViews"][img["bufferView"]]
        start = 28 + size + view.get("byteOffset", 0)
        data = buf[start : start + view["byteLength"]]
        assert data[8:12] == b"WEBP"
        if len(data) <= 180000:
            break
    assert len(data) <= 180000
    (g.qa / "ao_1024.webp").write_bytes(data)
    (n,) = doc["nodes"]
    assert n["name"] == obj.name and n["extras"]["buildingId"] == g.id
    assert np.allclose(
        n["translation"], [g.center[0], 0, -g.center[1]], rtol=0, atol=0.0001
    )
    items = doc["meshes"][0]["primitives"]
    assert all(
        "KHR_draco_mesh_compression" in p["extensions"]
        and {"TEXCOORD_0", "TEXCOORD_1"} <= p["attributes"].keys()
        for p in items
    )
    tris = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in items)
    # Cutout lettering needs depth testing, never sorted translucent geometry.
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    out = header + buf[20 + size :]
    buf = buf[:8] + struct.pack("<II", 20 + len(out), len(header)) + b"JSON" + out
    path.write_bytes(buf)
    report = {
        "id": g.id,
        "triangles": tris,
        "bytes": len(buf),
        "aoBytes": len(data),
        "samples": 40,
        "device": "OPTIX",
        "denoiser": "OIDN RT",
        "quality": quality,
        "source": g.photo.name,
        "eye": list(g.cam[0]),
        "aim": list(g.cam[1]),
        "lens": g.cam[2],
        "shift": g.cam[3:],
        "elevation": "photo-based estimate; hidden details unverified",
    }
    if hasattr(g, "entrance"):
        report["entranceENU"] = g.entrance
    print(report, flush=True)
    assert tris <= 25000 and len(buf) <= 1500000
    (g.qa / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (ROOT / "public/assets/models/landmarks" / path.name).write_bytes(buf)


def run(script, bid, design):
    entry = audit()[bid]
    row = next(b for b in zx.CAMPUS["buildings"] if b["building_id"] == entry["id"])
    proof = "--proof" in sys.argv
    qa = QA / Path(script).stem
    if proof:
        qa = qa / "proof"
    qa.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = zx.cycles()
    g = Hero(row, SRC / "realphotos" / entry["file"], qa)
    design(g)
    g.roof()
    # Each landmark runs in a separate process. Supply the reference functions
    # with this building's local frame, never rotating the survey twice.
    zx.PALETTE = PALETTE
    zx.ORIGIN, zx.ROT, zx.QA, zx.CENTER = np.zeros(2), np.eye(2), qa, g.center
    obj, mats = g.object()
    if not proof:
        sc.world = bpy.data.worlds.new("AO")
        sc.world.light_settings.distance = 2.35
        zx.bake(sc, obj, mats)
        export(g, obj)
    preview(g, sc, obj, proof)
    print("T1_OK", g.id, flush=True)

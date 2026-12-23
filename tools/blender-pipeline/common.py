"""Blender geometry kernel. Local facade coordinates run right, inward, up."""

import itertools
import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = Path(
    os.environ.get("BLENDER_OUT_DIR") or ROOT / "public/assets/models/wave2"
).resolve()
sys.path.append(str(HERE / ".venv/lib/python3.13/site-packages"))

from shapely import Polygon, constrained_delaunay_triangles, get_parts, orient_polygons

from materials import SWATCHES, linear


def init():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, (rgb, r, m) in SWATCHES.items():
        mat = bpy.data.materials.new(name)
        mat.use_backface_culling = False
        mat.diffuse_color = (*linear(rgb), 1)
        mat.roughness = r
        mat.metallic = m
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = mat.diffuse_color
        bsdf.inputs["Roughness"].default_value = r
        bsdf.inputs["Metallic"].default_value = m


def node(name, location, extras, mesh=None, parent=None):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    for k, v in extras.items():
        obj[k] = v
    return obj


class Model:
    def __init__(self):
        self.bm = bmesh.new(use_operators=False)
        self.frame()

    def frame(self, x=0, y=0, c=1, s=0, z=0):
        self.basis = (x, y, c, s, z)

    def face(self, mat, *pts):
        a, b, c, s, h = self.basis
        vertex = self.bm.verts.new
        f = self.bm.faces.new(
            [vertex((a + c * x - s * y, b + s * x + c * y, h + z)) for x, y, z in pts]
        )
        f.material_index = mat

    def plane(self, m, x, X, y, z, Z):
        self.face(m, (x, y, z), (X, y, z), (X, y, Z), (x, y, Z))

    def deck(self, m, x, X, y, Y, z):
        self.face(m, (x, y, z), (X, y, z), (X, Y, z), (x, Y, z))

    def box(self, m, x, y, z, w, d, h, faces="flrbut"):
        """Centered XY, bottom Z. Omit hidden faces on repeated fitted parts."""
        a, b = x - w / 2, x + w / 2
        l, r = y - d / 2, y + d / 2
        t = z + h
        if "f" in faces:
            self.plane(m, a, b, l, z, t)
        if "b" in faces:
            self.plane(m, b, a, r, z, t)
        if "l" in faces:
            self.face(m, (a, r, z), (a, l, z), (a, l, t), (a, r, t))
        if "r" in faces:
            self.face(m, (b, l, z), (b, r, z), (b, r, t), (b, l, t))
        if "u" in faces:
            self.deck(m, b, a, l, r, z)
        if "t" in faces:
            self.deck(m, a, b, l, r, t)

    def surface(self, m, shape, z, down=False):
        for tri in orient_polygons(constrained_delaunay_triangles(shape)).geoms:
            pts = [(x, y, z) for x, y in list(tri.exterior.coords)[:3]]
            if tri.area > 1e-6:
                self.face(m, *(pts[::-1] if down else pts))

    def risers(self, m, shape, z, top):
        """Extrude the outside AND the island rings, facing away from the solid."""
        for poly in get_parts(orient_polygons(shape)):
            if isinstance(poly, Polygon):
                for ring in [poly.exterior, *poly.interiors]:
                    pts = list(ring.coords)
                    for a, b in itertools.pairwise(pts):
                        if a != b:
                            self.face(m, (*a, z), (*b, z), (*b, top), (*a, top))

    def ring(self, m, x, y, z, r, R, h, n=16):
        def point(i, r, z):
            t = 2 * math.pi * i / n
            return (x + math.cos(t) * r, y + math.sin(t) * r, z)

        for i in range(n):
            pts = [point(i, r, z), point(i + 1, r, z), point(i + 1, R, z + h)]
            if R:
                pts.append(point(i, R, z + h))
            self.face(m, *pts)

    def finish(self, name, location, extras, parent=None):
        env = name.startswith("ENV__")
        mesh = bpy.data.meshes.new(name if env else "GEO__" + name.split("__", 1)[1])
        if env:
            mesh["pickable"] = False
        for key in SWATCHES:
            mesh.materials.append(bpy.data.materials[key])
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.update()
        # Facets have private loops so stone joints can turn sharp corners.
        n = len(mesh.loops)
        coords = np.empty(3 * len(mesh.vertices), np.float32)
        indices = np.empty(n, np.int32)
        normals = np.empty(3 * n, np.float32)
        mesh.vertices.foreach_get("co", coords)
        mesh.loops.foreach_get("vertex_index", indices)
        mesh.corner_normals.foreach_get("vector", normals)
        X, Y, Z = coords.reshape(-1, 3)[indices].T
        axis = np.abs(normals.reshape(-1, 3)).argmax(axis=1)
        uv = (
            np.column_stack((np.where(axis == 0, Y, X), np.where(axis == 2, Y, Z)))
            * 0.25
        )
        mesh.uv_layers.new(name="Meters4", do_init=False).data.foreach_set(
            "uv", uv.ravel()
        )
        return node(name, location, extras, mesh, parent)


def build(site):
    from architecture import building
    from inspect_glbs import read_glb
    from landscape import landscape

    init()
    data = json.loads((ROOT / f"data/spatial/campuses/{site}.json").read_text())
    assert data["north_bearing_deg"] == 0
    legacy = {}
    if site == "henau-longzihu":
        legacy = json.loads(
            (
                ROOT / "private/campus-sources/henau-longzihu/data/campus_data.json"
            ).read_text()
        )
    OUT.mkdir(parents=True, exist_ok=True)
    # Standalone photo models already contain their entire base. Keep all
    # footprints in Site for trees, paving and road exclusions.
    from inspect_glbs import standalone
    separate = standalone(site)
    for b in data["buildings"]:
        if b["building_id"] in separate:
            continue
        building(
            b, legacy.get("heroLandmarks", {}), data["site_id"], data.get("gates", ())
        )
    landscape(data, legacy, site)
    result = bpy.ops.export_scene.gltf(
        filepath=str(OUT / (site + ".glb")),
        export_format="GLB",
        export_yup=True,
        export_extras=True,
        export_animations=False,
        export_vertex_color="NAME",
        export_vertex_color_name="GrassMix",
        export_all_vertex_colors=False,
        export_cameras=False,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_draco_position_quantization=20,
        export_draco_texcoord_quantization=19,
        export_draco_normal_quantization=12,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    # Site-specific finishes need not coexist in any one GLB. Count only the
    # exported materials, since Blender drops unreferenced palette slots.
    doc, size = read_glb(OUT / (site + ".glb"))
    count = len(doc["materials"])
    if count > (25 if site == "huel-zhengdong" else 26):
        raise ValueError(f"{site} material budget exceeded: {count}")
    if not 0 < size <= (6_000_000 if site == "huel-zhengdong" else 12_000_000):
        raise ValueError(f"{site} GLB outside Wave 2 budget: {size} bytes")
    print("Exported", site, size, "bytes to", OUT)

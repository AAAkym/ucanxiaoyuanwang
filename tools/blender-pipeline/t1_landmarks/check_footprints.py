"""Read the delivered Draco meshes back into Blender and check every plinth edge."""

import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from common import ROOT
from photo_audit import QA, audit
from shapely import Polygon, union_all, hausdorff_distance


def check(row):
    id = row["building_id"]
    ref = Polygon(row["footprint_enu"], row.get("holes_enu"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = ROOT / "public/assets/models/landmarks" / (id + ".glb")
    assert bpy.ops.import_scene.gltf(filepath=str(path)) == {"FINISHED"}
    obj = bpy.data.objects["BLDG__" + id]
    mesh = obj.data
    bpy.context.view_layer.update()
    coords = np.array([tuple(obj.matrix_world @ v.co) for v in mesh.vertices])
    assert np.isfinite(coords).all() and abs(coords[:, 2].min()) < 0.0005
    # The surveyed polygon is the building slab, excluding exterior stairs,
    # open awnings and other overhangs. Include all courtyard boundaries.
    faces = [
        Polygon(coords[list(f.vertices), :2])
        for f in mesh.polygons
        if mesh.materials[f.material_index].name == "MAT_PLINTH_DARK"
        and f.normal.z < -0.999
        and abs(coords[list(f.vertices), 2]).max() < 0.0005
    ]
    if obj.get("sectionPlateM"):
        # Longzihu's plinth courses share the slab material. The courses
        # and steps have their own vertices. Recover the continuous slab
        # by shared edges, independent of the expected survey coordinates.
        from collections import defaultdict
        from itertools import pairwise

        neighbors = defaultdict(set)
        for i, face in enumerate(faces):
            for a, b in pairwise(face.exterior.coords):
                neighbors[tuple(sorted((a, b)))].add(i)
        groups = []
        unseen = set(range(len(faces)))
        while unseen:
            todo = [unseen.pop()]
            group = []
            while todo:
                face = faces[todo.pop()]
                group.append(face)
                for a, b in pairwise(face.exterior.coords):
                    found = neighbors[tuple(sorted((a, b)))] & unseen
                    todo.extend(found)
                    unseen -= found
            groups.append(union_all(group))
        shape = max(groups, key=lambda g: g.area)
    else:
        shape = union_all(faces)
    assert (
        shape.is_valid
        and shape.geom_type == "Polygon"
        and len(shape.interiors) == len(ref.interiors)
    ), (id, shape)
    err = hausdorff_distance(shape.boundary, ref.boundary, densify=0.05)
    delta = shape.symmetric_difference(ref).area
    result = dict(
        id=id,
        baseBoundaryError_mm=err * 1000,
        deltaGroundArea_m2=delta,
        minZ_m=coords[:, 2].min(),
        maxZ_m=coords[:, 2].max(),
        triangles=len(mesh.polygons),
        uvLayers=len(mesh.uv_layers),
        holes=len(shape.interiors),
    )
    print(result, flush=True)
    assert err < 0.001 and delta < 0.001 * ref.length and result["uvLayers"] == 2
    return result


if __name__ == "__main__":
    henau = "--henau" in sys.argv
    if henau:
        from henau_audit import audit as henau_audit
    campus = "henau-longzihu" if henau else "huel-zhengdong"
    buildings = json.loads(
        (ROOT / f"data/spatial/campuses/{campus}.json").read_text()
    )["buildings"]
    rows = {b["building_id"]: b for b in buildings}
    entries = henau_audit() if henau else audit()
    reports = [check(rows[r["id"]]) for r in entries.values()]
    out = QA / "henau" if henau else QA
    out.mkdir(exist_ok=True, parents=True)
    (out / "footprints.json").write_text(json.dumps(reports, indent=2) + "\n")

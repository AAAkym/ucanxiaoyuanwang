"""Validate both serialized GLBs, then compare decoded geometry to ENU source."""

import json
import math
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "public/assets/models"
LIMITS = {"demo-isolated": (24, 420, 180000, 8000000), "henau-longzihu": (92, 1200, 280000, 12000000)}
if (
    __name__ == "__main__"
    and sys.prefix != str(HERE / ".venv")
    and (HERE / ".venv/bin/python").exists()
):
    import os

    os.execv(HERE / ".venv/bin/python", [str(HERE / ".venv/bin/python"), __file__])

from shapely import Polygon, contains_xy, union_all

from materials import SWATCHES, linear
from terrain import Site


def check(condition, why):
    if not condition:
        raise ValueError(why)


def standalone(site):
    """Legacy landmarks retain fallback meshes. New complete GLBs own their bases."""
    folder = OUT / "landmarks"
    manifest = json.loads((folder / "manifest.json").read_text())
    result = set()
    for key in manifest.get("site-" + site, []):
        with (folder / (key + ".glb")).open("rb") as f:
            magic, version, _, size, tag = struct.unpack("<4sIII4s", f.read(20))
            check((magic, version, tag) == (b"glTF", 2, b"JSON"), key)
            doc = json.loads(f.read(size))
        node, = [n for n in doc["nodes"] if n["name"] == "BLDG__" + key]
        if node.get("extras", {}).get("campusAO"):
            check(node["extras"]["buildingId"] == key, key)
            result.add(key)
    return result


def read_glb(path):
    buf = path.read_bytes()
    magic, ver, size, n, tag = struct.unpack_from("<4sIII4s", buf)
    check((magic, ver, size, tag) == (b"glTF", 2, len(buf), b"JSON") and n % 4 == 0, "GLB header")
    doc = json.loads(buf[20 : 20 + n])
    length, kind = struct.unpack_from("<I4s", buf, 20 + n)
    check(kind == b"BIN\0" and length + n + 28 == size and length % 4 == 0, "BIN chunk")
    check(
        len(doc["buffers"]) == 1 and 0 <= length - doc["buffers"][0]["byteLength"] < 4, "buffer length"
    )
    check(not doc.get("images") and not doc.get("textures"), "embedded images")
    for view in doc["bufferViews"]:
        check(
            view["buffer"] == 0 and view.get("byteOffset", 0) + view["byteLength"] <= length,
            "bufferView range",
        )
    return doc, size


def near(a, b, tol=0.002):
    return len(a) == len(b) and all(math.isclose(x, y, abs_tol=tol) for x, y in zip(a, b))


def materials(doc):
    names = []
    for m in doc["materials"]:
        name = m["name"]
        check(name not in names and name in SWATCHES, name)
        names.append(name)
        color, r, metal = SWATCHES[name]
        pbr = m["pbrMetallicRoughness"]
        check(
            near(pbr["baseColorFactor"], [*linear(color), 1], 1e-5)
            and near([pbr.get("roughnessFactor", 1), pbr.get("metallicFactor", 1)], [r, metal], 1e-5),
            name,
        )
    return names


def primitives(doc):
    triangles = count = 0
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            count += 1
            a = p["attributes"]
            check({"POSITION", "NORMAL", "TEXCOORD_0"} <= a.keys(), mesh["name"])
            ext = p["extensions"]["KHR_draco_mesh_compression"]
            check(
                a.keys() == ext["attributes"].keys() and ext["bufferView"] < len(doc["bufferViews"]),
                "Draco mapping",
            )
            position = doc["accessors"][a["POSITION"]]
            for key, kind in [("POSITION", "VEC3"), ("NORMAL", "VEC3"), ("TEXCOORD_0", "VEC2")]:
                acc = doc["accessors"][a[key]]
                check(acc["type"] == kind and acc["count"] == position["count"] > 0, "attributes")
            check(
                all(
                    math.isfinite(lo) and math.isfinite(hi) and lo <= hi
                    for lo, hi in zip(position["min"], position["max"])
                ),
                "bounds",
            )
            n = doc["accessors"][p["indices"]]["count"]
            check(p.get("mode", 4) == 4 and n % 3 == 0 and n > 0, "triangles")
            triangles += n // 3
    return count, triangles


def inspect(site, decoded):
    nb, nt, max_tri, max_bytes = LIMITS[site]
    source = json.loads((ROOT / f"data/spatial/campuses/{site}.json").read_text())
    doc, size = read_glb(OUT / (site + ".glb"))
    count, tri = primitives(doc)
    check(0 < size <= max_bytes and 0 < tri <= max_tri, "asset budget")
    check(decoded["triangles"] == tri and decoded["primitives"] == count, "Three.js primitive mismatch")
    nodes = {n["name"]: n for n in doc["nodes"]}
    check(len(nodes) == len(doc["nodes"]), "duplicate node")
    check(
        {k for k in nodes if k.startswith("BLDG__")} == set(decoded["bases"]), "decoded building list"
    )
    check(len(decoded["bases"]) == nb == len(source["buildings"]), "building count")
    check(set(nodes) == set(decoded["bounds"]), "decoded node names")
    floors = {}
    max_error = 0
    for b in source["buildings"]:
        key = b["building_id"]
        name = "BLDG__" + key
        n = nodes[name]
        check(
            n["extras"]
            == {
                "buildingId": key,
                "siteId": source["site_id"],
                "category": b["category"],
                "isHeroLandmark": bool(b.get("is_hero_landmark")),
            },
            name,
        )
        raw = decoded["bases"][name]
        for pt in b["footprint_enu"]:
            max_error = max(max_error, min(math.dist(pt, r) for r in raw))
        check(max_error < 0.002 and abs(decoded["bounds"][name][1] + 0.30) < 0.002, "plinth " + name)
        if key != "d10":
            check("mesh" in n, name)
            continue
        check("mesh" not in n and near(n["translation"], [111, 0, 0]) and len(n["children"]) == 7, name)
        spec = b["g07_slice_spec"]
        children = [doc["nodes"][i] for i in n["children"]]
        for i, layer in enumerate(spec["floors"] + [spec["roof"]]):
            fid = layer["floor_id"]
            f = nodes["FLOOR__" + fid]
            check(
                f in children
                and "mesh" in f
                and f["extras"] == {"buildingId": "d10", "floorId": fid, "floorIndex": i},
                fid,
            )
            check(near(f.get("translation", [0, 0, 0]), [0, layer["z_min_m"], 0]), fid)
            bounds = decoded["bounds"][f["name"]]
            check(
                near([bounds[1], bounds[4]], [layer["z_min_m"] if i else -0.30, layer["z_max_m"]]), fid
            )
            floors[fid] = [round(bounds[1], 3), round(bounds[4], 3)]
    env = [k for k in nodes if k.startswith("ENV__")]
    check(
        set(env)
        == {
            "ENV__" + site.split("-")[0] + "_" + k
            for k in ("ground", "water", "roads", "sports", "plazas")
        },
        "environment",
    )
    check(len(nodes) == nb + len(env) + len(floors), "unexpected nodes")
    for k in env:
        check(nodes[k]["extras"]["pickable"] is False, k)
    trees = json.loads((OUT / (site + ".trees.json")).read_text())
    area = Site(source)
    water = union_all([Polygon(t) for t in decoded["water"]])
    check(water.symmetric_difference(area.water).area < area.water.area * 0.00002, "lake outline")
    for body in source.get("waterbodies", []):
        for hole in body.get("holes_enu", []):
            check(not water.intersects(Polygon(hole).buffer(-0.01)), "submerged island")
    check(len(trees) == nt, "tree count")
    for t in trees:
        check(
            t["species"] in ("willow", "autumn", "camphor")
            and 0 < t["scale"] < 3
            and 0 <= t["rotY"] <= math.tau
            and t["y"] == -0.06,
            "tree attributes",
        )
        check(contains_xy(area.allowed, t["x"], -t["z"]), "tree collision")
    names = materials(doc)
    return {
        "file": site + ".glb",
        "size_bytes": size,
        "size_MB": size / 1e6,
        "triangles": tri,
        "primitives": count,
        "meshes": len(doc["meshes"]),
        "nodes": len(nodes),
        "materials": len(names),
        "material_names": names,
        "buildings": nb,
        "building_ids_verified": nb,
        "hero_landmarks": sum(b.get("is_hero_landmark", False) for b in source["buildings"]),
        "max_plinth_vertex_error_m": round(max_error, 7),
        "floor_nodes": len(floors),
        "floor_bounds_y_m": floors,
        "environments": sorted(env),
        "lake_area_m2": round(water.area, 2),
        "lake_holes_verified": sum(len(w.get("holes_enu", [])) for w in source.get("waterbodies", [])),
        "tree_instances": nt,
        "tree_species": dict(Counter(t["species"] for t in trees)),
        "tree_collisions": 0,
        "nonfinite_bounds": 0,
        "embedded_images": 0,
        "compression": "KHR_draco_mesh_compression",
        "three_decoder": "Three.js r" + decoded["revision"] + " GLTFLoader + DRACOLoader (WASM)",
        "attributes_verified": ["POSITION", "NORMAL", "TEXCOORD_0"],
        "passed": True,
    }


if __name__ == "__main__":
    results = json.loads(
        subprocess.check_output(["node", HERE / "verify_three.mjs", *LIMITS], timeout=100)
    )
    reports = {site: inspect(site, results[site]) for site in LIMITS}
    report = {"passed": True, "models": reports}
    output = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
    (OUT / "stage1_glb_report.json").write_text(output + "\n")
    print(output)

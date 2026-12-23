#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
export BLENDER_OUT_DIR="${BLENDER_OUT_DIR:-$here/../../public/assets/models/wave2}"
mkdir -p "$BLENDER_OUT_DIR"
BLENDER_OUT_DIR="$(cd "$BLENDER_OUT_DIR" && pwd)"
cd "$here"
if [[ ! -x .venv/bin/python ]]; then
    uv venv --python 3.13 .venv
fi
if ! .venv/bin/python -c 'import shapely, numpy; assert shapely.__version__ == "2.1.2" and numpy.__version__ == "2.3.4"'; then
    uv pip install --python .venv/bin/python shapely==2.1.2 numpy==2.3.4
fi
for site in demo_isolated huel_zhengdong henau_longzihu; do
    flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python "$here/build_${site}.py"
done

# Reuse the Stage 1 container / Draco / PBR checks without touching its files
# or inheriting its old floor, water, tree or environment-node assumptions.
.venv/bin/python - <<'PY'
import json
import os
from pathlib import Path

from shapely import contains_xy
from inspect_glbs import ROOT, check, materials, near, primitives, read_glb, standalone
from terrain import Site

out = Path(os.environ["BLENDER_OUT_DIR"])
for site in ("demo-isolated", "huel-zhengdong", "henau-longzihu"):
    source = json.loads((ROOT / f"data/spatial/campuses/{site}.json").read_text())
    doc, size = read_glb(out / f"{site}.glb")
    names = materials(doc)
    _, triangles = primitives(doc)
    check(size <= 12_000_000 and triangles <= 450_000 and len(names) <= 26, site)
    nodes = {n["name"]: n for n in doc["nodes"]}
    check(len(nodes) == len(doc["nodes"]), "duplicate node")
    separate = standalone(site)
    rows = [b for b in source["buildings"] if b["building_id"] not in separate]
    check(sum(k.startswith("BLDG__") for k in nodes) == len(rows), "building count")
    for row in rows:
        key = row["building_id"]
        node = nodes["BLDG__" + key]
        check(node["extras"] == {
            "buildingId": key, "siteId": source["site_id"], "category": row["category"],
            "isHeroLandmark": bool(row.get("is_hero_landmark")),
        }, key)
        if key == "d10":
            spec = row["g07_slice_spec"]
            check(len(node["children"]) == 7, "G07 deck count")
            for i, layer in enumerate(spec["floors"] + [spec["roof"]]):
                fid = layer["floor_id"]
                floor = nodes["FLOOR__" + fid]
                check(floor in [doc["nodes"][j] for j in node["children"]], fid)
                check(floor["extras"] == {"buildingId": key, "floorId": fid, "floorIndex": i}, fid)
                check(near(floor.get("translation", [0,0,0]), [0,layer["z_min_m"],0]), fid)
    for name, node in nodes.items():
        if name.startswith("ENV__"):
            check(node["extras"]["pickable"] is False, name)
    trees = json.loads((out / f"{site}.trees.json").read_text())
    area = Site(source)
    check(len(trees) == (420 if area.demo else 1200), site + " tree count")
    for t in trees:
        check(1.05 <= t["scale"] <= 1.95 and contains_xy(area.allowed,t["x"],-t["z"]), str(t))
    print(f"{site}: {size / 1e6:.6f} MB, {triangles} triangles, {len(rows)} buildings, "
          f"{len(trees)} trees, {len(names)} materials")
    print(", ".join(names))
PY

"""Join *real* photo bids to canonical ENU polygons, never by filename."""

import json
from pathlib import Path
from shapely import Polygon, Point

PIPE = Path(__file__).resolve().parents[1]
ROOT = PIPE.parents[1]
SRC = ROOT / "private/campus-sources/huel-zhengdong"
QA = PIPE / ".qa/t1"
KEYS = {
    "p02": ("dorm2.jpg", "574058098", "文韬楼"),
    "p01": ("dorm3.jpg", "574058100", "文锦楼"),
    "p12": ("building_gray.jpg", "east-s", "建树楼"),
    "p00": ("teaching.jpg", "574058097", "行政办公楼"),
    "p17": ("gate_close.jpg", "574058125", "第二餐厅"),
    "p19": ("canteen2.jpg", "574058136", "第三餐厅"),
}


def audit():
    def data(name):
        return json.loads((SRC / f"data/{name}.json").read_text())

    campus = json.loads(
        (ROOT / "data/spatial/campuses/huel-zhengdong.json").read_text()
    )
    fit = json.loads(
        (ROOT / "data/spatial/verification/georef_audit_report.json").read_text()
    )
    matrix = fit["campuses"][campus["site_id"]]["affine"]["matrix"]
    web = {b["id"]: b for b in data("web_buildings")["buildings"]}
    legacy = data("plan_names_map")
    photos = [p for p in data("photos")["photos"] if p["kind"] == "real"]
    rows = {}
    for bid, (filename, suffix, name) in KEYS.items():
        (photo,) = [p for p in photos if bid in p["bids"]]
        assert photo["file"] == filename and photo["bids"] == [bid]
        assert (SRC / "realphotos" / filename).is_file()
        src = web[bid]
        assert name in src["name"]
        xy = (src["x"], src["y"], 1)
        point = Point([sum(a * b for a, b in zip(xy, col)) for col in zip(*matrix)])
        candidates = []
        for b in campus["buildings"]:
            if b.get("metadata_id") != bid:
                continue
            assert "./realphotos/" + filename in {p["src"] for p in b["realphotos"]}
            shape = Polygon(b["footprint_enu"], b.get("holes_enu"))
            candidates.append(
                dict(
                    id=b["building_id"],
                    name=b["name"],
                    centroid=b["centroid_enu"],
                    distance_m=point.distance(shape.centroid),
                    area=b["area_m2"],
                    confidence=b["metadata_confidence"],
                )
            )
        candidates.sort(key=lambda c: c["distance_m"])
        assert (
            candidates[0]["id"] == "huel-bldg-" + suffix
            and candidates[0]["distance_m"] < 25
        )
        if bid == "p12":
            # The plan label is on the courtyard block, not the narrow bar to its north.
            assert len(candidates) == 2 and candidates[1]["distance_m"] > 40
            assert any(
                b["building_id"] == candidates[0]["id"] and b.get("holes_enu")
                for b in campus["buildings"]
            )
        else:
            assert len(candidates) == 1 and candidates[0]["confidence"] == "name"
        rows[bid] = dict(
            file=filename,
            source=src["name"],
            id=candidates[0]["id"],
            photo=photo["desc"],
            old_plan=legacy[str(src["plan_idx"])][0],
            projected_center=list(point.coords[0]),
            candidates=candidates,
        )
    return rows


if __name__ == "__main__":
    rows = audit()
    QA.mkdir(parents=True, exist_ok=True)
    (QA / "mapping.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    )
    print("|bid|实拍|web 楼名|building_id|ENU 质心 m|配准残差 m|旧 plan_names_map|")
    print("|---|---|---|---|---|---|---|")
    for bid, r in rows.items():
        for c in r["candidates"]:
            x, y = c["centroid"]
            print(
                f"|{bid}|{r['file']}|{r['source']}|{c['id']}{'（排除）' if c['id'] != r['id'] else ''}|{x:.2f}, {y:.2f}|{c['distance_m']:.2f}|{r['old_plan']}|"
            )

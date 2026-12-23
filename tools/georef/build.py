"""Normalize campuses, audit provenance and check calibration. Run after fetch.py."""

import math
from collections import defaultdict
from hashlib import sha256

import numpy as np
from fetch import CACHE, ESRI, OUT, OVERPASS, SITES, SRC, load, osm_path, save
from geometry import Campus, parts
from landmark_metadata import apply_landmarks
from shapely.geometry import LineString, Point, Polygon, box
from traces import GATEHOUSES, HENAU_EXTRA, HOLES, HUEL, ISLAND, LAKE, NW, ROOF_CHECKS, WINGS, trace


def henau(c):
    data = load(SRC / "henau-longzihu/data/campus_data.json")
    src = {r["id"]: r for r in data["buildings"]}
    old_x = 111320 * math.cos(math.radians(c.origin[1]))
    old_y = 110540.0

    def invert(x, y):
        return c.origin[0] + x / old_x, c.origin[1] + y / old_y

    def legacy(row):
        x, y, X, Y = row["rect"]
        return box(*invert(x, y), *invert(X, Y))

    old_district = data["eastDistrict"]
    original = {r["name"]: r for r in old_district["dormWings"] + old_district["gatehouses"]}
    parents = {k for k, *_ in WINGS}
    c.data["osm_parent_footprints"] = []
    delta = []
    for k, (p, t) in c.features.items():
        r = src.get(k, {})
        name = r.get("name") or t.get("name") or f"生活区住宅 {k}"
        if k in parents:
            c.data["osm_parent_footprints"].append(dict(osm_id=k, name=name, **c.coords(p)))
            continue
        style = r.get("style", "")
        hero = style.startswith("neoclassical") or k in (574392449, 1079679064, 1079770665)
        cat = "academic"
        if "实验" in name:
            cat = "lab"
        elif k == 574091418:
            cat = "admin"
        elif k == 574091420:
            cat = "library"
        elif k in [574392449, 1079679064]:
            cat = "landmark"
        elif k in [1079770665, 1183688791]:
            cat = "gate"
        elif style == "gymnasium":
            cat = "gym"
        elif style == "canteen":
            cat = "canteen"
        elif style == "living_block":
            cat = "support"  # residential towers, not confirmed student dormitories
        elif k == 1079770660:
            name, cat = "东区后勤楼", "support"
        elif k in GATEHOUSES:
            name, cat = GATEHOUSES[k], "gate"
            delta.append(
                dict(
                    name=name,
                    osm_id=k,
                    legacy_wgs84=list(legacy(original[name]).exterior.coords),
                    centroid_delta_to_osm_m=c.enu(legacy(original[name])).centroid.distance(
                        c.enu(p).centroid
                    ),
                )
            )
        c.add(k, name, cat, hero, r.get("levels"), r.get("height"), metadata_id=r.get("id"), kind=style)
    for k, name, slug, rect in WINGS:
        r = original[name]
        p = legacy(r)
        q = trace("henau", rect, (2260, 1200))
        delta.append(
            dict(
                name=name,
                parent_osm_id=k,
                legacy_wgs84=list(p.exterior.coords),
                centroid_snap_m=c.enu(p).centroid.distance(c.enu(q).centroid),
                max_snap_m=c.enu(p).hausdorff_distance(c.enu(q)),
            )
        )
        c.add(
            "dorm-" + slug,
            name,
            "dorm",
            False,
            src[k]["levels"],
            r["h"],
            q,
            parent_osm_id=k,
            metadata_id=name,
        )
    for key, (i, px) in NW.items():
        r = src[i]
        c.add(
            key,
            r["name"] + (key[-1] if i == 990006 else ""),
            "academic",
            False,
            r["levels"],
            r["height"],
            trace("henau", px, (950, 650)),
            metadata_id=i,
            metadata_confidence="candidate",
        )
    for key, (label, cat, px) in HENAU_EXTRA.items():
        obj = c.add(
            key,
            label,
            cat,
            False,
            3,
            10.8,
            trace("henau", px),
            metadata_confidence="satellite_only",
        )
        obj["review_required"] = True
    clip_road(c, 968045230, "henau-bldg-nw-f1", trace("henau", NW["nw-f1"][1], (950, 650)))
    clip_road(c, 968045280, "henau-bldg-west-svc-n", trace("henau", HENAU_EXTRA["west-svc-n"][2]))
    r = old_district["bathhouse"]
    c.add(
        "east-service",
        r["name"],
        "support",
        False,
        None,
        r["h"],
        trace("henau", [(2696, 1536), (2804, 1536), (2804, 1599), (2788, 1599), (2788, 1614), (2696, 1614)]),
        metadata_id="bathhouse",
    )
    lake = Polygon(
        trace("henau", LAKE, (1450, 1420)).exterior, [trace("henau", ISLAND, (1450, 1420)).exterior]
    )
    c.data["waterbodies"].append(
        dict(name="中心湖", osm_id=None, geometry_source="esri_z18_verified", **c.coords(lake))
    )
    # Use the actual boundary nodes to quantify the original meters-per-degree error.
    old = Polygon(data["campusBoundary"])
    inverse = Polygon([invert(x, y) for x, y in data["campusBoundary"]])
    c.audit["projection"] = dict(
        legacy_m_per_degree=[old_x, old_y],
        latitude_scale_delta_pct=(c.sy / old_y - 1) * 100,
        max_boundary_north_delta_m=max(
            abs((y - c.origin[1]) * (c.sy - old_y)) for _, y in c.bound.exterior.coords
        ),
        legacy_boundary_hausdorff_m=c.local.hausdorff_distance(old),
        inverted_boundary_hausdorff_m=c.local.hausdorff_distance(c.enu(inverse)),
        wing_count=len(WINGS),
        gatehouse_count=len(GATEHOUSES),
        east_district=delta,
        max_wing_snap_m=max(r.get("max_snap_m", 0) for r in delta),
        replaced_parent_ids=sorted(parents),
        matched_source_osm_ids=sorted(src.keys() & c.features.keys()),
    )
    c.audit["manual_review"] = [
        "东区门厅有树影遮挡，保留独立 OSM 轮廓。1079770648 的 OSM 名称青梅园与源文件菊潭园门厅不同。",
        "西北组团按可见屋顶描绘，楼名及用途待核。生活区住宅未确认为学生宿舍。",
        "1079679064 创新大厦、574091418 行政综合楼、574091420 图书馆为概化外轮廓，含庭院或退台。",
        "南北门道路从门楼下通过。卫星屋顶和地面轮廓并非逐像素相同。",
    ]


CONTROL = {
    "p07": 103,
    "p02": 98,
    "p01": 100,
    "p00": 97,
    "p13": 102,
    "pZX": 101,
    "p04": 104,
    "p17": 125,
    "p19": 136,
    "pHOSP": 132,
}
CHECK = {"p24": 133, "p23": 134, "p22": 135}
# One-to-one spatial matches reviewed by row/order, usage and image context.
REVIEWED = {
    **CONTROL,
    **CHECK,
    "p30": 156,
    "p06": 105,
    "p05": 106,
    "p09": 107,
    "p08": 111,
    "p11": 109,
    "pYA1": 117,
    "pYA2": 118,
    "pYA3": 120,
    "pYA4": 116,
    "pYA5": 115,
    "pYA6": 119,
    "pYA7": 114,
    "pYA8": 113,
    "pDXSY": 122,
    "pDXSY2": 123,
    "pDXSY3": 124,
    "pBATH": 126,
    "pGX": 154,
    "pKIND": 153,
    "pSHOP1": 128,
    "p26": 155,
    "p34": 150,
    "p36": 157,
    "p33": 151,
    "p44": 138,
    "p38": 139,
    "p40": 143,
    "p42": 144,
}

# Names only, by row order on plan_ground.jpg. Plan vertices never enter the projection.
MINYUAN = {
    137: 3,
    138: 2,
    139: 1,
    140: 4,
    141: 8,
    142: 15,
    143: 16,
    144: 5,
    145: 6,
    146: 7,
    147: 12,
    148: 11,
    149: 13,
    150: 26,
    151: 17,
    152: 18,
    157: 21,
}


def fit(c, web):
    def target(i):
        return c.features[574058000 + i][0].centroid

    design = np.array([[web[k]["x"], web[k]["y"], 1] for k in CONTROL])
    real = np.array([c.enu(target(i)).coords[0] for i in CONTROL.values()])
    m, _, rank, _ = np.linalg.lstsq(design, real, rcond=None)
    assert rank == 3
    table = []
    for key, i in {**CONTROL, **CHECK}.items():
        r = web[key]
        raw = Point(r["lon"], r["lat"])
        actual = target(i)
        delta = c.enu(raw).distance(c.enu(actual))
        pred = np.array([r["x"], r["y"], 1]) @ m
        table.append(
            dict(
                metadata_id=key,
                name=r["name"],
                osm_id=574058000 + i,
                fit_control=key in CONTROL,
                local_xy=[r["x"], r["y"]],
                raw_wgs84=raw.coords[0],
                osm_wgs84=actual.coords[0],
                dLon=raw.x - actual.x,
                dLat=raw.y - actual.y,
                raw_offset_m=delta,
                affine_enu=pred.tolist(),
                residual_m=Point(pred).distance(c.enu(actual)),
            )
        )
    controls = table[: len(CONTROL)]
    c.audit["raw_drift"] = dict(
        mean_m=np.mean([r["raw_offset_m"] for r in controls]),
        max_m=max(r["raw_offset_m"] for r in controls),
        mean_dLon=np.mean([r["dLon"] for r in controls]),
        mean_dLat=np.mean([r["dLat"] for r in controls]),
        definition="web lon/lat minus OSM polygon centroid, fit controls only",
    )
    c.audit["affine"] = dict(
        model="[x, y, 1] @ matrix -> [east_m, north_m]; metadata only",
        matrix=m.tolist(),
        control_count=len(controls),
        rmse_m=math.sqrt(np.mean([r["residual_m"] ** 2 for r in controls])),
        max_m=max(r["residual_m"] for r in controls),
        points=table,
        check_note="怡苑三栋按排列及空间交叉核对，未用于拟合。",
    )
    return m


def huel(c):
    data = load(SRC / "huel-zhengdong/data/web_buildings.json")
    web = {r["id"]: r for r in data["buildings"]}
    c.audit["raw_origin"] = [data["campus"]["lon0"], data["campus"]["lat0"]]
    m = fit(c, web)
    matches = {574058000 + v: k for k, v in REVIEWED.items()}
    candidates = {i: c.enu(p) for i, (p, t) in c.features.items()}
    audit = {}
    for k, r in web.items():
        shape = Polygon(np.column_stack((r["pts"], np.ones(len(r["pts"])))) @ m).buffer(0)
        center = Point(np.array([r["x"], r["y"], 1]) @ m)
        scores = [
            dict(
                osm_id=i,
                centroid_m=center.distance(q.centroid),
                iou=shape.intersection(q).area / shape.union(q).area,
            )
            for i, q in candidates.items()
        ]
        best = sorted(scores, key=lambda d: d["centroid_m"])[:3]
        if k in REVIEWED:
            assert 574058000 + REVIEWED[k] in [item["osm_id"] for item in best], k
        audit[k] = dict(name=r["name"], nearest_osm=best, selected=[], status="pending_identity")

    def metadata(k, poly, confidence):
        if not k:
            return {}
        r = web[k]
        residual = Point(np.array([r["x"], r["y"], 1]) @ m).distance(c.enu(poly).centroid)
        return dict(
            metadata_id=k,
            metadata_confidence=confidence,
            source_name=r["name"],
            culture=r.get("culture"),
            functional=r.get("functional"),
            kind=r["kind"],
            floors=r["floors"],
            height=r["height"],
            levels=r["floors"],
            realphotos=[p for p in r.get("photos", []) if p["kind"] == "real"],
            affine_residual_m=residual,
            affine_over_3m=residual > 3,
        )

    for i, (p, t) in c.features.items():
        k = matches.get(i)
        suffix = i - 574058000
        r = web.get(k, {})
        category = {
            97: "admin",
            98: "academic",
            100: "academic",
            101: "lab",
            102: "academic",
            103: "library",
            104: "canteen",
            125: "canteen",
            126: "support",
            128: "academic",
            130: "support",
            132: "support",
            136: "canteen",
            153: "support",
            154: "admin",
            156: "gym",
        }.get(suffix, "dorm")
        name = (
            t.get("name")
            or r.get("name")
            or (
                "静苑宿舍（楼号待核）"
                if suffix == 108
                else f"北区住宅 {suffix}"
                if category == "dorm"
                else f"配套建筑 {suffix}"
            )
        )
        confidence = (
            "name" if k in CONTROL else "spatial" if suffix < 137 or suffix in (154, 156) else "candidate"
        )
        if suffix in MINYUAN:
            name = f"敏苑{MINYUAN[suffix]}号楼"
        if suffix == 155:
            name = "怡苑4号楼"
        if suffix == 108:
            name = "静苑3号楼"
            k = "p14"
            confidence = "plan_label"
        if suffix == 128:
            confidence = "conflict"
        if suffix == 132:
            confidence = "osm_name_conflict_with_plan"
        obj = c.add(i, name, category, suffix in [97, 98, 100, 101, 102, 103], **metadata(k, p, confidence))
        if suffix in MINYUAN or suffix in [108, 155]:
            obj["name_source"] = "plan_ground.jpg label by row order"
        if suffix in (108, 128, 132, 130):
            obj["review_required"] = True
    for key, (k, label, cat, px) in HUEL.items():
        poly = Polygon(trace("huel", px).exterior, [trace("huel", r).exterior for r in HOLES.get(key, [])])
        if not c.bound.covers(poly):
            # Keep separate perimeter structures intact; never crop a roof to fit a boundary.
            c.data["gates"].append(
                dict(
                    name=label,
                    geometry_source="esri_z18_verified",
                    metadata_id=k,
                    **c.coords(poly),
                    perimeter=True,
                )
            )
            continue
        c.add(
            key,
            label,
            cat,
            poly=poly,
            **metadata(k, poly, "candidate" if k in ("p12", "pSHOP2") else "spatial"),
        )
    for obj in c.data["buildings"]:
        k = obj.get("metadata_id")
        if k:
            if obj["metadata_confidence"] not in ("name", "spatial") or obj["affine_residual_m"] > 30:
                obj["review_required"] = True
            audit[k]["selected"].append(obj["building_id"])
            audit[k]["status"] = "osm_match" if obj["osm_id"] else "satellite_only"
            audit[k]["confidence"] = obj["metadata_confidence"]
            audit[k].setdefault("residuals_m", {})[obj["building_id"]] = obj["affine_residual_m"]
            obj["height"] = web[k]["height"]
    checks = []
    for i, rect in ROOF_CHECKS.items():
        ground = c.enu(c.features[i][0]).envelope.centroid
        roof = c.enu(trace("huel", rect)).centroid
        checks.append(
            dict(
                osm_id=i,
                roof_bbox_pixels=rect,
                east_m=roof.x - ground.x,
                north_m=roof.y - ground.y,
                distance_m=roof.distance(ground),
            )
        )
    c.audit["roof_checks"] = dict(
        method="Approximate visible roof bbox center minus OSM footprint bbox center. Includes parallax, footprint simplification and tracing error. No corrections applied.",
        max_m=max(r["distance_m"] for r in checks),
        samples=checks,
    )
    c.audit["perimeter_gates"] = [g["name"] for g in c.data["gates"] if g.get("perimeter")]
    c.audit["joins"] = audit
    c.audit["metadata_counts"] = {
        k: sum(r["status"] == k for r in audit.values())
        for k in ["osm_match", "satellite_only", "pending_identity"]
    }
    c.audit["v21_display_model"] = (
        "lon0 + x/(111320*cos(lat0)), lat0 + y/111320; illustrative raw geometry only. Drift statistics use stored web_buildings WGS84 claims."
    )
    c.audit["review_building_ids"] = [
        r["building_id"] for r in c.data["buildings"] if r.get("review_required")
    ]
    c.audit["pending"] = [dict(metadata_id=k, name=r["name"]) for k, r in audit.items() if not r["selected"]]
    c.audit["manual_review"] = [
        "pDX_A 推断位置与怡苑重叠。中部工地三栋可见屋顶已描绘，未赋鼎新楼名称。",
        "p12 东侧两处屋顶及 pSHOP2 阴影长廊用途待复核。敏苑楼号按平面图行列标注，北区用途和层数待核。",
        "p14 依据平面图静苑3号楼标签关联 574058108，原 web 中心点偏离该楼。pSHOP1 与 574058128 艺术学院楼用途冲突。",
        "平面图西侧为医院、东侧为后勤，OSM 将东侧 574058132 标作校医院。保留 OSM 对照，pLOGI 暂不强配。",
        "pGateS 仅描绘两侧门体。西北入口两处结构归属未定，东西门及北门无可靠独立楼体对应。",
        "137–146 等高层有明显投影差。实验楼、图书馆和教学楼为 OSM 概化轮廓，非测绘级屋顶。",
        "原始地理偏差不能唯一归因于 GCJ-02。影像核查不提供独立测量精度。",
    ]
    # Preserve the original way in cache and the precise intersection in the audit.
    clip_road(c, 1567613503, 574058103, c.features[574058103][0])


def clip_road(c, road_id, building_id, footprint):
    roads = []
    for road in c.data["roads"]:
        g = LineString(road["path_wgs84"])
        if road["osm_id"] == road_id and g.intersection(footprint).length > 0:
            overlap = g.intersection(footprint)
            rec = dict(
                road_osm_id=road_id,
                building_id=building_id,
                removed_m=c.enu(overlap).length,
                removed_wgs84=list(overlap.coords),
            )
            c.audit["road_clip"] = rec
            c.audit.setdefault("road_clips", []).append(rec)
            for piece in parts(g.difference(footprint), "LineString"):
                roads.append(
                    dict(
                        road,
                        path_wgs84=list(piece.coords),
                        path_enu=list(c.enu(piece).coords),
                        geometry_source="osm_wgs84_clipped",
                    )
                )
        else:
            roads.append(road)
    c.data["roads"] = roads


def henu(c):
    places = load(SRC / "henu-zhengzhou/data/extracted_places.json")["places"]
    aliases = defaultdict(list)
    for i, (p, t) in c.features.items():
        name = t["name"]
        match = (
            "右岸餐厅"
            if name == "右岸餐厅"
            else "九章学堂南楼 · B-8"
            if name.startswith("九章学堂南楼")
            else None
        )
        if match:
            aliases[match].append(i)
        c.add(i, name, "canteen" if name == "右岸餐厅" else "academic", metadata_id=match)
    c.data["stage2_pending"] = [r["name"] for r in places if r["name"] not in aliases]
    c.audit.update(
        matched_places=dict(aliases),
        stage2_pending=c.data["stage2_pending"],
        manual_review=["B-8 仅作整组南楼别名，A/B/C 三座分别保留。未以平面图位置推算校界或楼体。"],
    )


def main():
    report = dict(
        provenance=dict(
            osm=OVERPASS,
            imagery=ESRI,
            osm_license="© OpenStreetMap contributors · ODbL",
            projection="WGS84 local first-order ENU at origin, exact ellipsoidal radii. Closed rings, lon/lat.",
            heights="Source model heights assumed unless tagged in OSM. Metadata never supplies canonical coordinates.",
            residuals="Affine residuals use schematic centers only. No independent survey: absolute roof error unknown.",
            esri_z18_verified="Manually traced visible roof envelopes. Shadow and parallax limit precision.",
        ),
        campuses={},
    )
    for site in SITES:
        c = Campus(site)
        {"henau": henau, "huel": huel, "henu": henu}[c.code](c)
        apply_landmarks(c.data)
        c.validate()
        c.audit["osm_sha256"] = sha256(osm_path(site).read_bytes()).hexdigest()
        if c.code != "henu":
            c.audit["image_sha256"] = sha256((CACHE / f"esri_z18_{c.code}.jpg").read_bytes()).hexdigest()
        report["campuses"][site] = c.audit
        save(OUT / "campuses" / f"{site}.json", c.data)
        print(
            site, c.audit["counts"], c.audit["overlaps"], c.audit["water_conflicts"], c.audit["road_contacts"]
        )
    save(OUT / "verification/georef_audit_report.json", report)


if __name__ == "__main__":
    main()

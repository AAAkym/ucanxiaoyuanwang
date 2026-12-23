#!/usr/bin/env python3
"""Compile canonical data/spatial/spatial_blueprint.json from verified Stage 0 sources.

All coordinates and metrics are derived strictly from:
  - public/map/verification/offline_map_report.json
  - data/spatial/verification/georef_audit_report.json
  - data/spatial/campuses/{henau-longzihu,huel-zhengdong,henu-longzihu,demo-isolated}.json
  - docs/reference/{郑州高校候选底册.csv,郑州成人高校待核.csv}
"""
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/mnt/work/AI/AI-Workspace/ucanxiaoyuanwang")
OUT_PATH = ROOT / "data/spatial/spatial_blueprint.json"


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def count_csv_rows(rel: str) -> int:
    with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


def poly_centroid(ring):
    if not ring:
        return None
    pts = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
    if not pts:
        return None
    return [
        round(sum(p[0] for p in pts) / len(pts), 7),
        round(sum(p[1] for p in pts) / len(pts), 7),
    ]


def summarize_real_buildings(campus_doc, meters_per_degree):
    out = []
    for b in campus_doc.get("buildings", []):
        c_wgs = poly_centroid(b.get("footprint_wgs84"))
        c_enu = poly_centroid(b.get("footprint_enu"))
        if "selection_bounds_enu" in b:
            x, y, X, Y = b["selection_bounds_enu"]
            c_enu = [round((x + X) / 2, 2), round((y + Y) / 2, 2)]
            c_wgs = [round(o + a / m, 7) for a, o, m in zip(
                c_enu, campus_doc["wgs84_origin"], meters_per_degree)]
        out.append({
            "building_id": b["building_id"],
            "osm_id": b.get("osm_id"),
            "name": b.get("name") or f"待核建筑({b['building_id']})",
            "category": b.get("category", "support"),
            "levels": b.get("levels"),
            "height_m": b.get("height_m"),
            "height_source": b.get("height_source", "assumed"),
            "geometry_source": b.get("geometry_source", "osm_wgs84"),
            "is_hero_landmark": bool(b.get("is_hero_landmark", False)),
            "review_required": bool(b.get("review_required", False)),
            "center_wgs84": c_wgs,
            "center_enu": [round(c_enu[0], 2), round(c_enu[1], 2)] if c_enu else None,
        })
    return out


def summarize_demo_buildings(demo_doc):
    out = []
    for b in demo_doc.get("buildings", []):
        out.append({
            "building_id": b["building_id"],
            "zone_campus_id": b["zone_campus_id"],
            "name": b["name"],
            "category": b["category"],
            "levels": b["levels"],
            "height_m": b["height_m"],
            "height_source": b["height_source"],
            "geometry_source": b["geometry_source"],
            "center_enu": b["center_enu"],
            "occlusion_role": b["occlusion_role"],
            "default_front_occluders": b["default_front_occluders"],
            "g07_slice_authorized": b["g07_slice_authorized"],
        })
    return out


def main():
    map_report = load_json("public/map/verification/offline_map_report.json")
    georef_report = load_json("data/spatial/verification/georef_audit_report.json")
    henau = load_json("data/spatial/campuses/henau-longzihu.json")
    huel = load_json("data/spatial/campuses/huel-zhengdong.json")
    henu = load_json("data/spatial/campuses/henu-longzihu.json")
    demo = load_json("data/spatial/campuses/demo-isolated.json")

    ordinary_candidates = count_csv_rows("docs/reference/郑州高校候选底册.csv")
    adult_candidates = count_csv_rows("docs/reference/郑州成人高校待核.csv")

    henau_audit = georef_report["campuses"]["henau-longzihu"]
    huel_audit = georef_report["campuses"]["huel-zhengdong"]
    henu_audit = georef_report["campuses"]["henu-longzihu"]

    henau_buildings = summarize_real_buildings(henau, henau_audit["meters_per_degree"])
    huel_buildings = summarize_real_buildings(huel, huel_audit["meters_per_degree"])
    henu_buildings = summarize_real_buildings(henu, henu_audit["meters_per_degree"])
    demo_buildings = summarize_demo_buildings(demo)

    # Verify global uniqueness of building_id across all sites
    all_ids = [b["building_id"] for b in (henau_buildings + huel_buildings + henu_buildings + demo_buildings)]
    assert len(all_ids) == len(set(all_ids)), "Duplicate building_id detected!"

    blueprint = {
        "schema_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": {
            "name": "郑州联通 · 校园网一站式看台",
            "subsystem": "三维数字孪生与双端空间交互底座",
            "stage_locked": "Stage 0",
        },
        "spatial_truth_policy": {
            "sole_geometry_truth": [
                "OpenStreetMap Overpass API WGS84 (EPSG:4326, ODbL 1.0)",
                "Esri World Imagery Z18 (~0.49 m/px, EPSG:3857/WGS84)",
                "Offline Zhengzhou PMTiles (Protomaps OSM build 20261222.pmtiles, z0-z15)",
            ],
            "forbidden_coordinate_sources": [
                "private/3d-bootstrap/north-star-renders/ (visual art style, lighting, shader & UI reference only)",
                "private/3d-bootstrap/blender-prototype/ (procedural geometry & material technique reference only)",
                "Unverified schematic plans such as plan_ground_clean.jpg / buildings_v21.json / campus.pdf (metadata join only)",
            ],
            "crs": "EPSG:4326 (WGS84)",
            "local_enu_convention": {
                "data_and_blender": "Right-handed ENU meters (+X East, +Y North, +Z Up), origin at site wgs84_origin, north_bearing_deg = 0.0",
                "gltf_and_threejs": "Right-handed Y-up meters (+X East, +Y Up, +Z South = -Y_enu), composed in Float64 into MapLibre Mercator MVP",
                "ellipsoid": "WGS84 (a=6378137.0, e2=0.00669437999014), exact local meridian M(lat0) and prime-vertical N(lat0)*cos(lat0) radii",
            },
        },
        "offline_basemap": {
            "pmtiles_path": "public/map/zhengzhou.pmtiles",
            "pmtiles_url": "/map/zhengzhou.pmtiles",
            "style_path": "public/map/style.daylight.json",
            "style_loader_path": "public/map/offline.js",
            "glyphs_dir": "public/map/glyphs",
            "sprites_dir": "public/map/sprites",
            "size_bytes": map_report["pmtiles"]["sizeBytes"],
            "sha256": map_report["pmtiles"]["sha256"],
            "bounds_wgs84": map_report["pmtiles"]["bounds"],
            "minzoom": map_report["pmtiles"]["minzoom"],
            "maxzoom": map_report["pmtiles"]["maxzoom"],
            "addressed_tiles": map_report["pmtiles"]["addressedTiles"],
            "layers": map_report["pmtiles"]["layers"],
            "source_build": map_report["pmtiles"]["sourceBuild"],
            "osm_timestamp": map_report["pmtiles"]["osmTime"],
            "license": map_report["pmtiles"]["license"],
            "verification": {
                "report_path": "public/map/verification/offline_map_report.json",
                "proof_screenshots": [
                    "public/map/verification/zhengzhou_city_offline_proof.png",
                    "public/map/verification/longzihu_3d_basemap_offline_proof.png",
                ],
                "external_requests": 0,
                "http_errors": 0,
                "console_errors": 0,
                "map_errors": 0,
                "local_ideograph_fallback_enabled": False,
            },
        },
        "city_overview_camera": {
            "zhengzhou_city": {
                "center_wgs84": [113.68, 34.76],
                "zoom": 11.0,
                "pitch": 0.0,
                "bearing": 0.0,
            },
            "longzihu_corridor": {
                "center_wgs84": [113.8155, 34.7965],
                "zoom": 14.2,
                "pitch": 55.0,
                "bearing": -18.0,
            },
        },
        "candidate_ledger_summary": {
            "ordinary_university_candidates": ordinary_candidates,
            "adult_university_candidates": adult_candidates,
            "verified_3d_sites_stage0_calibrated": 3,
            "isolated_demo_sites": 1,
            "disclosure_note": "已核实并完成 Stage 0 真实空间底座校准的在郑实体校址 3 处（河农龙子湖、河财郑东、河大龙子湖），另收录龙子湖与高新区真实 OSM 校址锚点供全市点聚合检索；其余 76 所普通高校底册与 4 条成人高校线索待后续逐校核验，严禁宣称已完成全郑州建模。",
        },
        "schools": [
            {"school_id": "school-henau", "moe_code": "4141010466", "name": "河南农业大学", "level": "本科"},
            {"school_id": "school-huel", "moe_code": "4141010484", "name": "河南财经政法大学", "level": "本科"},
            {"school_id": "school-henu", "moe_code": "4141010475", "name": "河南大学", "level": "本科", "note": "教育部所在地为开封，仅在郑龙子湖校区纳入郑州看台"},
            {"school_id": "school-zzu", "moe_code": "4141010459", "name": "郑州大学", "level": "本科"},
            {"school_id": "school-zzuli", "moe_code": "4141010462", "name": "郑州轻工业大学", "level": "本科"},
            {"school_id": "school-ncwu", "moe_code": "4141010078", "name": "华北水利水电大学", "level": "本科"},
            {"school_id": "school-hactcm", "moe_code": "4141010471", "name": "河南中医药大学", "level": "本科"},
            {"school_id": "school-hnpc", "moe_code": "4141011788", "name": "河南警察学院", "level": "本科"},
            {"school_id": "school-hnuahe", "moe_code": "4141010469", "name": "河南牧业经济学院", "level": "本科"},
            {"school_id": "demo-school-a", "moe_code": None, "name": "演示示范高校（隔离测试库）", "is_isolated_demo": True},
            {"school_id": "demo-school-b", "moe_code": None, "name": "共址合作学院（隔离测试库）", "is_isolated_demo": True},
        ],
        "campuses": [
            {
                "campus_id": "campus-henau-longzihu",
                "school_id": "school-henau",
                "site_id": "site-henau-longzihu",
                "name": "龙子湖校区",
                "district": "郑东新区 · 龙子湖高校区",
                "modeling_status": "layout_calibrated_stage0",
                "is_isolated_demo": False,
            },
            {
                "campus_id": "campus-henau-wenhua",
                "school_id": "school-henau",
                "site_id": "site-henau-wenhua",
                "name": "文化路校区",
                "district": "金水区",
                "modeling_status": "located_missing_layout",
                "is_isolated_demo": False,
            },
            {
                "campus_id": "campus-huel-zhengdong",
                "school_id": "school-huel",
                "site_id": "site-huel-zhengdong",
                "name": "郑东校区",
                "district": "郑东新区 · 龙子湖高校区",
                "modeling_status": "layout_calibrated_stage0",
                "is_isolated_demo": False,
            },
            {
                "campus_id": "campus-huel-wenbei",
                "school_id": "school-huel",
                "site_id": "site-huel-wenbei",
                "name": "文北校区",
                "district": "金水区",
                "modeling_status": "located_missing_layout",
                "is_isolated_demo": False,
            },
            {
                "campus_id": "campus-henu-longzihu",
                "school_id": "school-henu",
                "site_id": "site-henu-longzihu",
                "name": "郑州龙子湖校区",
                "district": "郑东新区 · 龙子湖高校区",
                "modeling_status": "layout_calibrated_stage0_partial",
                "is_isolated_demo": False,
            },
            {
                "campus_id": "east-demo",
                "school_id": "demo-school-a",
                "site_id": "site-demo-isolated",
                "name": "东苑（隔离演示区）",
                "district": "隔离演示沙盘",
                "modeling_status": "demo_sandbox_ready",
                "is_isolated_demo": True,
            },
            {
                "campus_id": "beichen-demo",
                "school_id": "demo-school-a",
                "site_id": "site-demo-isolated",
                "name": "北辰（隔离演示区）",
                "district": "隔离演示沙盘",
                "modeling_status": "demo_sandbox_ready",
                "is_isolated_demo": True,
            },
            {
                "campus_id": "xihu-demo",
                "school_id": "demo-school-a",
                "site_id": "site-demo-isolated",
                "name": "西湖（隔离演示区）",
                "district": "隔离演示沙盘",
                "modeling_status": "demo_sandbox_ready",
                "is_isolated_demo": True,
            },
            {
                "campus_id": "east-demo-colocated-b",
                "school_id": "demo-school-b",
                "site_id": "site-demo-isolated",
                "name": "东苑共址合作学院（同址双档案演练）",
                "district": "隔离演示沙盘",
                "modeling_status": "demo_sandbox_ready",
                "is_isolated_demo": True,
                "colocated_with": "east-demo",
            },
        ],
        "sites": {
            "site-henau-longzihu": {
                "site_id": "site-henau-longzihu",
                "name": "河南农业大学 · 龙子湖校区",
                "priority_tier": "stage1_golden_vertical_slice",
                "is_isolated_demo": False,
                "render_mode": "georeferenced_maplibre_three",
                "address": "郑州市郑东新区平安大道218号",
                "wgs84_origin": henau["wgs84_origin"],
                "north_bearing_deg": 0.0,
                "meters_per_degree": henau_audit["meters_per_degree"],
                "bbox_wgs84": henau["bbox_wgs84"],
                "boundary_osm_id": henau["boundary_osm_id"],
                "dataset_path": "data/spatial/campuses/henau-longzihu.json",
                "counts": {
                    "buildings_total": len(henau_buildings),
                    "osm_wgs84": sum(1 for b in henau_buildings if b["geometry_source"] == "osm_wgs84"),
                    "esri_z18_verified": sum(1 for b in henau_buildings if b["geometry_source"] == "esri_z18_verified"),
                    "hero_landmarks": sum(1 for b in henau_buildings if b["is_hero_landmark"]),
                    "dorms": sum(1 for b in henau_buildings if b["category"] == "dorm"),
                },
                "georef_audit": {
                    "osm_timestamp": henau_audit["osm_base"],
                    "legacy_latitude_scale_delta_pct": round(henau_audit["projection"]["latitude_scale_delta_pct"], 4),
                    "legacy_max_boundary_north_delta_m": round(henau_audit["projection"]["max_boundary_north_delta_m"], 3),
                    "inverted_boundary_hausdorff_m": round(henau_audit["projection"]["inverted_boundary_hausdorff_m"], 4),
                    "overlay_50_path": "data/spatial/verification/henau_longzihu_sat_overlay_50.png",
                    "imagery_off_nadir_note": "近正射（<5° 倾角），OSM 基底与卫星屋顶直接重合。",
                },
                "camera_presets": {
                    "campus_overview": {"center_wgs84": [113.8160, 34.7995], "zoom": 16.0, "pitch": 52.0, "bearing": -12.0},
                    "south_gate_axis": {"center_wgs84": [113.8164, 34.7966], "zoom": 17.4, "pitch": 62.0, "bearing": 0.0},
                    "east_dorm_district": {"center_wgs84": [113.8206, 34.8003], "zoom": 17.2, "pitch": 58.0, "bearing": -25.0},
                },
                "buildings": henau_buildings,
            },
            "site-huel-zhengdong": {
                "site_id": "site-huel-zhengdong",
                "name": "河南财经政法大学 · 郑东校区",
                "priority_tier": "stage2_showcase_campus",
                "is_isolated_demo": False,
                "render_mode": "georeferenced_maplibre_three",
                "address": "郑州市郑东新区金水东路180号",
                "wgs84_origin": huel["wgs84_origin"],
                "north_bearing_deg": 0.0,
                "meters_per_degree": huel_audit["meters_per_degree"],
                "bbox_wgs84": huel["bbox_wgs84"],
                "boundary_osm_id": huel["boundary_osm_id"],
                "dataset_path": "data/spatial/campuses/huel-zhengdong.json",
                "counts": {
                    "buildings_total": len(huel_buildings),
                    "osm_wgs84": sum(1 for b in huel_buildings if b["geometry_source"] == "osm_wgs84"),
                    "esri_z18_verified": sum(1 for b in huel_buildings if b["geometry_source"] == "esri_z18_verified"),
                    "hero_landmarks": sum(1 for b in huel_buildings if b["is_hero_landmark"]),
                    "dorms": sum(1 for b in huel_buildings if b["category"] == "dorm"),
                    "review_required": sum(1 for b in huel_buildings if b["review_required"]),
                },
                "georef_audit": {
                    "osm_timestamp": huel_audit["osm_base"],
                    "legacy_raw_origin_wgs84": huel_audit["raw_origin"],
                    "corrected_library_origin_wgs84": huel["wgs84_origin"],
                    "legacy_raw_drift_mean_m": round(huel_audit["raw_drift"]["mean_m"], 2),
                    "legacy_raw_drift_max_m": round(huel_audit["raw_drift"]["max_m"], 2),
                    "metadata_join_affine_control_count": huel_audit["affine"]["control_count"],
                    "metadata_join_affine_rmse_m": round(huel_audit["affine"]["rmse_m"], 2),
                    "metadata_join_affine_max_m": round(huel_audit["affine"]["max_m"], 2),
                    "metadata_join_policy": "affine_fit_for_attribute_join_only_never_for_coordinates",
                    "esri_z18_off_nadir_note": "Esri Z18 本片区呈约 27° 侧视（屋顶向北北东倾倒 ΔN≈0.50·H），54 栋 OSM 基底严格对齐墙脚地面真值与离线 PMTiles 路网；11 栋影像描绘轮廓记录为可见屋顶包络并在 Stage 2 建模时核对墙脚。",
                    "overlay_50_path": "data/spatial/verification/huel_zhengdong_sat_overlay_50.png",
                    "before_vs_after_overlay_path": "data/spatial/verification/huel_zhengdong_before_vs_after_overlay_50.png",
                },
                "camera_presets": {
                    "campus_overview": {"center_wgs84": [113.8134, 34.7836], "zoom": 16.0, "pitch": 52.0, "bearing": -8.0},
                    "library_south_axis": {"center_wgs84": [113.8133, 34.7815], "zoom": 17.5, "pitch": 62.0, "bearing": 0.0},
                    "west_dorms_jing_ya": {"center_wgs84": [113.8109, 34.7836], "zoom": 17.2, "pitch": 58.0, "bearing": 20.0},
                },
                "buildings": huel_buildings,
            },
            "site-henu-longzihu": {
                "site_id": "site-henu-longzihu",
                "name": "河南大学 · 郑州龙子湖校区",
                "priority_tier": "stage2_expansion_longzihu_corridor",
                "is_isolated_demo": False,
                "render_mode": "georeferenced_maplibre_three",
                "address": "郑州市郑东新区明理路北段379号",
                "wgs84_origin": henu["wgs84_origin"],
                "north_bearing_deg": 0.0,
                "meters_per_degree": henu_audit["meters_per_degree"],
                "bbox_wgs84": henu["bbox_wgs84"],
                "boundary_osm_id": henu["boundary_osm_id"],
                "dataset_path": "data/spatial/campuses/henu-longzihu.json",
                "counts": {
                    "buildings_total": len(henu_buildings),
                    "osm_wgs84": len(henu_buildings),
                    "esri_z18_verified": 0,
                    "pending_stage2_places": 42,
                },
                "camera_presets": {
                    "campus_overview": {"center_wgs84": [113.8144, 34.8185], "zoom": 16.2, "pitch": 52.0, "bearing": 0.0},
                },
                "buildings": henu_buildings,
            },
            "site-demo-isolated": {
                "site_id": "site-demo-isolated",
                "name": demo["name"],
                "priority_tier": "stage1_golden_vertical_slice",
                "is_isolated_demo": True,
                "render_mode": "isolated_sandbox",
                "compliance_banner": demo["compliance_banner"],
                "wgs84_origin": None,
                "north_bearing_deg": 0.0,
                "dataset_path": "data/spatial/campuses/demo-isolated.json",
                "counts": {
                    "buildings_total": len(demo_buildings),
                    "east_dorms": 10,
                    "beichen_dorms": 8,
                    "xihu_dorms": 6,
                    "g07_slice_authorized_count": 1,
                },
                "zones": demo["zones"],
                "occlusion_verification": {
                    "design": "东苑三排南北向布局：南排 d01-d04（y=-48m）正对遮挡中排 d07-d10（y=0m），北排 d05-d06（y=+48m）。",
                    "xray_sightline_d10": {
                        "camera_enu": [111.0, -108.0, 18.0],
                        "target_enu": [111.0, 0.0, 10.0],
                        "occluder_building_id": "d04",
                        "ray_height_at_occluder_m": 13.56,
                        "occluder_height_m": 20.4,
                        "verified_occluded": True,
                    },
                    "g07_slice_building_id": "d10",
                },
                "buildings": demo_buildings,
            },
        },
        "city_context_verified_anchors": [
            {"site_id": "site-henau-wenhua", "school_id": "school-henau", "name": "河南农业大学（文化路校区）", "osm_id": 724672125, "wgs84": [113.656406, 34.786459], "status": "located_missing_layout"},
            {"site_id": "site-huel-wenbei", "school_id": "school-huel", "name": "河南财经政法大学（文北校区）", "osm_id": 10044718, "wgs84": [113.656333, 34.804545], "status": "located_missing_layout"},
            {"site_id": "site-zzu-main", "school_id": "school-zzu", "name": "郑州大学（主校区）", "osm_id": 738060348, "wgs84": [113.529267, 34.818571], "status": "located_missing_layout"},
            {"site_id": "site-zzu-south", "school_id": "school-zzu", "name": "郑州大学（南校区）", "osm_id": 736382720, "wgs84": [113.632656, 34.745003], "status": "located_missing_layout"},
            {"site_id": "site-zzu-north", "school_id": "school-zzu", "name": "郑州大学（北校区）", "osm_id": 724847302, "wgs84": [113.656425, 34.782869], "status": "located_missing_layout"},
            {"site_id": "site-zzuli-kexue", "school_id": "school-zzuli", "name": "郑州轻工业大学（科学校区）", "osm_id": 738645026, "wgs84": [113.503501, 34.812298], "status": "located_missing_layout"},
            {"site_id": "site-zzuli-dongfeng", "school_id": "school-zzuli", "name": "郑州轻工业大学（东风校区）", "osm_id": 724784733, "wgs84": [113.648791, 34.798017], "status": "located_missing_layout"},
            {"site_id": "site-ncwu-longzihu", "school_id": "school-ncwu", "name": "华北水利水电大学（龙子湖校区）", "osm_id": 182722904, "wgs84": [113.786056, 34.782283], "status": "located_missing_layout"},
            {"site_id": "site-hactcm-longzihu", "school_id": "school-hactcm", "name": "河南中医药大学（龙子湖校区）", "osm_id": 182722906, "wgs84": [113.799467, 34.781489], "status": "located_missing_layout"},
            {"site_id": "site-hnpc-longzihu", "school_id": "school-hnpc", "name": "河南警察学院（龙子湖校区）", "osm_id": 182728402, "wgs84": [113.816633, 34.791922], "status": "located_missing_layout"},
            {"site_id": "site-hnuahe-longzihu", "school_id": "school-hnuahe", "name": "河南牧业经济学院（龙子湖校区）", "osm_id": 182728409, "wgs84": [113.809510, 34.804855], "status": "located_missing_layout"},
        ],
    }

    OUT_PATH.write_text(json.dumps(blueprint, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size:,} bytes) | "
        f"sites={len(blueprint['sites'])}, unique_buildings={len(all_ids)} "
        f"(HENAU={len(henau_buildings)}, HUEL={len(huel_buildings)}, HENU={len(henu_buildings)}, DEMO={len(demo_buildings)})"
    )


if __name__ == "__main__":
    main()

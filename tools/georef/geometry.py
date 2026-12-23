"""Shared campus geometry. Coordinate arrays are always lon/lat or east/north."""

import math
import re

from fetch import CACHE, SITES, load, lonlat, osm_path
from shapely.affinity import affine_transform
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, polygonize, unary_union
from traces import GRID, HUEL_SE_WALL_TANGENT_PX

ORIGIN = {"henau": (113.816, 34.7995), "huel": (113.813338, 34.782387), "henu": (113.8144, 34.8185)}


def radii(lat):
    a, e2, phi = 6378137.0, 0.00669437999014, math.radians(lat)
    w = 1 - e2 * math.sin(phi) ** 2
    return (math.radians(a * math.cos(phi) / math.sqrt(w)), math.radians(a * (1 - e2) / w**1.5))


def parts(g, kind="Polygon"):
    if g.is_empty:
        return
    if g.geom_type == kind:
        yield g
    elif hasattr(g, "geoms"):
        for part in g.geoms:
            yield from parts(part, kind)


def line(element):
    return LineString([(p["lon"], p["lat"]) for p in element["geometry"]])


def polygons(e):
    if e["type"] == "way":
        if line(e).is_closed:
            yield Polygon(line(e))
        return
    if e["type"] == "relation" and e["tags"].get("type") == "multipolygon":

        def rings(inner):
            segments = [
                line(m) for m in e["members"] if m["type"] == "way" and (m["role"] == "inner") == inner
            ]
            if not segments:
                return []
            merged = linemerge(segments)
            if any(not part.is_closed for part in parts(merged, "LineString")):
                raise ValueError(f"Incomplete relation {e['id']}")
            return list(polygonize(merged))

        yield from parts(unary_union(rings(False)).difference(unary_union(rings(True))))


def number(raw):
    if raw is not None and re.fullmatch(r"\d+(?:\.\d+)?(?: m)?", str(raw)):
        return float(str(raw).split()[0])


class Campus:
    def __init__(self, site):
        self.site = site
        self.code = site.split("-")[0]
        self.origin = ORIGIN[self.code]
        self.sx, self.sy = radii(self.origin[1])
        self.osm = load(osm_path(site))
        self.elements = self.osm["elements"]
        self.boundary_id, bbox = SITES[site]
        boundary = next(e for e in self.elements if e["type"] == "way" and e["id"] == self.boundary_id)
        raw_bound = Polygon(line(boundary))
        self.bound = raw_bound
        boundary_source = "osm_wgs84"
        boundary_se_fix = None
        if site == "huel-zhengdong":
            coords = list(raw_bound.exterior.coords)
            u, v = GRID["huel"]
            tx, ty = HUEL_SE_WALL_TANGENT_PX
            tangent_wgs84 = lonlat(u + tx / 256.0, v + ty / 256.0)
            # Replace OSM inward-bowed vertices v11..v15 (between SE curve v10 and East Gate v16)
            fixed_coords = coords[:11] + [tangent_wgs84] + coords[16:]
            self.bound = Polygon(fixed_coords)
            boundary_source = "osm_wgs84_with_esri_z18_se_wall_fix"
            boundary_se_fix = dict(
                replaced_osm_indices=[11, 12, 13, 14, 15],
                replaced_osm_coords_wgs84=[list(c) for c in coords[11:16]],
                tangent_px=[tx, ty],
                tangent_wgs84=list(tangent_wgs84),
                reason="OSM way/182722916 bowed ~40-55m inward across SE campus nursery; Esri Z18 confirms dead-straight east wall from East Gate (v16) to SE corner tangent.",
            )
        self.local = self.enu(self.bound)
        self.audit = dict(
            origin=self.origin,
            query_bbox_s_w_n_e=bbox,
            bbox_wgs84=self.bound.bounds,
            meters_per_degree=[self.sx, self.sy],
            osm_base=self.osm["osm3s"]["timestamp_osm_base"],
            boundary_source=boundary_source,
            boundary_se_fix=boundary_se_fix,
            perimeter_review=[],
            road_contacts=[],
            water_conflicts=[],
            overlaps=[],
            manual_review=[],
        )
        if self.code in GRID:
            meta = load(CACHE / f"esri_z18_{self.code}.json")
            if (meta["x_min"], meta["y_min"]) != GRID[self.code] or meta["zoom"] != 18:
                raise ValueError("Tile grid changed. Review traces before regenerating.")
            self.audit["imagery"] = meta
        self.data = dict(
            schema_version="1.0.0",
            site_id=site,
            campus_id=site,
            school_id=self.code,
            name=boundary["tags"]["name"],
            origin=self.origin,
            wgs84_origin=self.origin,
            crs="EPSG:4326",
            coordinate_frame="local_enu_meters_x_east_y_north_z_up",
            north_bearing_deg=0,
            bbox_wgs84=self.bound.bounds,
            boundary_osm_id=self.boundary_id,
            **self.coords(self.bound, "boundary"),
            buildings=[],
            roads=[],
            waterbodies=[],
            sports=[],
            gates=[],
            attribution="© OpenStreetMap contributors (ODbL)"
            + (" · Esri World Imagery Z18" if self.code in GRID else ""),
        )
        self.features = {}
        self.read_osm()

    def enu(self, g):
        return affine_transform(
            g, [self.sx, 0, 0, self.sy, -self.sx * self.origin[0], -self.sy * self.origin[1]]
        )

    def coords(self, p, key="footprint"):
        q = self.enu(p)
        d = {key + "_wgs84": list(p.exterior.coords), key + "_enu": list(q.exterior.coords)}
        if p.interiors:
            d.update(
                holes_wgs84=[list(r.coords) for r in p.interiors],
                holes_enu=[list(r.coords) for r in q.interiors],
            )
        return d

    def read_osm(self):
        members = {
            m["ref"]
            for e in self.elements
            if e["type"] == "relation" and "building" in e.get("tags", {})
            for m in e["members"]
            if m["type"] == "way" and m["role"] != "inner"
        }
        for e in self.elements:
            t = e.get("tags", {})
            base = dict(
                osm_id=e["id"], osm_type=e["type"], name=t.get("name", ""), geometry_source="osm_wgs84"
            )
            if e["type"] == "node":
                g = Point(e["lon"], e["lat"])
                if ("gate" in t.get("barrier", "") or "entrance" in t) and self.local.distance(
                    self.enu(g)
                ) < 15:
                    self.data["gates"].append(
                        dict(**base, point_wgs84=g.coords[0], point_enu=self.enu(g).coords[0])
                    )
                continue
            if e["type"] == "way" and "highway" in t:
                for road in parts(line(e).intersection(self.bound), "LineString"):
                    self.data["roads"].append(
                        dict(
                            **base,
                            highway=t["highway"],
                            path_wgs84=list(road.coords),
                            path_enu=list(self.enu(road).coords),
                        )
                    )
            if t.get("building", "no") != "no":
                if e["type"] == "way" and e["id"] in members:
                    continue
                for j, p in enumerate(polygons(e)):
                    if self.bound.covers(p):
                        key = e["id"] if e["type"] == "way" else f"relation-{e['id']}-{j + 1}"
                        self.features[key] = (p, t)
                    elif self.local.distance(self.enu(p)) <= 15:
                        self.audit["perimeter_review"].append(
                            dict(
                                **base,
                                distance_m=self.local.distance(self.enu(p)),
                                reason="not wholly within campus, no confirmed gate",
                                **self.coords(p),
                            )
                        )
            elif t.get("natural") == "water" or "water" in t or t.get("waterway") == "riverbank":
                for p in polygons(e):
                    for q in parts(p.intersection(self.bound)):
                        self.data["waterbodies"].append(dict(**base, **self.coords(q)))
            elif "leisure" in t:
                for p in polygons(e):
                    for q in parts(p.intersection(self.bound)):
                        self.data["sports"].append(
                            dict(**base, kind=t["leisure"], sport=t.get("sport"), **self.coords(q))
                        )
        self.audit["osm_buildings_inside"] = len(self.features)

    def add(self, key, name, category, hero=False, levels=None, height=None, poly=None, **extra):
        is_osm = poly is None
        if is_osm:
            poly, t = self.features[key]
        else:
            t = {}
        levels = number(t.get("building:levels")) or levels
        measured = number(t.get("height"))
        source = (
            "osm_measured" if measured else "assumed" if height or not levels else "estimated_from_levels"
        )
        height = measured or height or (levels * 3.6 if levels else 10.8)
        loc = self.enu(poly)
        if not poly.is_valid or not loc.is_valid or loc.area <= 0 or not self.bound.covers(poly):
            raise ValueError((key, loc.bounds, "invalid geometry or outside boundary"))
        obj = dict(
            building_id=f"{self.code}-" + (key if str(key).startswith("dorm-") else f"bldg-{key}"),
            osm_id=(int(str(key).split("-")[1]) if str(key).startswith("relation-") else key)
            if is_osm
            else None,
            osm_type=("relation" if str(key).startswith("relation-") else "way") if is_osm else None,
            name=name,
            category=category,
            is_hero_landmark=hero,
            levels=levels,
            height_m=height,
            height_source=source,
            geometry_source="osm_wgs84" if is_osm else "esri_z18_verified",
            centroid_wgs84=poly.centroid.coords[0],
            centroid_enu=loc.centroid.coords[0],
            area_m2=loc.area,
            **self.coords(poly),
            **extra,
        )
        if t.get("name"):
            obj["osm_name"] = t["name"]
        self.data["buildings"].append(obj)
        return obj

    def validate(self):
        rows = self.data["buildings"]
        assert len({r["building_id"] for r in rows}) == len(rows)
        buildings = {}
        for r in rows:
            key = r["building_id"]
            p = Polygon(r["footprint_enu"], r.get("holes_enu"))
            for other, q in buildings.items():
                area = p.intersection(q).area
                if area > 0.01:
                    self.audit["overlaps"].append([other, key, area])
            buildings[key] = p
            for w in self.data["waterbodies"]:
                area = p.intersection(Polygon(w["footprint_enu"], w.get("holes_enu"))).area
                if area > 0.01:
                    self.audit["water_conflicts"].append([key, w["name"], area])
            for road in self.data["roads"]:
                length = p.intersection(LineString(road["path_enu"])).length
                if length > 0.01:
                    self.audit["road_contacts"].append(
                        dict(building_id=key, road_osm_id=road["osm_id"], length_m=length)
                    )
        self.audit["counts"] = dict(
            total=len(rows),
            dorms=sum(r["category"] == "dorm" for r in rows),
            landmarks=sum(r["is_hero_landmark"] for r in rows),
            matched=sum(bool(r.get("metadata_id")) for r in rows),
            osm_wgs84=sum(r["geometry_source"] == "osm_wgs84" for r in rows),
            esri_z18_verified=sum(r["geometry_source"] == "esri_z18_verified" for r in rows),
            waterbodies=len(self.data["waterbodies"]),
            sports=len(self.data["sports"]),
            road_segments=len(self.data["roads"]),
            invalid=0,
            outside_campus=0,
        )

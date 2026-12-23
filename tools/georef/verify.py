"""Offline, independent output checks against the cached Overpass snapshot."""

from math import cos, dist, isfinite, log, pi, radians, tan

from fetch import OUT, SITES, SRC, load, lonlat, osm_path, tile
from geometry import radii
from PIL import Image
from shapely.geometry import Polygon


def check():
    report = load(OUT / "verification/georef_audit_report.json")["campuses"]
    for site in SITES:
        data = load(OUT / f"campuses/{site}.json")
        audit = report[site]
        rows = data["buildings"]
        boundary = Polygon(data["boundary_wgs84"])
        lon, lat = data["origin"]
        sx, sy = radii(lat)
        raw = {
            e["id"]: [(v["lon"], v["lat"]) for v in e["geometry"]]
            for e in load(osm_path(site))["elements"]
            if e["type"] == "way" and e.get("tags", {}).get("building") and "geometry" in e
        }
        expected = {i for i, ring in raw.items() if boundary.covers(Polygon(ring))}
        actual = set()
        assert len(rows) == len({r["building_id"] for r in rows}) == audit["counts"]["total"]
        assert not audit["overlaps"] and not audit["water_conflicts"]
        for contact in audit["road_contacts"]:
            assert any(r["building_id"] == contact["building_id"] and r["category"] == "gate" for r in rows)
        for r in rows + data.get("osm_parent_footprints", []):
            p = Polygon(r["footprint_wgs84"], r.get("holes_wgs84"))
            q = Polygon(r["footprint_enu"], r.get("holes_enu"))
            assert p.is_valid and q.is_valid and q.area > 0 and boundary.covers(p)
            if r["osm_id"] is not None and r.get("osm_type", "way") == "way":
                actual.add(r["osm_id"])
                assert list(p.exterior.coords) == raw[r["osm_id"]]
            for (x, y), local in zip(p.exterior.coords, q.exterior.coords, strict=True):
                assert all(map(isfinite, (x, y, *local)))
                assert dist(local, ((x - lon) * sx, (y - lat) * sy)) < 1e-6
                u, v = tile(x, y)
                phi = radians(y)
                assert abs(v - 2**17 * (1 - log(tan(phi) + 1 / cos(phi)) / pi)) < 1e-8
                assert dist(lonlat(u, v), (x, y)) < 1e-10
            for photo in r.get("realphotos", []):
                assert photo["kind"] == "real" and (SRC / site / photo["src"]).is_file()
        assert actual == expected, (site, expected - actual, actual - expected)
        print(site, len(rows), "valid footprints,", len(actual), "exact OSM rings")
    for name, size in [
        ("henau_longzihu_sat", (2870, 3375)),
        ("huel_zhengdong_sat", (2750, 3405)),
        ("huel_zhengdong_before_vs_after", (4352, 3825)),
    ]:
        with Image.open(OUT / f"verification/{name}_overlay_50.png") as im:
            assert im.size == size and im.format == "PNG"
            im.load()
            assert all(hi - lo > 180 for lo, hi in im.getextrema())
            print(name, im.size, "OK")


if __name__ == "__main__":
    check()

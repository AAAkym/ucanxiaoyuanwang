"""Ground polygons shared by export and tree placement validation."""

import itertools
import math
import random

from shapely import (
    LineString,
    Polygon,
    box,
    contains_xy,
    get_parts,
    orient_polygons,
    prepare,
    union_all,
)
from shapely.geometry import Point

# HUEL south axis, Esri Z18. The surveyed avenue is wider than the generic
# route buffer. Its east sidewalk stops just short of the inner tree row.
MINGDE_X = 5.7
MINGDE_AVENUE = box(MINGDE_X - 10.8, -380, MINGDE_X + 10.8, -239)
MINGDE_APPROACH = MINGDE_AVENUE | box(-46, -249, 56, -239)
MINGDE_SQUARE = box(-46, -239, 56, -208)
MINGDE_GARDEN = Point(MINGDE_X, -162).buffer(21.5, quad_segs=24)
MINGDE_PAVING = MINGDE_SQUARE | box(-12, -208, 23.4, -172) | MINGDE_GARDEN

# Both main doors open to the road on the north at the two outer notches.
# The paved strip on the opposite, Mingde side is a separate walk.
TEACHING_COURTS = union_all([
    box(-130, -134, -106, -97), box(-150, -109, -128, -97),
    box(119, -136, 144, -95), box(142, -106, 157, -95),
])
HUEL_FORECOURTS = union_all([
    TEACHING_COURTS,
    box(-59, -169, 61, -155),
    box(-59, -158, -46, -137),
    box(48, -158, 61, -139),
    Polygon([(-162, 324), (-169, 310), (-145, 282), (-111, 271), (-99, 292)]),
    Polygon([(224, 405), (224, 397), (249, 384), (304, 381), (304, 397)]),
    box(-136, -347, -105, -331),
])


class Site:
    def __init__(self, data):
        self.site_id = data["site_id"].removeprefix("site-")
        self.demo = bool(data.get("is_isolated_demo"))
        self.rows = data["buildings"]
        self.blocks = [orient_polygons(Polygon(b["footprint_enu"])) for b in self.rows]
        self.gate_buildings = union_all(
            [p for p, b in zip(self.blocks, self.rows) if b["category"] == "gate"]
        )
        self.north_gate = next(
            (p for p, b in zip(self.blocks, self.rows) if b["name"] == "北门"), None
        )
        self.gates = [Polygon(g["footprint_enu"]) for g in data.get("gates", [])]
        self.structures = union_all(self.blocks + self.gates)
        self.entrances = []
        for poly in self.blocks:
            coords = list(poly.exterior.coords)
            a, b = max(
                itertools.pairwise(coords),
                key=lambda e: math.dist(*e) + 0.45 * (e[1][0] - e[0][0]),
            )
            length = math.dist(a, b)
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            nx, ny = (b[1] - a[1]) / length, (a[0] - b[0]) / length
            self.entrances.append(LineString([(x, y), (x + nx * 4, y + ny * 4)]))
        self.entries = union_all(
            [e.buffer(4.7, cap_style="flat") for e in self.entrances]
        )
        if self.demo:
            context = data["context_features"]
            routes = context["campus_ring_roads_enu"]
            self.bound = box(-445, -146, 505, 169)
            self.water = Polygon(context["west_lake_pond_enu"])
            self.fields = [Polygon(context["east_athletic_field_enu"])]
            self.kinds = ["stadium"]
            # The two outer zones straddle the surveyed demonstration grid.
            # Bypass occupied runs through the gaps between the two dorm rows.
            routes = routes + [
                [(-430, -5), (-165, -5)],
                [(165, -6), (490, -6)],
                [(-430, 67), (490, 67)],
                [(-430, -76), (-430, 67)],
                [(490, -76), (490, 67)],
            ]
        else:
            self.bound = Polygon(data["boundary_enu"])
            routes = [r["path_enu"] for r in data["roads"]]
            self.water = union_all(
                [
                    Polygon(w["footprint_enu"], w.get("holes_enu"))
                    for w in data["waterbodies"]
                ]
            )
            self.fields = [Polygon(s["footprint_enu"]) for s in data["sports"]]
            self.kinds = [
                "stadium"
                if s["kind"] == "stadium" or s.get("name") == "田径场"
                else s.get("sport") or "basketball"
                for s in data["sports"]
            ]
        self.sports = union_all(self.fields)
        self.routes = [LineString(r) for r in routes]
        self.reserve = union_all([r.buffer(3.6, quad_segs=3) for r in self.routes])
        self.banks = self.water.buffer(0.50, join_style="mitre") - self.water
        dry = self.bound - union_all([self.water, self.banks, self.sports])
        edge = self.structures.buffer(1.0, join_style="mitre")
        self.aprons = (edge - self.structures) & dry
        self.roads = (self.reserve & dry) - union_all(
            [edge.buffer(0.6, quad_segs=1), self.entries]
        )
        if self.site_id == "huel-zhengdong":
            self.roads |= MINGDE_APPROACH
        self.curbs = (self.roads.buffer(0.22, quad_segs=2) - self.roads) & (dry - edge)
        self.walks = (self.roads.buffer(1.82, quad_segs=2) & dry) - union_all(
            [self.roads, self.curbs, edge]
        )
        available = dry - union_all([self.roads, self.walks, self.curbs, edge])
        self.plazas = (
            self.structures.buffer(5.5 if self.demo else 3.6, join_style="mitre")
            | self.water.buffer(2.4, quad_segs=2)
        ) & available
        self.terraces = self.structures.buffer(3.1, join_style="mitre") & self.plazas
        # Cut after constructing the curb offsets so the roads meet stone
        # without a curb across the carriageway. Gate paving runs under the
        # arches and continues past the surveyed boundary at both south gates.
        self.ceremonial, tree_free = self.landmark_zones()
        if not self.ceremonial.is_empty:
            self.plazas |= self.ceremonial
        if self.site_id == "huel-zhengdong":
            self.ceremonial |= MINGDE_PAVING
        if not self.ceremonial.is_empty:
            self.roads -= self.ceremonial
            self.curbs -= self.ceremonial
            self.walks -= self.ceremonial
            self.aprons -= self.ceremonial
            self.terraces -= self.ceremonial
        porticos = union_all(
            [
                p.buffer(12.5)
                for p, b in zip(self.blocks, data["buildings"])
                if b.get("is_hero_landmark")
            ]
        )
        # All trunk positions clear paved surfaces. Extra setbacks accommodate
        # the foliage.ts cards, entry canopies, and the library's flared roof.
        # Keep the Z18 peak catalogue and mound random stream stable when
        # adding a local exclusion. Apply the surveyed axis to final sites only.
        self.survey_area = self.bound.buffer(-6) - union_all(
            [
                self.structures.buffer(6.2),
                self.entries.buffer(5.8),
                self.plazas.buffer(1.1),
                porticos,
                # Even the outer corners of the tilted willow cards in
                # foliage.ts reach just over 8 m at maximum scale (1.95).
                tree_free.buffer(8.1),
                self.reserve.buffer(3.2),
                self.water.buffer(3.7),
                self.sports.buffer(2.5),
            ]
        )
        self.allowed = self.survey_area
        if self.site_id == "huel-zhengdong":
            # Clip against existing curbs, road edges and plinths. Apply
            # after survey_area so rebuilding leaves the tree survey intact.
            courts = HUEL_FORECOURTS & available
            self.plazas |= MINGDE_PAVING | courts
            # Bring the two ramps down flush with the forecourt paving.
            self.terraces -= TEACHING_COURTS
            self.allowed -= union_all(
                [
                    courts.buffer(1.1),
                    box(-22, -242, 34, -142).buffer(8.1),
                    MINGDE_SQUARE.buffer(1.1),
                    MINGDE_APPROACH.buffer(2.9),
                    # Hongyi cascade and summit. Keep the initial peak order
                    # and relocate only trees occluding the water or pavilion.
                    box(-5, 248, 11, 266).buffer(2.2),
                ]
            )
        prepare(self.survey_area)
        prepare(self.allowed)

    def south_frontage(self):
        # South apron tie point and slope of the southern boundary in ENU.
        if self.site_id == "huel-zhengdong":
            return MINGDE_X, -432, 0.0
        if self.site_id == "henau-longzihu":
            return 73, -448, 140 / 1127
        return None

    def landmark_zones(self):
        """Surveyed plaza surfaces and clear approaches, in campus ENU metres."""
        paving = Polygon()
        clear = [self.gate_buildings.buffer(28)]
        if self.site_id == "huel-zhengdong":
            south = box(-46, -432, 46, -380)
            # The separately mapped east wing projects beyond this rectangle.
            # Fill its existing apron all the way under the replacement mesh.
            for wing in self.gates:
                if wing.intersects(south):
                    south |= wing.buffer(3.6, join_style="mitre") & self.bound
            dingxin = box(48, 335, 132, 408)
            # Follow the diagonal road edge instead of leaving a tapered lane.
            north_edge = box(48, 408, 132, 414) & self.reserve
            paving = union_all(
                [
                    south,
                    box(-42, -62, 42, -32),  # Boya Plaza
                    (dingxin | north_edge) - self.structures,
                ]
            )
            clear.extend(
                [
                    box(-48, -438, 48, -372),
                    box(-38, -62, 38, -28),  # Library stairs
                    dingxin,
                    box(188, -105, 208, 5),  # Zhixing west entrance
                ]
            )
        elif self.site_id == "henau-longzihu":
            # Finish the last sliver of the western lane at the angled street
            # edge. Both surveyed lanes terminate here at the campus boundary.
            paving = box(50, -445, 96, -392) | (box(50, -450, 96, -445) & self.bound)
            if self.north_gate is not None:
                # Join both approaches beneath the open north gate arches.
                paving |= self.north_gate.buffer(4, join_style="mitre")
            clear.extend(
                [
                    box(46, -450, 100, -382),
                    box(56, 220, 92, 245),  # Library portico
                    box(-32, 464, 36, 492),  # Yinglin stairs
                ]
            )
        return paving, union_all(clear)


def source_trees(data, legacy):
    # Invert the legacy local projection before applying the Stage 0 ellipsoid.
    lon, lat = data["wgs84_origin"]
    assert (legacy["meta"]["originLon"], legacy["meta"]["originLat"]) == (lon, lat)
    phi = math.radians(lat)
    e2 = 0.00669437999014
    den = 1 - e2 * math.sin(phi) ** 2
    sx = math.radians(6378137 * math.cos(phi) / math.sqrt(den))
    sy = math.radians(6378137 * (1 - e2) / den**1.5)
    for x, y, scale, kind in legacy["trees"]:
        lng = lon + x / (111320 * math.cos(phi))
        latitude = lat + y / 110540
        yield (lng - lon) * sx, (latitude - lat) * sy, scale, kind


def rings(shape):
    for poly in get_parts(shape):
        if isinstance(poly, Polygon):
            yield poly.exterior
            yield from poly.interiors


def mounds(site):
    """Disjoint irregular outlines. The two uphill rings are built in landscape."""
    rng = random.Random(25991)
    x, y, X, Y = site.bound.bounds
    occupied = []
    for _ in range(4500):
        p = Point(rng.uniform(x, X), rng.uniform(y, Y))
        if not site.survey_area.contains(p):
            continue
        r = rng.uniform(12, 44)
        d = rng.uniform(0.36, 0.87)
        angle = rng.uniform(0, math.pi)
        c, s = math.cos(angle), math.sin(angle)
        outline = []
        phase = rng.uniform(0, math.tau)
        for i in range(24):
            t = math.tau * i / 24
            k = r * (
                1 + 0.16 * math.sin(3 * t + phase) + 0.09 * math.cos(5 * t - phase)
            )
            u, v = k * math.cos(t), k * d * math.sin(t)
            outline.append((p.x + c * u - s * v, p.y + s * u + c * v))
        poly = Polygon(outline)
        if not site.survey_area.contains(poly) or any(
            poly.intersects(other) for other in occupied
        ):
            continue
        occupied.append(poly)
        top = rng.uniform(0.23, 0.42)
        if site.allowed.contains(poly):
            yield (p.x, p.y), outline, top
        if len(occupied) >= (64 if site.demo else 175):
            break


def trees(site, data, legacy):
    if not site.demo:
        from extract_z18_trees import Survey

        return Survey(site, data, legacy).trees()

    # The isolated demo has no geographic origin or imagery. Preserve its
    # deterministic lake edge, avenue rows and clustered groves.
    rng = random.Random(18491)
    result = []
    target = 420
    cells = {}
    shore = site.water.boundary

    def add(x, y):
        x, y = round(x, 3), round(y, 3)
        if not contains_xy(site.allowed, x, y):
            return
        willow = Point(x, y).distance(shore) < 11
        height = round(rng.uniform(1.35, 1.95), 3)
        radius = (3 if willow else 2.8) * height
        i, j = math.floor(x / 12), math.floor(y / 12)
        for a in range(i - 1, i + 2):
            for b in range(j - 1, j + 2):
                if any(
                    (x - u) ** 2 + (y - v) ** 2 < (radius + r) ** 2
                    for u, v, r in cells.get((a, b), ())
                ):
                    return
        cells.setdefault((i, j), []).append((x, y, radius))
        result.append(
            {
                "x": x,
                "y": 0.06,
                "z": -y,
                "scale": height,
                "rotY": round(rng.random() * math.tau, 4) % math.tau,
                "species": "willow"
                if willow
                else "autumn"
                if rng.random() < 0.13
                else "camphor",
            }
        )

    for ring in rings(site.water.buffer(7.0, quad_segs=3)):
        for i in range(int(ring.length / 13)):
            p = ring.interpolate((i + 0.5) * 13)
            add(p.x, p.y)
    samples = []
    for route in site.routes:
        for offset in (-8.85, 8.85):
            for walk in get_parts(route.offset_curve(offset)):
                for i in range(int(walk.length / 11.6)):
                    p = walk.interpolate((i + 0.5) * 11.6)
                    samples.append(
                        (p.x + rng.uniform(-0.24, 0.24), p.y + rng.uniform(-0.24, 0.24))
                    )
    rng.shuffle(samples)
    for pt in samples:
        add(*pt)
        if len(result) >= target * 0.60:
            break
    # Irregular grove edges, then infill only if a small remnant is left.
    x, y, X, Y = site.bound.bounds
    for _ in range(4500):
        u, v = rng.uniform(x, X), rng.uniform(y, Y)
        if not contains_xy(site.allowed, u, v):
            continue
        for _ in range(18):
            if len(result) == target:
                return result
            add(rng.gauss(u, 21), rng.gauss(v, 21))
    raise ValueError(f"Tree placement exhausted at {len(result)}")

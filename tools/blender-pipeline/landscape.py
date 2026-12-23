"""Layered ENU ground, shorelines, road markings and non-pickable street furniture."""

import itertools
import json
import math

from mathutils import Vector
from shapely import (
    LineString,
    Point,
    Polygon,
    STRtree,
    box,
    contains_xy,
    get_parts,
    line_merge,
    prepare,
    union_all,
)
from shapely.affinity import rotate, translate

from common import OUT, Model
from materials import (
    ASPHALT,
    BANK,
    COURT,
    CURB,
    EQUIP,
    FLAG_RED,
    GRAY,
    LAWN,
    MEADOW,
    PLAZA,
    PLINTH,
    STEEL,
    SWATCHES,
    TRACK,
    TRIM,
    TURF,
    WATER,
    linear,
)
from terrain import MINGDE_AVENUE, MINGDE_GARDEN, MINGDE_X, Site, mounds, rings, trees

PLAZA_HEIGHT = 0.18


def pitch(w, d):
    def outline(p):
        return p.exterior.buffer(0.085, join_style="mitre")

    return [
        outline(box(-w, -d, w, d)),
        outline(Point(0, 0).buffer(w * 0.25, quad_segs=7)),
        box(-w, -0.085, w, 0.085),
        outline(box(-0.54 * w, -d, 0.54 * w, -d * 0.72)),
        outline(box(-0.54 * w, d * 0.72, 0.54 * w, d)),
    ]


def sports(g, site):
    for poly, kind in zip(site.fields, site.kinds):
        a, b, c = list(poly.minimum_rotated_rectangle.exterior.coords)[:3]
        if math.dist(a, b) > math.dist(b, c):
            a, b = b, c
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        x, y, X, Y = rotate(poly, -angle, (0, 0), use_radians=True).bounds
        w, d = X - x, Y - y

        def to_site(shape, x=x, y=y, X=X, Y=Y, angle=angle, poly=poly):
            return (
                rotate(
                    translate(shape, (x + X) / 2, (y + Y) / 2),
                    angle,
                    (0, 0),
                    use_radians=True,
                )
                & poly
            )

        if kind == "stadium":
            r = w * 0.465
            length = d * 0.48 - r
            axis = LineString([(0, -length), (0, length)])
            inner = r - 8.5
            g.surface(TURF, poly, 0.08)
            g.surface(TRACK, to_site(axis.buffer(r) - axis.buffer(inner)), 0.10)
            lines = [
                axis.buffer(inner + j * 1.4).exterior.buffer(0.068, join_style="mitre")
                for j in range(7)
            ]
            # Huel already has a calibrated soccer pitch inside its stadium.
            if not any(p.within(poly) and p != poly for p in site.fields):
                lines.extend(
                    pitch(inner * 0.79, min(length + inner * 0.54, inner * 1.53))
                )
        elif kind == "basketball":
            g.surface(COURT, poly, 0.09)
            lines = []
            nx, ny = max(1, int(w / 17)), max(1, int(d / 29))
            for j in range(nx):
                for k in range(ny):
                    u, v = (j + 0.5) * w / nx - w / 2, (k + 0.5) * d / ny - d / 2
                    lines.extend(translate(p, u, v) for p in pitch(7.5, 13.4))
        else:
            g.surface(TURF, poly, 0.11)
            lines = pitch(w * 0.46, d * 0.47)
        g.surface(TRIM, to_site(union_all(lines)), 0.13)


def lawns(g, site):
    # Cut out asphalt and the full lake, retaining the islands. Raised paving
    # covers the tiny overlap at the outer edge of the cuts after Draco decoding.
    ground = site.bound - union_all(
        [site.water, site.roads.buffer(0.08, quad_segs=1), site.ceremonial]
    )
    border = ground - site.bound.buffer(-3.0, join_style="mitre")
    holes = []
    for (x, y), outline, top in mounds(site):
        holes.append(Polygon(outline))
        middle = [
            (x + (u - x) * 0.36, y + (v - y) * 0.36, 0.06 + (top - 0.06) * 0.75)
            for u, v in outline
        ]
        for j, p in enumerate(outline):
            g.face(LAWN, (*outline[j - 1], 0.06), (*p, 0.06), middle[j], middle[j - 1])
            g.face(MEADOW, middle[j - 1], middle[j], (x, y, top))
    g.surface(LAWN, ground - union_all([border, *holes]), 0.06)
    g.surface(MEADOW, border, 0.06)
    # Interpolate the two olive albedos across each slope. No light or AO is
    # baked into COLOR_0. The flat perimeter strip keeps its own meadow finish.
    light = linear(SWATCHES["MAT_GROUND_LAWN"][0])
    dark = linear(SWATCHES["MAT_GROUND_LAWN_DEEP"][0])
    tint = (*(d / l for d, l in zip(dark, light)), 1.0)
    layer = g.bm.loops.layers.float_color.new("GrassMix")
    for face in g.bm.faces:
        # HUEL can fold its meadow border into the existing grass tint pass,
        # freeing a draw for the flag without changing the border colour.
        meadow = site.site_id == "huel-zhengdong" and face.material_index == MEADOW
        if meadow:
            face.material_index = LAWN
        for loop in face.loops:
            blend = face.material_index == LAWN and loop.vert.co.z > 0.061
            loop[layer] = tint if meadow or blend else (1, 1, 1, 1)


def lake(g, site):
    # Keep the shallow bed out of the embankment shadow pass. Its 15 cm
    # clearance is smaller than a campus shadow texel at grazing incidence.
    g.surface(BANK, site.water, -1.20)
    g.surface(WATER, site.water, -1.05)


def shore(g, site):
    g.risers(BANK, site.banks, -1.20, 0.18)
    coping = site.water.buffer(0.58, join_style="mitre") - site.water.buffer(
        -0.085, join_style="mitre"
    )
    g.surface(TRIM, coping, 0.30)
    g.risers(TRIM, coping, 0.18, 0.30)
    # Traverse the offset polygon's interior rings too, including island piers.
    for ring in rings(site.water.buffer(0.23, join_style="mitre")):
        for (x, y), (X, Y) in itertools.pairwise(ring.coords):
            length = math.hypot(X - x, Y - y)
            if length < 0.01:
                continue
            g.frame(x, y, (X - x) / length, (Y - y) / length)
            n = max(1, round(length / 2.65))
            for j in range(n):
                g.box(STEEL, j * length / n, 0, 0.30, 0.12, 0.12, 1.08, "flrb")
            # One interval between surveyed east-bank posts opens onto the
            # Minghu bridge. Keep the two posts supporting the adjacent rails.
            if site.site_id == "huel-zhengdong" and 131 < X < 132 and 3 < Y < 4:
                length *= (n - 1) / n
            for z in (0.62, 0.98, 1.36):
                g.box(STEEL, length / 2, 0, z, length + 0.045, 0.085, 0.075, "ftb")
    g.frame()


def crosswalks(site, flat):
    """Place zebra bars across clear approaches, never in the intersection."""
    used = []
    interior = flat.buffer(-0.20, quad_segs=1)
    prepare(interior)
    for i, r in enumerate(site.routes):
        if r.length < 35:
            continue
        stations = []
        for other in site.routes[:i]:
            for p in get_parts(r.intersection(other)):
                if isinstance(p, Point):
                    d = r.project(p)
                    stations.extend([d - 8, d + 8])
        for entry in site.entrances:
            if r.distance(entry) < 14:
                stations.append(r.project(entry.interpolate(entry.length)))
        for t in stations:
            if t < 2 or t > r.length - 2:
                continue
            p = r.interpolate(t)
            if any(q.distance(p) < 21 for q in used):
                continue
            a, b = r.interpolate(t - 1), r.interpolate(t + 1)
            angle = math.atan2(b.y - a.y, b.x - a.x)

            def positioned(shape, angle=angle, p=p):
                return translate(
                    rotate(shape, angle, (0, 0), use_radians=True), p.x, p.y
                )

            footprint = positioned(box(-1.55, -3.10, 1.55, 3.10))
            if interior.contains(footprint):
                used.append(p)
                yield (
                    footprint,
                    [
                        positioned(box(-1.4, 0.72 * k - 0.19, 1.4, 0.72 * k + 0.19))
                        for k in range(-4, 5)
                    ],
                )


def sidewalks(g, site):
    g.surface(CURB, site.curbs, 0.16)
    g.risers(CURB, site.curbs, 0, 0.16)
    g.surface(PLAZA, site.walks, 0.16)
    # Only the outer sidewalk edge needs a second riser.
    g.risers(PLAZA, site.walks | site.curbs | site.roads, 0.06, 0.16)


def streets(g, site):
    # Ramp the last 2.4 metres up to the stone instead of leaving an 18 cm
    # step. Split the asphalt first so only approach vertices change height.
    run = 2.4
    approaches = site.ceremonial.buffer(run, join_style="mitre")
    flat = site.roads
    if not approaches.is_empty:
        g.surface(ASPHALT, site.roads & approaches, 0)
        for vertex in g.bm.verts:
            distance = site.ceremonial.distance(Point(vertex.co.x, vertex.co.y))
            vertex.co.z = PLAZA_HEIGHT * max(0, 1 - distance / run)
        flat = site.roads - approaches
    g.surface(ASPHALT, flat, 0)
    stripes = site.roads.buffer(-0.28, quad_segs=1) - site.roads.buffer(
        -0.42, quad_segs=1
    )
    # The asphalt ends at an open plaza edge, without a painted stop bar.
    g.surface(TRIM, stripes - approaches, 0.012)
    crossings = list(crosswalks(site, flat))
    clear = flat.buffer(-0.56, quad_segs=1) - union_all([p for p, _ in crossings])
    if site.site_id == "huel-zhengdong":
        # The generic centreline is offset east of the surveyed six lanes.
        # Replace its single dash and short zebra bars across this avenue.
        clear -= MINGDE_AVENUE
        crossings = [
            (p, bars) for p, bars in crossings if not p.intersects(MINGDE_AVENUE)
        ]
        mingde_markings(g)
    dashes = []
    for r in site.routes:
        for i in range(int(r.length // 10)):
            dash = LineString([r.interpolate(i * 10 + 2), r.interpolate(i * 10 + 6)])
            dashes.append(dash.buffer(0.084, cap_style="flat"))
    g.surface(TRIM, union_all(dashes) & clear, 0.012)
    for _, bars in crossings:
        for bar in bars:
            g.face(TRIM, *[(x, y, 0.012) for x, y in list(bar.exterior.coords)[:-1]])

    if site.south_frontage():
        municipal_road(g, site)


def municipal_road(g, site):
    """36 m beyond the forecourt: two 6 m sidewalks and six asphalt lanes."""
    x, y, slope = site.south_frontage()
    a = math.atan(slope)
    c, s = math.cos(a), math.sin(a)
    g.frame(x, y, c, s)
    half = 230
    # Clip the inner pavement around the surveyed plaza and campus boundary.
    apron = box(-half, -6, half, 46)
    apron = translate(rotate(apron, a, origin=(0, 0), use_radians=True), x, y)
    apron -= site.bound | site.plazas
    g.frame()
    g.surface(PLAZA, apron, PLAZA_HEIGHT)
    g.risers(CURB, apron, 0, PLAZA_HEIGHT)
    g.frame(x, y, c, s)
    g.deck(ASPHALT, -half, half, -30, -6, 0.03)
    g.deck(PLAZA, -half, half, -36, -30, PLAZA_HEIGHT)
    g.plane(CURB, -half, half, -30, 0, PLAZA_HEIGHT)
    for v in (-6.42, -17.85, -18.15, -29.58):
        g.deck(TRIM, -half, half, v - 0.07, v + 0.07, 0.045)
    for v in (-10, -14, -22, -26):
        for u in range(-half, half - 4, 10):
            if abs(u) > 24:
                g.deck(TRIM, u, u + 4, v - 0.08, v + 0.08, 0.045)
    g.frame()


def mingde_markings(g):
    g.frame(MINGDE_X, 0)
    for y in (-341, -257):
        for i in range(-13, 14):
            g.deck(TRIM, i * 0.75 - 0.19, i * 0.75 + 0.19, y - 1.8, y + 1.8, 0.012)
    for start, end in ((-377, -354), (-338, -260)):
        for x in (-0.15, 0.15):
            g.deck(TRIM, x - 0.07, x + 0.07, start, end, 0.012)
        for x in (-6.8, -3.4, 3.4, 6.8):
            for y in range(start + 2, end - 3, 9):
                g.deck(TRIM, x - 0.08, x + 0.08, y, y + 3.5, 0.012)
    g.frame()


def perimeter(g, area):
    def post(u):
        g.box(TRIM, u, 0, 0.8, 0.43, 0.46, 1.58, "flrbt")
        g.box(PLINTH, u, 0, 2.38, 0.56, 0.56, 0.11, "flrbt")

    boundary = area.bound.exterior
    gaps = area.structures.buffer(0.4, quad_segs=1)
    if area.demo:
        gaps |= area.roads.buffer(1.84, quad_segs=1)
    else:
        # Centerlines survive where the gate paving replaces the asphalt.
        passages = [gaps, area.gate_buildings.buffer(32)]
        passages.extend(r.buffer(14) for r in area.routes)
        if area.site_id == "huel-zhengdong":
            passages.append(box(-46, -440, 46, -378))
        elif area.site_id == "henau-longzihu":
            passages.append(box(46, -455, 100, -395))
            if area.north_gate is not None:
                # Carry the full gate width out to the sloping boundary.
                x, y, X, _ = area.north_gate.bounds
                passages.append(box(x - 6, y, X + 6, boundary.bounds[3]))
        # Allow for the diagonal of the 56 cm post cap and buffer tessellation.
        gaps = union_all(passages).buffer(0.45)
    for path in get_parts(line_merge(boundary - gaps)):
        for (x, y), (X, Y) in itertools.pairwise(path.coords):
            length = math.hypot(X - x, Y - y)
            if length < 0.26:
                continue
            g.frame(x, y, (X - x) / length, (Y - y) / length)
            g.box(PLINTH, length / 2, 0, 0, length, 0.40, 0.8, "flrbt")
            spans = max(1, round(length / 6))
            for j in range(spans):
                u = length * j / spans
                post(u)
                for k in range(1, 12):
                    mid = u + k * length / (spans * 12)
                    g.plane(STEEL, mid - 0.036, mid + 0.036, 0, 0.8, 2.26)
            if not path.is_closed and (X, Y) == path.coords[-1]:
                post(length)
            for z in (0.91, 2.21):
                g.box(STEEL, length / 2, 0, z, length, 0.105, 0.09, "ftb")
    g.frame()


def furniture(g, area, placements):
    lamps = []
    # Keep the entire lamp head as well as its pole clear of mature crowns.
    crowns = STRtree([Point(t["x"], -t["z"]) for t in placements])
    safe = area.walks.buffer(-0.23, quad_segs=1) - area.entries.buffer(1.5)
    prepare(safe)
    for r in area.routes:
        if r.length < 65:
            continue
        for i in range(int(r.length / 39)):
            t = (i + 0.5) * 39
            a, b, p = r.interpolate(t - 1), r.interpolate(t + 1), r.interpolate(t)
            sign = 1 if i % 2 else -1
            angle = math.atan2(b.y - a.y, b.x - a.x)
            c, s = sign * math.cos(angle), sign * math.sin(angle)
            x, y = p.x - s * 4.15, p.y + c * 4.15
            if not contains_xy(safe, x, y) or any(
                math.hypot(x - u, y - v) < 21 for u, v in lamps
            ):
                continue
            arm = LineString([(x, y), (x + s * 2, y - c * 2)])
            if len(crowns.query(arm, predicate="dwithin", distance=6.15)):
                continue
            lamps.append((x, y))
            g.frame(x, y, c, s)
            g.box(PLINTH, 0, 0, 0.16, 0.36, 0.36, 0.5, "flrbt")
            g.box(STEEL, 0, 0, 0.66, 0.155, 0.155, 5.78, "flrb")
            g.box(STEEL, 0, -0.67, 6.36, 0.16, 1.5, 0.145, "flrbt")
            g.box(TRIM, 0, -1.5, 6.25, 0.49, 0.94, 0.18, "flrbu")
            g.box(STEEL, 0, -1.5, 6.43, 0.52, 0.97, 0.12, "flrbt")
    g.frame()
    roadside = area.roads.buffer(5.75, quad_segs=1)
    prepare(roadside)
    for t in placements[::3]:
        x, y = t["x"], -t["z"]
        if contains_xy(roadside, x, y):
            for sign in (-1, 1):
                g.box(TRIM, x + sign * 0.96, y, 0.06, 0.18, 2.1, 0.24, "flrbt")
                g.box(TRIM, x, y + sign * 0.96, 0.06, 1.74, 0.18, 0.24, "fbt")
    beds = area.terraces.buffer(-0.59, quad_segs=1) - area.entries.buffer(1.5)
    prepare(beds)
    for block, row in zip(area.blocks, area.rows):
        if row.get("is_hero_landmark"):
            continue
        for (x, y), (X, Y) in itertools.pairwise(block.exterior.coords):
            length = math.hypot(X - x, Y - y)
            if length < 23:
                continue
            c, s = (X - x) / length, (Y - y) / length
            for k in (0.23, 0.77):
                u, v = x + (X - x) * k + 2 * s, y + (Y - y) * k - 2 * c
                if all(
                    contains_xy(beds, u + offset * c, v + offset * s)
                    for offset in (-2.3, 0, 2.3)
                ):
                    g.frame(u, v, c, s)
                    g.box(PLINTH, 0, 0, 0.30, 4.5, 1.04, 0.36, "flrb")
                    g.box(TRIM, 0, 0, 0.66, 4.62, 1.14, 0.09, "flrbt")
                    g.box(MEADOW, 0, 0, 0.75, 4.23, 0.86, 0.29, "flrbt")
    g.frame()


def mingde_garden(g):
    """Three south-to-north lawn beds and the circular island beyond them."""

    def planter(shape, height, plinth=0):
        base = PLAZA_HEIGHT + plinth
        if plinth:
            g.risers(GRAY, shape, PLAZA_HEIGHT, base)
        inside = shape.buffer(-0.28, join_style="mitre")
        g.risers(TRIM, shape, base, base + height - 0.04)
        g.surface(TRIM, shape - inside, base + height)
        g.surface(MEADOW, inside, base + height - 0.04)
        g.risers(TRIM, shape - inside, base + height - 0.04, base + height)

    for i, y in enumerate((-212.5, -201.5, -190.5)):
        planter(box(-5.5, y, 16.9, y + 8), 0.32, 0.12 * i)
    planter(Point(MINGDE_X, -162).buffer(9.5, quad_segs=24), 0.28)

    # Low granite bollards leave a pedestrian gap centred on the south stairs.
    for i in range(-14, 14):
        x, y, z = MINGDE_X + (i + 0.5) * 3.5, -238.5, PLAZA_HEIGHT
        g.ring(GRAY, x, y, z, 0.26, 0.26, 0.12, 12)
        g.ring(GRAY, x, y, z + 0.12, 0.26, 0.19, 0.06, 12)
        g.ring(GRAY, x, y, z + 0.18, 0.19, 0.17, 0.48, 12)
        g.ring(TRIM, x, y, z + 0.66, 0.17, 0.14, 0.06, 12)
        g.ring(TRIM, x, y, z + 0.72, 0.14, 0, 0.03, 12)


def mingde_balustrade(g):
    # Local to the deck. Share a single carved post at each turn.
    corners = [
        (-2.46, -3.74),
        (-4.74, -3.74),
        (-4.74, 3.74),
        (4.74, 3.74),
        (4.74, -3.74),
        (2.46, -3.74),
    ]
    posts = [corners[0]]
    for a, b in itertools.pairwise(corners):
        count = round(math.dist(a, b) / 2.4)
        for i in range(1, count + 1):
            posts.append(tuple(u + (v - u) * i / count for u, v in zip(a, b)))
    for x, y in posts:
        g.box(TRIM, x, y, 1.15, 0.51, 0.51, 0.15, "flrbt")
        g.box(TRIM, x, y, 1.30, 0.42, 0.42, 0.84, "flrb")
        g.box(TRIM, x, y, 2.14, 0.51, 0.51, 0.10)
        g.ring(TRIM, x, y, 2.24, 0.20, 0.13, 0.09, 8)
        g.ring(TRIM, x, y, 2.33, 0.13, 0.16, 0.10, 8)
        g.ring(TRIM, x, y, 2.43, 0.16, 0, 0.14, 8)
    for (x, y), (u, v) in itertools.pairwise(posts):
        horizontal = abs(x - u) > 0.01
        length = math.dist((x, y), (u, v)) - 0.42
        for z, w, h in ((1.15, 0.24, 0.15), (1.96, 0.21, 0.14)):
            width, depth = (length, w) if horizontal else (w, length)
            g.box(TRIM, (x + u) / 2, (y + v) / 2, z, width, depth, h)
        for i in range(1, 6):
            a, b = x + (u - x) * i / 6, y + (v - y) * i / 6
            g.ring(TRIM, a, b, 1.30, 0.10, 0.065, 0.14, 8)
            g.ring(TRIM, a, b, 1.44, 0.065, 0.085, 0.41, 8)
            g.ring(TRIM, a, b, 1.85, 0.085, 0.10, 0.11, 8)


def mingde_dais(g):
    g.frame(MINGDE_X, -221.0)
    deck = 1.15
    rise = (deck - PLAZA_HEIGHT) / 6
    # Cut the whole south stair well out of each tier. The six shallower
    # entrance risers sit inside the surveyed 11.6 x 9.6 m footprint.
    well = box(-2.15, -4.8, 2.15, -2.64)
    footprint = box(-5.8, -4.8, 5.8, 4.8)
    for i in range(3):
        tier = footprint.buffer(-0.36 * i, join_style="mitre") - well
        z = PLAZA_HEIGHT + 2 * i * rise
        g.risers(TRIM, tier, z, z + 2 * rise)
        g.surface(TRIM, tier, z + 2 * rise)
    for i in range(6):
        y, z = -4.8 + i * 0.36, PLAZA_HEIGHT + i * rise
        g.plane(TRIM, -2.15, 2.15, y, z, z + rise)
        g.deck(TRIM, -2.15, 2.15, y, y + 0.36, z + rise)
    mingde_balustrade(g)
    for width, z, height in (
        (2.4, deck, 0.20),
        (1.96, 1.35, 0.18),
        (1.52, 1.53, 0.30),
        (1.68, 1.83, 0.12),
    ):
        g.box(TRIM, 0, 0.4, z, width, width, height, "flrbt")
    g.frame()


def mingde_flagpole(g):
    """Develop the flag flat, then fold both cloth and stars at the same seams."""
    # Five stars in a 30 x 20 construction grid, the four smaller ones
    # pointing at the large star. Tint silver with vertex colour for gold.
    stars = []
    for x, y in ((5, 5), (10, 2), (12, 4), (12, 7), (10, 9)):
        big = x == 5
        angle = math.pi / 2 if big else math.atan2(y - 5, 5 - x)
        points = []
        for i in range(10):
            a = angle + i * math.pi / 5
            r = (3 if big else 1) * (0.382 if i % 2 else 1)
            points.append((x + r * math.cos(a), 20 - y + r * math.sin(a)))
        stars.append(Polygon(points))
    emblem = union_all(stars)
    for i in range(6):
        strip = box(5 * i, 0, 5 * (i + 1), 20)
        g.surface(FLAG_RED, strip - emblem, 0)
        g.surface(EQUIP, strip & emblem, 0)
    phase = math.pi * 0.4
    offsets = [0.09 * i + 0.17 * math.sin(i * phase) for i in range(7)]
    normals = []
    for vertex in g.bm.verts:
        u, v, _ = vertex.co
        i = min(int(u / 5), 5)
        wave = offsets[i] + (offsets[i + 1] - offsets[i]) * (u / 5 - i)
        vertex.co = (MINGDE_X + 0.06 + 3.2 * u / 30, -220.6 + wave, 18.2 + 2.1 * v / 20)
        # Use the analytic tangent across strip and star seams. Model.face
        # normally gives each triangle its own sharp architectural normals.
        slope = 0.09 + 0.17 * phase * math.cos(phase * u / 5)
        normals.append(Vector((slope, -3.2 / 6, 0)).normalized())
    for face in g.bm.faces:
        face.tag = face.material_index == EQUIP

    g.frame(MINGDE_X, -220.6)
    g.ring(EQUIP, 0, 0, 1.95, 0.14, 0.06, 20.5 - 1.95)
    mast_end = len(g.bm.verts)
    for i in range(1, 10):
        a, b = (i - 5) * math.pi / 10, (i - 4) * math.pi / 10
        g.ring(
            EQUIP,
            0,
            0,
            20.5 + 0.18 * math.sin(a),
            0.18 * math.cos(a),
            0.18 * math.cos(b) if i < 9 else 0,
            0.18 * (math.sin(b) - math.sin(a)),
        )
    g.frame()
    cloth_end = len(normals)
    for i, vertex in enumerate(
        itertools.islice(g.bm.verts, cloth_end, None), cloth_end
    ):
        normal = vertex.co - Vector((MINGDE_X, -220.6, 20.5))
        if i < mast_end:
            normal.z = math.hypot(normal.x, normal.y) * 0.08 / (20.5 - 1.95)
        normals.append(normal.normalized())
    layer = g.bm.loops.layers.float_color.new("GrassMix")
    for face in g.bm.faces:
        face.smooth = True
        for loop in face.loops:
            loop[layer] = (1, 0.73, 0.012, 1) if face.tag else (1, 1, 1, 1)
    return normals


def landscape(data, legacy, site):
    area = Site(data)
    placements = trees(area, data, legacy)

    def emit(g, name):
        return g.finish(
            "ENV__" + site.split("-")[0] + "_" + name, (0, 0, 0), {"pickable": False}
        )

    for name, fn in (
        ("ground", lawns),
        ("water", lake),
        # The engine selects static shadow casters by these ENV suffixes.
        ("embankment", shore),
        ("curb", sidewalks),
        ("roads", streets),
        ("sports", sports),
    ):
        g = Model()
        fn(g, area)
        emit(g, name)
    g = Model()
    huel = area.site_id == "huel-zhengdong"

    # Batch HUEL's grey plinths with the matching stonework in props.
    def aprons(g):
        g.surface(GRAY, area.aprons, 0.08)
        g.risers(GRAY, area.aprons, 0.04, 0.08)

    if not huel:
        aprons(g)
    paving = area.plazas
    if huel:
        # Flush concentric stone courses, cut into the paving rather than
        # coplanar overlays. The outer edge is exactly 21.5 m from the centre.
        inlay = (MINGDE_GARDEN - MINGDE_GARDEN.buffer(-0.7)) | (
            MINGDE_GARDEN.buffer(-6.5) - MINGDE_GARDEN.buffer(-6.9)
        )
        g.surface(TRIM, inlay, PLAZA_HEIGHT)
        paving -= inlay
    g.surface(PLAZA, paving, PLAZA_HEIGHT)
    g.risers(PLAZA, area.plazas, 0.06, PLAZA_HEIGHT)
    g.surface(TRIM, area.terraces, 0.30)
    g.risers(TRIM, area.terraces, PLAZA_HEIGHT, 0.30)
    emit(g, "plazas")
    g = Model()
    perimeter(g, area)
    if not area.demo:
        emit(g, "wall")
        g = Model()
    furniture(g, area, placements)
    if huel:
        aprons(g)
        mingde_garden(g)
        mingde_dais(g)
    for poly, gate in zip(area.gates, data.get("gates", [])):
        if gate["name"] == "南门东侧":
            continue  # Both wings belong to the replaceable south gate mesh.
        else:
            g.risers(PLINTH, poly, -0.30, 0.8)
            g.risers(GRAY, poly, 0.8, 3.6)
            g.surface(TRIM, poly, 3.6)
    emit(g, "props")
    if huel:
        from huel_gardens import Garden, cascade, pavilion

        garden, pool = Garden(), Model()
        pavilion(garden)
        cascade(garden, pool)
        emit(garden, "props_garden")
        emit(pool, "water_falls")
        g = Model()
        normals = mingde_flagpole(g)
        pole = emit(g, "flagpole")
        pole.data.normals_split_custom_set_from_vertices(normals)
    (OUT / (site + ".trees.json")).write_text(
        json.dumps(placements, separators=(",", ":")) + "\n"
    )

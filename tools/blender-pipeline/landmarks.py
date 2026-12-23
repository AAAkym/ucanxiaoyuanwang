"""Landmark vocabulary. Dimensions from the architectural survey, anchors from ENU."""

import math

from architecture import edges, plant
from materials import (
    BRICK,
    CREAM,
    CURTAIN,
    EQUIP,
    GLASS,
    GRAY,
    LIME,
    ROOF,
    STEEL,
    TILE,
    TRIM,
)


def gate(g, poly, h):
    # Keep the two long surveyed edges, including the tapered north entrance.
    sides = list(edges(poly))
    _, (x, y, c, s) = max(sides, key=lambda e: e[0] * e[1][2])
    p = sorted(
        [
            ((X - x) * c + (Y - y) * s, (Y - y) * c - (X - x) * s)
            for X, Y in list(poly.exterior.coords)[:-1]
        ]
    )
    a, b = sorted(p[:2], key=lambda q: q[1])
    d, e = sorted(p[2:], key=lambda q: q[1])

    def across(t):
        return [(u + (v - u) * t, w + (r - w) * t) for (u, w), (v, r) in [(a, d), (b, e)]]

    g.frame(x, y, c, s)

    def beam(m, start, end, z, Z):
        l, L = across(start)
        r, R = across(end)
        corners = [l, r, R, L]
        for i, u in enumerate(corners):
            v = corners[(i + 1) % 4]
            g.face(m, (*u, z), (*v, z), (*v, Z), (*u, Z))
        g.face(m, *[(*u, Z) for u in corners])
        g.face(m, *[(*u, z) for u in corners[::-1]])

    for i, (l, r) in enumerate([(0, 0.061), (0.196, 0.29), (0.71, 0.804), (0.939, 1)]):
        top = h if i in [1, 2] else h * 0.71
        beam(GRAY, l, r, -0.3, 0.64)
        beam(LIME, l, r, 0.64, top)
        beam(TRIM, l - 0.006, r + 0.006, top, top + 0.32)
        beam(TRIM, l - 0.003, r + 0.003, top - 0.68, top - 0.45)
        for u in (0.3, 0.7):
            (px, py), _ = across(l + (r - l) * u)
            g.box(TRIM, px, py, 0.65, 0.24, 0.32, top - 1.34)
    for l, r, z in [(0.061, 0.196, h * 0.64), (0.29, 0.71, h * 0.966), (0.804, 0.939, h * 0.64)]:
        beam(LIME, l, r, z - 1.83, z)
        beam(TRIM, l, r, z, z + 0.23)
        beam(GRAY, l, r, z - 1.95, z - 1.83)

    # Continuous curved soffit with stone spandrels above both openings.
    def arch(t, k, top=False):
        z = h * 0.966 - 1.95
        return (*across(0.29 + 0.42 * t)[k], z if top else z - 0.08 - 1.55 * (2 * t - 1) ** 2)

    for i in range(16):
        u, v = i / 16, (i + 1) / 16
        for k in (0, 1):
            g.face(TRIM, arch(u, k), arch(v, k), arch(v, k, True), arch(u, k, True))
        g.face(LIME, arch(u, 0), arch(v, 0), arch(v, 1), arch(u, 1))


def hip(g, x, y, z, w, d, rise):
    a, b = x - w / 2, x + w / 2
    l, r = y - d / 2, y + d / 2
    g.box(TRIM, x, y, z, w, d, 0.48, "flrb")
    k = z + 0.48
    pts = [(a, l, k), (b, l, k), (b, r, k), (a, r, k)]
    u = max(0, (w - d) / 2)
    v = max(0, (d - w) / 2)
    ridge = [
        (x - u, y - v, k + rise),
        (x + u, y - v, k + rise),
        (x + u, y + v, k + rise),
        (x - u, y + v, k + rise),
    ]
    for i in range(4):
        p, q = ridge[i - 1], ridge[i]
        g.face(TILE, pts[i - 1], pts[i], q, *([p] if p != q else []))
    g.box(BRICK, x, y, k + rise - 0.09, 2 * u + 0.27, 2 * v + 0.27, 0.25)


def dome(g, x, y, z, r, h, glass=False):
    cap = CURTAIN if glass else TILE
    for m, d, R, H in [
        (LIME, 1, 1, 0.65),
        (TRIM, 1.06, 1.06, 0.55),
        (GLASS, 0.95, 0.95, h - 2),
        (TRIM, 1, 1, 0.49),
        (LIME, 1.04, 1.04, 0.31),
    ]:
        g.ring(m, x, y, z, r * d, r * R, H, 32)
        z += H
    for i in range(24):
        a = math.tau * i / 24
        g.box(
            TRIM,
            x + r * 0.95 * math.cos(a),
            y + r * 0.95 * math.sin(a),
            z - h + 1.16,
            0.70,
            0.70,
            h - 1.9,
            "flrb",
        )
    for j in range(7):
        a, b = math.pi * j / 14, math.pi * (j + 1) / 14
        g.ring(
            cap,
            x,
            y,
            z + r * 0.76 * math.sin(a),
            1.04 * r * math.cos(a),
            1.04 * r * math.cos(b) if j < 6 else 0,
            0.76 * r * (math.sin(b) - math.sin(a)),
            32,
        )
        # Raised meridian ribs follow the cap, including the skylight.
        for i in range(16):
            t = math.tau * i / 16

            def p(angle, s, t=t):
                R = r * 1.04 * math.cos(angle) + 0.062
                return (
                    x + R * math.cos(t) + s * math.sin(t),
                    y + R * math.sin(t) - s * math.cos(t),
                    z + 0.76 * r * math.sin(angle) + 0.045,
                )

            g.face(EQUIP, p(a, 0.082), p(a, -0.082), p(b, -0.082), p(b, 0.082))
    z += 0.76 * r
    g.ring(TRIM, x, y, z - 0.25, 1.15, 1.15, 0.92)
    g.ring(STEEL, x, y, z + 0.67, 1.16, 0, 1.9)


def portico(g, w, d, h, glazed):
    b = g.box
    for i in range(6):
        b(
            GRAY,
            0,
            -d * 0.55 + i * 0.24,
            -0.22 + i * 0.18,
            w + 3.6 - i * 0.54,
            d * 1.15 - i * 0.48,
            0.18,
            "flrt",
        )
    b(CURTAIN, 0, -0.35, 0.82, w * 0.92, 1.17, h - 0.85, "flr")
    for j in range(15):
        b(STEEL, (j - 7) * w * 0.064, -1, 0.82, 0.14, 0.19, h - 0.85, "flr")
    for j in range(1, 6):
        b(EQUIP, 0, -1.14, j * h / 6, w * 0.92, 0.14, 0.13)
    for i in range(8):
        x = (i - 3.5) * (w - 2.8) / 7
        if glazed and i in [2, 3, 4, 5]:
            continue
        b(LIME, x, -d * 0.72, 0.82, 1.56, 1.56, 1.06)
        g.ring(TRIM, x, -d * 0.72, 1.88, 0.62, 0.53, h - 2.71, 12)
        b(TRIM, x, -d * 0.72, h - 0.85, 1.52, 1.52, 0.85)
    b(LIME, 0, -d * 0.48, h, w, d, 1.17)
    b(TRIM, 0, -d * 0.48, h + 1.17, w + 0.83, d + 0.72, 0.45)
    if glazed:
        b(CURTAIN, 0, -d * 0.44, h * 0.26, w * 0.6, d * 0.94, 0.34)
        for j in [-1, 1]:
            b(STEEL, j * w * 0.27, -d * 0.85, 0.85, 0.23, 0.23, h * 0.26 - 0.85)
    else:
        for y in [-d, -0.15]:
            g.face(CREAM, (-w * 0.49, y, h + 1.62), (w * 0.49, y, h + 1.62), (0, y, h + 4.45))
        for s in [-1, 1]:
            g.face(
                TILE,
                (s * w * 0.51, -d - 0.25, h + 1.55),
                (0, -d - 0.25, h + 4.58),
                (0, 0, h + 4.58),
                (s * w * 0.51, 0, h + 1.55),
            )


def tower(g, x, y, z, w, h):
    b = g.box
    for fraction, k in [(0.76, 1), (0.19, 0.86), (0.05, 0.69)]:
        d = w * k
        H = h * fraction
        b(CURTAIN, x, y, z, d, d, H, "flrb")
        for i in range(1, max(2, round(H / 3.6))):
            b(EQUIP, x, y, z + H * i / round(H / 3.6), d + 0.16, d + 0.16, 0.32, "flrb")
        for side in (-1, 1):
            for i in range(-5, 6):
                m = TRIM if i % 5 == 0 else STEEL
                sz = 0.55 if i % 5 == 0 else 0.16
                b(m, x + side * d * 0.501, y + i * d / 10, z, sz, sz, H, "flrb")
                b(m, x + i * d / 10, y + side * d * 0.501, z, sz, sz, H, "flrb")
        z += H
        b(TRIM, x, y, z - 0.51, d + 0.86, d + 0.86, 0.52, "flrbt")
    plant_z = z
    b(ROOF, x, y, plant_z, d * 0.58, d * 0.53, 2.65)


def landmark(g, poly, row, cues):
    name = row["name"]
    z = row.get("body_height_m", row["height_m"])
    key = next(
        k
        for n, k in [
            ("繁塔", "fanta_complex"),
            ("第一实验", "exp1_palace"),
            ("行政", "admin_palace"),
            ("图书", "library_palace"),
            ("第二实验", "exp2_chateau"),
            ("创新", "innovation_towers"),
            ("英林", "yinglin_auditorium"),
        ]
        if n in name
    )
    cue = cues[key]
    x, y, X, Y = poly.bounds
    u, v = (x + X) / 2, (y + Y) / 2
    w, d = X - x, Y - y
    sides = list(edges(poly))
    west = name == "繁塔楼C区"
    front = max(sides, key=lambda e: e[0] * e[1][2])
    if west:
        front = min(sides, key=lambda e: e[1][0])
    if "第二实验楼(中)" in name:
        front = min(sides, key=lambda e: e[1][0])
    entrance = cue.get("portico_west" if west else "portico_south", {})
    g.frame(*front[1])
    portico(
        g,
        min(front[0] * 0.89, entrance.get("width", 26)),
        entrance.get("depth", 6),
        z * 0.89,
        key in ["library_palace", "innovation_towers"],
    )
    g.frame()
    if "dome" in cue:
        # Only the library has an individually modelled lantern. Keep the
        # unverified administrative and lab roofs flat between the hips.
        if key == "library_palace":
            cap = cue["dome"]
            dome(g, u, v, z + 0.18, cap["radius"], cap["drum_h"], True)
        for s in (-1, 1):
            for t in (-1, 1):
                a, b = u + s * (w / 2 - 11), v + t * (d / 2 - 9.9)
                g.box(CREAM, a, b, z + 0.18, 16, 15, 2.7)
                hip(g, a, b, z + 2.88, 16.9, 16, 3.55)
            if key != "exp1_palace":
                for t in [-1, 1] if d > 70 else [0]:
                    a, b = u + w * 0.248 * s, v + d * 0.24 * t
                    g.box(TRIM, a, b, z + 0.18, w * 0.172, 14, 1.12)
                    g.box(CURTAIN, a, b, z + 1.3, w * 0.164, 13, 0.5)
                    for j in range(-3, 4):
                        g.box(EQUIP, a + j * w * 0.021, b, z + 1.78, 0.17, 13, 0.15)
    elif key == "fanta_complex":
        cross = max(sides, key=lambda e: e[0])[1][1]
        band = next(
            e[1][1]
            for e in sorted(sides, reverse=True)
            if abs(e[1][1] - cross) > 15 and abs(e[1][2]) > 0.9
        )
        mid = (cross + band) / 2
        if west:
            for a in (x + 14, X - 14):
                hip(g, a, mid, z + 0.18, 24, 21, 3.8)
        else:
            hip(g, X - 15, v, z + 0.18, 24, d - 5, 4)
        hip(g, u - 1, mid, z + 0.18, w - 62, 18, 3.2)
    elif key == "exp2_chateau":
        middle = "中" in name
        mid = v if middle else Y - 15.4 if "北" in name else y + 15.9
        # Split the ridge at a recessed service terrace between pavilions.
        gap = u + w * 0.23
        for left, right in [(x + 2.5, gap - 10), (gap + 10, X - 2.5)]:
            hip(g, (left + right) * 0.5, mid, z + 0.19, right - left, 26, 5.3)
        for a in (x + 14, u, X - 14):
            if not middle:
                hip(g, a, v + (mid - v) * -0.45, z + 0.19, 22, d * 0.64, 4.65)
            g.box(LIME, a, mid, z + 0.18, 23, 22, 5.6)
            hip(g, a, mid, z + 5.78, 24.7, 23.6, 5.4)
    elif key == "yinglin_auditorium":
        g.box(GRAY, u, Y - 27, z + 0.19, w * 0.6, 42, 7.4)
        hip(g, u, Y - 27, z + 7.59, w * 0.62, 44, 3)
        for i in range(20):

            def p(t, v):
                return (u + math.sin(t) * w * 0.43, v, z + 0.25 + math.cos(t) * 9.5)

            a, b = (i - 10) * math.pi / 20, (i - 9) * math.pi / 20
            g.face(ROOF if i % 5 else CURTAIN, p(a, y + 15), p(b, y + 15), p(b, Y - 32), p(a, Y - 32))
            for end in (y + 15, Y - 32):
                g.face(CURTAIN, p(a, end), p(b, end), (u, end, z + 0.19))
    elif key == "innovation_towers":
        for s, k in [(-1, "tower_sw"), (1, "tower_ne")]:
            tower(g, u + s * w * 0.245, v + s * d * 0.233, z + 0.18, w * 0.38, cue[k][-1] - z)
    if key in ("admin_palace", "library_palace"):
        # A stepped lantern base and paired pavilions break up the parapet line.
        for s in (-1, 1):
            a = u + s * (w / 2 - 11)
            g.box(LIME, a, y + 0.45, 0, 17.8, 2.7, z + 2.55, "flrt")
            for j in range(-2, 3):
                g.box(CURTAIN, a + j * 3, -1.01 + y, 1.63, 1.83, 0.31, z - 2.96, "flr")
                for t in (-1, 1):
                    g.box(TRIM, a + j * 3 + t, -1.19 + y, 1.63, 0.22, 0.48, z - 2.96, "flr")
                for k in range(1, 5):
                    g.box(EQUIP, a + j * 3, -1.19 + y, k * z / 5, 1.83, 0.25, 0.25, "ftu")
            g.box(TRIM, a, y - 0.33, z + 0.58, 18.56, 2.61, 0.75)
        if key == "admin_palace":
            for s in (-1, 1):
                g.box(LIME, u, v + s * 24, z + 0.18, 36, 17, 3.5)
                hip(g, u, v + s * 24, z + 3.68, 37, 18, 2.4)
                g.box(LIME, u + s * 60, v, z + 0.18, 12, 64, 2.7)
                hip(g, u + s * 60, v, z + 2.88, 13, 65, 2.8)
    # Put service equipment on a clear strip, avoiding domes and ridges.
    if "dome" in cue or key == "innovation_towers":
        g.frame(
            u + (3 if key == "innovation_towers" else 0),
            v - d * (0.29 if key == "innovation_towers" else 0.34),
            1,
            0,
            z,
        )
        plant(g, 19, 12, False)
    elif key == "exp2_chateau":
        g.frame(gap, mid, 1, 0, z)
        plant(g, 17, 14, False)
    elif key == "fanta_complex":
        g.frame(X - 14 if west else x + 15, mid + 17 if west else mid, 1, 0, z)
        plant(g, 16, 12, False)
    elif key == "yinglin_auditorium":
        g.frame(u, y + 8, 1, 0, z)
        plant(g, 18, 12, False)

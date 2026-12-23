"""The two Mingde Square classrooms share elevations, never footprint coordinates.

The doorway and its two adjoining walls are anchored at the surveyed inside
bend for each building. The north and south wings have different frontages.
"""

import itertools

import numpy as np
from campus_hero import (
    BRICK,
    CURTAIN,
    DARK,
    EQUIP,
    GLASS,
    GRAY,
    LIME,
    PLINTH,
    ROOF,
    STEEL,
    TRIM,
)
from shapely import box, maximum_inscribed_circle


def lantern(g, a, b, cells, top=26, bottom=0.32, dense=True):
    """Glazed vertical strips, with continuous, raised steel mullions."""
    g.plane(CURTAIN, a, b, 0, bottom, top)
    for u in np.linspace(a + 0.04, b - 0.04, cells + 1):
        g.box(STEEL, u, -0.098, bottom, 0.071, 0.20, top - bottom, "flrt")
    if dense or top > 10:
        for z in np.arange(bottom + 2.13, top - 0.12, 2.13):
            g.plane(STEEL, a, b, -0.04, z, z + 0.07)
    if dense:
        # Top-hung open lights against the reflected sky.
        dx = (b - a - 0.08) / cells
        for i, z in enumerate(np.arange(11.52, top - 1, 4.26)):
            u = a + 0.08 + (i % cells) * dx
            v = u + dx - 0.09
            g.face(
                GLASS,
                (u, -0.34, z),
                (v, -0.34, z),
                (v, -0.044, z + 1),
                (u, -0.044, z + 1),
            )
            g.box(STEEL, (u + v) / 2, -0.34, z - 0.03, v - u, 0.06, 0.07, "ftu")


def gallery(g, a, b, bays, flip=False, main=False):
    """Staggered piers on alternate floors, transoms and condenser wells."""
    pitch = (b - a) / bays
    g.plane(GLASS, a, b, 0.23, 0.32, 26)
    for u in np.linspace(a, b, bays * 10 + 1):
        g.plane(STEEL, u - 0.033, u + 0.033, 0.175, 0.32, 26)
    # Lower glazed bays with the characteristic white double T motif.
    g.plane(GRAY, a, b, 0, 0.32, 0.93)
    g.deck(LIME, a, b, 0, 0.23, 0.93)
    g.box(TRIM, (a + b) / 2, 0.045, 3.35, b - a, 0.29, 0.23, "ftu")
    for u in np.linspace(a, b, bays * 8 + 1):
        g.box(TRIM, u, 0.05, 0.32, 0.22, 0.36, 4.18, "flr")
    for i in range(1, 6):
        z = 4.90 + (i - 1) * 4.12
        # The relief continues into the window instead of overlaying a wall.
        g.box(GRAY, (a + b) / 2, 0.112, z - 0.34, b - a, 0.226, 1.47, "ftu")
        g.box(TRIM, (a + b) / 2, -0.165, z - 0.09, b - a, 0.35, 0.16, "ftu")
        g.plane(STEEL, a, b, 0.125, z + 3.04, z + 3.145)
        g.plane(STEEL, a, b, 0.14, z + 3.67, z + 3.85)
        g.plane(EQUIP, a, b, -0.019, z + 1.037, z + 1.13)
        for j in range(bays):
            u = a + pitch * (j + 0.5)
            direction = 1 if (i % 2 == 1) != flip else -1
            # A half-bay offset reads even in the view from the south gate.
            g.box(GRAY, u, 0.105, z + 1.12, pitch * 0.101, 0.25, 2.58, "flr")
            for dx in (-0.20, 0.36):
                g.box(
                    TRIM,
                    u + direction * dx * pitch,
                    -0.073,
                    z + 0.07,
                    0.29,
                    0.58,
                    3.96,
                    "flr",
                )
            x = u + 0.43 * pitch * direction
            w = pitch * 0.133
            g.box(PLINTH, x, 0.164, z + 0.951, w, 0.108, 2.73, "flr")
            g.box(LIME, x, 0.03, z + 1.94, w, 0.36, 0.12, "ftu")
            if main:
                for y in (z + 0.11, z + 2.06):
                    if i == 5 and y > z + 2 and not flip:
                        g.box(BRICK, x, 0.06, y, w, 0.21, 1.58, "flr")
                        for k in range(8):
                            g.plane(
                                DARK,
                                x - w / 2,
                                x + w / 2,
                                -0.059,
                                y + 0.1 + 0.18 * k,
                                y + 0.13 + 0.18 * k,
                            )
                        continue
                    g.box(EQUIP, x, -0.029, y, 1.01, 0.38, 0.71, "flrtu")
                    for k in range(10):
                        u = np.pi * k / 5
                        v = u + np.pi / 5
                        g.face(
                            PLINTH,
                            (x - 0.14, -0.226, y + 0.355),
                            (
                                x - 0.14 + 0.29 * np.cos(u),
                                -0.226,
                                y + 0.355 + 0.29 * np.sin(u),
                            ),
                            (
                                x - 0.14 + 0.29 * np.cos(v),
                                -0.226,
                                y + 0.355 + 0.29 * np.sin(v),
                            ),
                        )
                    for k in range(4):
                        g.plane(
                            EQUIP,
                            x - 0.44,
                            x + 0.15,
                            -0.228,
                            y + 0.13 + k * 0.137,
                            y + 0.165 + k * 0.137,
                        )
            else:
                g.box(EQUIP, x, -0.024, z + 0.12, 0.94, 0.39, 0.69, "flrt")
                g.plane(PLINTH, x - 0.39, x + 0.14, -0.224, z + 0.21, z + 0.72)
    g.box(GRAY, (a + b) / 2, 0.114, 25.03, b - a, 0.235, 0.97, "fu")
    g.box(GRAY, (a + b) / 2, 0.111, 4.13, b - a, 0.227, 0.43, "fu")
    for u in np.linspace(a, b, bays + 1):
        g.box(TRIM, u, -0.018, 4.14, 0.27, 0.5, 21.46, "flr")


def crosses(g, a, b, n):
    """The smaller triple windows have two extended cream ribs."""
    pitch = (b - a) / n
    for k in range(n):
        x = a + (k + 0.5) * pitch
        w = min(pitch * 0.67, 3.32)
        l, r = x - w / 2, x + w / 2
        g.plane(GRAY, x - pitch / 2, l, 0, 0.32, 26)
        g.plane(GRAY, r, x + pitch / 2, 0, 0.32, 26)
        g.plane(GLASS, l, r, 0.22, 0.32, 26)
        g.side(GRAY, l, 0, 0.22, 0.32, 26)
        g.side(GRAY, r, 0.22, 0, 0.32, 26)
        for i in range(6):
            z = 0.32 + 4.28 * i
            g.box(GRAY, x, 0.112, z, w, 0.224, 1.22, "ftu")
            g.box(GRAY, x, 0.11, z + 3.76, w, 0.22, 0.52, "fu")
            g.box(TRIM, x, 0.03, z + 2.94, w, 0.31, 0.189, "ftu")
            for d in (-1, 1):
                g.box(TRIM, x + d * w / 6, 0.027, z + 0.45, 0.176, 0.384, 3.31, "flru")


def framed(g, w, flip):
    """Portal-side wall and white braces visible in both portrait shots."""
    right = 13.38

    def interval(a, b):
        return (w - b, w - a) if flip else (a, b)

    gallery(g, *interval(0.46, 11.49), 1, flip=flip, main=True)
    for a, b in [interval(0, 0.46), interval(11.49, right)]:
        g.box(GRAY, (a + b) / 2, -0.212, 4.12, b - a, 0.424, 21.88, "flru")
        g.plane(GRAY, a, b, 0, 0.32, 4.12)
    a, b = interval(0.46, 11.49)
    g.box(GRAY, (a + b) / 2, -0.224, 25.48, b - a, 0.448, 0.52, "flru")
    g.box(GRAY, (a + b) / 2, -0.226, 4.14, b - a, 0.451, 0.43, "flru")
    # The parapet behind the projecting frame ends at 27.12 m.
    a, b = interval(0, right)
    g.box(GRAY, (a + b) / 2, -0.22, 26, b - a, 0.44, 1.028, "flrt")
    g.box(LIME, (a + b) / 2, -0.25, 27.028, b - a + 0.075, 0.49, 0.092, "flrtu")
    a, b = interval(right, w - 2.2)
    crosses(g, a, b, max(2, round((b - a) / 4.7)))
    lantern(g, *interval(w - 2.2, w), 2, dense=False)


def tall_end(g, a, b):
    """Narrow glazed end wall with one-storey crown band."""
    n = max(3, round((b - a) / 1.72))
    lantern(g, a, b, n, dense=False)
    for x in np.linspace(a + 0.24, b - 0.24, n + 1):
        g.box(TRIM, x, -0.16, 0.32, 0.42, 0.34, 22.4, "flrt")
    for i in range(1, 6):
        g.box(TRIM, (a + b) / 2, -0.155, 4.28 * i, b - a, 0.326, 0.205, "ftu")


def tower(g, w, flip, name, course):
    def interval(a, b):
        return (w - b, w - a) if not flip else (a, b)

    lantern(g, *interval(0, 5.05), 6)
    # The north returns are only 13.20 m (east) and 13.72 m (west).
    # dorm3 shows the glazed return to the right of Wenjin's inscription.
    assert 13 < w < 14
    end = w - (0.68 if flip else 0.48)
    a, b = interval(5.05, end)
    # Continue the shaft in front of the lower roof cap.
    g.box(GRAY, (a + b) / 2, -0.106, 0.32, b - a, 0.212, 25.68, "flru")
    g.box(GRAY, (a + b) / 2, 2.454, 26, b - a, 5.332, 3.68, "flrbt")
    g.box(PLINTH, (a + b) / 2, 2.43, 29.68, b - a + 0.42, 5.72, 0.14)
    g.box(ROOF, (a + b) / 2, 2.5, 29.82, b - a + 0.29, 5.52, 0.078, "flrbt")
    g.text(
        name,
        a + 4.97 if flip else b - 5.115,
        -0.213,
        22.65 if flip else 22.42,
        1.42,
        5.40,
        vertical=True,
        mat=TRIM,
    )
    if flip:
        g.text(course, a + 4.86, -0.213, 4.01, 4.46, 0.61, vertical=False, mat=STEEL)
    else:
        # Framed timber door and inset notice panel beside the main vestibule.
        x = b - 1.64
        g.text("博物馆", x - 4.47, -0.213, 3.88, 3.42, 0.69, vertical=False, mat=STEEL)
        g.box(DARK, x, -0.308, 0.75, 1.96, 0.19, 3.33, "flrt")
        for d in (-1, 1):
            g.box(BRICK, x + d * 0.968, -0.352, 0.75, 0.148, 0.283, 3.49, "flrt")
        g.box(BRICK, x, -0.371, 4.08, 2.26, 0.36, 0.17)
        g.box(PLINTH, x, -0.422, 4.25, 2.04, 0.36, 0.31)
        g.box(STEEL, x - 4.1, -0.307, 1.82, 2.67, 0.19, 1.34)
        g.plane(TRIM, x - 5.35, x - 2.85, -0.408, 1.903, 3.077)
    l, r = interval(end, w)
    lantern(g, l, r, 1)
    # Slender glazed stair return with the flat metal crown seen in dorm3.
    g.box(CURTAIN, (l + r) / 2, 1.85, 26, r - l, 4.16, 3.38, "flrbt")
    for x in np.linspace(l + 0.04, r - 0.04, 2):
        g.box(STEEL, x, -0.223, 0.32, 0.072, 0.088, 29.07, "flrt")
    g.box(STEEL, (l + r) / 2, 1.83, 29.38, r - l + 0.09, 4.28, 0.15)


def tie(g, x, end, low, high):
    """Small four-sided steel section from the glazing shoe to the fascia."""
    d = 0.047
    for a, b in (
        ((-d, -d), (d, -d)),
        ((d, -d), (d, d)),
        ((d, d), (-d, d)),
        ((-d, d), (-d, -d)),
    ):
        g.face(
            STEEL,
            (x + a[0], end + a[1], low),
            (x + b[0], end + b[1], low),
            (x + b[0], b[1], high),
            (x + a[0], a[1], high),
        )


def entry_ramp(g, start, direction):
    """Run from the landing along the window wall, away from the tower."""
    x, y = start
    dx, dy = direction * 8

    def surface(mat, *pts, reverse=False):
        g.face(mat, *(pts if (dx > 0) != reverse else pts[::-1]))

    for v, z in [(y, 0.75), (y + 1.65, 0.75)]:
        surface(
            LIME,
            (x, v, 0),
            (x + dx, v + dy, 0),
            (x + dx, v + dy, 0.18),
            (x, v, z),
            reverse=v > y,
        )
        for t in np.linspace(0, 1, 7):
            g.box(
                EQUIP, x + t * dx, v + t * dy, z - t * 0.57, 0.06, 0.06, 1.02, "flrbt"
            )
        for h in (0.24, 0.49, 0.74, 1.0):
            for side in (-0.032, 0.032):
                surface(
                    EQUIP,
                    (x, v + side, h + z - 0.026),
                    (x + dx, v + dy + side, h + 0.154),
                    (x + dx, v + dy + side, h + 0.206),
                    (x, v + side, h + z + 0.026),
                    reverse=side > 0,
                )
            surface(
                EQUIP,
                (x, v - 0.032, h + z + 0.026),
                (x + dx, v + dy - 0.032, h + 0.206),
                (x + dx, v + dy + 0.032, h + 0.206),
                (x, v + 0.032, h + z + 0.026),
            )
    surface(
        LIME,
        (x, y, 0.75),
        (x + dx, y + dy, 0.18),
        (x + dx, y + dy + 1.65, 0.18),
        (x, y + 1.65, 0.75),
    )
    v = y + dy
    g.side(LIME, x + dx, v if dx > 0 else v + 1.65, v + 1.65 if dx > 0 else v, 0, 0.18)


def entry(g, flip, course, corner):
    p = g.p[corner]

    def point(idx, offset):
        d = g.p[idx] - p
        return p + d * (offset / np.linalg.norm(d))

    a, b = point(corner - 1, 5.05), point(corner + 1, 6.5)
    if flip:
        a, b = b, a
    w = g.along(a, b)
    # The renderer uses the actual jamb midpoint and outward unit vector.
    mid = (a + b) / 2 + g.center
    normal = np.array([b[1] - a[1], a[0] - b[0]]) / w
    expected = (122.54, -132.53) if flip else (-109.87, -130.66)
    assert np.linalg.norm(mid - expected) < 0.05
    assert normal[1] > 0.7 and (normal[0] > 0.5 if flip else normal[0] < -0.5)
    g.entrance = [*mid.tolist(), *normal.tolist()]
    # Level glazed screen with two open awning pairs and dark side returns.
    lantern(g, 0, w, 9, top=8.43, bottom=0.75, dense=False)
    for x in (0.295 * w, 0.729 * w):
        g.box(STEEL, x, -0.159, 0.75, 0.107, 0.34, 3.92, "flr")
        for s in (-1, 1):
            g.box(EQUIP, x + 0.165 * s, -0.237, 1.62, 0.038, 0.065, 0.83)
            l, r = sorted((x + s * 0.06, x + s * 1.02))
            g.face(
                GLASS,
                (l, -0.39, 6.07),
                (r, -0.39, 6.07),
                (r, -0.12, 7.89),
                (l, -0.12, 7.89),
            )
            g.box(STEEL, (l + r) / 2, -0.388, 6.07, r - l, 0.068, 0.079, "ftu")
    for z in (3.72, 4.62, 5.96, 7.86):
        g.box(STEEL, w / 2, -0.137, z, w, 0.19, 0.105, "ftu")
    g.box(GRAY, w / 2, -0.048, 8.43, w, 0.262, 1.45, "flrtu")
    if not flip:
        g.text(course, w / 2, -0.18, 9.45, 6.75, 0.71, vertical=False, mat=TRIM)
    # The canopy returns are clipped to both orthogonal walls.
    l, r = (-2.22, w + 2.87) if flip else (-2.52, w + 2.39)
    front = -3.69
    g.deck(GLASS, l, r, front, -3.35, 4.98)
    g.face(GLASS, (l, -3.35, 4.98), (r, -3.35, 4.98), (w, 0, 4.98), (0, 0, 4.98))
    g.face(GLASS, (0, 0, 4.93), (w, 0, 4.93), (r, front, 4.93), (l, front, 4.93))
    for x in np.linspace(0, w, 9):
        g.box(STEEL, x, front / 2, 4.69, 0.121, -front, 0.24, "flrbu")
    for x in (l, r):
        g.box(STEEL, x, front + 0.40, 4.73, 0.145, 0.9, 0.265)
    g.box(STEEL, (l + r) / 2, front, 4.73, r - l, 0.17, 0.275)
    g.box(EQUIP, (l + r) / 2, front - 0.1, 4.9, r - l, 0.063, 0.086)
    for x in np.linspace(0.24, w - 0.24, 4):
        g.box(STEEL, x, -0.234, 8.83, 0.23, 0.14, 0.22)
        tie(g, x, front + 0.063, 5, 8.89)
    # Both north courts are paved at +0.18. Keep all five step edges visible.
    g.box(LIME, (l + r) / 2, -1.84, 0, r - l, 3.68, 0.75, "flrt")
    grade = 0.18
    for i in range(1, 6):
        y = front + 0.01 - (5 - i + 0.5) * 0.39
        z = grade + (0.75 - grade) * i / 5
        g.box(LIME, (l + r) / 2, y, 0, r - l, 0.39, z, "flrt")
        g.box(TRIM, (l + r) / 2, y - 0.18, z - 0.037, r - l, 0.071, 0.043, "ft")
    tangent = (b - a) / w
    wing = (a if flip else b) - p
    wing /= np.linalg.norm(wing)
    entry_ramp(g, (l if flip else r, -3.68), np.array([wing @ tangent, -wing @ normal]))
    # Flat triangular vestibule roof is bounded by the two source wall planes.
    g.frame()
    g.face(ROOF, (*a, 9.873), (*b, 9.873), (*p, 9.873))


def classroom(g, *, east, corner, name, course, eye, aim, lens):
    assert len(g.p) == 24 and g.h == 26 and g.n == 6
    for i in range(len(g.p)):
        w = g.edge(i)
        g.plane(PLINTH, 0, w, 0, 0, 0.32)
        if i == corner - 1:
            tower(g, w, east, name, course)
        elif i == corner:
            framed(g, w, east)
        elif i == 21:
            # Glazed links at the Mingde ends, facing the central walk.
            a, b = (8.4, w - 5.1) if east else (5.1, w - 8.4)
            gallery(g, a, b, 4, flip=east)
            if east:
                lantern(g, 0, a, 7)
                g.plane(GRAY, b, w, 0, 0.32, 26)
            else:
                g.plane(GRAY, 0, a, 0, 0.32, 26)
                lantern(g, b, w, 7)
        elif i == 22:
            a, b = (2.2, w) if east else (0, w - 2.2)
            gallery(g, a, b, round((b - a) / 10), flip=east)
            lantern(g, 0 if east else b, a if east else w, 2, dense=False)
        elif i == 20:
            # Offset bays and the dark glazed strip are visible from Mingde.
            a, b = (7.8, w) if east else (0, w - 7.8)
            gallery(g, a, b, 5, flip=east)
            a, b = (0, 7.8) if east else (w - 7.8, w)
            l, r = (0, 5.28) if east else (w - 5.28, w)
            g.plane(GRAY, r if east else a, b if east else l, 0, 0.32, 26)
            lantern(g, l, r, 5, dense=False)
        elif i == 0:
            # North lawn photograph, looking south from behind the library.
            a, b = (6.4, w - 13.8) if east else (13.8, w - 6.4)
            gallery(g, a, b, 5, flip=not east)
            # The stair glazing turns the outer corner and meets the
            # curtain wall above the parapet, visible in both entry views.
            if east:
                lantern(g, 0, 3.94, 5)
                g.plane(GRAY, 3.94, a, 0, 0.32, 26)
                crosses(g, b, w, 2)
                start = 0
            else:
                crosses(g, 0, a, 2)
                g.plane(GRAY, b, w - 3.94, 0, 0.32, 26)
                lantern(g, w - 3.94, w, 5)
                start = w - 3.94
            # Carry the curtain wall in front of the lower coping.
            g.box(CURTAIN, start + 1.97, -0.10, 26, 3.94, 0.21, 3.38, "flrtu")
            for x in np.linspace(start + 0.04, start + 3.9, 6):
                g.box(STEEL, x, -0.216, 26, 0.071, 0.079, 3.39, "flrt")
        elif i in (3, 23):
            tall_end(g, 0, w)
        elif i in (1, 5, 7, 9, 19):
            lantern(g, 0, w, max(2, round(w / 1.65)), dense=False)
        elif i in range(12, 19):
            # Faceted rotunda on the surveyed outer return; keep the individual chords.
            lantern(g, 0, w, max(3, round(w / 2)), dense=False)
            for z in (4.28, 8.58, 21.43, 25.46):
                g.box(GRAY, w / 2, -0.127, z, w, 0.26, 0.54, "ftu")
        else:
            g.windows(0, w, 0.32, g.h, max(1, round(w / 5.3)), g.n)
    entry(g, east, course, corner)
    roof_details(g, east, corner)
    # Follow the window wall. At Wentao's NW bend local +x points west.
    width = g.edge(corner)
    shift = width if east else 0

    def signed(p):
        x, y, z = p
        return (shift - x if east else x, y, z)

    g.camera(signed(eye), signed(aim), lens)
    g.facing = (*g.entrance[2:], 0)


def roof_details(g, east, corner):
    """Set out rows of inset roof panels and a long glazed light over the link.

    Dark fields and light joints follow Esri Z18 and library_aerial. Nothing
    extends past the parapet or into the shared roof plant's service area.
    """
    g.frame()
    x, y = maximum_inscribed_circle(g.plan, tolerance=0.1).coords[0]
    clear = g.plan.buffer(-0.85).difference(box(x - 5.5, y - 2.7, x + 5.5, y + 2.7))
    u, v = g.p[22]
    sign = -1 if east else 1

    def panel(l, r, p, q, mat=PLINTH):
        a, b = sorted([u + sign * l, u + sign * r])
        c, d = v + p, v + q
        assert clear.contains(box(a, c, b, d))
        g.box(mat, (a + b) / 2, (c + d) / 2, 26.18, b - a, d - c, 0.115, "flrbt")

    def array(l, r, p, q, cols, rows):
        a = np.linspace(l, r, cols + 1)
        b = np.linspace(p, q, rows + 1)
        for left, right in itertools.pairwise(a):
            for bottom, top in itertools.pairwise(b):
                aa, bb = sorted([u + sign * (left + 0.24), u + sign * (right - 0.24)])
                if clear.contains(box(aa, v + bottom + 0.16, bb, v + top - 0.16)):
                    panel(left + 0.24, right - 0.24, bottom + 0.16, top - 0.16)

    # Raised rail and glazing assembly on the long central link.
    a, b = sorted([u - sign * 59, u - sign * 35])
    y = v - 2.86
    bounds = box(a, y - 3.3, b, y + 3.3)
    assert clear.contains(bounds)
    clear = clear.difference(bounds)
    # Preserve clearance for the raised sign shaft and its glazed stair.
    tx, ty = g.p[corner]
    left, right = sorted((tx - sign * 0.6, tx + sign * 5.55))
    clear = clear.difference(box(left, ty + 4.64, right, ty + 14))
    array(-62, 0, -53.5, -39, 9, 4)
    array(-15, -6, -38, -12, 2, 5)
    array(-80, -1, -14, 3.8, 12, 4)
    array(-43, 20 if east else 32, 4, 17, 11, 3)
    g.box(STEEL, (a + b) / 2, y, 26.18, b - a, 6.6, 0.68, "flrb")
    g.box(GLASS, (a + b) / 2, y, 26.86, b - a, 6.6, 0.086, "flrbt")
    for x in np.linspace(a, b, 13):
        g.box(EQUIP, x, y, 26.94, 0.084, 6.7, 0.09, "flrbt")
    g.box(EQUIP, (a + b) / 2, y, 26.94, b - a, 0.08, 0.085, "fbt")
    # Narrow strips over the polygonal auditorium.
    pts = g.p[12:19]
    cx, cy = pts.mean(axis=0)
    g.frame(cx, cy, 0.866, -sign * 0.5, 26.18)
    for j in range(-3, 4):
        g.box(PLINTH, 0, j * 2.34, 0, 13.5 - 0.41 * j * j, 2.05, 0.22, "flrbt")
    g.frame()

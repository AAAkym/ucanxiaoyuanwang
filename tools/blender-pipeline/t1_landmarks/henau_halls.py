"""Photographic elevations for the west-facing sports hall and the domed
administration building. Hidden returns continue their observed vocabulary.
"""

from itertools import pairwise
from math import cos, pi, sin

import numpy as np
from campus_hero import BRICK, GLASS, GRAY, LIME, PLINTH, STEEL, TRIM
from henau_classical import (
    SLATE,
    bays,
    cupola,
    dormers,
    gable,
    hip,
    ledges,
    opening,
    plate,
    shaft,
)
from shapely import box, orient_polygons


def fanlight(g, x, width, base, spring, wall):
    """Shallow segmental fanlight over the track-level entrance doors."""
    l, r = x - width / 2, x + width / 2
    g.strip(wall, l, r, 0, 0, base)
    g.side(wall, l, 0, 0.23, base, spring)
    g.side(wall, r, 0.23, 0, base, spring)
    g.deck(TRIM, l, r, 0, 0.23, base)
    g.plane(GLASS, l, r, 0.23, base, spring)
    for a, b in pairwise(np.linspace(0, pi, 9)):
        xa, xb = x + width * 0.5 * cos(a), x + width * 0.5 * cos(b)
        za, zb = spring + 0.34 * sin(a), spring + 0.34 * sin(b)
        g.face(wall, (xb, 0, zb), (xa, 0, za), (xa, 0, 7.63), (xb, 0, 7.63))
        g.face(TRIM, (xa, 0, za), (xb, 0, zb), (xb, 0.23, zb), (xa, 0.23, za))
        g.face(GLASS, (x, 0.23, spring), (xa, 0.23, za), (xb, 0.23, zb))
    for u in [x - width * 0.25, x, x + width * 0.25]:
        g.box(STEEL, u, 0.13, base, 0.078, 0.125, spring - base, "flr")
    g.box(STEEL, x, 0.135, spring - 0.92, width, 0.11, 0.078, "ftu")


def track_lights(g, a, b, n, wall, balcony=True):
    # The south annex has five course-level openings but just four tall lights.
    count = 5 if wall == LIME else n
    pitch = (b - a) / count
    for i in range(count):
        x = a + (i + 0.5) * pitch
        l, r = x - pitch * 0.5, x + pitch * 0.5
        g.strip(LIME, l, x - pitch * 0.32, 0, 0, 7.63)
        g.strip(LIME, x + pitch * 0.32, r, 0, 0, 7.63)
        fanlight(g, x, pitch * 0.64, 2.22, 5.83, LIME)
    pitch = (b - a) / n
    for i in range(n):
        x = a + (i + 0.5) * pitch
        l, r = x - pitch * 0.5, x + pitch * 0.5
        if n == 3 and i != 1:
            x += 1.19 if i == 0 else -1.19
            g.strip(wall, l, x - 0.7, 0, 7.63, g.h)
            g.strip(wall, x + 0.7, r, 0, 7.63, g.h)
            g.strip(wall, x - 0.7, x + 0.7, 0, 7.63, 8.54)
            opening(g, x, 1.4, 8.54, 10.52, wall, False, True)
            g.strip(wall, x - 0.7, x + 0.7, 0, 10.52, 12.76)
            opening(g, x, 1.4, 12.76, 14.2, wall, False, True)
            g.strip(wall, x - 0.7, x + 0.7, 0, 14.2, g.h)
            continue
        w = 0.46 * pitch
        g.strip(wall, l, x - w / 2, 0, 7.63, g.h)
        g.strip(wall, x + w / 2, r, 0, 7.63, g.h)
        g.strip(wall, x - w / 2, x + w / 2, 0, 7.63, 8.54)
        end = opening(g, x, w, 8.54, 14.91, wall, True, True, 0.235)
        g.strip(wall, x - w / 2, x + w / 2, 0, end, g.h)
        for sign in [-1, 1]:
            g.box(STEEL, x + sign * w * 0.26, 0.137, 8.55, 0.071, 0.111, 5.47, "flr")
        if balcony:
            for u in np.linspace(x - 1.06, x + 1.06, 8):
                g.box(TRIM, u, -0.46, 7.72, 0.09, 0.12, 0.61, "flr")
            g.box(TRIM, x, -0.44, 8.31, 2.33, 0.23, 0.14, "flrtu")
            g.box(LIME, x - pitch * 0.5, -0.36, 7.68, pitch - 2.3, 0.45, 0.76, "flrt")
    g.box(TRIM, (a + b) / 2, -0.28, 7.34, b - a, 0.73, 0.35)


def gym_tower(g, a, b):
    pitch = (b - a) / 4
    for i in range(4):
        x = a + pitch * (i + 0.5)
        l, r = x - pitch / 2, x + pitch / 2
        x += 0.305 * (1.5 - i)
        g.strip(LIME, l, x - 0.34, 0, 0, 4.96)
        g.strip(LIME, x + 0.34, r, 0, 0, 4.96)
        g.strip(LIME, x - 0.34, x + 0.34, 0, 0, 2.47)
        opening(g, x, 0.68, 2.47, 4.49, LIME)
        g.strip(LIME, x - 0.34, x + 0.34, 0, 4.49, 4.96)
        g.strip(BRICK, l, x - 0.49, 0, 4.96, g.h)
        g.strip(BRICK, x + 0.49, r, 0, 4.96, g.h)
        g.strip(BRICK, x - 0.49, x + 0.49, 0, 4.96, 5.27)
        opening(g, x, 0.98, 5.27, 15.69, BRICK, False, True)
        g.strip(BRICK, x - 0.49, x + 0.49, 0, 15.69, g.h)
    x = (a + b) / 2
    g.box(TRIM, x, -0.12, 4.88, b - a + 0.25, 0.34, 0.22)
    g.box(LIME, x, 4.8, g.h + 0.18, b - a, 9.6, 2.45, "flrbt")
    for u in [x - 2.91, x, x + 2.91]:
        g.box(GLASS, u, -0.019, g.h + 0.41, 1.08, 0.047, 1.4, "flr")
        g.box(TRIM, u, -0.06, g.h + 0.41, 0.085, 0.063, 1.4, "flr")
    g.box(TRIM, x, 4.8, g.h + 2.63, b - a + 0.38, 10.1, 0.21)


def gym(g):
    g.h = 17.6
    plate(g)
    w = g.edge(4)
    # Facing the west track, the classroom annex extends south of the
    # right-hand stair tower. The portico is deliberately off centre.
    mid = 45.5
    left, right = mid - 8.2, mid + 8.2
    gym_tower(g, 0, 11.4)
    track_lights(g, 11.4, left, 7, BRICK)
    track_lights(g, left, right, 3, BRICK, False)
    track_lights(g, right, 79.5, 7, BRICK)
    gym_tower(g, 79.5, 90.9)
    track_lights(g, 90.9, w, 4, LIME, False)
    ledges(g, w)
    g.box(GRAY, mid, -1.78, 7.32, 16.6, 3.58, 0.86)
    for u in [mid - 6.74, mid - 2.33, mid + 2.33, mid + 6.74]:
        for offset in [-0.47, 0.47]:
            shaft(g, u + offset, -2.87, 8.18, 15.93, 0.373, 10)
    gable(g, mid, -3.72, 17.32, 17.09, 3.64, 4.55, False)
    g.box(TRIM, mid, -1.93, 15.93, 16.31, 3.91, 1.39)
    g.box(TRIM, mid, -1.96, 17.17, 17.35, 4.13, 0.29)
    g.box(GRAY, mid, -1.95, 0, 16.48, 3.96, 2.23)
    for i in range(12):
        g.box(
            BRICK,
            mid,
            -4.11 - i * 0.35,
            0,
            16.48 + i * 0.18,
            0.36,
            2.23 - i * 0.185,
            "flrt",
        )
    # A continuous folded roof follows the actual splayed corner at NE.
    g.frame()
    ridge = [(-1.4, 30.43), (1.4, 30.43), (1.4, 29.34), (1.4, -10.64), (-1.4, -10.64)]
    for i in range(5):
        j = (i + 1) % 5
        g.face(
            SLATE,
            (*g.p[j], g.h + 0.18),
            (*g.p[i], g.h + 0.18),
            (*ridge[i], 27.45),
            (*ridge[j], 27.45),
        )
    g.box(STEEL, 0, 9.895, 27.45, 2.92, 41.2, 0.14)
    for i in range(4):
        w = g.edge(i)
        bays(
            g,
            0,
            w,
            round(w / 4.75),
            [(2.32, 6.42, False), (8.39, 15.13, True)],
            BRICK if i == 2 else LIME,
            0.48,
            True,
        )
        ledges(g, w, [7.51])


def admin_face(g, w):
    """South order. Six columns under a single pediment. Two square
    belvederes flank the porch, and two capped pavilions end the wings.
    """
    mid = w / 2
    for side in [-1, 1]:
        a, b = sorted((mid + side * 32, mid + side * 64))
        bays(g, a, b, 8, [(1.06, 4.3, True), (5.66, 16.59, False)], LIME, 0.63, True)
        for u in np.linspace(a, b, 9):
            g.box(TRIM, u, -0.39, 4.92, 0.95, 0.88, 12.4, "flr")
            for z in [4.92, 16.95]:
                g.box(TRIM, u, -0.44, z, 1.35, 1.14, 0.38, "flrtu")
        for offset in [24, (mid + 64) * 0.5]:
            x = mid + side * offset
            outer = offset > 64
            width = mid - 64 if outer else 16
            bays(
                g,
                x - width / 2,
                x + width / 2,
                1,
                [(1.04, 4.26, True), (5.5, 16.42, True)],
                LIME,
                0.26,
                True,
            )
            for j in [-1, 1]:
                u = x + j * (width / 2 - 1.61)
                g.box(LIME, u, -0.42, 0, 1.69, 0.97, g.h, "flr")
                g.box(TRIM, u, -0.97, 4.98, 0.94, 0.42, g.h - 5.7, "flr")
                for z in [4.91, g.h - 1.25]:
                    g.box(TRIM, u, -0.93, z, 1.26, 0.83, 0.44, "flrtu")
            # The flat central pair rises above the eaves on the end caps.
            attic = 2.56 if outer else 5.2
            g.box(LIME, x, 7.82, g.h + 0.18, width, 15.7, attic)
            g.box(TRIM, x, 7.82, g.h + attic + 0.18, width + 0.54, 16.25, 0.46)
            gable(
                g, x, -1.24, g.h + (0.12 if outer else 1.96), width, 2.99, 2.31, False
            )
            if outer:
                hip(g, x, 7.85, width - 0.41, 15.34, g.h + attic + 0.64, 6.18, 2, 2)
            else:
                g.box(PLINTH, x, 7.82, g.h + attic + 0.64, width - 0.56, 15.21, 0.18)
                for dx in [-3.5, 3.5]:
                    g.box(
                        GRAY, x + dx, 7.82, g.h + attic + 0.82, 2.51, 4.7, 0.73, "flrbt"
                    )
    bays(
        g,
        mid - 16,
        mid + 16,
        5,
        [(1.54, 5.98, False), (6.53, 16.73, False)],
        LIME,
        0.76,
        True,
    )
    g.box(GRAY, mid, -2.73, 0, 32.4, 5.48, 1.54)
    for j in range(9):
        g.box(
            PLINTH,
            mid,
            -5.64 - 0.36 * j,
            0,
            27.2 + 0.43 * j,
            0.37,
            1.54 - 0.17 * j,
            "flrt",
        )
    for x in np.linspace(mid - 14.51, mid + 14.51, 6):
        g.box(GRAY, x, -4.11, 1.54, 2.81, 2.81, 3.37)
        shaft(g, x, -4.11, 4.91, g.h - 0.33, 0.914, 12)
    g.box(TRIM, mid, -2.86, g.h - 0.33, 32.34, 5.78, 0.81)
    gable(g, mid, -5.96, g.h + 1.59, 32.64, 7.64, 7.77)
    ledges(g, w, [4.91])


def admin(g):
    g.h = 18.66
    # Correct the residual convergence of the two pavilions against the aerial.
    eye, aim, lens, sx, sy = g.cam
    g.cam = eye, aim, lens * 1.029, sx + 0.029 * (sx + 0.064), sy + 0.029 * (sy - 0.21)
    # The source has only the four corners of the perimeter slab. Retain
    # this slab at grade and leave four courtyards open above its top.
    courtyards = [
        box(x - 17.65, y - 12.55, x + 17.65, y + 12.55)
        for x in [-39, 39]
        for y in [-23, 23]
    ]
    g.frame()
    shape = g.plan
    for court in courtyards:
        shape = shape.difference(court)
        g.surface(GRAY, court, 0.22)
        for a, b in pairwise(orient_polygons(court, exterior_cw=True).exterior.coords):
            w = g.along(a, b)
            bays(
                g,
                0,
                w,
                round(w / 6.8),
                [(1.15, 3.83, False), (5.69, 10.49, False), (11.75, 16.51, False)],
                ratio=0.47,
            )
            g.box(TRIM, w / 2, -0.15, g.h - 0.48, w, 0.37, 0.66, "flrtu")
        g.frame()
    plate(g, shape)
    w = g.edge(2)
    admin_face(g, w)
    for i in [0, 1, 3]:
        w = g.edge(i)
        bays(
            g,
            0,
            w,
            round(w / 5.59),
            [(1.17, 4.16, True), (5.7, 16.3, False)],
            LIME,
            0.48,
            False,
            True,
        )
        ledges(g, w, [4.91])
        for s in [-1, 1]:
            u = w * 0.5 + s * (w * 0.5 - 7.3)
            gable(g, u, -0.84, g.h + 0.15, 14.02, 3.03, 3.55, False)
    g.frame()
    z = g.h + 0.18
    for s in [-1, 1]:
        hip(g, 0, 49 * s, 154, 26.1, z, 5.72, 7.61, 10.27)
        hip(g, 67.1 * s, 0, 21.47, 118, z, 5.42, 9.61, 9.85)
        hip(g, 39 * s, 0, 35.71, 20.86, z, 5.27, 7.35, 9.61)
        for t in [-1, 1]:
            x, y = 70 * s, t * 24
            g.box(LIME, x, y, z, 15.05, 13.04, 3.27, "flrbt")
            g.box(TRIM, x, y, z + 3.27, 15.5, 13.51, 0.49)
            hip(g, x, y, 14.78, 12.92, z + 3.76, 4.97, 1.6, 1.6)
        x = 71 * s
        g.box(LIME, x, 54.22, z, 13.98, 15.7, 3.31, "flrbt")
        g.box(TRIM, x, 54.22, z + 3.31, 14.53, 16.1, 0.46)
        hip(g, x, 54.22, 13.67, 15.35, z + 3.77, 5.34, 2, 2)
    hip(g, 0, 0, 42.31, 124, z, 8.11, 18.03, 9.1)
    for sign in [-1, 1]:
        # Roof lights on the transverse galleries flank the drum.
        g.frame(0, -sign * 10.2, sign, 0)
        for start, end in [(-51, -26), (26, 51)]:
            dormers(g, start, end, 4, z + 1.24, 2.36, 3.13)
        g.frame(sign * 20.8, 0, 0, sign)
        dormers(g, -44, -23, 3, z + 1.39, 2.81)
        dormers(g, 23, 44, 3, z + 1.39, 2.81)
    g.frame()
    g.box(LIME, 0, 0, z, 32.5, 32.5, 8.11)
    g.box(TRIM, 0, 0, z + 8.11, 33.1, 33.1, 0.62)
    cupola(g, 0, 0, z + 8.73, 11.55, 6.34, 1.42)

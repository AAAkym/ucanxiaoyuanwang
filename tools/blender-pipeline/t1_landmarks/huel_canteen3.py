"""郑东 p19 第三食堂. A deep south arcade under four groups of terracotta blades.

The right return in canteen2.jpg and the visible distant 18-storey block
match ENU edge 2. The sign PNGs supplied with the project take precedence
over temporary shop lettering. Back and service bays are interpretations.
"""

import sys
from itertools import pairwise
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from campus_hero import (
    BRICK,
    CURTAIN,
    DARK,
    EQUIP,
    GLASS,
    GRAY,
    LIME,
    PLINTH,
    STEEL,
    TRIM,
    maximum_inscribed_circle,
    run,
)
from sign_relief import relief


def storefront(g, a, b, y, z, top, n, door=False):
    g.plane(CURTAIN, a, b, y, z, top)
    pitch = (b - a) / n
    for j, x in enumerate(np.linspace(a, b, n + 1)):
        g.box(STEEL, x, y - 0.055, z, 0.086, 0.12, top - z, "flr")
        if door and j % 2 == 1:
            for dx in [-0.087, 0.087]:
                g.box(EQUIP, x + dx, y - 0.172, z + 0.77, 0.032, 0.071, 0.67, "flrtu")
                for h in [0.80, 1.4]:
                    g.box(EQUIP, x + dx, y - 0.092, z + h, 0.032, 0.16, 0.038, "ltur")
        if j < n and door:
            g.box(
                PLINTH, x + pitch / 2, y - 0.081, z, pitch - 0.09, 0.065, 0.135, "ftu"
            )
    for h in [z + 0.02, top - 0.064, top - 0.72]:
        g.box(STEEL, (a + b) / 2, y - 0.074, h, b - a, 0.147, 0.066, "ftu")


def shop_sign(g, a, b, d, z, i):
    x = (a + b) / 2
    g.box(PLINTH, x, d - 0.29, z, b - a - 0.14, 0.58, 0.76)
    g.box(
        [BRICK, DARK, PLINTH, BRICK][i % 4],
        x,
        d - 0.60,
        z + 0.043,
        b - a - 0.22,
        0.083,
        0.67,
    )
    # Small hooded downlights. No synthetic shop names or tenant logos.
    for u in np.linspace(a + 0.42, b - 0.42, 5):
        g.box(STEEL, u, d - 0.69, z + 0.66, 0.21, 0.256, 0.073)
        g.box(TRIM, u, d - 0.758, z + 0.65, 0.15, 0.102, 0.021, "u")


def handrail(g, x, y0, y1, z0, z1):
    for h in (0.52, 0.99):
        w = 0.047
        for side in (-1, 1):
            s = x + side * w
            p = [
                (s, y0, z0 + h),
                (s, y1, z1 + h),
                (s, y1, z1 + h + 0.079),
                (s, y0, z0 + h + 0.079),
            ]
            g.face(STEEL, *(p if side == 1 else p[::-1]))
        g.face(
            EQUIP,
            (x - w, y0, z0 + h + 0.079),
            (x + w, y0, z0 + h + 0.079),
            (x + w, y1, z1 + h + 0.079),
            (x - w, y1, z1 + h + 0.079),
        )
        g.face(
            STEEL,
            (x + w, y0, z0 + h),
            (x - w, y0, z0 + h),
            (x - w, y1, z1 + h),
            (x + w, y1, z1 + h),
        )
    for k in np.linspace(0, 1, 10):
        g.box(
            STEEL,
            x,
            y0 + k * (y1 - y0),
            z0 + k * (z1 - z0) - 0.09,
            0.061,
            0.071,
            1.11,
            "flrb",
        )


def stair(g, left, right):
    # The stair in canteen2.jpg climbs west, across the bay. Its lower end
    # aligns with the second column. Retain the open soffit above the shops.
    basis = g.basis
    x, y, c, s, _h = basis
    g.frame(x + c * right + 1.59 * s, y + s * right - 1.59 * c, -s, c)
    w = 5.54
    length = right - left
    rise = 3.90 / 26
    run = length / 26
    for j in range(26):
        z = 0.32 + rise * j
        g.plane(LIME, 0, w, j * run, z, z + rise)
        g.deck(LIME, 0, w, j * run, (j + 1) * run, z + rise)
        g.box(TRIM, w / 2, j * run, z + rise - 0.045, w, 0.049, 0.046, "ftu")
    g.plane(PLINTH, 0, w, 0, 0, 0.32)
    g.face(PLINTH, (w, 0, 0), (0, 0, 0), (0, length, 3.63), (w, length, 3.63))
    g.plane(PLINTH, w, 0, length, 3.63, 4.22)
    for side in (-1, 1):
        a = 0 if side == -1 else w
        b = a + 0.25 * side

        def cheek(t):
            return [(t, 0, 0), (t, length, 3.63), (t, length, 5.13), (t, 0, 1.23)]

        u, v = cheek(a), cheek(b)
        g.face(BRICK, *(v if side == 1 else v[::-1]))
        g.face(BRICK, *(u if side == -1 else u[::-1]))
        for k in range(4):
            j = (k + 1) % 4
            face = [u[k], u[j], v[j], v[k]]
            g.face(LIME if k == 2 else GRAY, *(face if side == 1 else face[::-1]))
    for xx in [0.095, w / 2, w - 0.095]:
        handrail(g, xx, 0, length, 0.47, 4.22)
    g.frame(*basis)
    # The landing returns around the column to the first-floor gallery.
    g.box(LIME, left - 0.87, 1.96, 3.64, 1.74, 7.6, 0.58)
    g.box(GRAY, left - 1.66, 1.80, 0.32, 0.30, 0.53, 3.32, "flrb")


def lanterns(g, cols):
    """Continuous upper masonry with four independently recessed screens."""
    for a, b in pairwise(cols):
        x = (a + b) / 2
        g.plane(GRAY, a, b, 0, 8.70, 10.24)
        g.plane(GRAY, a, b, 0, 14.36, g.h)
        g.deck(PLINTH, a, b, 0, 0.25, 10.24)
        g.deck(GRAY, b, a, 0, 0.25, 14.36)
        g.side(GRAY, a, 0, 0.25, 10.24, 14.36)
        g.side(GRAY, b, 0.25, 0, 10.24, 14.36)
        g.plane(GLASS, a, b, 0.25, 10.24, 14.36)
        for h in [10.28, 11.38, 12.64, 13.94, 14.26]:
            g.box(STEEL, x, 0.17, h, b - a, 0.17, 0.074, "ftu")
        for j, xx in enumerate(np.linspace(a + 0.94, b - 0.94, 6)):
            # Thin bronze frame at both sides of each projecting red-brick fin.
            g.box(BRICK, xx, 0.05, 10.24, 0.594, 0.40, 4.12, "flr")
            for dx in (-0.335, 0.335):
                g.box(STEEL, xx + dx, 0.14, 10.24, 0.09, 0.225, 4.12, "flr")
            if j != 5:
                g.box(
                    STEEL,
                    xx + (b - a - 1.88) / 10,
                    0.074,
                    10.24,
                    0.042,
                    0.12,
                    4.12,
                    "flr",
                )
        g.box(PLINTH, x, 0.055, 14.31, b - a, 0.28, 0.13, "ftu")


def arcade(g, cols, d):
    a, b = cols[0], cols[-1]
    g.side(PLINTH, a, 0, d, 0, 8.70)
    g.side(PLINTH, b, d, 0, 0, 8.70)
    g.deck(GRAY, b, a, 0, d, 8.70)
    g.box(GRAY, (a + b) / 2, d / 2, 0, b - a, d, 0.32, "ft")
    for i, (u, v) in enumerate(pairwise(cols)):
        g.box(LIME, (u + v) / 2, -0.27, 0, v - u, 0.54, 0.16, "flrt")
        storefront(g, u, v, d, 0.32, 3.29, 8, True)
        shop_sign(g, u, v, d, 3.29, i)
        storefront(g, u, v, d, 4.05, 7.96, 8)
        shop_sign(g, u, v, d, 7.94, i + 2)
        # Projecting beams and ceiling panels aligned to each 9.4 m bay.
        for j in range(3):
            w = (v - u) / 3
            x = u + (j + 0.5) * w
            g.box(LIME, x, d / 2, 8.57, w - 0.04, d, 0.13, "flru")
            g.box(TRIM, x, d * 0.31, 8.522, 0.41, 0.42, 0.05, "flrbu")
            g.box(PLINTH, u + j * w, d / 2, 8.24, 0.23, d, 0.46, "flru")
    for j, x in enumerate(cols):
        g.box(GRAY, x, 0.41, 0, 1.045, 1.21, 14.36, "flrb")
        g.box(PLINTH, x, 0.41, 0, 1.13, 1.29, 0.39, "flrbt")
        g.box(PLINTH, x, d / 2, 8.05, 0.99, d, 0.65, "flru")
        g.box(LIME, x - 0.47, -0.201, 0.4, 0.066, 0.045, 13.93, "flr")
        for y in np.arange(1.52, 8.4, 1.23):
            g.box(PLINTH, x, -0.20, y, 1.02, 0.025, 0.025, "ftu")
    g.box(
        LIME, (cols[0] + cols[2]) / 2, (5.03 + d) / 2, 3.93, cols[2] - a, d - 5.03, 0.29
    )
    stair(g, cols[0] + 0.65, cols[1] - 0.61)


def main(g, w):
    cols = [14.38, 23.92, 33.29, 42.20, 52.36]
    d = 7.2
    a, b = cols[0], cols[-1]
    # Broad signature pier on the east side. Avoid extending the glazing
    # behind this pier or spanning the void with a generic elevation.
    g.plane(PLINTH, b, w, 0, 0, 0.34)
    g.plane(GRAY, b, w, 0, 0.34, g.h)
    g.box(GRAY, w / 2, -0.056, 14.39, w, 0.125, 2.58, "flrtu")
    relief(g, "sign_canteen3_vertical.png", 54.85, 0, 10.20, 2.16, 8.61, EQUIP)
    relief(g, "sign_canteen3_top.png", 31.02, -0.119, 15.445, 43.11, 2.41, BRICK, 0.106)
    arcade(g, cols, d)
    lanterns(g, cols)
    # A short western wing with a pair of shop entrances below the media box.
    g.plane(PLINTH, 0, a, 0, 0, 0.32)
    for j in range(2):
        u, v = j * a / 2, (j + 1) * a / 2
        storefront(g, u, v, 0.22, 0.32, 3.30, 6, True)
        shop_sign(g, u, v, 0.22, 3.30, j)
        storefront(g, u, v, 0.22, 4.06, 7.72, 6)
        shop_sign(g, u, v, 0.22, 7.72, j + 2)
        g.box(GRAY, u + 0.21, 0.095, 0.32, 0.42, 0.27, 8.16, "flr")
    g.box(LIME, a / 2, -0.82, 3.92, a, 2.14, 0.30)
    g.box(GRAY, a / 2, -0.62, 0, a, 1.82, 0.32, "flrt")
    for h in [4.26, 4.73, 5.24]:
        g.box(STEEL, a / 2, -1.80, h, a, 0.085, 0.075)
    for x in np.linspace(0.02, a, 16):
        g.box(STEEL, x, -1.80, 4.22, 0.065, 0.082, 1.04)
    g.plane(GRAY, 0, a, 0, 8.48, g.h)
    g.box(PLINTH, a / 2, -0.234, 8.67, a - 1.03, 0.47, 5.70)
    g.box(DARK, a / 2, -0.48, 8.92, a - 1.49, 0.08, 5.23)
    g.camera((64.8, -26.88, 1.92), (46.315, 0, 12.385), 26.35)


def east_wing(g):
    w = g.edge(1)
    g.plane(PLINTH, 0, w, 0, 0, 0.41)
    # Six tiny square vents per group on the stone end wall.
    a, b = 11.42, 41.80
    g.plane(GRAY, 0, 7.61, 0, 0.41, g.h)
    g.plane(GRAY, 9.82, a, 0, 0.41, g.h)
    g.plane(GRAY, 7.61, 9.82, 0, 0.41, 1.88)
    for j in range(3):
        z = 1.88 + j * 4.82
        g.windows(7.61, 9.82, z, z + 2.55, 2, 3, GRAY)
        g.plane(GRAY, 7.61, 9.82, 0, z + 2.55, z + 4.82 if j < 2 else g.h)
    g.windows(a, b, 0.41, g.h, 10, 4, BRICK, True)
    for x in np.linspace(a + 0.59, b - 0.59, 6):
        g.box(BRICK, x, -0.47, 0.41, 1.00, 0.97, 15.59, "flr")
    g.box(BRICK, (a + b) / 2, -0.47, 14.73, b - a, 1.00, 1.26, "flrtu")
    g.box(GRAY, b + 2.4, -0.54, 0.41, 4.8, 1.1, 12.09, "flrt")
    g.plane(GRAY, b, b + 4.8, 0, 12.50, g.h)
    g.windows(b + 4.8, w, 0.41, g.h, 6, 4, GRAY, True)


def side(g, i):
    w = g.edge(i)
    g.plane(PLINTH, 0, w, 0, 0, 0.48)
    g.box(LIME, w / 2, -0.07, 0.48, w, 0.18, 0.127, "flrtu")
    count = max(2, round((w - 8) / 4.02))
    g.windows(0, 4, 0.48, g.h, 1, 4, GRAY)
    g.windows(4, w - 4, 0.48, g.h, count, 4, BRICK if i in (3, 5) else GRAY, True)
    g.windows(w - 4, w, 0.48, g.h, 1, 4, GRAY)
    for x in np.linspace(4, w - 4, count + 1)[::2]:
        g.box(PLINTH, x, -0.12, 0.48, 0.28, 0.31, g.h - 0.48, "flrt")
    for h in [3.94, 7.89, 11.89, 15.86]:
        g.box(LIME, w / 2, -0.088, h, w, 0.179, 0.13, "ftu")
    if i in (0, 4):
        x = w / 2
        g.box(LIME, x, -1.43, 0, 8.5, 2.87, 0.33, "flrt")
        g.box(TRIM, x, -1.28, 3.58, 8.31, 2.62, 0.28)
        g.box(CURTAIN, x, -0.45, 0.33, 7.38, 0.94, 3.25, "flr")
        storefront(g, x - 3.69, x + 3.69, -0.934, 0.33, 3.58, 8, True)


def arrays(g):
    # Aerial imagery separates three rows of long roof collectors, with
    # narrow maintenance alleys and a bank of exhausts on the west roof.
    px, py = maximum_inscribed_circle(g.plan, tolerance=0.10).coords[0]
    x, y, c, s, _ = g.basis
    px, py = (px - x) * c + (py - y) * s, -(px - x) * s + (py - y) * c
    for j in range(3):
        for i in range(20):
            u, v = 9.3 + i * 2.04, 4.01 + j * 18
            if abs(u - px) < 7.5 and v - 5 < py < v + 20:
                continue
            g.box(PLINTH, u, v + 7.4, 16.18, 1.95, 14.82, 0.32, "flrb")
            g.deck(CURTAIN, u - 0.975, u + 0.975, v, v + 14.81, 16.5)
            g.box(EQUIP, u - 0.95, v + 7.4, 16.5, 0.066, 14.82, 0.053, "flrt")
            for dy in np.linspace(0, 14.81, 6):
                g.deck(
                    STEEL, u - 0.975, u + 0.975, v + dy - 0.032, v + dy + 0.032, 16.526
                )
    for u in (-18, -9):
        for v in [16, 21, 26, 31]:
            g.box(EQUIP, u, v, 16.18, 3.42, 2.6, 1.14, "flrbt")
            for dx in [-0.81, 0.81]:
                g.ring(PLINTH, u + dx, v, 17.32, 0.74, 0.74, 0.22, 12)
                g.ring(DARK, u + dx, v, 17.54, 0.74, 0, 0, 12)


def design(g):
    assert (len(g.p), g.h, g.n) == (7, 16, 4)
    for i in (0, 3, 4, 5, 6):
        side(g, i)
    east_wing(g)
    w = g.edge(2)
    assert 57 < w < 58
    main(g, w)
    arrays(g)


run(__file__, "p19", design)

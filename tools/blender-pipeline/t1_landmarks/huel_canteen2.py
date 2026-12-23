"""郑东 p17 第二食堂 · 知味轩餐厅.

gate_close.jpg shows the short SW elevation. Esri Z18 shows both comb-like
eaves and the broad dark roof field. Unseen service elevations are estimates.
"""

import sys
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
    ROOF,
    STEEL,
    TRIM,
    Polygon,
    maximum_inscribed_circle,
    run,
)
from sign_relief import relief


def opening(g, a, b, y, z, top, nx, nz, doors=False):
    """Back glazing, projecting box mullions and individual door pulls."""
    g.plane(CURTAIN if doors else GLASS, a, b, y, z, top)
    for j in range(nx + 1):
        u = a + (b - a) * j / nx
        w = 0.12 if j % 8 == 0 else 0.069
        g.box(STEEL, u, y - 0.072, z, w, 0.145, top - z, "flr")
        if doors and j % 2 == 1:
            for dx in [-0.11, 0.11]:
                g.box(EQUIP, u + dx, y - 0.19, z + 0.78, 0.039, 0.066, 0.72, "flrtu")
                for h in [0.83, 1.43]:
                    g.box(EQUIP, u + dx, y - 0.10, z + h, 0.04, 0.16, 0.04, "lurt")
    for h in np.linspace(z + 0.04, top - 0.04, nz + 1):
        g.box(STEEL, (a + b) / 2, y - 0.085, h - 0.04, b - a, 0.16, 0.08, "ftu")


def tower(g, w):
    """Dark masonry piers, white stack panels and a glass return bay."""
    top = 16.31
    g.plane(PLINTH, 0, w, 0, 0, 0.42)
    for a, b in [(0, 3.8), (5, 6.74), (7.94, 9.46), (11.89, w)]:
        g.plane(PLINTH, a, b, 0, 0.42, top)
    for a, b in [(3.8, 5), (6.74, 7.94), (9.46, 11.89)]:
        g.side(PLINTH, a, 0, 0.225, 0.42, top)
        g.side(PLINTH, b, 0.225, 0, 0.42, top)
        g.deck(LIME, a, b, 0, 0.225, 0.42)
        g.deck(GRAY, b, a, 0, 0.225, top)
        opening(g, a, b, 0.225, 0.42, top, 2, 9)
        if a < 9:
            for z in [0.42, 4.3, 8.3, 12.04, 15.16]:
                g.box(
                    TRIM, (a + b) / 2, 0.10, z, b - a, 0.23, min(1.24, top - z), "ftu"
                )
        else:
            for z in [2.1, 6.24, 10.4]:
                g.box(PLINTH, (a + b) / 2, 0.148, z, b - a, 0.15, 0.32, "ftu")
    # A raised headwall and the four slim mast groups, clear of the canopy.
    g.side(PLINTH, 0, 7.5, 0, g.h, top)
    g.side(PLINTH, w, 0, 7.5, g.h, top)
    g.plane(PLINTH, w, 0, 7.5, g.h, top)
    g.deck(ROOF, 0, w, 0, 7.5, g.h + 0.18)
    g.box(PLINTH, w / 2, 3.75, top, w + 0.11, 7.61, 0.105)
    for i, x in enumerate([1.21, 3.2, 6.0, 8.27, 11.69]):
        y = 1.05 + 0.83 * (i % 2)
        z = top + 0.105
        g.box(EQUIP, x, y, z, 0.51, 0.50, 0.24, "flrbt")
        g.ring(STEEL, x, y, z + 0.24, 0.055, 0.055, 1.46, 8)
        g.ring(STEEL, x, y, z + 1.7, 0.055, 0, 0, 8)
        g.box(EQUIP, x, y - 0.15, z + 0.73, 0.29, 0.23, 0.89)
        for h in [0.8, 1.51]:
            g.box(STEEL, x, y - 0.1, z + h, 0.18, 0.45, 0.07)
    relief(g, "sign_canteen2_vertical.png", 2.02, 0, 10.48, 2.11, 7.73, EQUIP)


def slots(g, a, b, depth, n):
    """Actual open roof slots between longitudinal steel purlins."""
    g.box(PLINTH, (a + b) / 2, -0.11, 13.28, b - a + 0.35, 0.86, 0.71)
    g.box(STEEL, (a + b) / 2, -0.11, 13.99, b - a + 0.55, 1.04, 0.11)
    g.box(STEEL, (a + b) / 2, depth - 0.32, 13.27, b - a, 0.7, 0.57)
    for j, x in enumerate(np.linspace(a, b, n + 1)):
        w = 0.89 if j % 5 == 0 else 0.36
        g.box(PLINTH, x, depth / 2, 13.45, w, depth, 0.47)
        g.box(ROOF, x, depth / 2, 13.92, w + 0.07, depth, 0.068, "flrbt")
    for x in np.linspace(a, b, n * 2 + 1):
        g.box(STEEL, x, -0.552, 13.31, 0.025, 0.036, 0.66, "flr")


def plaza(g, a, b, depth):
    """Two open halls stacked over the broad flight to the shop windows."""
    d = depth
    g.side(PLINTH, a, 0, d, 0, g.h)
    g.side(PLINTH, b, d, 0, 0, g.h)
    g.box(LIME, (a + b) / 2, d / 2, 0, b - a, d, 0.47, "ft")
    for i in range(3):
        g.box(
            LIME,
            (a + b) / 2,
            -1.15 + 0.4 * i,
            0,
            b - a - 0.36 * i,
            0.41,
            0.12 + 0.115 * i,
            "flrt",
        )
    opening(g, a, b, d, 0.47, 3.59, 28, 1, True)
    g.box(STEEL, (a + b) / 2, d - 0.095, 2.95, b - a, 0.19, 0.12, "ftu")
    for i in range(4):
        x = a + (b - a) * (i + 0.5) / 4
        g.box(PLINTH, x, d - 0.17, 3.01, (b - a) / 4 - 0.08, 0.36, 0.59, "flrtu")
        g.box(
            [BRICK, PLINTH, BRICK, DARK][i],
            x,
            d - 0.36,
            3.075,
            (b - a) / 4 - 0.24,
            0.042,
            0.46,
            "flrtu",
        )
    g.box(LIME, (a + b) / 2, d / 2, 3.6, b - a, d, 0.78, "uft")
    g.box(TRIM, (a + b) / 2, 0.076, 3.65, b - a, 0.29, 0.69, "ftu")
    g.box(PLINTH, (a + b) / 2, 0.23, 4.38, b - a, 0.47, 0.17, "ftb")
    opening(g, a, b, d, 4.38, g.h, 28, 8)
    # A handful of tilted opening lights in the shaded glass field.
    for j, k in [(5, 4), (10, 5), (15, 3), (19, 4), (21, 2), (24, 6)]:
        x = a + (b - a) * j / 28
        z = 4.38 + (g.h - 4.38) * k / 8
        g.face(
            DARK,
            (x, d - 0.41, z),
            (x + 1.14, d - 0.41, z),
            (x + 1.14, d - 0.18, z + 1.03),
            (x, d - 0.18, z + 1.03),
        )
        g.box(STEEL, x + 0.57, d - 0.42, z, 1.14, 0.08, 0.075)
    for x in [20.46, 36.25]:
        g.box(TRIM, x, 0.57, 0.47, 0.77, 0.87, 14.02 - 0.47, "flrb")
        g.box(PLINTH, x, 0.57, 0.47, 0.91, 1.01, 0.34, "flrbt")
        for z in [4.55, 6.40, 8.3, 10.20, 12.1]:
            g.box(LIME, x, 0.57, z, 0.79, 0.89, 0.046, "flrb")
        g.box(LIME, x, d / 2, 3.35, 0.71, d, 0.25, "flru")
        g.box(PLINTH, x, d / 2, 13.77, 0.69, d, 0.25, "flru")
    # Outer comb floats over the glazed line, visibly open from below.
    basis = g.basis
    g.frame(*basis[:4], z=0.74)
    slots(g, a, b, d, 20)
    g.frame(*basis)
    # Keep the steel support frame, hung sign and LED basket independent.
    x = 26.66
    for s in [-1, 1]:
        g.box(STEEL, x + s * 4.68, 0.70, 10.9, 0.095, 0.11, 3.35)
        g.box(STEEL, x + s * 5.30, 0.78, 7.14, 0.11, 1.34, 0.095)
    g.box(TRIM, x, 0.68, 9.82, 10.93, 0.29, 1.66)
    g.box(STEEL, x, 0.51, 9.86, 10.83, 0.06, 1.58)
    g.sign("sign_canteen2_board.png", x, 0.463, 10.65, 10.91, 1.66)
    g.box(EQUIP, x, 0.78, 6.03, 10.65, 1.61, 0.16)
    for h in [6.18, 7.23]:
        g.box(EQUIP, x, -0.048, h, 10.59, 0.10, 0.076)
    for j, xx in enumerate(np.linspace(x - 5.2, x + 5.2, 31)):
        for k in [-1, 1]:
            u = xx + 0.31 * k
            g.face(
                EQUIP,
                (xx - 0.024, -0.07, 6.23),
                (xx + 0.024, -0.07, 6.23),
                (u + 0.024, -0.07, 7.23),
                (u - 0.024, -0.07, 7.23),
            )
    g.box(BRICK, x, -0.133, 6.39, 3.71, 0.10, 0.72)


def screen(g, a, b):
    """Clad projecting room with a screen and six inset light slots."""
    x = (a + b) / 2
    g.plane(PLINTH, a, b, 0, 0, 0.41)
    g.plane(BRICK, a, b, 0, 0.41, 3.6)
    for u in np.linspace(a + 1.1, b - 1.1, 9):
        g.box(PLINTH, u, -0.07, 1.18, 0.5, 0.15, 0.32)
        g.box(DARK, u, -0.15, 1.22, 0.39, 0.025, 0.23, "flrtu")
    g.deck(LIME, b, a, -0.95, 0, 3.6)
    g.side(GRAY, a, 0, -0.95, 3.6, g.h)
    g.side(GRAY, b, -0.95, 0, 3.6, g.h)
    g.deck(GRAY, a, b, -0.95, 0, g.h)
    g.plane(PLINTH, a, b, -0.95, 3.6, g.h)
    for i in range(10):
        p = a + i * (b - a) / 10
        for j in range(10):
            z = 3.60 + j * 0.94
            g.box(
                LIME,
                p + 0.05 * (b - a),
                -1.013,
                z + 0.015,
                0.1 * (b - a) - 0.034,
                0.13,
                0.91,
                "flrtu",
            )
    for u in np.linspace(a + 2, b - 2, 6):
        g.box(STEEL, u, -1.16, 12.27, 2.24, 0.18, 0.39)
        g.box(DARK, u, -1.25, 12.31, 2.04, 0.05, 0.274, "flrtu")
    x -= 1.48
    g.box(PLINTH, x, -1.34, 6.53, 9.7, 0.56, 5.38)
    g.box(DARK, x, -1.64, 6.73, 9.27, 0.06, 4.98, "flrtu")
    for s in [-1, 1]:
        g.box(EQUIP, x + 4.73 * s, -1.73, 6.49, 0.24, 0.28, 5.46)
        g.box(EQUIP, x, -1.73, 9.12 + 2.61 * s, 9.68, 0.29, 0.23)
    x += 1.48
    g.box(LIME, x, -0.45, g.h, b - a, 1.26, 1.78)
    g.box(PLINTH, x, -0.46, g.h + 1.78, b - a + 0.15, 1.38, 0.52)
    g.box(STEEL, x, -0.48, g.h + 2.30, b - a + 0.34, 1.66, 0.10)


def return_wall(g, i):
    w = g.edge(i)
    g.plane(PLINTH, 0, w, 0, 0, 0.5)
    g.box(GRAY, w / 2, -0.05, 0.5, w, 0.15, 0.17, "flrt")
    if i == 4:
        # The long return has its own slot roof. Its depth was read from Z18.
        a, b, d = 10.2, w - 9.8, 5.46
        g.windows(0, a, 0.5, g.h, 3, 3, GRAY, True)
        g.windows(b, w, 0.5, g.h, 3, 3, GRAY, True)
        g.side(GRAY, a, 0, d, 0.5, g.h)
        g.side(GRAY, b, d, 0, 0.5, g.h)
        g.deck(LIME, a, b, 0, d, 0.5)
        opening(g, a, b, d, 0.5, 4.22, 48, 1, True)
        opening(g, a, b, d, 4.22, g.h, 60, 6)
        for x in np.linspace(a, b, 10):
            g.box(LIME, x, 0.31, 0, 0.64, 0.84, 13.40, "flrbt")
            g.box(PLINTH, x, d / 2, 12.84, 0.69, d, 0.47)
        slots(g, a, b, d, 45)
        g.box(LIME, (a + b) / 2, d / 2, 3.72, b - a, d, 0.5)
        return notch(g, a, b, d)
    piers = max(2, round(w / 4.1))
    g.windows(0, w, 0.5, g.h, piers, 3, BRICK if i in (1, 3) else GRAY, True)
    for j in range(0, piers + 1, 3):
        g.box(GRAY, j * w / piers, -0.121, 0.52, 0.37, 0.27, g.h - 0.52, "flrt")
    for z in [4.28, 8.5, 12.78]:
        g.box(LIME, w / 2, -0.13, z, w, 0.28, 0.15, "ftu")
    if i in (0, 3):
        x = w * 0.5
        g.box(CURTAIN, x, -0.36, 0.22, 6.18, 0.78, 3.35, "flr")
        for u in np.linspace(x - 3.06, x + 3.06, 7):
            g.box(STEEL, u, -0.82, 0.22, 0.09, 0.155, 3.35, "flr")
        g.box(GRAY, x, -1.12, 3.57, 7.01, 2.38, 0.23)
        g.box(LIME, x, -0.78, 0, 6.64, 1.77, 0.22, "flrt")


def notch(g, a, b, depth):
    x, y, c, s, _ = g.basis
    return Polygon(
        [
            (x + c * u - s * v, y + s * u + c * v)
            for u, v in [(a, -1), (b, -1), (b, depth), (a, depth)]
        ]
    )


def roof_arrays(g):
    ox, oy = maximum_inscribed_circle(g.roof_shape, tolerance=0.10).coords[0]
    x, y, c, s, _ = g.basis
    ox, oy = (ox - x) * c + (oy - y) * s, -(ox - x) * s + (oy - y) * c
    for j in range(18):
        v = 18 + j * 2.61
        for i in range(5):
            u = 2.1 + i * 10.29
            if u - 5 < ox < u + 15.1 and abs(oy - v) < 7:
                continue
            g.box(PLINTH, u + 5, v + 0.39, 13.18, 9.97, 0.32, 0.36, "flrb")
            g.face(
                CURTAIN,
                (u, v, 13.46),
                (u + 10, v, 13.46),
                (u + 10, v + 2.29, 14.02),
                (u, v + 2.29, 14.02),
            )
            g.box(EQUIP, u + 5, v + 2.27, 13.18, 10, 0.085, 0.86, "fbt")
            for dx in [0, 2.5, 5, 7.5, 10]:
                g.face(
                    EQUIP,
                    (u + dx - 0.023, v, 13.48),
                    (u + dx + 0.023, v, 13.48),
                    (u + dx + 0.023, v + 2.29, 14.04),
                    (u + dx - 0.023, v + 2.29, 14.04),
                )


def design(g):
    assert (len(g.p), g.h, g.n) == (6, 13, 3)
    for i in range(4):
        return_wall(g, i)
    side = return_wall(g, 4)
    w = g.edge(5)
    assert 65 < w < 66
    a, b, d = 12.24, 45.21, 6.75
    g.roof_shape = g.plan.difference(
        notch(g, a, b, d).union(notch(g, -1, a, 7.5))
    ).difference(side)
    tower(g, a)
    plaza(g, a, b, d)
    screen(g, b, w)
    roof_arrays(g)
    g.camera((-47.84, -77.84, 1.94), (26.59, 0, 12.27), 77.94)


run(__file__, "p17", design)

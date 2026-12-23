"""建树楼 courtyard block, p12. The courtyard and envelope come from Z18.
Only the upper corner, lettering, slits and grille are visible in the photos.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campus_hero import (
    GRAY,
    TRIM,
    PLINTH,
    BRICK,
    STEEL,
    GLASS,
    CURTAIN,
    GOLD,
    LIME,
    run,
)
from shapely import orient_polygons


def screen(g, a, b, z, Z, mesh=False):
    # Insulating glass with narrow pressure plates under a projecting sun screen.
    g.side(GRAY, a, 0, 0.24, z, Z)
    g.side(GRAY, b, 0.24, 0, z, Z)
    g.deck(PLINTH, a, b, 0, 0.24, z)
    g.deck(GRAY, b, a, 0, 0.24, Z)
    g.plane(CURTAIN, a, b, 0.24, z, Z)
    count = max(1, round((b - a) / 1.36))
    for i in range(count + 1):
        g.box(STEEL, a + (b - a) * i / count, 0.18, z, 0.081, 0.12, Z - z, "flr")
    for i in range(round((Z - z) / 1.85)):
        g.box(STEEL, (a + b) / 2, 0.15, z + i * 1.85, b - a, 0.12, 0.076, "ftu")
    if mesh:
        bars = round((b - a) / 0.55)
        for i in range(bars + 1):
            g.box(BRICK, a + (b - a) * i / bars, -0.096, z, 0.085, 0.20, Z - z, "flrtu")
        for j in range(int((Z - z) / 0.55) + 1):
            g.box(BRICK, (a + b) / 2, -0.084, z + 0.55 * j, b - a, 0.17, 0.089, "ftu")


def punched(g, a, b, cols):
    step = (b - a) / cols
    for j in range(cols):
        u = a + step * (j + 0.5)
        l, r = u - step * 0.37, u + step * 0.37
        g.plane(GRAY, u - step * 0.5, l, 0, 0, g.h)
        g.plane(GRAY, r, u + step * 0.5, 0, 0, g.h)
        for i in range(g.n):
            z = i * g.h / g.n
            lo, hi = z + 0.92, z + 3.73
            g.plane(GRAY, l, r, 0, z, lo)
            g.plane(GRAY, l, r, 0, hi, z + g.h / g.n)
            g.side(GRAY, l, 0, 0.22, lo, hi)
            g.side(GRAY, r, 0.22, 0, lo, hi)
            g.deck(PLINTH, l, r, 0, 0.22, lo)
            g.deck(GRAY, r, l, 0, 0.22, hi)
            g.plane(
                PLINTH if j >= cols - 2 and cols == 6 else GLASS, l, r, 0.22, lo, hi
            )
            g.box(STEEL, u, 0.18, lo, 0.078, 0.08, hi - lo, "flr")
            g.box(STEEL, u, 0.16, hi - 0.49, r - l, 0.08, 0.064, "ftu")
            g.box(BRICK, u, 0.066, lo, r - l, 0.082, 0.86, "ft")
            for k in range(7):
                g.box(PLINTH, u, 0.008, lo + 0.09 + k * 0.113, r - l, 0.069, 0.04, "ft")


def portal(g, a, b):
    g.plane(GRAY, a, b, 0, 0, 0.6)
    screen(g, a, b, 0.6, g.h - 0.95, True)
    g.plane(GRAY, a, b, 0, g.h - 0.95, g.h)
    u = (a + b) / 2
    for i in range(4):
        d = 4 - i * 0.4
        g.box(LIME, u, -d / 2, i * 0.15, b - a + 1.6, d, 0.15, "flrt")
    g.box(CURTAIN, u, -0.36, 0.6, b - a, 0.4, 3.5, "flrt")
    for j in range(7):
        g.box(STEEL, a + (b - a) * j / 6, -0.59, 0.6, 0.10, 0.12, 3.5, "flr")
    g.box(STEEL, u, -0.59, 3.25, b - a, 0.17, 0.13)
    g.box(PLINTH, u, -1.47, 4.1, b - a + 1.3, 3, 0.22)
    g.box(TRIM, u, -1.51, 4.32, b - a + 1.55, 3.1, 0.11)
    for j in (a, b):
        g.box(GRAY, j, -2.45, 0.6, 0.43, 0.45, 3.5)


def design(g):
    for i in range(4):
        w = g.edge(i)
        g.box(PLINTH, w / 2, -0.046, 0, w, 0.095, 0.54, "flrt")
        if i == 2:
            g.camera((w + 63, -67, 1.6), (w + 0.03, 0, 14.45), 110.6, -0.008, 0)
            a, b = w / 2 - 4.1, w / 2 + 4.1
            punched(g, 0, a, 7)
            portal(g, a, b)
            punched(g, b, w - 4.4, 6)
            g.plane(GRAY, w - 4.4, w, 0, 0, g.h)
            g.text("建树楼", w - 2.46, -0.002, 17.78, 1.18, 6.12, mat=GOLD)
        elif i == 1:
            g.plane(GRAY, 0, 5.2, 0, 0, g.h)
            for a, b in [(5.2, 6.44), (7.12, 7.86), (9.77, 19.9), (25.3, 34.7)]:
                g.plane(GRAY, a, b, 0, 0, 1.1)
                screen(g, a, b, 1.1, g.h - 1.1, a > 20)
                g.plane(GRAY, a, b, 0, g.h - 1.1, g.h)
            for a, b in [(6.44, 7.12), (7.86, 9.77), (19.9, 21.2), (34.7, 36.3)]:
                g.plane(GRAY, a, b, 0, 0, g.h)
            punched(g, 21.2, 25.3, 1)
            punched(g, 36.3, w, 2)
        elif i == 3:
            punched(g, 0, 4, 1)
            screen(g, 4, 14, 0.6, g.h - 0.9, True)
            g.plane(GRAY, 4, 14, 0, 0, 0.6)
            g.plane(GRAY, 4, 14, 0, g.h - 0.9, g.h)
            punched(g, 14, w, 9)
        else:
            g.windows(0, w, 0, g.h, 15, g.n, rich=True)
    for ring in orient_polygons(g.plan).interiors:
        for a, b in zip(ring.coords, list(ring.coords)[1:]):
            w = g.along(a, b)
            g.windows(0, w, 0, g.h, round(w / 3.7), g.n)
            g.box(PLINTH, w / 2, -0.04, 0, w, 0.08, 0.5, "ft")
    # Z18 reveals a rectangular white service lattice on all four wings.
    for i in range(4):
        w = g.edge(i)
        for j in range(2, round(w / 4.5) - 1):
            g.box(LIME, j * 4.5, 3.37, g.h + 0.18, 0.17, 5.65, 0.16, "flrt")
        g.box(LIME, w / 2, 4.4, g.h + 0.18, w - 2.2, 0.18, 0.16, "fbt")


if __name__ == "__main__":
    run(__file__, "p12", design)

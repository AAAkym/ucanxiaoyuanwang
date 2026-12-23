"""p00, administrative building. teaching.jpg is an uncertain attribution.
Keep the electronic display and lobby mullions without guessing a name or message.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from campus_hero import (
    GRAY,
    TRIM,
    PLINTH,
    BRICK,
    STEEL,
    GLASS,
    CURTAIN,
    EQUIP,
    LIME,
    DARK,
    run,
)

LEVELS = [0, 5.8, 9.95, 14.1, 18.25, 22.4, 26]


def condenser(g, x, z):
    g.box(EQUIP, x, -0.39, z, 1.12, 0.57, 0.81, "flrtu")
    g.plane(PLINTH, x - 0.365, x + 0.205, -0.685, z + 0.136, z + 0.704)
    for k in range(5):
        g.plane(
            EQUIP,
            x - 0.375,
            x + 0.213,
            -0.692,
            z + 0.155 + 0.114 * k,
            z + 0.179 + 0.114 * k,
        )
    g.box(STEEL, x, -0.37, z - 0.093, 1.19, 0.68, 0.093, "ftu")


def bay(g, a, b, plant, detail):
    x = (a + b) * 0.5
    w = min(2.55, 0.65 * (b - a))
    l, r = x - w * 0.5, x + w * 0.5
    g.plane(GRAY, a, l, 0, 0, 22.4)
    g.plane(GRAY, r, b, 0, 0, 22.4)
    prev = 0
    for i in range(5):
        z = LEVELS[i]
        lo, hi = z + (1.18 if i else 1.67), LEVELS[i + 1] - (0.71 if i else 1.58)
        g.plane(GRAY, l, r, 0, prev, lo)
        g.side(PLINTH, l, 0, 0.225, lo, hi)
        g.side(PLINTH, r, 0.225, 0, lo, hi)
        g.deck(PLINTH, r, l, 0, 0.225, hi)
        g.deck(LIME, l, r, 0, 0.225, lo)
        g.plane(GLASS, l, r, 0.225, lo, hi)
        for k in (-1, 1):
            g.box(EQUIP, x + k * w * 0.177, 0.19, lo, 0.064, 0.07, hi - lo, "flr")
        g.box(TRIM, x, 0.143, hi - 0.43, w, 0.08, 0.075, "ftu")
        if plant:
            g.plane(PLINTH, l, r, -0.014, lo - 0.86, lo)
            for k in range(4):
                g.box(BRICK, x, -0.042, lo - 0.75 + k * 0.19, w, 0.06, 0.052, "ft")
            if i and detail and (i % 3 or x < 70):
                condenser(g, x, lo - 0.88)
        prev = hi
    g.plane(GRAY, l, r, 0, prev, 22.4)


def clerestory(g, a, b, n):
    x = (a + b) / 2
    g.plane(BRICK, a, b, 0, 22.4, 23.23)
    g.plane(BRICK, a, b, 0, 25.54, 26)
    g.deck(PLINTH, b, a, 0, 0.19, 25.54)
    g.deck(TRIM, a, b, 0, 0.19, 23.23)
    g.side(BRICK, a, 0, 0.19, 23.23, 25.54)
    g.side(BRICK, b, 0.19, 0, 23.23, 25.54)
    g.plane(GLASS, a, b, 0.19, 23.23, 25.54)
    for i in range(n + 1):
        u = a + (b - a) * i / n
        g.box(BRICK, u, 0.034, 22.4, 0.37, 0.34, 3.42, "flr")
        if i < n:
            for k in (1, 2):
                g.box(
                    TRIM,
                    u + (b - a) / n * k / 3,
                    0.14,
                    23.23,
                    0.066,
                    0.095,
                    2.31,
                    "flr",
                )
    g.box(TRIM, x, -0.65, 25.72, b - a, 1.44, 0.28)
    g.box(LIME, x, -1.39, 25.66, b - a, 0.085, 0.35, "ftu")


def foyer(g, x):
    a, b = x - 4, x + 4
    g.plane(PLINTH, a, b, 0, 0, 0.64)
    g.plane(DARK, a, b, 0.225, 0.64, 5.82)
    g.plane(CURTAIN, a, b, 0.225, 5.82, 17.77)
    g.side(GRAY, a, 0, 0.225, 0.64, 17.77)
    g.side(GRAY, b, 0.225, 0, 0.64, 17.77)
    g.deck(GRAY, b, a, 0, 0.225, 17.77)
    g.deck(PLINTH, a, b, 0, 0.225, 0.64)
    for j in range(7):
        u = a + j * 8 / 6
        g.box(STEEL, u, 0.128, 0.64, 0.092, 0.20, 16.9, "flr")
        if j in (2, 3):
            g.box(EQUIP, u + 0.16, -0.017, 1.16, 0.04, 0.09, 1.52)
    for z in (0.67, 4.23, 5.45, 6.16, 7.8, 9.47, 11.14, 12.81, 14.48, 16.15, 17.46):
        g.box(STEEL, x, 0.089, z, 8, 0.18, 0.078, "ftu")
    g.box(STEEL, x, -0.05, 4.67, 7.7, 0.23, 0.88)
    g.box(BRICK, x, -0.19, 4.78, 7.5, 0.06, 0.66, "f")
    for j in (-1, 1):
        g.box(LIME, x + j * 5.17, -3.26, 0.64, 1.06, 1.13, 4.76, "flrb")
        for i in range(1, 5):
            g.box(
                PLINTH, x + j * 5.17, -3.26, 0.64 + i * 0.90, 1.08, 1.15, 0.018, "flrb"
            )
    g.box(LIME, x, -2, 5.4, 12.53, 4, 1.36)
    for j in range(-5, 6):
        g.plane(PLINTH, x + j - 0.009, x + j + 0.009, -4.009, 5.4, 6.76)
    g.box(TRIM, x, -1.91, 5.35, 12.25, 3.8, 0.058)
    for i in range(4):
        d = 5.6 - i * 0.36
        g.box(LIME, x, -d / 2, 0.16 * i, 13, d, 0.16, "flrt")
    # A sloped stone ramp under the handrail, aligned to the fourth tread.
    g.face(
        LIME,
        (x + 6.5, -3.65, 0.64),
        (x + 12.94, -3.65, 0.06),
        (x + 12.94, -2, 0.06),
        (x + 6.5, -2, 0.64),
    )
    for side in (-3.65, -2):
        g.face(
            PLINTH,
            (x + 6.5, side, 0),
            (x + 12.94, side, 0),
            (x + 12.94, side, 0.06),
            (x + 6.5, side, 0.64),
        )
    for j in range(8):
        g.box(STEEL, x + 6.5 + j * 0.92, -3.54, 0.66 - 0.082 * j, 0.055, 0.055, 1)
    for off in (0.0, 0.31):
        g.face(
            EQUIP,
            (x + 6.5, -3.58, 1.68 - off),
            (x + 12.94, -3.58, 1.1 - off),
            (x + 12.94, -3.58, 1.17 - off),
            (x + 6.5, -3.58, 1.75 - off),
        )
    g.windows(a, b, 17.77, 22.4, 2, 1, rich=True)
    condenser(g, x - 3.28, 18.04)
    for j in (-1, 1):
        g.box(PLINTH, x + j * 4.37, -0.065, 6.8, 0.64, 0.15, 11.25, "flrt")
        g.box(TRIM, x + j * 4.45, -0.09, 2.64, 0.4, 0.11, 0.52, "flrt")
    for j in range(-5, 6):
        u = x + 4.53 * j
        g.box(STEEL, u, -0.146, 22.08, 1.22, 0.45, 0.086, "flrtu")
        if j % 2:
            condenser(g, u, 22.18)


def design(g):
    for i in range(8):
        w = g.edge(i)
        mid = w / 2
        g.box(PLINTH, mid, -0.035, 0, w, 0.078, 0.62, "flrt")
        if i != 7:
            n = round(w / 5.15)
            g.windows(0, w, 0, 22.4, n, 5)
            clerestory(g, 0, w, n)
            for j in range(2, n, 4):
                g.box(PLINTH, j * w / n, -0.09, 0.62, 0.22, 0.18, 21.78, "flr")
            continue
        g.camera((mid + 13.96, -23.25, 2), (mid + 1.55, 0, 10.78), 31.35, -0.094, 0.12)
        for j in (-1, 1):
            dx = (mid - 4) / 15
            for k in range(15):
                u = mid + j * (4 + (k + 0.5) * dx)
                bay(
                    g,
                    u - dx / 2,
                    u + dx / 2,
                    (k % 4 in (0, 1) if j > 0 else k % 4 in (2, 3)),
                    k < 8 and (k % 4 == 0 if j > 0 else k % 4 == 2),
                )
                if k % 4 == 2:
                    g.box(EQUIP, u + j * dx / 2, -0.13, 0.6, 0.124, 0.158, 25.1, "flr")
        clerestory(g, 0, w, 34)
        foyer(g, mid)
        g.box(GRAY, mid, 5.3, 26.18, 9.8, 4, 2.22, "flrbt")
        g.box(LIME, mid, 5.3, 28.4, 10.21, 4.45, 0.21)
        for j in range(6):
            g.box(PLINTH, mid - 3.61 + 1.42 * j, 3.26, 26.79, 1.13, 0.12, 1.02, "flrt")


if __name__ == "__main__":
    run(__file__, "p00", design)

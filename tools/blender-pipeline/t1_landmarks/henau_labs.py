"""First experimental building · west aerial, south elevation and double courts.

May 2022 photographs 01, 02 and 04. The outer towers and galleries are
open extensions beyond the H-shaped floor slab. Heights are fitted visual
estimates. Use the source's four levels and an attic, with no inferred signs.
"""

import itertools
from math import cos, pi, sin

import numpy as np
from henau_classical import (
    CURTAIN,
    GLASS,
    GRAY,
    LIME,
    PLINTH,
    SLATE,
    STEEL,
    TRIM,
    cupola,
    dormers,
    gable,
    hip,
    ledges,
    plate,
    shaft,
)


def lights(g, a, b, count, front=False):
    """Glazing in a real 22 cm reveal behind two projecting arrises."""
    pitch = (b - a) / count
    prev = a
    for j in range(count):
        x = a + (j + 0.5) * pitch
        l, r = x - pitch * 0.216, x + pitch * 0.216
        g.strip(LIME, prev, l, 0, 0, g.h)
        prev = r
        base = 0
        for k in range(5):
            z = 1.14 + k * 4.54
            t = z + 2.46
            g.strip(LIME, l, r, 0, base, z)
            g.side(LIME, l, 0, 0.22, z, t)
            g.side(LIME, r, 0.22, 0, z, t)
            g.deck(TRIM, l, r, 0, 0.22, z)
            g.plane(GLASS, l, r, 0.22, z, t)
            if front and k == 4:
                peak = t + (r - l) * 0.5
                pts = [
                    (l, 0, t),
                    (l + 0.15 * (r - l), 0, t + 0.71 * (peak - t)),
                    (x, 0, peak),
                    (r - 0.15 * (r - l), 0, t + 0.71 * (peak - t)),
                    (r, 0, t),
                ]
                for p, q in itertools.pairwise(pts):
                    g.face(LIME, p, q, (q[0], 0, peak + 0.02), (p[0], 0, peak + 0.02))
                    g.face(TRIM, q, p, (p[0], 0.22, p[2]), (q[0], 0.22, q[2]))
                g.face(GLASS, *[(p[0], 0.22, p[2]) for p in reversed(pts)])
                base = peak + 0.02
            else:
                g.deck(LIME, r, l, 0, 0.22, t)
                base = t
            if front and 0 < k < 4:
                g.box(STEEL, x, 0.156, z, 0.069, 0.099, t - z, "flr")
        g.strip(LIME, l, r, 0, base, g.h)


def porch(g, x, width, depth):
    # A central recessed glass lobby beneath the paired freestanding order.
    g.strip(LIME, x - width / 2, x + width / 2, 0, 0, 0.86)
    pitch = width / 5
    for j in range(-2, 3):
        u = x + j * pitch
        l, r = u - pitch * 0.5, u + pitch * 0.5
        g.strip(LIME, l, l + 0.94, 0, 0.86, g.h)
        g.strip(LIME, r - 0.94, r, 0, 0.86, g.h)
        g.side(LIME, l + 0.94, 0, 0.23, 0.86, g.h)
        g.side(LIME, r - 0.94, 0.23, 0, 0.86, g.h)
        g.plane(CURTAIN, l + 0.94, r - 0.94, 0.23, 0.86, g.h)
        g.box(STEEL, u, 0.14, 0.86, 0.15, 0.14, g.h - 0.86, "flr")
        for k in range(1, 6):
            g.box(LIME, u, -0.02, 4.54 * k - 0.21, pitch - 1.8, 0.53, 0.48, "ftu")
    g.box(GRAY, x, -depth / 2, 0, width + 0.3, depth + 0.1, 0.86)
    for i in range(5):
        g.box(
            PLINTH,
            x,
            -depth - 0.25 - 0.46 * i,
            0,
            width * 0.69 + 0.37 * i,
            0.48,
            0.86 - i * 0.165,
            "flrt",
        )
    for sign in [-1, 1]:
        for fraction in [0.17, 0.37, 0.445]:
            shaft(
                g,
                x + sign * width * fraction,
                -depth + 1.27,
                0.86,
                g.h - 0.91,
                0.78,
                10,
            )
    g.box(TRIM, x, -depth / 2, g.h - 0.93, width + 0.5, depth + 0.4, 1.17)
    gable(g, x, -depth - 0.37, g.h + 1.61, width + 0.93, 6.08, depth + 11.5)


def turret(g, x, y):
    """Eight-sided corner stair, top lantern and conical finial."""
    g.frame()
    previous = 0
    for m, z, r, R, h in [
        (GRAY, 0, 6, 6, 0.73),
        (LIME, 0.73, 5.74, 5.74, 4.14),
        (TRIM, 4.87, 6, 6, 0.37),
        (LIME, 5.24, 5.74, 5.74, g.h - 5.24),
        (TRIM, g.h, 6.22, 6.22, 0.51),
        (LIME, g.h + 0.51, 5.62, 5.62, 3.05),
        (TRIM, g.h + 3.56, 5.95, 5.95, 0.5),
        (GRAY, g.h + 4.06, 5.95, 0, 0),
        (TRIM, g.h + 4.06, 3.53, 3.53, 1.08),
        (GLASS, g.h + 5.14, 2.92, 2.92, 4.13),
        (TRIM, g.h + 9.27, 3.61, 3.61, 0.56),
        (LIME, g.h + 9.83, 3.61, 1.55, 3.12),
        (TRIM, g.h + 12.95, 1.79, 1.79, 0.47),
        (SLATE, g.h + 13.42, 1.52, 0.47, 2.54),
        (TRIM, g.h + 15.96, 0.57, 0, 0.96),
    ]:
        if previous != r and previous:
            # Close each change in radius, including the undersides of the mouldings.
            g.ring(m, x, y, z, previous, r, 0, 8)
        g.ring(m, x, y, z, r, R, h, 8)
        previous = R
    for j in range(8):
        a = (j + 0.5) * pi / 4
        s, c = sin(a), cos(a)
        g.frame(x, y, -s, c)
        g.box(GLASS, 0, -5.32, 1.08, 1.77, 0.09, 3.04, "flr")
        g.box(CURTAIN, 0, -5.32, 5.69, 1.3, 0.1, g.h - 6.51, "flr")
        g.box(STEEL, 0, -5.43, 5.69, 0.09, 0.14, g.h - 6.51, "flr")
        # Moulded stone bosses on the upper frieze, above the tall lights.
        if j % 2:
            for k in range(8):

                def rim(i, r, depth):
                    return r * cos(i * pi / 4), depth, g.h + 2.01 + r * sin(i * pi / 4)

                g.face(
                    TRIM,
                    rim(k, 1, -5.26),
                    rim(k, 1.25, -5.22),
                    rim(k + 1, 1.25, -5.22),
                    rim(k + 1, 1, -5.26),
                )
        for u in (-1.77, 1.77):
            g.box(TRIM, u, -5.38, 5.21, 0.31, 0.25, g.h - 5.21, "flr")
        for k in range(5):
            g.box(STEEL, 0, -5.42, 6.43 + k * 3.72, 1.33, 0.15, 0.126, "f")
        g.box(TRIM, 0, -3.02, g.h + 5.09, 0.65, 0.72, 4.27, "flrb")
    g.frame()


def gallery(g, a, b):
    length = g.along(g.p[a], g.p[b])
    g.box(GRAY, length / 2, 4, g.h - 1.44, length + 0.46, 8, 0.98)
    g.box(TRIM, length / 2, 4, g.h - 0.47, length + 0.58, 8.4, 0.59)
    for u in [0.2, 7.8]:
        g.box(LIME, length / 2, u, g.h + 0.11, length + 0.45, 0.39, 0.96)
        g.box(TRIM, length / 2, u, g.h + 1.06, length + 0.45, 0.58, 0.14)
    for x in [0.127, 0.37, 0.63, 0.873]:
        for y in [1.33, 6.67]:
            shaft(g, x * length, y, 0, g.h - 1.44, 0.8)


def first(g):
    g.h = 23.6
    plate(g)
    for i in range(12):
        w = g.edge(i)
        if i in (0, 6):
            mid = w * 0.5
            porch(g, mid, 35.8, 6.17)
            for a, b in [(7.9, mid - 17.9), (mid + 17.9, w - 7.9)]:
                lights(g, a, b, 14, True)
                for x in np.linspace(a, b, 8):
                    g.box(TRIM, x, -0.59, 0.72, 1.15, 1.31, 17.9, "flr")
                    g.box(LIME, x, -0.6, 0.67, 1.76, 1.7, 0.76, "flrt")
                    g.box(TRIM, x, -0.65, 18.29, 1.74, 1.74, 0.62, "flru")
                # The western hip falls away quickly. Keep lights clear of the rake.
                origin = a + 7.3 if a < 10 else a + 3.7
                end = b - 7.3 if b > w - 10 else b - 3.7
                dormers(g, origin, end, 7, g.h + 1.38, 2.61, 2.8)
            for a, b in [(0, 7.9), (w - 7.9, w)]:
                g.strip(LIME, a, b, 0, 0, g.h)
            ledges(g, w, [18.97])
            d = 29 if i == 0 else 26.45
            hip(g, mid, d / 2, w - 11, d, g.h + 0.18, 7.14, 12, d * 0.49)
        elif i in (3, 9):
            porch(g, w / 2, w, 3.98)
            ledges(g, w)
        elif i in (2, 4, 8, 10):
            lights(g, 0, w, 12)
            ledges(g, w, [18.97])
            for x in np.linspace(2, w - 2, 7):
                g.box(TRIM, x, -0.26, 0.66, 1, 0.77, 18.29, "flr")
            dormers(g, 13.6, w - 13.6, 6, g.h + 1.32, 2.62, 2.8)
        else:
            lights(g, 0, w, 6)
            ledges(g, w, [4.87, 18.97])
    for i in (0, 1, 6, 7):
        x, y = g.p[i]
        turret(g, x - np.sign(x) * 2.72, y - np.sign(y) * 2.72)
    gallery(g, 11, 8)
    gallery(g, 5, 2)
    # Central drum stands on a two-stage parapeted plinth between the hips.
    g.frame()
    g.box(LIME, 1, -1, g.h + 0.18, 42, 29, 5.4, "flrbt")
    g.box(TRIM, 1, -1, g.h + 5.57, 42.8, 29.82, 0.5)
    g.box(LIME, 1, -1, g.h + 6.05, 35, 28, 2.92, "flrbt")
    g.box(TRIM, 1, -1, g.h + 8.94, 35.77, 28.59, 0.35)
    for side in [-1, 1]:
        # Low parapet and rooftop plant on the middle setback.
        g.box(LIME, 1 + side * 20.77, -1, g.h + 6.07, 0.39, 29, 0.87, "flrbt")
        g.box(TRIM, 1 + side * 20.77, -1, g.h + 6.94, 0.62, 29, 0.18)
        for v in (-8, -5.9, 6.2):
            g.box(GRAY, 1 + side * 19, v, g.h + 6.07, 1.37, 1.88, 1.06, "flrbt")
            g.box(STEEL, 1 + side * 19, v, g.h + 7.13, 0.94, 1.23, 0.06, "flrbt")
    cupola(g, -0.8, -1.18, g.h + 9.29, 12.1, 5.45, 4.56, 20)

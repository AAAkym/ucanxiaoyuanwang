"""Second experimental complex. The west side is nearest in the 2022 aerial.

Three separate surveyed slabs share two construction joints. Tunnels on the
outer wings run all the way to the courtyards; no door or lettering is inferred.
Concealed elevations continue the same four-register masonry scheme.
"""

from math import cos, pi, sin

import numpy as np
from henau_classical import (
    CURTAIN,
    EQUIP,
    GLASS,
    GRAY,
    LIME,
    STEEL,
    TRIM,
    arch,
    bays,
    gable,
    hip,
    ledges,
    plate,
)

REGISTERS = [
    (1.1, 3.55, False),
    (6.1, 9.07, False),
    (10.73, 13.75, False),
    (15.5, 18.55, False),
]


def pier(g, x, width=1.4, depth=0.64):
    g.box(TRIM, x, -depth / 2, 0, width, depth, g.h - 0.55, "flr")
    for z, d, h in [(0, 0.27, 0.58), (4.69, 0.31, 0.44), (18.79, 0.23, 0.41)]:
        g.box(TRIM, x, -(depth + d) / 2, z, width + d * 1.4, depth + d, h, "flrtu")


def finial(g, x, z, r, y):
    # Round oculus and projecting collar in the pediment.
    for k in range(16):

        def pt(step, radius, v):
            a = step * pi / 8
            return (x + radius * cos(a), v, z + radius * sin(a))

        g.face(CURTAIN, (x, y - 0.05, z), pt(k, r, y - 0.05), pt(k + 1, r, y - 0.05))
        g.face(
            TRIM,
            pt(k, r, y - 0.05),
            pt(k, r + 0.23, y - 0.23),
            pt(k + 1, r + 0.23, y - 0.23),
            pt(k + 1, r, y - 0.05),
        )


def rooflight(g, x, z, width=1.85, y=1.94):
    g.box(LIME, x, y + 1.88, z, width, 3.76, 1.61, "flrt")
    g.box(GLASS, x, y - 0.074, z + 0.084, width * 0.61, 0.17, 1.36, "flr")
    g.box(TRIM, x, y - 0.21, z, 0.095, 0.27, 1.45, "flr")
    g.box(TRIM, x, y - 0.14, z - 0.04, width + 0.25, 0.42, 0.14, "flrt")
    gable(g, x, y - 0.26, z + 1.59, width + 0.51, 0.51, 3.82, False)


def attic(g, x, depth, corner):
    # Each of the nine tower caps has a low, recessed service terrace.
    z = g.h + 0.18
    g.box(LIME, x, depth, z, 22.9, 23.3, 5, "flrb")
    for offset, extent in [(0, 24.32), (4.41, 23.62), (4.86, 24.49)]:
        g.box(TRIM, x, depth, z + offset, extent, extent, 0.29)
    hip(g, x, depth, 24.15, 24.15, z + 5.15, 4.55, 2.52, 2.52)
    g.box(GRAY, x, depth, z + 9.7, 19.35, 19.35, 0.22, "flrbt")
    saved = g.basis
    a, b, c, s, _ = saved
    u, v = a + c * x - s * depth, b + s * x + c * depth
    for i in range(4):
        dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[i]
        g.frame(u, v, c * dx - s * dy, s * dx + c * dy)
        g.box(TRIM, 0, -9.52, z + 9.92, 19.41, 0.34, 0.53, "flrbt")
        for j in [-1, 1]:
            g.box(GLASS, j * 7.31, -11.69, z + 2.28, 1.01, 0.59, 1.04, "flr")
        for j in range(-2, 3):
            rooflight(g, j * 3.91, z + 6.16, 1.66, -11.77)
    g.basis = saved
    if corner:
        for a in [-4.6, 0, 4.6]:
            for b in [-4.1, 0, 4.1]:
                g.box(STEEL, x + a, depth + b, z + 9.92, 2.32, 1.74, 0.26, "flrbt")
                g.box(TRIM, x + a, depth + b, z + 10.18, 2.1, 1.53, 0.44, "flrbt")
                g.box(EQUIP, x + a, depth + b, z + 10.62, 1.88, 1.33, 0.092, "flrbt")
    else:
        g.box(STEEL, x, depth, z + 9.92, 12, 9, 0.35, "flrbt")
        g.box(GLASS, x, depth, z + 10.27, 11.2, 8.27, 0.16, "flrbt")
        for j in range(-3, 4):
            g.box(TRIM, x + j * 1.65, depth, z + 10.425, 0.13, 8.25, 0.17, "flrt")
        for j in (-1, 0, 1):
            g.box(TRIM, x, depth + j * 2.07, z + 10.438, 11.36, 0.125, 0.17, "fbt")


def crown(g, x):
    # Small three-light projecting gable above the outer tower window stack.
    for sign in [-1, 1]:
        pier(g, x + sign * 6.24, 1.34, 1.56)
        pier(g, x + sign * 10.49, 1.19, 0.89)
        g.box(TRIM, x + sign * 7.02, -0.42, 4.88, 0.5, 0.87, 14.22, "flr")
    for z, t, d in [(4.5, 0.48, 1.75), (18.9, 0.37, 1.72), (19.34, 0.72, 2.16)]:
        g.box(TRIM, x, -d * 0.5, z, 14.1, d, t, "flrtu")
    g.box(LIME, x, 1.17, g.h + 0.18, 14, 5.9, 3.28, "flrbt")
    for j in range(-1, 2):
        u = x + 3.1 * j
        g.box(CURTAIN, u, -1.824, g.h + 0.33, 1.34, 0.18, 2.52, "flr")
        arch(g, u, -2.14, g.h + 2.32, 0.78, 0.15, 0.38, 6)
    gable(g, x, -2.05, g.h + 3.31, 14.63, 2.54, 7.25, False)
    g.box(TRIM, x, -0.79, g.h + 0.14, 15.14, 3.29, 0.36)


def vault(g, w, x, inside, far_mid=None):
    """Join the surveyed outer edge to its actual facing courtyard edge."""
    r = 5.72
    spring = 9.12
    for l, b in [(0, x - r), (x + r, w)]:
        if b - l > 22:
            bays(g, l, b, round((b - l) / 4.67), REGISTERS, ratio=0.41)
        else:
            bays(g, l, b, round((b - l) / 4.27), REGISTERS, ratio=0.41)
    # Facing mouth and the banding to either side of the through arch.
    for a, b in [(0, x - r), (x + r, w)]:
        for z, t, d in [(0, 0.65, 0.24), (4.69, 0.42, 0.27)]:
            g.box(TRIM, (a + b) / 2, -d / 2, z, b - a, d, t, "flrt")
    for j in [-1, 1]:
        pier(g, x + j * (r + 0.7), 1.41, 1.45)
        pier(g, x + j * 13.43, 1.62, 1.1)
    arch(g, x, -1.16, spring, r, 0.49, 1.19, 14)
    arch(g, x, -0.81, spring, r + 0.51, 0.66, 0.84, 14, LIME)
    for z, d in [(10.01, 1.2), (18.98, 1.12), (19.51, 1.27)]:
        for j in [-1, 1]:
            g.box(TRIM, x + j * 9.79, -d / 2, z, 8.75, d, 0.45, "flrtu")
    ledges(g, w, base=False)
    gable(g, x, -1.73, g.h + 0.95, 28.9, 5.09, 9.78, False)
    for sign in [-1, 1]:
        g.box(TRIM, x + sign * 13.51, -0.94, g.h - 0.52, 2.64, 2.04, 0.41, "flrtu")
    g.box(TRIM, x, -0.88, g.h - 0.23, 29.11, 1.92, 1.19)
    finial(g, x, g.h + 2.68, 1.01, -1.73)

    def mouth(i):
        a = i * pi / 14
        return (x + r * cos(a), 0, spring + r * sin(a))

    if not inside:
        X, Y, C, S, _ = g.basis
        U, V, cc, ss, _ = far_mid

        def remote(p):
            q = x - p[0]
            dx = U + cc * q - X
            dy = V + ss * q - Y
            return (dx * C + dy * S, -dx * S + dy * C, p[2])

        for j in [1, -1]:
            a = (x + j * r, 0, 0)
            b = (x + j * r, 0, spring)
            face = (a, b, remote(b), remote(a))
            g.face(GRAY, *(face if j > 0 else face[::-1]))
        a, b = (x - r, 0, 0.048), (x + r, 0, 0.048)
        g.face(GRAY, a, b, remote(b), remote(a))
    for i in range(14):
        a, b = mouth(i), mouth(i + 1)
        g.face(LIME, b, a, (a[0], 0, g.h), (b[0], 0, g.h))
        if not inside:
            g.face(LIME, a, b, remote(b), remote(a))


def arcade_wing(g, outer, inner, near):
    cw = g.edge(inner)
    vault(g, cw, cw / 2, True)
    u, v, c, s, _ = g.basis
    far = (u + c * cw / 2, v + s * cw / 2, c, s, 0)
    w = g.edge(outer)
    center = near + cw / 2
    vault(g, w, center, False, far)
    crown(g, near / 2 if near else w - (w - cw) / 2)
    start = near
    end = near + cw
    hip(
        g,
        (start + end) / 2 + (-2.78 if near else 2.78),
        13.66,
        end - start + 4.69,
        26.8,
        g.h + 0.18,
        5.95,
        1.6,
        12.47,
    )
    for x in [center - 17.7, center + 17.7]:
        rooflight(g, x, g.h + 1.05, 2.2)


def skylights(g, mid, distance=14.8):
    # Narrow dark roof glazing flanks the upper ridge.
    for j in range(-3, 4):
        x = mid + j * 3.17
        for side in [-1, 1]:
            y = distance + side * 2.24
            g.box(STEEL, x, y, g.h + 4.8, 2.83, 1.59, 0.86, "flrbt")
            g.box(GLASS, x, y, g.h + 5.66, 2.55, 1.34, 0.08, "flrbt")
            g.box(EQUIP, x, y, g.h + 5.739, 0.06, 1.41, 0.04, "flrt")
            for sign in (-1, 1):
                g.box(EQUIP, x + 1.33 * sign, y, g.h + 5.658, 0.11, 1.48, 0.12, "flrt")


def long_elevation(g, w):
    for u in (14.2, w / 2, w - 14.2):
        crown(g, u)
        attic(g, u, 15.33, True)
        bays(g, u - 14.2, u + 14.2, 7, REGISTERS, ratio=0.41)
    for a, b in [(28.4, w / 2 - 14.2), (w / 2 + 14.2, w - 28.4)]:
        mid = (a + b) / 2
        bays(g, a, b, 14, REGISTERS, ratio=0.45)
        for v in [mid - 12.82, mid + 12.82]:
            pier(g, v, 1.33, 0.85)
        gable(g, mid, -1.54, g.h + 0.75, 28.5, 4.92, 9.28, False)
        finial(g, mid, g.h + 2.51, 0.89, -1.54)
        g.box(TRIM, mid, -0.61, g.h - 0.37, 29.3, 2, 1.17)
        hip(g, mid, 15.22, b - a + 6.01, 29.62, g.h + 0.18, 6.09, 1.79, 14.22)
        skylights(g, mid, 15.22)
        for x in (a + 5.4, b - 5.4):
            rooflight(g, x, g.h + 1.18, 2.21)
    ledges(g, w, [4.88])


def second(g):
    g.h = 20.0
    plate(g)
    mid = g.key == "lab2_m"
    south = g.key == "lab2_s"
    if mid:
        for i in [0, 2, 4, 6, 8, 10]:
            w = g.edge(i)
            g.strip(LIME, 0, w, 0, 0, g.h)
        for i in (1, 3, 7, 9):
            w = g.edge(i)
            for left, right, n in (
                (0, 0.19 * w, 2),
                (0.19 * w, 0.81 * w, 9),
                (0.81 * w, w, 2),
            ):
                bays(g, left, right, n, REGISTERS, ratio=0.41, pier=True)
            for offset in (-0.31, 0.31):
                pier(g, (0.5 + offset) * w, 1.75, 1.03)
            ledges(g, w, [4.87])
            gable(g, w / 2, -0.89, g.h + 0.83, 37.66, 5.18, 11.21, False)
            g.box(TRIM, w / 2, -0.35, g.h - 0.15, 37.9, 1.26, 1.02)
            for j in (-1.5, -0.5, 0.5, 1.5):
                g.box(
                    GLASS, w / 2 + j * 3.41, -0.97, g.h + 1.27, 1.27, 0.21, 2.07, "flr"
                )
            if i in (1, 3):
                hip(g, w / 2, 15.41, w + 6.8, 30.71, g.h + 0.18, 6.16, 1.66, 14.8)
                skylights(g, w / 2, 15.41)
            for x in [4.44, 8.71, w - 8.71, w - 4.44]:
                rooflight(g, x, g.h + 1.09, 2.18)
        for i in (5, 11):
            w = g.edge(i)
            bays(g, 0, w, 7, REGISTERS, ratio=0.41, rich=True)
            crown(g, w / 2)
            ledges(g, w, [4.87])
            attic(g, w / 2, 14.0, True)
        g.frame()
        attic(g, 0, 0, False)
    else:
        # On the south wing the west elevation begins along the north seam.
        arcade_wing(g, 0, 10, 0 if south else 30.17)
        arcade_wing(g, 2, 4, 31.41 if south else 0)
        long_elevation(g, g.edge(1))
        for i in (3, 7, 11):
            w = g.edge(i)
            g.strip(LIME, 0, w, 0, 0, g.h)
        for i in (5, 6, 8, 9):
            w = g.edge(i)
            bays(g, 0, w, round(w / 4.19), REGISTERS, ratio=0.45)
            ledges(g, w, [4.87])
            if i in (5, 9):
                for u in np.linspace(7, w - 7, 7):
                    rooflight(g, u, g.h + 1.15, 2.12)
            if i in (6, 8):
                for u in np.linspace(6, w - 6, 5):
                    rooflight(g, u, g.h + 0.87, 2.14)
                if i == 6:
                    hip(
                        g,
                        w / 2 + (-2.6 if south else 2.6),
                        13.55,
                        w + 4.76,
                        26.86,
                        g.h + 0.18,
                        6.09,
                        1.51,
                        12.63,
                    )

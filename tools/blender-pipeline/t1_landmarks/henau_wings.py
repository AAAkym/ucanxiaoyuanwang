"""Fanta A–E. Outer wings are read from MEK 80/81, inner ones from
the lakeside elevation (xyfg 05) and the May 2022 aerial. No speculative text.
"""

from henau_classical import (
    GLASS,
    GRAY,
    LIME,
    STEEL,
    TRIM,
    arcade,
    arch,
    bays,
    cupola,
    dormers,
    hip,
    ledges,
    opening,
    plate,
    portal,
    shaft,
    simple,
)


def pavilion(g, x, y, side, h):
    # Pale corner attic with arched light and cropped slate cap.
    z = g.h + 0.18
    g.box(LIME, x, y, z, side, side, h, "flrb")
    for i in range(4):
        c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][i]
        saved = g.basis
        a, b, C, S, _ = saved
        g.frame(a + C * x - S * y, b + S * x + C * y, c * C - s * S, s * C + c * S, z)
        d = -side / 2
        g.box(GLASS, 0, d - 0.04, 0.42, 2.07, 0.16, h - 1.45, "flr")
        g.box(STEEL, 0, d - 0.15, 0.42, 0.095, 0.16, h - 1.45, "flr")
        for u in (-1, 1):
            g.box(
                TRIM, u * (side * 0.5 - 0.86), d - 0.11, 0, 0.54, 0.28, h - 0.74, "flr"
            )
        arch(g, 0, d - 0.21, h - 1.75, 1.11, 0.18, 0.25)
        g.basis = saved
    for dz, d in [(h - 1, 0.32), (h - 0.28, 0.77)]:
        g.box(TRIM, x, y, z + dz, side + d, side + d, 0.32)
    hip(g, x, y, side - 0.1, side - 0.1, z + h, 1.68, 1.85, 1.85)


def tall(g, l, r, count, rich=True):
    bays(
        g,
        l,
        r,
        count,
        [(1.31, 4.32, False), (6.01, 13.97, False), (15.38, g.h - 1.94, True)],
        ratio=0.48,
        rich=rich,
        pier=True,
    )


def wing(g):
    k = g.key[-1]
    outer = k in "ae"
    g.h = 21.4 if outer else 21.0
    plate(g)
    for i in range(8):
        w = g.edge(i)
        if outer and i == 6:
            span = 33.6
            margin = 11.3
            center = w / 2 + (-1.08 if k == "a" else 2.06)
            a, b = center - span / 2, center + span / 2
            tall(g, 0, margin, 1)
            tall(g, margin, a, 10 if k == "a" else 11)
            portal(g, center, span, 4.85)
            tall(g, b, w - margin, 11)
            tall(g, w - margin, w, 1)
            ledges(g, w, [5.2])
            hip(g, w / 2, 12.1, w - 10.6, 24.2, g.h + 0.18, 7.55, 9, 9.7)
            for start, end in [(margin + 4, a - 3.5), (b + 3.5, w - margin - 4)]:
                dormers(g, start, end, 5, g.h + 1.04, 1.61, 2.96)
            for u in [5.85, w - 5.85]:
                pavilion(g, u, 5.82, 11.65, 7.54)
                for dx in [-4.25, 4.25]:
                    g.box(TRIM, u + dx, -0.34, 5.17, 0.84, 0.78, g.h - 5.23, "flr")
        elif i == 7:
            span = min(20 if outer else 23, w * 0.72)
            a, b = (w - span) / 2, (w + span) / 2
            for l, r in [(0, a), (b, w)]:
                tall(g, l, r, max(1, round((r - l) / 6)))
            if k in "ae":
                portal(g, w / 2, span, 3.92, True)
            elif k == "c":
                # The domed entrance is crowned by a flat attic, not a temple gable.
                u = w / 2
                for l, r in ((a, u - 4.58), (u + 4.58, b)):
                    tall(g, l, r, 2)
                g.strip(LIME, u - 4.58, u + 4.58, 0, 0, 1.04)
                high = opening(
                    g, u, 9.16, 1.04, 20.47, arched=True, rich=True, depth=0.25
                )
                g.strip(LIME, u - 4.58, u + 4.58, 0, high, g.h)
                arch(g, u, -1.16, 15.89, 4.58, 0.9, 1.19, 18)
                for j in [-1, 1]:
                    for dx in [5.14, 10.1]:
                        shaft(g, u + j * dx, -1.29, 1.04, 20.33, 0.67, 12)
                    g.box(LIME, u + j * 8, -1.08, 20.29, 6.4, 2.46, 2.64)
                    g.box(TRIM, u + j * 8, -1.08, 22.87, 6.86, 2.64, 0.34)
                for z in [4.98, 10.42, 15.43]:
                    g.box(TRIM, u, -0.21, z, 9.24, 0.64, 0.38)
                for j in range(7):
                    g.box(
                        GRAY, u, -2.6 - 0.4 * j, 0, 15 + 0.21 * j, 0.42, 1.04 - 0.14 * j
                    )
                g.box(GRAY, u, -1.22, 0, 23.11, 2.47, 1.04)
                g.box(LIME, w / 2, 13.8, g.h + 0.18, 27.6, 27.1, 4.16)
                g.box(TRIM, w / 2, 13.8, g.h + 4.25, 28, 27.64, 0.45)
                for j in range(11):
                    g.box(
                        GLASS,
                        w / 2 + (j - 5) * 2.23,
                        0.19,
                        g.h + 1.08,
                        1.05,
                        0.13,
                        2.28,
                        "flr",
                    )
            else:
                # Opposite short stair returns flank the paired giant windows.
                tall(g, a, b, 3)
                side = 1 if k == "b" else -1
                u = w / 2 + side * (span / 2 - 1.7)
                pavilion(g, u, 4.8, 7.4, 4.38)
                g.box(TRIM, u, -0.31, 5.09, 1.48, 0.92, g.h - 5.31, "flr")
                for z in [1.16, 2.07, 2.98, 3.89, 4.8]:
                    g.box(GRAY, w / 2, -0.055, z, w, 0.16, 0.08, "ftu")
                for u in (a + 0.72, b - 0.72):
                    shaft(g, u, -0.88, 5.31, g.h - 0.35, 0.58)
            ledges(g, w, [5.17])
            if k != "c":
                hip(g, w / 2, 14.1, w - 0.3, 27.6, g.h + 0.18, 6.8, 7.8, 9)
                if outer:
                    pavilion(g, (w - 5 if k == "e" else 5), 5.1, 9.6, 6.0)
        elif i == (5 if outer else 3):
            simple(g, 0, w, spacing=4.05)
            ledges(g, w, [5.17])
            hip(g, w / 2, 14.5, w - 0.3, 28.5, g.h + 0.18, 6.14, 7.6, 9)
            if k == "c":
                g.box(LIME, w * 0.5, 14.5, g.h + 0.18, 18.9, 18.9, 6.2)
                g.box(TRIM, w * 0.5, 14.5, g.h + 6.36, 19.5, 19.5, 0.45)
        else:
            simple(g, 0, w, spacing=4.45)
            ledges(g, w, [5.17])
            if w > 59:
                if not outer and i == 0:
                    hip(g, w / 2, 13.05, w - 0.4, 26, g.h + 0.18, 7.25, 9.7, 11.55)
                if outer:
                    dormers(g, 10, w - 10, 7, g.h + 0.94, 1.95)
                else:
                    # No dormers embedded in the crossing, nor on the flat attic.
                    start = 30 if i == 6 else 8
                    dormers(g, start, start + 60, 10, g.h + 1.1, 1.95)
                    for j in range(1, round(w / 4.45)):
                        x = w * j / round(w / 4.45)
                        g.box(TRIM, x, -0.11, 5.27, 0.62, 0.28, 15.06, "flr")
                        g.box(TRIM, x, -0.14, 19.91, 0.93, 0.38, 0.39, "flrtu")
                    g.box(TRIM, w / 2, -0.18, 15.16, w, 0.45, 0.21, "ftu")
    g.frame()
    if k == "c":
        cupola(g, 174.7 - g.center[0], -23 - g.center[1], g.h + 4.7, 12.95, 7.46, 4.84)
        x, y = 268.3 - g.center[0], -24 - g.center[1]
        for j in range(6):
            import math

            a, b = j * math.pi / 12, (j + 1) * math.pi / 12
            g.ring(
                GRAY,
                x,
                y,
                g.h + 6.81 + 6.3 * math.sin(a),
                8.48 * math.cos(a),
                8.48 * math.cos(b) if j != 5 else 0,
                6.3 * (math.sin(b) - math.sin(a)),
                20,
            )
    # Each colonnade belongs to just one wing. Columns span only the lake
    # frontage, leaving the garden visible behind the arches.
    if k == "a":
        arcade(g, (156, -103.5), (156, -131.35), 20.13, 4)
    if k == "b":
        arcade(g, (161.9, -37.45), (155.96, -77.50), 20.05, 4)
    if k == "d":
        arcade(g, (155.2, 28.12), (161.8, -9.23), 20.05, 4)
    if k == "e":
        arcade(g, (154.55, 80.48), (154.55, 53.66), 20.13, 4)

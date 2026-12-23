"""Footprint-following masonry galleries and the six removable G07 decks."""

import itertools
import math

from shapely import Polygon, box, maximum_inscribed_circle, orient_polygons
from shapely.affinity import rotate, translate

from common import Model, node
from materials import (
    BRICK,
    CREAM,
    CURTAIN,
    DARK,
    EQUIP,
    FLOOR,
    GLASS,
    GRAY,
    LIME,
    PLINTH,
    ROOF,
    SOLAR,
    STEEL,
    TRIM,
    WALL,
)


def edges(poly):
    pts = list(poly.exterior.coords)
    for (x, y), (X, Y) in itertools.pairwise(pts):
        w = math.hypot(X - x, Y - y)
        yield w, ((X + x) / 2, (Y + y) / 2, (X - x) / w, (Y - y) / w)


def entrance(g, width, h, grand=False):
    """A raised glazed vestibule and unsupported leading edge on the canopy."""
    w = min(width * 0.74, 9 if grand else 6.8)
    for i in range(3):
        edge = 3.92 - 0.38 * i
        g.box(GRAY, 0, -edge / 2, 0.30 + 0.14 * i, w - 0.34 * i, edge, 0.14, "flrt")
    g.box(PLINTH, 0, -1.96, -0.05, w, 3.92, 0.35, "flr")
    g.box(CURTAIN, 0, -0.63, 0.72, w * 0.75, 1.36, h - 0.99, "flr")
    for i in range(-2, 3):
        g.box(STEEL, i * w * 0.185, -1.33, 0.72, 0.09, 0.10, h - 1.05, "flr")
    g.box(STEEL, 0, -1.34, h - 0.68, w * 0.75, 0.09, 0.09, "ftu")
    g.box(TRIM, 0, -1.51, h - 0.34, w, 3.16, 0.22)
    g.box(STEEL, 0, -1.54, h - 0.12, w + 0.15, 3.23, 0.11, "flrtu")


def windows(g, left, right, h, n, ground, wall, detail):
    """One run between masonry piers. Local +Y points into the building."""
    # Slabs and spandrels occlude the continuous rear lining and metal jambs.
    g.plane(DARK, left, right, 0.39, 0, n * h)
    for i in range(n):
        z = i * h
        sill = z + (1.15 if ground and not i else min(1.12, h * 0.27))
        head = z + h - min(0.67, h * 0.16)
        start = 1.0 if ground and not i else z
        g.plane(wall, left, right, 0, start, sill - 0.11)
        g.plane(TRIM, left, right, -0.095, sill - 0.11, sill)
        g.deck(TRIM, left, right, -0.095, 0.25, sill)
        g.deck(TRIM, right, left, 0, 0.25, head)
        g.plane(wall, left, right, 0, head, z + h)
        g.plane(GLASS, left, right, 0.25, sill, head)
        g.plane(STEEL, left, right, 0.214, head - 0.115, head)
        if detail:
            g.deck(TRIM, right, left, -0.095, 0, sill - 0.11)
            g.plane(STEEL, left, right, 0.211, head - 0.54, head - 0.47)
            g.plane(STEEL, left, right, 0.214, sill, sill + 0.08)


def balcony(g, left, right, bay, count, h, n, ground, wall, detail):
    """Stacked open loggias. Nothing spans their mouths except slab and guard."""
    x, width = (left + right) / 2, right - left
    z0 = h if ground else 0
    if ground:
        windows(g, left, right, h, 1, True, wall, detail)
    if z0 >= h * n:
        return
    # The glass doors sit inside a second reveal in the recessed back wall.
    g.plane(DARK, left, right, 1.44, z0, h * n)
    g.plane(GLASS, left, right, 1.30, z0, h * n)
    for j in range(count):
        u = left + (j + 0.5) * bay
        g.box(wall, u + bay * 0.26, 1.20, z0, bay * 0.39, 0.29, n * h - z0, "flr")
        g.box(STEEL, u - bay * 0.17, 1.266, z0, 0.095, 0.11, n * h - z0, "flr")
        if j:
            g.box(CREAM, left + j * bay, 0.65, z0, 0.18, 1.38, n * h - z0, "flr")
    for i in range(int(ground), n):
        z = i * h
        g.box(TRIM, x, 0.48, z, width, 1.65, 0.2, "ftu")
        g.plane(wall, left, right, 1.04, z + h - 0.57, z + h)
        g.deck(wall, right, left, 1.04, 1.30, z + h - 0.57)
        g.box(wall, x, -0.115, z + 0.2, width, 0.19, 0.44, "fbt")
        # Alternate a reflective insert with an open metal section. Open areas
        # reveal the door and cast shadows without blended transparent draws.
        g.box(STEEL, x, -0.11, z + 0.88, width, 0.06, 0.05, "ft")
        g.box(STEEL, x, -0.11, z + 1.28, width, 0.125, 0.085, "fbt")
        for j in range(count):
            a = left + j * bay
            g.plane(CURTAIN, a + bay * 0.25, a + bay * 0.75, -0.126, z + 0.64, z + 1.28)
            for k in (0.125, 0.25, 0.75, 0.875) if detail else (0.25, 0.75):
                u = left + (j + k) * bay
                g.plane(STEEL, u - 0.036, u + 0.036, -0.165, z + 0.64, z + 1.28)
    g.deck(wall, right, left, -0.20, 1.31, h * n)


def dorm_windows(g, a, b, bays, h, n, wall):
    """Deep steel casements between uninterrupted masonry piers."""
    width = (b - a) / bays
    pier = min(1.12, width * 0.34)
    # Keep the jambs continuous. A single inset sheet lies behind the
    # spandrels, reducing the cost of additional storeys to horizontal strips.
    g.plane(GLASS, a, b, 0.22, 0.84, n * h)
    for i in range(bays + 1):
        u = a + i * width
        if 0 < i < bays:
            g.box(wall, u, 0.10, 0.84, pier, 0.30, n * h - 0.84, "flr")
        if i < bays:
            g.box(
                STEEL, u + width * 0.50, 0.163, 0.84, 0.092, 0.11, n * h - 0.84, "flr"
            )
    for i in range(n):
        z = h * i
        bottom = z + max(1.02, h * 0.31)
        top = z + h - 0.55
        g.plane(wall, a, b, 0, z or 0.84, bottom - 0.085)
        g.plane(TRIM, a, b, -0.046, bottom - 0.085, bottom)
        g.deck(TRIM, a, b, -0.046, 0.22, bottom)
        g.plane(STEEL, a, b, 0.134, top - 0.47, top - 0.38)
        g.deck(wall, b, a, 0, 0.22, top)
        g.plane(wall, a, b, 0, top, z + h)


def dorm_loggias(g, a, b, bays, h, n):
    """One bank of walk-in balconies, with a separate rear door reveal."""
    width = (b - a) / bays
    x, w = (a + b) / 2, b - a
    # Street-level rooms sit flush under the first balcony soffit.
    dorm_windows(g, a, b, bays, h, 1, GRAY)
    g.plane(GLASS, a, b, 1.54, h, h * n)
    for i in range(bays):
        u = a + i * width
        if i:
            g.box(CREAM, u, 0.683, h, 0.21, 1.74, (n - 1) * h, "flr")
        # The glazing turns back 21 cm behind the solid masonry panel.
        g.box(GRAY, u + width * 0.75, 1.443, h, width * 0.46, 0.226, (n - 1) * h, "flr")
        g.plane(STEEL, u + width * 0.25 - 0.05, u + width * 0.25 + 0.05, 1.45, h, n * h)
    for i in range(1, n):
        z = i * h
        g.box(TRIM, x, 0.632, z, w, 1.826, 0.205, "ftu")
        g.plane(GRAY, a, b, 1.325, z + h - 0.52, z + h)
        g.deck(GRAY, b, a, 1.325, 1.54, z + h - 0.52)
        # Metal rails and stanchions stand clear of the half-height apron.
        g.box(GRAY, x, -0.093, z + 0.205, w, 0.16, 0.45, "fbt")
        g.box(STEEL, x, -0.097, z + 0.938, w, 0.065, 0.048, "ft")
        g.box(STEEL, x, -0.097, z + 1.283, w, 0.11, 0.066, "fbt")
        for j in range(bays):
            u = a + j * width
            g.plane(
                CURTAIN, u + 0.26 * width, u + 0.74 * width, -0.14, z + 0.655, z + 1.283
            )
            for ratio in (0.26, 0.74):
                p = u + ratio * width
                g.plane(STEEL, p - 0.032, p + 0.032, -0.149, z + 0.655, z + 1.283)
    g.deck(TRIM, b, a, -0.235, 1.54, n * h)


def huel_residence(g, w, h, n, main):
    """HUEL-only family. Grey reveals from facade_dorm_photo; pale slab bands
    from library_aerial. Room pitch and loggia partitions are illustrative.
    """
    half, height = w / 2, h * n
    g.plane(PLINTH, -half, half, 0, -0.30, 0.84)
    g.box(PLINTH, 0, -0.07, 0, w, 0.16, 0.75, "flrt")
    g.box(GRAY, 0, -0.091, 0.75, w, 0.19, 0.09, "flrt")
    if w < 5.8:
        g.plane(GRAY, -half, half, 0, 0.84, height)
        return
    # Keep short returns quieter. On stepped footprints only the longer
    # runs receive loggias. End piers run right up to the surveyed corners.
    pocket = w > 21
    end = min(w * 0.19, 1.53 if pocket else 3.25)
    span = w - 2 * end
    if pocket:
        bays = max(1, round(span / 4.22))
        center = max(1, round(bays * 0.24)) | 1
        wing = max(1, (bays - center + 1) // 2)
        mid = span * center / (2 * wing + center) / 2
        dorm_loggias(g, -span / 2, -mid, wing, h, n)
        dorm_loggias(g, mid, span / 2, wing, h, n)
        dorm_windows(g, -mid, mid, center, h, n, CREAM)
        for u in (-mid, mid):
            g.box(GRAY, u, 0.68, 0.84, 0.86, 1.77, height - 0.84, "flr")
            g.box(TRIM, u, -0.25, 0.84, 0.28, 0.17, height - 0.84, "flr")
    else:
        dorm_windows(g, -span / 2, span / 2, max(1, round(span / 3.5)), h, n, GRAY)
    for side in (-1, 1):
        u = side * (half - end / 2)
        g.box(
            GRAY, u, 0.68, 0.84, end, 1.78 if pocket else 1.36, height - 0.84, "flrut"
        )
        if pocket:
            # Pale precast arris alongside a recessed shadow joint.
            g.box(CREAM, u, -0.235, 0.84, end * 0.54, 0.10, height - 0.84, "flrut")
    if main:
        entrance(g, min(w, max(5.5, 2 * mid)) if pocket else w, h)


def facade(g, w, h, n, dorm, demo, main, wall, hero, ground, library=False):
    a, height = w / 2, h * n
    start = 1.0 if ground else 0
    if ground:
        g.plane(PLINTH, -a, a, 0, -0.30, 1.0)
        g.box(PLINTH, 0, -0.075, 0, w, 0.17, 1.0, "flrt")
    if w < 3.8:
        g.plane(wall, -a, a, 0, start, height)
        return
    detail = demo or hero
    pitch = 4.0 if demo else 5.1 if dorm else 6.4
    count = max(1, round((w - 0.6) / pitch))
    if main and count % 2 == 0:
        count += 1
    bay = (w - 0.60) / count
    # A balanced pair of loggia banks leaves a dry central stair/entry bay.
    extent = min((count - 1) // 2, max(1, round(count * 0.29)))
    loggias = dorm and w >= 23 and count >= 4
    runs = [(0, count, False)]
    if loggias:
        runs = [
            (0, extent, True),
            (extent, count - extent, False),
            (count - extent, count, True),
        ]
    for lo, hi, recessed in runs:
        left, right = (lo - count / 2) * bay, (hi - count / 2) * bay
        if recessed:
            balcony(g, left, right, bay, hi - lo, h, n, ground, wall, detail)
        else:
            windows(g, left, right, h, n, ground, wall, detail)
    for j in range(count + 1):
        x = (j - count / 2) * bay
        # Full-height turned side jambs close the openings, including the
        # two deep returns from the outermost balcony to the corner pier.
        partition = loggias and (j < extent or j > count - extent) and 0 < j < count
        deep = loggias and j in (0, extent, count - extent, count)
        accent = j in (0, count) or deep or (dorm and j % 4 == 0)
        finish = BRICK if accent and not library else wall
        pier = 0.60 if j in (0, count) else min(0.92, bay * 0.22)
        if not partition or ground:
            depth = 1.47 if deep else 0.46
            g.box(
                finish,
                x,
                depth / 2 - 0.12,
                start,
                pier,
                depth,
                (h if partition else height) - start,
                "flr",
            )
        if j == count:
            continue
        end = h if loggias and (j < extent or j >= count - extent) else height
        if end == h and loggias and not ground and (j < extent or j >= count - extent):
            continue
        g.box(STEEL, x + bay / 2, 0.235, start, 0.105, 0.07, end - start, "flr")
        for k in (0.25, 0.75) if detail or bay >= 4.6 else ():
            u = x + k * bay
            g.plane(STEEL, u - 0.04, u + 0.04, 0.208, start, end)
        for k in (0, 1):
            width = 0.60 if j + k in (0, count) else min(0.92, bay * 0.22)
            u = x + k * bay + (0.5 - k) * width
            g.box(
                STEEL,
                u,
                0.235,
                start,
                0.15,
                0.07,
                end - start,
                "fr" if k == 0 else "fl",
            )
    if detail and dorm and w > 28:
        # Service units attach to the central piers, clear of the balcony void.
        for j in (extent + 1, count - extent - 1):
            u = (j - count / 2) * bay
            for i in range(n):
                z = i * h + 1.2
                g.box(EQUIP, u, -0.34, z, 0.84, 0.52, 0.55, "flrtu")
                g.plane(STEEL, u - 0.34, u + 0.34, -0.61, z + 0.09, z + 0.47)
                for k in (0.15, 0.24, 0.33):
                    g.plane(EQUIP, u - 0.34, u + 0.34, -0.625, z + k, z + k + 0.033)
    if hero and w > 24:
        for j in range(0, count + 1, 2 if library else 3):
            x = (j - count / 2) * bay
            g.box(
                CREAM if library else LIME, x, -0.27, 1, 0.98, 0.65, height - 1.5, "flr"
            )
            g.box(PLINTH, x, -0.33, 0, 1.34, 0.85, 1, "flrt")
            g.box(TRIM, x, -0.33, height - 0.91, 1.5, 0.85, 0.42, "flrtu")
        g.box(TRIM, 0, -0.33, height - 0.49, w + 1.14, 0.88, 0.47, "flrtu")
    if library and w > 35:
        # White corner screens flank the blue central curtain, as seen in
        # library_aerial.jpg. The unphotographed rear stays a neutral grid.
        for sign in (-1, 1):
            u = sign * (a - 7)
            g.box(CURTAIN, u, -0.71, 1, 13, 0.56, height - 1.6, "flr")
            for j in range(-3, 4):
                g.box(CREAM, u + j * 1.95, -1.03, 1, 1.12, 0.90, height - 1.60, "flr")
            g.box(PLINTH, u, -0.75, 0, 13.5, 1.52, 1, "flrt")
            g.box(TRIM, u, -0.75, height - 0.6, 13.5, 1.52, 0.60, "flrt")
        if main:
            g.box(CURTAIN, 0, -0.71, 1, 31, 0.55, height - 1.6, "flr")
            for j in range(-2, 3):
                g.box(CREAM, j * 7.4, -1.07, 1, 0.97, 0.68, height - 1.60, "flr")
            for j in range(1, n):
                g.box(GRAY, 0, -1.01, j * h, 31, 0.20, 0.62, "ftu")
            for sign in (-1, 1):
                g.box(TRIM, sign * 9, -2.25, 0, 1.4, 3.5, 10.4, "flrb")
            g.box(TRIM, 0, -2.25, 10.4, 19.4, 3.5, 2.1)
    if main and ground:
        entrance(g, w, h, detail)


def cornice(g, poly, z):
    g.frame()
    g.surface(ROOF, poly, z + 0.18)
    for w, frame in edges(poly):
        g.frame(*frame, z)
        g.box(TRIM, 0, 0.02, 0, w, 0.39, 0.22, "ftu")
        g.box(LIME, 0, 0.115, 0.20, w, 0.23, 1.0, "flrb")
        g.box(TRIM, 0, 0.11, 1.20, w + 0.11, 0.42, 0.13, "flrbtu")


def plant(g, w, d, rich):
    """Stair core, louvered service door, tilt racks, heat exchangers."""
    b = g.box
    count = 2 if w > 46 and rich else 1
    for j in range(count):
        x = (j - 0.5) * w * 0.58 if count == 2 else -w * 0.23
        b(CREAM, x, 0.6, 0.18, 4.65, 3.6, 2.54, "flrb")
        b(TRIM, x, 0.6, 2.72, 5.04, 4, 0.28, "flrbt")
        g.plane(STEEL, x - 0.84, x + 0.84, -1.21, 0.18, 2.32)
        for k in range(4):
            g.plane(EQUIP, x - 0.8, x + 0.8, -1.24, 1.5 + k * 0.16, 1.56 + k * 0.16)
    panels = min(12 if rich else 6, max(2, int((w - 3) / 4.6)))
    for i in range(panels):
        u = (i - (panels - 1) / 2) * min(4.4, (w - 3) / panels)
        y = -d * 0.31
        b(EQUIP, u, y, 0.18, 3.4, 1.75, 0.23, "flr")
        g.face(
            SOLAR,
            (u - 1.74, y - 0.91, 0.41),
            (u + 1.74, y - 0.91, 0.41),
            (u + 1.74, y + 0.91, 1.06),
            (u - 1.74, y + 0.91, 1.06),
        )
        b(EQUIP, u, y + 0.85, 0.18, 3.54, 0.24, 0.94, "fbt")
        if rich:
            g.face(
                TRIM,
                (u - 0.035, y - 0.91, 0.425),
                (u + 0.035, y - 0.91, 0.425),
                (u + 0.035, y + 0.91, 1.075),
                (u - 0.035, y + 0.91, 1.075),
            )
    units = 4 if count == 2 else 2
    for i in range(units):
        x = i * 2.12 - (3.18 if count == 2 else 0)
        b(EQUIP, x, d * 0.27, 0.18, 1.82, 1.8, 1.17, "flrbt")
        g.ring(STEEL, x, d * 0.27, 1.36, 0.68, 0, 0, 10)
        if rich:
            for j in [-0.3, 0, 0.3]:
                g.deck(EQUIP, x - 0.5, x + 0.5, d * 0.27 + j, d * 0.27 + j + 0.06, 1.39)


def interior(g, w, d, h, ground):
    b = g.box
    # Continue the deck to the window wall, stopping at the back of each
    # balcony slab. The two facades have different bay counts.
    if ground:
        b(FLOOR, 0, 0, 0, w, d, 0.2, "ut")
    else:
        b(FLOOR, 0, 0, 0, w, d - 2.61, 0.2, "ut")
        for sign, bays in ((-1, 15), (1, 14)):
            center = (w - 0.6) * (bays - 8) / bays
            b(FLOOR, 0, sign * (d / 2 - 0.6525), 0, center, 1.305, 0.2, "ut")
    n = 15
    t = (w - 0.6) / n
    for s in [-1, 1]:
        for j in range(n + 1):
            x = (j - n / 2) * t
            if 0 < j < n:
                b(WALL, x, s * 3.96, 0.2, 0.15, 5.28, h - 0.22, "flrbt")
            if j == n:
                continue
            # Corridor wall with a 1.05 m door opening and continuous header.
            if j == n // 2:
                continue
            b(WALL, x + (t - 1.05) / 2, s * 1.24, 0.2, t - 1.05, 0.16, h - 0.22, "frbt")
            b(WALL, x + t - 0.525, s * 1.24, 2.39, 1.05, 0.16, h - 2.41, "fbut")
            for a in [0.77, t - 0.77]:
                b(GRAY, x + a, s * 5.35, 0.2, 1.03, 2.12, 0.50, "flrbt")
                b(WALL, x + a, s * 6.04, 0.7, 0.87, 0.42, 0.12, "flrbt")
            b(LIME, x + t / 2, s * 3.38, 0.2, 1.68, 0.70, 0.82, "flrbt")


def residence_roof(g, w, d):
    """Repeated low solar banks and stair heads observed on western dorms
    (Esri Z18, pixel rectangle [451,1981]–[950,2298]). Fit inside roof_plant.
    """
    long = w >= 34
    for x in (-0.29 * w, 0.29 * w) if long else (-0.25 * w,):
        g.box(GRAY, x, d * 0.18, 0.18, 4.21, 3.44, 2.52, "flrb")
        g.box(TRIM, x, d * 0.18, 2.70, 4.55, 3.78, 0.22, "flrbt")
        g.box(ROOF, x, d * 0.18, 2.92, 4.2, 3.44, 0.12, "flrbt")
        front = d * 0.18 - 1.75
        g.plane(STEEL, x - 0.74, x + 0.74, front, 0.18, 2.35)
        for z in (1.56, 1.78, 2.00):
            g.plane(EQUIP, x - 0.68, x + 0.68, front - 0.04, z, z + 0.09)
    for x in (-1.24, 1.24) if long else (w * 0.2,):
        y = d * 0.21
        g.box(EQUIP, x, y, 0.18, 1.86, 1.85, 1.10, "flrbt")
        g.ring(STEEL, x, y, 1.30, 0.76, 0, 0, 10)
        for t in range(3):
            a = t * math.tau / 3
            g.face(
                GRAY,
                (x, y, 1.33),
                (x + 0.68 * math.cos(a), y + 0.68 * math.sin(a), 1.33),
                (x + 0.55 * math.cos(a + 0.80), y + 0.55 * math.sin(a + 0.80), 1.33),
            )
    # Close both rake edges and elevate each dark collector on two purlins.
    for y in (-d * 0.39, -d * 0.19) if d >= 10 else (-d * 0.35,):
        width = w - 1.25
        span = width / 2
        g.box(EQUIP, 0, y - 0.73, 0.18, width, 0.14, 0.27, "flrb")
        g.box(EQUIP, 0, y + 0.74, 0.18, width, 0.12, 0.88, "flrb")
        g.face(
            SOLAR,
            (-span, y - 0.8, 0.45),
            (span, y - 0.8, 0.45),
            (span, y + 0.8, 1.06),
            (-span, y + 0.8, 1.06),
        )
        panels = max(3, round(width / 2.25))
        for i in range(panels + 1):
            x = (i / panels - 0.5) * width
            g.face(
                TRIM,
                (x - 0.041, y - 0.8, 0.47),
                (x + 0.041, y - 0.8, 0.47),
                (x + 0.041, y + 0.8, 1.08),
                (x - 0.041, y + 0.8, 1.08),
            )


def roof_plant(g, poly, front, z, rich, residence=False):
    """Fit racks to a clear rectangle instead of spanning a courtyard or notch."""
    c, s = front[1][2:]
    local = rotate(poly, -math.atan2(s, c), (0, 0), use_radians=True)
    (x, y), _ = maximum_inscribed_circle(local, tolerance=0.08).coords
    if local.centroid.within(local) and local.area > local.envelope.area * 0.97:
        x, y = local.centroid.coords[0]
    for d in (16, 13, 10, 8):
        for w in (58, 50, 43, 34, 25, 19, 14, 12):
            if local.covers(box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)):
                g.frame(c * x - s * y, s * x + c * y, c, s, z)
                if residence:
                    residence_roof(g, w, d)
                else:
                    plant(g, w, d, rich)
                return
    # Small service annexes have room for one compact vent only.
    if local.covers(box(x - 1, y - 1, x + 1, y + 1)):
        g.frame(c * x - s * y, s * x + c * y, c, s, z)
        g.box(EQUIP, 0, 0, 0.18, 1.2, 1.2, 1.22, "flrbt")
        g.ring(STEEL, 0, 0, 1.42, 0.48, 0, 0, 10)


def library_crown(g, poly, z):
    """Huel library_aerial.jpg shows a blue clerestory and a broad flared eave."""
    x, y, X, Y = poly.bounds
    u, v = (X + x) / 2, (Y + y) / 2
    g.frame(u, v, 1, 0, z)
    w, d = X - x, Y - y
    g.box(CURTAIN, 0, 0, 0.18, w - 2, d - 2, 3.5, "flrb")
    for length, depth, c, s in [
        (w, d, 1, 0),
        (d, w, 0, 1),
        (w, d, -1, 0),
        (d, w, 0, -1),
    ]:
        g.frame(u, v, c, s, z)
        a, b = length / 2, depth / 2
        g.face(
            PLINTH,
            (-a + 1, -b + 1, 3.5),
            (a - 1, -b + 1, 3.5),
            (a + 4, -b - 4, 7.6),
            (-a - 4, -b - 4, 7.6),
        )
        for j in range(13):
            k = j / 6 - 1
            x0, x1 = k * (a - 1), k * (a + 4)
            g.face(
                GRAY,
                (x0 - 0.19, -b + 0.9, 3.45),
                (x0 + 0.19, -b + 0.9, 3.45),
                (x1 + 0.19, -b - 4.1, 7.6),
                (x1 - 0.19, -b - 4.1, 7.6),
            )
            g.box(STEEL, x0, -b + 0.96, 0.18, 0.19, 0.2, 3.3, "flr")
        g.box(GRAY, 0, -b - 1.54, 5.46, length + 3.25, 0.18, 0.21, "ftu")
    g.frame(u, v, 1, 0, z)
    g.box(TRIM, 0, 0, 7.6, w + 8.4, d + 8.4, 0.68)
    g.deck(ROOF, -w / 2 - 2, w / 2 + 2, -d / 2 - 2, d / 2 + 2, 8.31)
    g.box(CREAM, 0, 0, 8.31, w * 0.66, d * 0.61, 1.30, "flrb")
    g.box(TRIM, 0, 0, 9.61, w * 0.67, d * 0.62, 0.26, "flrbt")
    g.frame(u, v, 1, 0, z + 9.69)
    plant(g, 44, 34, True)


def gate_wing(g, poly, west):
    """Calibrated Huel south gate wings, with no added text or invented IDs."""
    g.surface(PLINTH, poly, -0.30, True)
    g.risers(PLINTH, poly, -0.30, 1)
    g.risers(GRAY, poly, 1, 5.2)
    g.surface(TRIM, poly, 5.2)
    # The inner masonry pylons taper away from the passage (south_gate.jpg).
    x, _, X, Y = poly.bounds
    u = X - 3.2 if west else x + 3.2
    v = Y - 3.45
    for side in (-1, 1):
        a, b = u + side * 1.91, u + side * 1.5
        for t in (-1, 1):
            g.face(
                PLINTH,
                (a - 1.24, v + 3.55 * t, 0),
                (a + 1.24, v + 3.55 * t, 0),
                (b + 1.1, v + 3.32 * t, 10.3),
                (b - 1.1, v + 3.32 * t, 10.3),
            )
            g.face(
                PLINTH,
                (a + t * 1.24, v - 3.55, 0),
                (a + t * 1.24, v + 3.55, 0),
                (b + t * 1.1, v + 3.32, 10.3),
                (b + t * 1.1, v - 3.32, 10.3),
            )
    g.box(PLINTH, u, v, 8.5, 5.27, 6.7, 1.8)
    g.box(BRICK, u, v, 10.3, 2.9, 2.9, 1.7, "flrbt")


def building(row, cues, site, gates=()):
    from landmarks import gate, landmark

    key = row["building_id"]
    name = "BLDG__" + key
    hero = bool(row.get("is_hero_landmark"))
    extras = {
        "buildingId": key,
        "siteId": site,
        "category": row["category"],
        "isHeroLandmark": hero,
    }
    cx, cy = row.get("center_enu") or row["centroid_enu"]
    poly = orient_polygons(translate(Polygon(row["footprint_enu"]), -cx, -cy))
    demo = site == "site-demo-isolated"
    dorm = row["category"] == "dorm"
    residence = dorm and site == "huel-zhengdong"
    levels = int(row.get("levels") or max(2, round(row["height_m"] / 3.6)))
    henau_hero = hero and site == "henau-longzihu"
    library = site == "huel-zhengdong" and row["category"] == "library"
    h = (
        row["floor_height_m"]
        if demo
        else row.get("body_height_m", row["height_m"]) / levels
    )
    height = h * levels
    sliced = row.get("g07_slice_authorized", False)
    origin = (cx, cy, 0)
    if sliced:
        parent = node(name, origin, extras)
    g = Model()
    if key == "huel-bldg-south-w":
        # The T1 gate replaces the full pair using the west tower's source ID.
        gate_wing(g, poly, west=True)
        for other in gates:
            if other["name"] == "南门东侧":
                east = translate(Polygon(other["footprint_enu"]), -cx, -cy)
                gate_wing(g, east, west=False)
        g.finish(name, origin, extras)
        return
    if row["name"] in ("南门", "北门"):
        gate(g, poly, row["height_m"])
        g.finish(name, origin, extras)
        return
    x, y, X, Y = poly.bounds
    sides = list(edges(poly))
    front = max(sides, key=lambda e: e[0] * (1 + 0.45 * e[1][2]))
    wall = CREAM if dorm else GRAY if levels > 10 or row["category"] == "gym" else LIME
    if site == "huel-zhengdong" and row["category"] in ("academic", "admin", "lab"):
        wall = GRAY
    if demo:
        # The three fictional dorm zones deliberately use different masonry.
        wall = {"bc": LIME, "xh": GRAY}.get(key[:2], CREAM)
    for i in range(levels if sliced else 1):
        if i == 0:
            g.surface(PLINTH, poly, -0.30, True)
        for side in sides:
            w, frame = side
            g.frame(*frame)
            if residence:
                huel_residence(g, w, h, levels, side == front)
                continue
            facade(
                g,
                w,
                h,
                1 if sliced else levels,
                dorm,
                demo,
                side == front and not henau_hero,
                wall,
                hero,
                i == 0,
                library and (frame[2] > -0.9),
            )
        if sliced:
            g.frame()
            interior(g, X - x, Y - y, h, ground=i == 0)
            fid = row["g07_slice_spec"]["floors"][i]["floor_id"]
            g.finish(
                "FLOOR__" + fid,
                (0, 0, i * h),
                {"buildingId": key, "floorId": fid, "floorIndex": i},
                parent,
            )
            g = Model()
    z = 0 if sliced else height
    cornice(g, poly, z)
    if sliced:
        g.frame()
        g.surface(ROOF, poly, 0, True)
    if henau_hero:
        landmark(g, poly, row, cues)
    elif library:
        library_crown(g, poly, z)
    else:
        roof_plant(g, poly, front, z, dorm or hero or levels > 10, residence)
    if sliced:
        fid = row["g07_slice_spec"]["roof"]["floor_id"]
        g.finish(
            "FLOOR__" + fid,
            (0, 0, height),
            {"buildingId": key, "floorId": fid, "floorIndex": levels},
            parent,
        )
    else:
        g.finish(name, origin, extras)

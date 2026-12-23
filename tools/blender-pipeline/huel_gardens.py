"""HUEL's two garden structures. All numbers are local ENU metres.

Evidence: Esri Z18 huel mosaic (4352 × 3584) and lake_pavilion.jpg,
waterfall.jpg, rockery.jpg. Roof pitch, stone courses and basin depth are
interpretations, not surveyed heights. No public texture or new draw bucket.
"""

import math
import random
from functools import cache

from common import Model
from materials import (
    BANK,
    EQUIP,
    GRAY,
    MEADOW,
    PLINTH,
    STEEL,
    SWATCHES,
    TRIM,
    WATER,
    linear,
)


@cache
def tint(mat, color):
    swatch = list(SWATCHES.values())[mat][0]
    return (*[min(a / b, 1) for a, b in zip(linear(color), linear(swatch))], 1)


class Garden(Model):
    """Use the existing GrassMix channel for pigment, never light or shadows."""

    def __init__(self):
        super().__init__()
        self.tones = []

    def face(self, paint, *pts):
        if isinstance(paint, tuple):
            self.tones.append(tint(*paint))
            paint = paint[0]
        else:
            self.tones.append((1, 1, 1, 1))
        super().face(paint, *pts)

    def finish(self, *args):
        channel = self.bm.loops.layers.float_color.new("GrassMix")
        for face, value in zip(self.bm.faces, self.tones, strict=True):
            for loop in face.loops:
                loop[channel] = value
        return super().finish(*args)


def polar(radius, angle):
    return radius * math.cos(angle), radius * math.sin(angle)


# The shore path in the mosaic is just east of the white canopy (~1622,2252).
# Use the two existing rail posts as bridge abutments. The span midpoint and
# normal determine the pavilion centre, allowing for oblique roof parallax.
PIER = (124.8, 5.86)
BEARING = -0.104
SUMMIT = (3.0, 257.0)  # centre of stepped arc at x=1374 px, y=1742 px


def pavilion(g):
    x, y = PIER
    slate = (EQUIP, "7392A8")
    blue = (EQUIP, "507082")
    timber = (GRAY, "5C3F35")
    # Lower the circular floor towards the observed waterline.
    platform = -0.64
    g.frame(x, y, math.cos(BEARING), math.sin(BEARING), platform)
    g.ring(BANK, 0, 0, -0.545, 5.52, 5.52, 0.525, 24)
    g.ring(TRIM, 0, 0, -0.02, 5.52, 5.64, 0.11, 24)
    g.ring(TRIM, 0, 0, 0.09, 5.64, 5.64, 0.21, 24)
    g.ring(GRAY, 0, 0, 0.30, 5.64, 0, 0, 24)
    # Four 16 cm risers carry the shore path down to the landing.
    g.box(timber, 5.58, 0, 0.097, 0.54, 2.65, 0.19)
    for k in range(4):
        g.box(
            timber,
            5.93 + k * 0.275,
            0,
            0.097,
            0.275,
            2.65,
            0.203 + 0.16 * (k + 1),
            "flbt",
        )
    for sign in (-1, 1):
        side = sign * 1.32
        for dy in (-0.05, 0.05):
            g.face(
                timber,
                (5.24, side + dy, 1.34),
                (6.92, side + dy, 1.93),
                (6.92, side + dy, 2.04),
                (5.24, side + dy, 1.45),
            )
        g.face(
            timber,
            (5.24, side - 0.05, 1.45),
            (6.92, side - 0.05, 2.04),
            (6.92, side + 0.05, 2.04),
            (5.24, side + 0.05, 1.45),
        )
        for k in range(1, 6):
            g.box(
                timber,
                5.28 + k * 0.28,
                side,
                0.28,
                0.065,
                0.085,
                1.08 + 0.10 * k,
                "flrb",
            )
    for k in range(16):
        a = BEARING + math.tau * (k + 0.5) / 16
        u, v = polar(5.34, a)
        g.frame(x + u, y + v, -math.sin(a), math.cos(a), platform)
        g.box(TRIM, 0, 0, 0.30, 0.285, 0.28, 1.11, "flrb")
        g.box(TRIM, 0, 0, 1.41, 0.365, 0.37, 0.09, "flrbt")
        g.ring(STEEL, 0, 0, 1.50, 0.185, 0.135, 0.10, 4)
        g.ring(TRIM, 0, 0, 1.60, 0.135, 0, 0.07, 4)
        if k == 15:
            continue
        angle = a + math.pi / 16
        u, v = polar(5.34 * math.cos(math.pi / 16), angle)
        g.frame(x + u, y + v, -math.sin(angle), math.cos(angle), platform)
        for z in (0.42, 1.30):
            g.box(timber, 0, 0, z, 1.87, 0.11, 0.09, "fbt")
        for j in range(-3, 4):
            g.box(timber, j * 0.245, 0, 0.51, 0.052, 0.074, 0.80, "fr")
    g.frame(
        x, y, math.cos(BEARING - math.pi / 8), math.sin(BEARING - math.pi / 8), platform
    )
    for k in range(8):
        u, v = polar(3.21, k * math.tau / 8)
        g.ring(GRAY, u, v, 0.30, 0.35, 0.35, 0.27, 8)
        g.ring(TRIM, u, v, 0.57, 0.27, 0.22, 3.23, 10)
        g.ring(TRIM, u, v, 3.80, 0.22, 0.39, 0.28, 8)
        g.ring(TRIM, u, v, 4.08, 0.39, 0.39, 0.10, 8)
    # Open brackets under a shallow octagonal metal roof. Leave sky between
    # the sloping ribs and the ring beam, as in the defocused lake view.
    g.ring(blue, 0, 0, 4.18, 3.56, 3.56, 0.21, 8)
    g.ring(slate, 0, 0, 4.18, 3.56, 3.06, 0, 8)
    g.ring(blue, 0, 0, 4.39, 3.06, 3.56, 0, 8)
    for k in range(24):
        a = BEARING + (k - 1.5) * math.tau / 24
        g.frame(x, y, math.cos(a), math.sin(a), platform)
        end = 4.93 if k % 3 == 0 else 4.62
        for dy in (-0.084, 0.084):
            g.face(blue, (3, dy, 4.19), (end, dy, 5.03), (end, dy, 5.18), (3, dy, 4.39))
        g.face(
            slate,
            (3, 0.084, 4.19),
            (end, 0.084, 5.03),
            (end, -0.084, 5.03),
            (3, -0.084, 4.19),
        )
    g.frame(
        x, y, math.cos(BEARING - math.pi / 8), math.sin(BEARING - math.pi / 8), platform
    )
    g.ring(blue, 0, 0, 5.02, 5.18, 0, 0, 8)
    g.ring(slate, 0, 0, 5.02, 5.18, 5.18, 0.195, 8)
    g.ring((EQUIP, "B6CBDA"), 0, 0, 5.215, 5.18, 0.18, 0.82, 8)
    g.ring(blue, 0, 0, 6.035, 0.18, 0, 0.14, 8)
    g.frame()


def summit(g):
    x, y = SUMMIT
    y += 6.1
    wood = (GRAY, "886141")
    roof = (EQUIP, "5B717B")
    window = (EQUIP, "849DAC")
    g.frame(x, y)
    g.ring(GRAY, 0, 0, 4.72, 3.48, 3.48, 0.59, 6)
    g.ring(GRAY, 0, 0, 5.31, 3.48, 0, 0, 6)
    for k in range(6):
        a = k * math.pi / 3
        u, v = polar(2.43, a)
        g.frame(x + u, y + v, math.cos(a), math.sin(a))
        g.box(PLINTH, 0, 0, 5.31, 0.43, 0.43, 0.37, "flrbt")
        g.box(wood, 0, 0, 5.68, 0.27, 0.27, 2.59, "flrb")
        g.box(wood, 0, 0, 8.27, 0.45, 0.45, 0.28, "flrbu")
        # Short timber louvre screens between every other pair of posts.
        a += math.pi / 6
        u, v = polar(2.1, a)
        g.frame(x + u, y + v, -math.sin(a), math.cos(a))
        g.box(wood, 0, 0, 8.08, 2.37, 0.14, 0.20, "fbu")
        if not k % 2:
            for j in range(11):
                g.box(wood, 0.79, 0, 5.52 + j * 0.22, 0.66, 0.10, 0.09, "fbt")
        for u in (-0.84, 0, 0.84):
            g.box(roof, u, 0.38, 9.09, 0.06, 0.10, 0.88, "flr")
    g.frame(x, y)
    g.ring(wood, 0, 0, 8.53, 3.31, 0, 0, 6)
    g.ring(wood, 0, 0, 8.53, 3.31, 3.31, 0.15, 6)
    g.ring(roof, 0, 0, 8.68, 3.31, 2, 0.47, 6)
    g.ring(window, 0, 0, 9.15, 2, 2, 0.81, 6)
    g.ring(roof, 0, 0, 9.96, 2.56, 2.56, 0.13, 6)
    g.ring(roof, 0, 0, 10.09, 2.56, 1.03, 0.52, 6)
    g.ring(roof, 0, 0, 10.61, 1.03, 0.13, 0.54, 6)
    g.ring(wood, 0, 0, 11.15, 0.13, 0, 0.33, 6)
    g.frame()


def boulder(g, rng, x, y, z, w, d, h):
    """Uneven split faces, shoulders and caps of a weathered stone."""
    angle = rng.uniform(-0.5, 0.5)
    stone = (GRAY, rng.choice(["B8B4AB", "A19989", "B1AC9E", "988F7F", "8E8B85"]))
    rings = []
    for r, height in ((1, 0), (0.91, 0.69), (0.68, 1)):
        points = []
        for k in range(6):
            a = angle + math.tau * k / 6 + rng.uniform(-0.15, 0.15)
            u, v = polar(r * rng.uniform(0.86, 1.11), a)
            points.append(
                (x + u * w, y + v * d, z + (height + rng.uniform(-0.10, 0.06)) * h)
            )
        if rings:
            p = rings[-1]
            for k in range(6):
                g.face(stone, p[k - 1], p[k], points[k], points[k - 1])
        rings.append(points)
    for k in range(1, 5):
        g.face(stone, points[0], points[k], points[k + 1])


def lip(x):
    return 1.54 - 0.049 * x * x


def cascade(rock, water):
    """Tiered arc at the north end of the walk; the pond is self-contained."""
    rng = random.Random(42691)
    rock.frame(*SUMMIT)
    water.frame(*SUMMIT)
    # Terrace around an open collecting basin, following the oblique photo's
    # curved crest. Three ledges break the fall into a broad sheet and steps.
    # Only the rear half of the hill slopes down to the lawn. A full
    # cone would project through the retaining wall and the middle steps.
    crest = 4.90
    for i in range(-8, 8):
        a, b = lip(i) + 0.09, lip(i + 1) + 0.09
        rock.face(
            (GRAY, "645E5B"), (i, a, 0), (i + 1, b, 0), (i + 1, b, crest), (i, a, crest)
        )
        rock.face(
            BANK,
            (i, a, crest),
            (i + 1, b, crest),
            (i + 1, 5.56, crest),
            (i, 5.56, crest),
        )
    for i in range(12):
        a, b = math.pi * i / 12, math.pi * (i + 1) / 12
        p, q = polar(9.1, a), polar(9.1, b)
        u, v = polar(4.3, a), polar(4.3, b)
        rock.face(
            MEADOW,
            (p[0], p[1] + 5.56, 0.01),
            (q[0], q[1] + 5.56, 0.01),
            (v[0], v[1] + 5.56, crest),
            (u[0], u[1] + 5.56, crest),
        )
        rock.face(
            MEADOW,
            (u[0], u[1] + 5.56, crest),
            (v[0], v[1] + 5.56, crest),
            (0, 5.56, crest),
        )
    # Close the tapered returns from the rectangular crest to the rear bank.
    for side in (-1, 1):
        u = side * 8
        v = lip(u) + 0.09
        rock.face(BANK, (u, v, 0), (u, 5.56, 0), (u, 5.56, crest), (u, v, crest))
        rock.face(
            BANK,
            (u, 5.56, 0),
            (side * 9.1, 5.56, 0.01),
            (side * 4.3, 5.56, crest),
            (u, 5.56, crest),
        )
        for j in range(4):
            for k in range(2):
                boulder(
                    rock,
                    rng,
                    side * (6.9 + 1.1 * k),
                    -3.4 + j * 2.35,
                    0.01,
                    2.06,
                    2.32,
                    rng.uniform(2.42, 5.57) + j * 0.46,
                )
        for j in range(3):
            boulder(
                rock, rng, side * (6.1 + 0.72 * j), -4.13 + j, 0.02, 1.48, 1.46, 1.12
            )
    for i in range(-4, 5):
        boulder(
            rock,
            rng,
            i * 1.62,
            lip(i * 1.62) + 1.28,
            4.35,
            1.49,
            1.4,
            rng.uniform(1.33, 2.50),
        )
    # A shallow circular retaining rim. Vary the stones where it meets the reeds.
    rock.ring(BANK, 0, -3.25, 0.025, 7.22, 7.14, 0.31, 24)
    rock.ring(BANK, 0, -3.25, 0.335, 7.14, 6.87, 0.045, 24)
    rock.ring(BANK, 0, -3.25, 0.38, 6.87, 6.87, -0.22, 24)
    water.ring(WATER, 0, -3.25, 0.25, 6.94, 0, 0, 24)
    for x in (-5.5, -4.2, 4.4, 5.6):
        for i in range(14):
            u = x + rng.uniform(-0.56, 0.55)
            v = -7.4 + rng.uniform(-0.8, 0.9)
            rock.face(
                MEADOW,
                (u - 0.08, v, 0.19),
                (u + 0.08, v, 0.19),
                (
                    u + rng.uniform(-0.58, 0.58),
                    v + rng.uniform(-0.33, 0.32),
                    rng.uniform(0.71, 1.32),
                ),
            )
    # Wet shelves behind each drop give the water a solid return at
    # oblique angles. Stagger the glints and leave veins of dark basalt.
    for t in (-1, 1):
        for k in range(5):
            u = t * (4.3 + 0.8 * k)
            boulder(
                rock, rng, u, lip(u) - 3.54, 0.09, 1.02, 0.80, rng.uniform(0.54, 1.16)
            )
    # Ribbons are opaque, narrow and broken to expose recessed strata.
    # No transparent sorting, refraction pass or full-screen effects.
    profile = [
        (0, 4.9),
        (-0.34, 4.64),
        (-0.51, 1.68),
        (-1.45, 1.61),
        (-1.66, 1.12),
        (-2.6, 1.03),
        (-2.83, 0.59),
        (-3.56, 0.55),
        (-3.82, 0.20),
    ]
    # The upper ledge is uneven. Vary section width instead of using
    # parallel pickets; short, broken splashes gather at the feet of drops.
    edges = (
        [-6] + [-6 + i * 0.25 + rng.uniform(-0.085, 0.085) for i in range(1, 48)] + [6]
    )

    def run(u):
        crest_offset = math.sin(1.9 * u) * 0.12 + math.sin(4.6 * u) * 0.04
        return [
            (
                u,
                lip(u) + dy + crest_offset * (0.27 if i <= 2 else 0.90),
                z + (crest_offset if i <= 1 else 0),
            )
            for i, (dy, z) in enumerate(profile)
        ]

    for i, u in enumerate(edges[:-1]):
        x = edges[i + 1]
        p, q = run(u), run(x)
        rock.face(BANK, p[0], q[0], (x, lip(x) + 0.32, 4.83), (u, lip(u) + 0.32, 4.83))
        for j in range(1, len(p)):
            if j == 2:
                # Undercut the basalt behind the free-falling curtain.
                top, base = (EQUIP, "A3ABA8"), (EQUIP, "8A959A")
                wet = (GRAY, rng.choice(["656764", "6A6C68", "707370", "7D827F"]))
                a = (u, p[j - 1][1] - 0.09, 4.2 + 0.22 * math.sin(9 * u))
                b = (x, q[j - 1][1] - 0.09, 4.2 + 0.22 * math.sin(9 * x))
                c = (u, p[j][1] + 0.08, 2.00 + 0.16 * math.sin(7 * u))
                d = (x, q[j][1] + 0.08, 2.00 + 0.16 * math.sin(7 * x))
                rock.face(top, a, b, q[j - 1], p[j - 1])
                rock.face(wet, c, d, b, a)
                rock.face(base, p[j], q[j], d, c)
            else:
                rock.face(
                    (EQUIP, rng.choice(["9A9F9B", "919894", "92928A"])),
                    p[j],
                    q[j],
                    q[j - 1],
                    p[j - 1],
                )
        for j in (1, 3, 5, 7):
            # Let the stream spread as it falls away from the crest.
            start, end = p[j], p[j + 1]
            width = (x - u) * rng.uniform(0.10, 0.45)
            y1, y2 = start[1] - 0.05, end[1] - 0.04
            z1, z2 = start[2], end[2]
            tone = (EQUIP, rng.choice(["BBC5C5", "A9B1AC", "B0BDBE", "8E9D9D"]))
            rock.face(
                tone,
                (u, y2, z2),
                (u + width * 1.3, y2, z2),
                (u + width, y1, z1),
                (u, y1, z1),
            )
            if j == 1:
                for _ in range(2):
                    t = rng.uniform(0.04, 0.89)
                    a = rng.uniform(0.45, 1.0)
                    u0, v0 = u + (x - u) * t, y1 + t * (q[j][1] - start[1]) - 0.03
                    rock.face(
                        (EQUIP, "C6CDD0"),
                        (u0 + 0.03, v0 - 0.19, z2),
                        (u0 + 0.06, v0 - 0.19, z2),
                        (u0, v0, z2 + a * (z1 - z2)),
                    )
            if j != 7:
                rock.face(
                    TRIM,
                    (u, y2 - rng.uniform(0.04, 0.26), z2 + 0.03),
                    (x, q[j + 1][1] - rng.uniform(0.08, 0.24), z2 + 0.03),
                    (x, q[j + 1][1], z2 + 0.03),
                    (u, y2, z2 + 0.03),
                )
    # Separate eroded lower stones from the large flanking faces.
    for t in (-1, 1):
        for k in range(5):
            boulder(
                rock,
                rng,
                t * rng.uniform(5.7, 7.3),
                -4.60 + 0.45 * k,
                0.5 + 0.56 * k,
                rng.uniform(0.98, 1.38),
                1.2,
                1.19,
            )
    summit(rock)
    rock.frame()
    water.frame()

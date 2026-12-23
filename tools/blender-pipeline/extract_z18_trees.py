"""Rebuild only the two real campuses' tree sidecars and native Z18 proofs.

Run from tools/blender-pipeline with the Wave 2 venv.
    uv pip install --python .venv/bin/python opencv-python-headless==5.1.0.95
    .venv/bin/python extract_z18_trees.py

All imagery and prior inventories are local. The winter RGB score estimates
canopy support. Species and individual stems are inferred.
"""

import json
import math
from collections import Counter
from pathlib import Path

import cv2 as cv
import numpy as np
import shapely as sh
from shapely.affinity import translate

# Shared with the Blender export, without importing bpy or landscape.
from terrain import Site, mounds, source_trees

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "private/georef-cache"
SOURCES = ROOT / "private/campus-sources"
MODELS = ROOT / "public/assets/models"
PROOFS = ROOT / "public/verification/pos_audit"
TARGET = 1200
MIN_SCORE = 0.30
LAMP_CLEARANCE = 6.16  # landscape.furniture's 6.15 m plus decoding tolerance
# Allow for projecting leaf tips on the sculpted meshes and rotation of the
# fallback cards (up to 4.11 m for a tilted willow card).
RADIUS = 3.85
WILLOW_RADIUS = 4.16
COLORS = {  # OpenCV BGR
    "plane": (105, 255, 169),
    "willow": (255, 235, 28),
    "autumn": (49, 186, 255),
    "pine": (109, 193, 0),
}


def load(path):
    return json.loads(path.read_text())


def pixel_axes(meta, data):
    """Invert XYZ at pixel centres, then apply Stage 0's ellipsoidal ENU."""
    if meta["zoom"] != 18 or meta["crs"] != "EPSG:3857" or data["north_bearing_deg"]:
        raise ValueError("Expected north-up Esri Z18")
    size = meta["tile_size"]
    world = size * 2 ** meta["zoom"]
    w, h = meta["size_px"]
    u = size * meta["x_min"] + np.arange(w) + 0.5
    v = size * meta["y_min"] + np.arange(h) + 0.5
    lon, lat = data["wgs84_origin"]
    phi = math.radians(lat)
    e2 = 0.00669437999014
    den = 1 - e2 * math.sin(phi) ** 2
    sx = math.radians(6378137 * math.cos(phi) / math.sqrt(den))
    sy = math.radians(6378137 * (1 - e2) / den**1.5)
    east = (360 * u / world - 180 - lon) * sx
    north = (np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * v / world)))) - lat) * sy
    return east, north


def inventory(site, data, legacy, image, east, north):
    if site.site_id == "henau-longzihu":
        return np.array([(x, y) for x, y, _, _ in source_trees(data, legacy)])

    # HUEL's Z17 points use a library pixel as origin, not the Stage 0 origin.
    # Register the actual summer image to the winter mosaic at half resolution.
    src = SOURCES / site.site_id
    prior = load(src / "data/vegetation.json")
    meta = prior["meta"]
    summer = cv.imread(str(src / "maps" / meta["image"]), cv.IMREAD_GRAYSCALE)
    if summer is None:
        raise FileNotFoundError(src / "maps" / meta["image"])
    winter = cv.resize(
        cv.cvtColor(image, cv.COLOR_BGR2GRAY),
        None,
        fx=0.5,
        fy=0.5,
        interpolation=cv.INTER_AREA,
    )

    def detail(gray):
        gray = gray.astype(np.float32)
        return cv.GaussianBlur(gray, (0, 0), 1.35) - cv.GaussianBlur(gray, (0, 0), 6)

    match = cv.matchTemplate(detail(winter), detail(summer), cv.TM_CCOEFF_NORMED)
    _, correlation, _, (u, v) = cv.minMaxLoc(match)
    if correlation < 0.18:
        raise ValueError("HUEL Z17 inventory registration failed")
    x, y = np.array([(t["x"], t["y"]) for t in prior["trees"]]).T
    col = 2 * (u + meta["lib_px"] + x / meta["res17"]) + 0.5
    row = 2 * (v + meta["lib_py"] - y / meta["res17"]) + 0.5
    return np.column_stack(
        (
            np.interp(col, np.arange(len(east)), east),
            np.interp(row, np.arange(len(north)), north),
        )
    )


def ramp(a, lo, hi):
    return np.clip((a - lo) / (hi - lo), 0, 1)


def canopy_score(image, rows):
    """Combine foliage colour, crown-scale texture and adjacent cast shade."""
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    light = gray.astype(np.float32)
    # A 13 px window covers ~6.4 m. Require variation in *both* directions
    # to suppress single, high-contrast roof edges and long kerb shadows.
    mean = cv.blur(light, (13, 13))
    std = np.sqrt(np.maximum(0, cv.blur(light**2, (13, 13)) - mean**2))
    texture = 255 * np.sqrt(np.maximum(0, cv.cornerMinEigenVal(gray, 11)))
    detail = ramp(std, 4, 15) * ramp(texture, 3, 11)
    center = cv.blur(light, (5, 5))
    shadow = cv.erode(center, np.ones((19, 19), np.uint8))
    contrast = ramp(center - shadow, 3, 27) * ramp(100 - shadow, 0, 50)

    # Both mosaics have a blue cast in deep shade. Compare against blue as
    # well as red, allowing ochre leafless crowns next to darker green ones.
    b, g, r = cv.split(cv.blur(image.astype(np.float32), (5, 5)))
    olive = ramp(g - b + 0.4 * (g - r), 2, 16) * ramp(g - r, -16, 5)
    winter = ramp(g - b, 6, 20) * ramp(g - r, -22, -4)
    leaf = np.maximum(olive, 0.74 * winter)
    dark = ramp(139 - center, 0, 53) * ramp(center, 13, 32)
    # Reward clusters, penalise bright roofs mixed with near-black shadows.
    cover = cv.blur(leaf * dark, (13, 13))
    score = (
        leaf
        * dark
        * (0.32 + 0.68 * cover)
        * (0.25 + 0.75 * detail)
        * (0.58 + 0.42 * contrast)
        * ramp(60 - std, 0, 27)
    )
    # Bare deciduous rows have a warmer, lighter centre but still cast a
    # shadow. Shaded hillside crowns instead have strong green chromaticity
    # and lower absolute contrast. Require texture in both cases.
    bare = (
        ramp(g - b, 12, 23)
        * ramp(g - r, -21, -8)
        * ramp(154 - center, 0, 40)
        * ramp(std, 8, 18)
        * ramp(texture, 5, 11)
        * ramp(center - shadow, 7, 31)
        * ramp(111 - shadow, 0, 39)
    )
    shade = (
        ramp(g - r, 14, 24)
        * ramp(g - b, -1, 6)
        * ramp(52 - center, 0, 18)
        * ramp(std, 2, 7)
        * ramp(texture, 1.5, 5)
        * ramp(center - shadow, 3, 12)
    )
    bright = cv.blur((gray > 175).astype(np.float32), (15, 15))
    score = np.maximum(score, 0.80 * np.maximum(bare, shade)) * ramp(
        0.10 - bright, 0, 0.09
    )
    # The closely pruned rows on the pale verges cast short, narrow shadows.
    # Test their lighter twigs within the observed strips only.
    twigs = (
        ramp(g[rows] - b[rows], 6, 17)
        * ramp(g[rows] - r[rows], -22, -10)
        * ramp(166 - center[rows], 0, 35)
        * ramp(std[rows], 9, 20)
        * ramp(texture[rows], 5, 11)
        * ramp(center[rows] - shadow[rows], 6, 25)
        * ramp(136 - shadow[rows], 0, 32)
    )
    score[rows] = np.maximum(score[rows], twigs)
    return cv.GaussianBlur(score, (0, 0), 1.6)


def image_exclusions(site):
    """Additional observed non-canopy features in ENU, independent of Site.allowed."""
    if site.site_id == "henau-longzihu":
        return sh.union_all(
            [
                sh.box(-126, -119, -65, -73),  # paved square south of Admin
                sh.Point(-75, -35).buffer(10),  # fountain
                sh.box(98, -142, 124, 4),  # reflecting pool and steps
                sh.box(13, 207, 144, 235),  # lakeside parking apron
            ]
        )
    # HUEL's Z18 pass looks ~27 degrees off nadir. Tall roofs can appear
    # well outside their ground footprints (see tools/georef/render.py).
    roofs = [
        translate(b, 0.12 * row["height_m"], 0.50 * row["height_m"]).buffer(3)
        for b, row in zip(site.blocks, site.rows)
    ]
    return sh.union_all(
        [
            *roofs,
            sh.Polygon(
                [
                    (67, 275),
                    (185, 284),
                    (183, 400),
                    (287, 366),
                    (232, 184),
                    (131, 205),
                    (94, 251),
                ]
            ),  # construction pit and blue site huts
            sh.box(551, 526, 604, 572),  # northeast tennis courts
            sh.Polygon([(422, 257), (498, 228), (476, 169), (400, 194)]),
            sh.box(-281, -240, -195, -112),  # west courts
            sh.box(-265, -277, -213, -240),
            sh.box(-9, -157, 17, -95),  # formal parterres on the library axis
            sh.box(-9, -215, 17, -188),
            sh.Point(-184, 288).buffer(10),  # west roundabout
            sh.Point(238, 81).buffer(12),
        ]
    )


def lamp_arms(site):
    """Conservative superset of the existing GLB's lamps, including the arms.

    landscape.furniture skips some stations based on the *old* crowns and
    neighbouring lamps. Reserve every possible station so neither an existing
    GLB nor a future export can put a lamp through a crown.
    """
    for route in site.routes:
        if route.length < 65:
            continue
        for i in range(int(route.length / 39)):
            t = (i + 0.5) * 39
            a, b, p = (
                route.interpolate(t - 1),
                route.interpolate(t + 1),
                route.interpolate(t),
            )
            angle = math.atan2(b.y - a.y, b.x - a.x)
            sign = 1 if i % 2 else -1
            dx, dy = -sign * math.sin(angle), sign * math.cos(angle)
            yield sh.LineString([(p.x + d * dx, p.y + d * dy) for d in (4.15, 2.15)])


def nearest(shapes, pts):
    tree = sh.STRtree(shapes)
    return sh.distance(pts, tree.geometries.take(tree.nearest(pts)))


def elevations(site, xy):
    """Interpolate the two planar slopes per radial sector in landscape.lawns."""
    heights = np.full(len(xy), 0.06)
    pts = sh.points(xy)
    tree = sh.STRtree(pts)
    for center, outline, top in mounds(site):
        poly = sh.Polygon(outline)
        for i in tree.query(poly, predicate="contains"):
            # The homothetic middle ring is 36% of the way to the edge,
            # at 75% of the rise. All four vertices of each outer quad are coplanar.
            delta = xy[i] - center
            distance = np.linalg.norm(delta)
            if distance == 0:
                heights[i] = top
                continue
            ray = sh.LineString([center, center + delta * (poly.length / distance)])
            edge = ray.intersection(poly.boundary)
            t = distance / sh.Point(center).distance(edge)
            heights[i] += np.interp(t, [0, 0.36, 1], [1, 0.75, 0]) * (top - 0.06)
    return heights.round(4)


class Survey:
    def __init__(self, site, data, legacy):
        self.site = site
        if site.site_id not in ("huel-zhengdong", "henau-longzihu"):
            raise ValueError(f"No canopy survey for {site.site_id}")
        self.code = site.site_id.split("-")[0]
        path = CACHE / f"esri_z18_{self.code}"
        meta = load(path.with_suffix(".json"))
        image = cv.imread(str(path.with_suffix(".jpg")))
        if image is None or list(image.shape[1::-1]) != meta["size_px"]:
            raise ValueError(f"Missing or misaligned mosaic {path}")
        east, north = pixel_axes(meta, data)
        self.prior = inventory(site, data, legacy, image, east, north)
        x, y, X, Y = site.bound.bounds
        left, right = np.searchsorted(east, [x - 21, X + 21])
        top, bottom = np.searchsorted(-north, [-Y - 21, -y + 21])
        self.east, self.north = east[left:right], north[top:bottom]
        self.image = image[top:bottom, left:right]
        x, y = self.east[None, :], self.north[:, None]
        if self.code == "huel":
            # Mingde Avenue. Four rows flank the ceremonial approach.
            rows = (
                (y > -365)
                & (y < -256)
                & ((abs(abs(x - 2) - 21) < 5) | (abs(abs(x - 2) - 42) < 5))
            )
        else:
            # South perimeter shelterbelt, east of the south gate.
            rows = (y < -328) & (y > -373) & (x > 233) & (x < 421)
        score = canopy_score(self.image, rows)
        allowed = sh.contains_xy(site.survey_area, x, y)
        self.score = np.where(allowed, score, 0)
        self.lamps = list(lamp_arms(site))
        self.rows = rows

    def trees(self):
        site = self.site
        score = self.score
        peaks = score == cv.dilate(score, np.ones((11, 11), np.uint8))
        if self.code == "huel":
            peaks |= self.rows & (score == cv.dilate(score, np.ones((5, 5), np.uint8)))
        row, col = np.where((score >= MIN_SCORE) & peaks)
        xy = np.column_stack((self.east[col], self.north[row])).round(3)
        pts = sh.points(xy)
        excluded = image_exclusions(site)
        sh.prepare(excluded)
        lamp = nearest(self.lamps, pts)
        supported = (
            cv.blur((score >= MIN_SCORE).astype(np.float32), (81, 81))[row, col] > 0.025
        )
        valid = (
            sh.contains_xy(site.survey_area, *xy.T)
            & (lamp > LAMP_CLEARANCE)
            & ~sh.contains_xy(excluded, *xy.T)
            & supported
        )
        # Avoid lone textured patches in open lawns. Require another credible
        # peak beyond this crown but within the same grove or row.
        left, right = sh.STRtree(pts).query(pts, predicate="dwithin", distance=32)
        paired = valid[right] & (sh.distance(pts[left], pts[right]) > 9)
        valid &= np.bincount(left[paired], minlength=len(pts)) > 0
        xy, pts, row, col = xy[valid], pts[valid], row[valid], col[valid]
        canopy = score[row, col]
        prior = nearest(sh.points(self.prior), pts)
        shore = sh.distance(site.water, pts)
        avenue = nearest(site.routes, pts)
        willow = shore <= 12
        # Snap prior observations only to supported Z18 peaks. Favour the
        # denser HENAU catalogue and use HUEL's older summer data as a tie-break.
        weight = 0.34 if self.code == "henau" else 0.16
        rank = (
            canopy
            + weight * ramp(7 - prior, 0, 5)
            + 0.32 * willow
            + 0.07 * (avenue < 14)
            + (1.3 if self.code == "huel" else 0.30) * self.rows[row, col]
        )
        stand = cv.blur(score, (49, 49))[row, col]
        rng = np.random.default_rng(18491)
        mature = (avenue < 14) | willow | (stand >= 0.18) | self.rows[row, col]
        scale = np.where(
            mature, rng.uniform(1.35, 1.75, len(xy)), rng.uniform(1.15, 1.35, len(xy))
        ).round(3)
        # Start with the lamp housing setback. Shrink a crown only if the
        # remaining room admits a young tree, otherwise skip this peak.
        room = lamp[valid] - 0.35
        radius = np.where(willow, WILLOW_RADIUS, RADIUS)
        candidates = sh.STRtree(pts)
        # Preserve the original ordering, scales and rotations outside a new
        # landmark. Reserve each displaced crown during the initial pass, then
        # fill just those slots with the next disjoint, supported Z18 peaks.
        allowed = sh.contains_xy(site.allowed, *xy.T)
        selected = []
        displaced = []
        replacements = {}
        for i in np.argsort(-rank, kind="stable"):
            if room[i] < 1.15 * radius[i]:
                continue
            scale[i] = min(scale[i], math.floor(room[i] / radius[i] * 1000) / 1000)
            if len(selected) < TARGET:
                if not allowed[i]:
                    displaced.append(len(selected))
                selected.append(i)
            elif allowed[i] and willow[i] == willow[selected[displaced[-1]]]:
                replacements[displaced.pop()] = i
            else:
                continue
            if len(selected) == TARGET and not displaced:
                break
            near = candidates.query(
                pts[i], predicate="dwithin", distance=2 * WILLOW_RADIUS * 1.75
            )
            room[near] = np.minimum(
                room[near], sh.distance(pts[i], pts[near]) - radius[i] * scale[i]
            )
        if len(selected) != TARGET or displaced:
            raise ValueError(
                f"Only {len(selected) - len(displaced)} disjoint canopy peaks at {site.site_id}"
            )
        b, g, r = (
            cv.blur(self.image, (7, 7))[row[selected], col[selected]].astype(float).T
        )
        species = np.where(willow[selected], "willow", "plane")
        belt = sh.distance(site.bound.boundary, pts[selected]) < 30
        pine = g - r + 0.5 * (g - b) - 0.18 * g + 12 * stand[selected] + 5 * belt
        warm = r - g + 0.6 * (g - b) + 10 * (avenue[selected] < 16)
        for name, merit, fraction in [("pine", pine, 0.19), ("autumn", warm, 0.145)]:
            order = np.argsort(-merit, kind="stable")
            species[order[species[order] == "plane"][: round(fraction * TARGET)]] = name
        # Keep species assignments at all unaffected positions stable too.
        for slot, candidate in replacements.items():
            selected[slot] = candidate
        xy, scale = xy[selected], scale[selected]
        scale[species == "pine"] = np.minimum(1.70, scale[species == "pine"])

        if self.code == "huel":
            # Prefer the spreading plane crown over narrow red fronds along
            # the approach. Keep surveyed trunk clearances and the 1200 cap.
            axis = (np.abs(xy[:, 0] - 5.7) < 55) & (xy[:, 1] > -381) & (xy[:, 1] < -142)
            species[axis & (species != "willow")] = "plane"

        heights = elevations(site, xy)
        angles = rng.uniform(0, math.tau, TARGET).round(4)
        return [
            {
                "x": float(x),
                "y": float(h),
                "z": float(-y),
                "scale": float(s),
                "rotY": float(a),
                "species": str(k),
            }
            for (x, y), h, s, a, k in zip(xy, heights, scale, angles, species)
        ]

    def pixels(self, xy):
        # Resolve the nearest pixel centre even after sidecar rounding.
        x, y = xy.T
        col = np.interp(x, self.east, np.arange(len(self.east)))
        row = np.interp(-y, -self.north, np.arange(len(self.north)))
        return np.rint(row).astype(int), np.rint(col).astype(int)

    def audit(self, trees):
        xy = np.array([(t["x"], -t["z"]) for t in trees])
        pts = sh.points(xy)
        scale = np.array([t["scale"] for t in trees])
        species = np.array([t["species"] for t in trees])
        if len(trees) != TARGET or set(species) != set(COLORS):
            raise ValueError("Unexpected tree count or species")
        if not np.all((scale >= 1.15) & (scale <= 1.75)):
            raise ValueError("Scale outside calibrated range")
        if not np.all(
            (species == "willow") == (sh.distance(self.site.water, pts) <= 12)
        ):
            raise ValueError("Shoreline species mismatch")

        radius = np.where(species == "willow", WILLOW_RADIUS, RADIUS) * scale
        i, j = sh.STRtree(pts).query(
            pts, predicate="dwithin", distance=2 * radius.max()
        )
        overlaps = (i < j) & (sh.distance(pts[i], pts[j]) < radius[i] + radius[j])
        lamps = nearest(self.lamps, pts)
        outside = ~sh.contains_xy(self.site.allowed, *xy.T)
        if (
            outside.any()
            or overlaps.any()
            or np.any(lamps < np.maximum(LAMP_CLEARANCE, radius + 0.35))
        ):
            raise ValueError(f"Tree collision at {self.site.site_id}")

        row, col = self.pixels(xy)
        scores = self.score[row, col]
        if np.any(scores < MIN_SCORE):
            raise ValueError("Placement without a supported crown")
        prior = nearest(sh.points(self.prior), pts)
        strong = np.count_nonzero(scores >= 0.40)
        print(
            f"{self.site.site_id}  {len(trees)} trees  {dict(Counter(t['species'] for t in trees))}"
        )
        print(
            f"  Z18 score >= 0.40  {strong}/{len(trees)} ({strong / len(trees):.2%})"
            f"  minimum {scores.min():.3f}  prior within 7 m {np.count_nonzero(prior <= 7)}"
        )
        print(
            f"  outside allowed 0  crown pairs 0  lamp overlaps 0"
            f"  minimum arm distance {lamps.min():.3f} m  raised roots {sum(t['y'] > 0.06 for t in trees)}"
        )

    def overlay(self, trees):
        """Project the serialized Three.js positions back onto the unscaled mosaic."""
        row, col = self.pixels(np.array([(t["x"], -t["z"]) for t in trees]))
        ink = (34, 25, 12)
        bar = 144
        proof = cv.copyMakeBorder(
            self.image, bar, 0, 0, 0, cv.BORDER_CONSTANT, value=ink
        )
        for u, v, tree in zip(col, row, trees):
            p = int(u), int(v) + bar
            cv.circle(proof, p, 6, ink, -1, cv.LINE_AA)
            cv.circle(proof, p, 4, COLORS[tree["species"]], -1, cv.LINE_AA)

        def label(x, y, text, size, color=(246, 250, 247)):
            cv.putText(
                proof, text, (x, y), cv.FONT_HERSHEY_SIMPLEX, size, color, 2, cv.LINE_AA
            )

        name = "HUEL   /   Zhengdong" if self.code == "huel" else "HENAU   /   Longzihu"
        label(36, 63, name, 1.55)
        label(
            38,
            112,
            "Esri World Imagery   /   Z18   /   0.49 m per pixel",
            0.86,
            (215, 198, 162),
        )
        counts = Counter(t["species"] for t in trees)
        label(900, 55, f"{len(trees):,}  TREE POSITIONS", 0.91, (215, 198, 162))
        for i, (key, color) in enumerate(COLORS.items()):
            x = 912 + 311 * i
            cv.circle(proof, (x, 100), 11, color, -1, cv.LINE_AA)
            label(x + 26, 111, f"{key.title()}  {counts[key]}", 1.02)

        x = proof.shape[1] - 258
        width = round(100 / (self.east[1] - self.east[0]))
        label(x, 60, "N up   /   100 m", 0.77)
        for i in range(4):
            color = (246, 250, 247) if i % 2 == 0 else (145, 114, 74)
            cv.rectangle(
                proof,
                (x + width * i // 4, 91),
                (x + width * (i + 1) // 4, 106),
                color,
                -1,
            )
        PROOFS.mkdir(parents=True, exist_ok=True)
        path = PROOFS / f"{self.code}_trees_z18_overlay.png"
        if not cv.imwrite(str(path), proof, [cv.IMWRITE_PNG_COMPRESSION, 4]):
            raise OSError(f"Failed to write {path}")


def main():
    for name in ("huel-zhengdong", "henau-longzihu"):
        data = load(ROOT / f"data/spatial/campuses/{name}.json")
        legacy = (
            load(SOURCES / name / "data/campus_data.json")
            if name == "henau-longzihu"
            else {}
        )
        survey = Survey(Site(data), data, legacy)
        trees = survey.trees()
        survey.audit(trees)
        path = MODELS / f"{name}.trees.json"
        path.write_text(
            json.dumps(trees, separators=(",", ":"), allow_nan=False) + "\n"
        )
        survey.overlay(load(path))


if __name__ == "__main__":
    main()

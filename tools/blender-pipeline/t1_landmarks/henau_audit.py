"""Cross-check ENU wings, inspectable photo crops and façade orientations."""

import json
import math
import subprocess
from pathlib import Path

import numpy as np

PIPE = Path(__file__).resolve().parents[1]
ROOT = PIPE.parents[1]
SOURCE = ROOT / "private/campus-sources/henau-longzihu/realphotos"
QA = PIPE / ".qa/t1"
DATA = json.loads((ROOT / "data/spatial/campuses/henau-longzihu.json").read_text())
SITE = "site-" + DATA["site_id"]
ROWS = {b["building_id"]: b for b in DATA["buildings"]}
# Source: campus catalogue + roof layout and adjacent paths on the Z18 mosaic.
# The ranges index a centroid check, never a transformation of the survey.
INDEX = {
    "fanta_a": (545129412, "繁塔楼A区", 226, -151, 6, "south"),
    "fanta_b": (545129413, "繁塔楼B区", 231, -90, 7, "lake"),
    "fanta_c": (545129414, "繁塔楼C区", 233, -24, 7, "lake"),
    "fanta_d": (1079770663, "繁塔楼D区", 231, 41, 7, "lake"),
    "fanta_e": (1079770664, "繁塔楼E区", 222, 101, 6, "north"),
    "lab1": (574091419, "第一实验楼", -125, -248, 6, "first"),
    "lab2_s": (1079679067, "第二实验楼(南)", -369, -435, 1, "second"),
    "lab2_m": (1079679065, "第二实验楼(中)", -367, -373, 11, "second"),
    "lab2_n": (1079679066, "第二实验楼(北)", -367, -312, 1, "second"),
    "admin": (574091418, "行政综合楼", -74, 91, 2, "office"),
    "gym": (574091417, "运动馆", 295, 385, 4, "track"),
}


def drone(n):
    return (
        "wm_" if n == 3 else ""
    ) + f"20220521_Longzihu_Campus_of_Henan_Agricultural_University_0{n}.jpg"


# Input, optional scale then crop (no warping), pinhole parameters and
# 3D control points paired with pixels in the cropped reference. Heights
# are estimates; retain fit residuals rather than forcing a planar warp.
SHOTS = {
    "lake": (
        drone(1),
        None,
        (768, 253, 735, 300),
        (-309, -389, 120, 39, -21, 1200, 132, 347),
        [
            (155, -169, 0, 550, 244),
            (155, -169, 27, 550, 164),
            (285, -169, 0, 697, 205),
            (285, -169, 26, 697, 121),
            (153, 118, 0, 85, 164),
            (153, 118, 27, 85, 92),
            (160, -23, 0, 277, 191),
            (173, -23, 54, 287, 54),
            (154, 41, 25, 167, 111),
            (155, -90, 25, 403, 151),
            (220, -169, 26, 642, 144),
        ],
    ),
    "office": (
        drone(2),
        None,
        (154, 148, 660, 350),
        (-209, -477, 120, 27, -22, 1200, 746, 452),
        [
            (-152, 29, 0, 154, 292),
            (-152, 29, 31, 154, 197),
            (4, 29, 0, 578, 248),
            (4, 29, 31, 557, 169),
            (-74, 29, 0, 374, 272),
            (-74, 29, 27, 374, 185),
            (-74, 91, 46, 325, 82),
            (-152, 153, 29, 109, 150),
            (74, 263, 43, 521, 26),
        ],
    ),
    "first": (
        drone(4),
        1440,
        None,
        (-309, -389, 120, 48, -30, 965, 720, 480),
        [
            (-211, -290, 0, 507, 880),
            (-211, -290, 42, 494, 505),
            (-212, -209, 0, 119, 628),
            (-212, -209, 42, 114, 347),
            (-39, -290, 0, 1182, 370),
            (-39, -290, 42, 1194, 141),
            (-37, -208, 42, 854, 88),
            (-124, -248, 58, 732, 110),
            (-124, -290, 0, 966, 560),
            (-124, -290, 28, 960, 362),
        ],
    ),
    "second": (
        drone(3),
        None,
        None,
        (-620, -245, 120, 115, -24, 650, 480, 320),
        [
            (-456, -298, 28, 336, 398),
            (-456, -373, 28, 610, 304),
            (-456, -449, 28, 815, 225),
            (-367, -298, 28, 204, 239),
            (-367, -373, 28, 444, 199),
            (-367, -449, 28, 609, 147),
            (-279, -298, 28, 150, 159),
            (-279, -373, 28, 332, 132),
            (-279, -449, 28, 478, 104),
            (-470, -283, 0, 331, 600),
            (-470, -464, 0, 858, 361),
            (-470, -337, 0, 510, 494),
            (-470, -410, 0, 752, 408),
        ],
    ),
    "south": (
        "mek_81.jpg",
        None,
        None,
        (226, -330, 2, 0, 4, 1060, 683, 404),
        [
            (155, -169, 0, 250, 635),
            (288, -169, 0, 1080, 635),
            (221, -169, 0, 644, 632),
            (155, -169, 22, 250, 499),
            (288, -169, 22, 1080, 499),
            (221, -169, 33, 644, 424),
        ],
    ),
    "north": (
        "mek_80.jpg",
        None,
        None,
        (211, 403, 3, 180, 1, 1150, 683, 407),
        [
            (153, 118, 0, 753, 540),
            (286, 118, 0, 230, 540),
            (220, 118, 0, 505, 540),
            (153, 118, 21, 753, 463),
            (286, 118, 21, 230, 463),
            (220, 118, 31, 505, 425),
        ],
    ),
    "track": (
        "xyfg_09.jpg",
        1600,
        (0, 320, 1600, 480),
        (129, 389, 2, 90, 2, 1970, 800, 213),
        [
            (276, 442, 0, 173, 390),
            (274, 333, 0, 1460, 381),
            (275, 397, 0, 717, 392),
            (276, 442, 18, 173, 179),
            (274, 333, 18, 1422, 176),
            (275, 397, 22, 717, 128),
        ],
    ),
}


def solve(key):
    _file, _scale, _crop, initial, marks = SHOTS[key]
    pts = np.array(marks, float)

    def project(p):
        x, y, z, a, b, f, u, v = p
        a, b = np.radians([a, b])
        s, c = math.sin(a), math.cos(a)
        dx, dy, dz = (pts[:, :3] - [x, y, z]).T
        forward = s * dx + c * dy
        k = f / (math.cos(b) * forward + math.sin(b) * dz)
        return np.column_stack(
            [
                u + k * (c * dx - s * dy),
                v + k * (math.sin(b) * forward - math.cos(b) * dz),
            ]
        )

    p = np.array(initial, float)
    # Penalize implausible focal lengths and camera heights for almost planar views.
    sigma = np.array(
        [22, 22, 8, 8, 6, 80, 40, 100]
        if key in ["first", "second", "lake", "office"]
        else [18, 18, 1, 3, 6, 30, 2, 3]
    )

    def error(p):
        return np.r_[(project(p) - pts[:, 3:]).ravel(), (p - initial) * 5 / sigma]

    for _ in range(20):
        j = np.stack(
            [(error(p + q) - error(p)) * 10000 for q in np.eye(len(p)) * 0.0001], axis=1
        )
        p -= np.linalg.lstsq(j, error(p), rcond=None)[0]
    x, y, z, a, b, f, u, v = p
    a, b = np.radians([a, b])
    aim = [
        x + 100 * math.sin(a) * math.cos(b),
        y + 100 * math.cos(a) * math.cos(b),
        z + 100 * math.sin(b),
    ]
    rms = np.sqrt(np.mean(np.sum((project(p) - pts[:, 3:]) ** 2, axis=1)))
    return {"eye": [x, y, z], "aim": aim, "pixels": [f, u, v], "rms_px": round(rms, 2)}


def audit():
    result = {}
    for k, (suffix, name, x, y, i, shot) in INDEX.items():
        bid = "henau-bldg-" + str(suffix)
        b = ROWS[bid]
        assert b["name"] == name and math.dist(b["centroid_enu"], [x, y]) < 0.8
        assert b["footprint_enu"][0] == b["footprint_enu"][-1]
        file, _scale, _crop, *_ = SHOTS[shot]
        assert (SOURCE / file).is_file(), file
        result[k] = dict(
            id=bid,
            name=name,
            front=i,
            source=file,
            shot=shot,
            centroid=b["centroid_enu"],
            **solve(shot),
        )
    return result


def photo(shot, qa):
    file, scale, crop, *_ = SHOTS[shot]
    args = ["magick", SOURCE / file]
    if scale:
        args += ["-resize", str(scale) + "x"]
    if crop:
        x, y, w, h = crop
        args += ["-crop", f"{w}x{h}+{x}+{y}", "+repage"]
    path = qa / "reference.png"
    subprocess.run([*args, path], check=True)
    return path


if __name__ == "__main__":
    out = QA / "henau"
    out.mkdir(exist_ok=True, parents=True)
    rows = audit()
    (out / "mapping.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    )
    for k, r in rows.items():
        print(k, r["id"], r["name"], r["shot"], np.round(r["eye"], 1), r["rms_px"])

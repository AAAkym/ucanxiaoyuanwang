"""Raised strokes traced from the supplied 4-channel calligraphy cutouts."""

import cv2
import numpy as np
from campus_hero import SRC


def relief(g, filename, x, y, z, width, height, edge_mat, depth=0.074):
    """PNG preserves fine brush ends. Follow all alpha islands including counters."""
    pixels = cv2.imread(str(SRC / "tex_refs" / filename), cv2.IMREAD_UNCHANGED)
    assert pixels.shape[2] == 4
    mask = (pixels[:, :, 3] > 114).astype(np.uint8)
    paths, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    scale = np.array([width, -height]) / mask.shape[::-1]
    for points in paths:
        contour = cv2.approxPolyDP(points, 1.16, True).reshape(-1, 2)
        if len(contour) < 3:
            continue
        coords = (contour + 0.5) * scale + [x - width * 0.5, z + height * 0.5]
        # Downward image Y becomes upward building Z. cv2's outer rings
        # therefore wind counterclockwise and inner rings clockwise.
        for (u, h), (v, H) in zip(coords, np.roll(coords, -1, axis=0)):
            g.face(edge_mat, (u, y, h), (v, y, H), (v, y - depth, H), (u, y - depth, h))
    g.sign(filename, x, y - depth - 0.002, z, width, height)

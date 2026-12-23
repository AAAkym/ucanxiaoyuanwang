"""Build the four metre-scale campus trees and their sunlit contact sheet.

flock /tmp/blender_gpu.lock /home/wang/.local/opt/blender-5.3.1-linux-x64/blender --background --python tools/blender-pipeline/build_foliage_species.py

Geometry only. The preview uses the same external WebP cutouts, tints and
alpha thresholds as packages/engine/src/foliage.ts (glTF, flipY=false).
ImageMagick joins the three Cycles renders into one sheet.
"""

import json
import struct
import subprocess
import sys
from math import cos, radians, sin, tau
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "public/assets"
MODEL = ASSETS / "models/foliage_species.glb"
SHEET = HERE / ".qa/foliage_species/preview_lite.png"
SPECIES = ("plane", "willow", "autumn", "pine")
UP = Vector((0, 0, 1))
# The two broadleaf textures grow from the left. The redwood grows upwards.
# The tuple gives the glTF (top-left origin) pixel where the wood meets the stem.
# Family, root pixel, alphaTest and first instance tint follow the runtime.
CUTOUT = {
    "plane": ("camphor", (206, 618), 0.44, "F4F9EE"),
    "willow": ("willow", (206, 618), 0.44, "EEF7E4"),
    "autumn": ("redwood", (366, 865), 0.48, "FFE6B8"),
    "pine": ("redwood", (366, 865), 0.48, "3F7354"),
}


def radial(angle):
    return Vector((cos(angle), sin(angle), 0))


class Surface:
    """One vertex per grid point, including across adjoining patches of a tube."""

    def __init__(self):
        self.points = []
        self.uvs = []
        self.normals = []
        self.faces = []

    def vertex(self, p, uv, normal):
        self.points.append(p)
        self.uvs.append(uv)
        self.normals.append(normal.normalized())

    def strip(self, columns, rows, wrap=False):
        first = len(self.points) - rows * columns
        for row in range(rows - 1):
            start = first + row * columns
            for i in range(columns if wrap else columns - 1):
                a, b = start + i, start + (i + 1) % columns
                self.faces.append((a, b, b + columns, a + columns))

    def object(self, name, material):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.faces, shade_flat=False)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            uv.data[loop.index].uv = self.uvs[loop.vertex_index]
        mesh.normals_split_custom_set_from_vertices(self.normals)
        mesh.materials.append(material)
        obj = bpy.data.objects.new(name, mesh)
        obj["pickable"] = False
        bpy.context.scene.collection.objects.link(obj)
        return obj


def wood(surface, sides, path, root=False):
    """Sweep a tapered tube in a transported frame, with buried buttresses."""
    cross = Vector((1, 0, 0))
    for i, (p, radius) in enumerate(path):
        prev, r0 = path[max(0, i - 1)]
        nxt, r1 = path[min(i + 1, len(path) - 1)]
        axis = (nxt - prev).normalized()
        if root and i == 0:
            axis = UP
        if abs(axis.dot(cross)) > 0.98:
            cross = UP if abs(axis.z) < 0.9 else Vector((0, 1, 0))
        side = axis.cross(cross).normalized()
        cross = side.cross(axis)
        for j in range(sides):
            angle = tau * j / sides
            normal = cross * cos(angle) + side * sin(angle)
            flare = (1.35 if j % 2 else 0.89) if root and i == 0 else 1
            point = p + normal * radius * flare
            surface.vertex(
                point,
                (j / sides, i / (len(path) - 1)),
                normal + axis * ((r0 - r1) / (nxt - prev).length),
            )
    surface.strip(sides, len(path), wrap=True)


def bole(surface, sides, rings):
    path = [(Vector((x, y, z)), radius) for x, y, z, radius in rings]
    wood(surface, sides, path, root=True)
    return [p for p, _ in path]


class Crown(Surface):
    """Bent fans and pendants rooted on wood, with a shading center per bough."""

    def __init__(self, species, center, seed):
        super().__init__()
        self.center = Vector(center)
        self.jitter = Random(seed).uniform
        self.anchors = []
        family, (x, y), _, _ = CUTOUT[species]
        self.sideways = family != "redwood"
        self.feathery = species == "autumn"
        self.broadleaf = species == "plane"
        # Rotate the card coordinates to put growth along increasing longitudinal v.
        # Blender's glTF exporter inverts the second UV coordinate once on export.
        self.root = (y / 1024, x / 1024) if self.sideways else (x / 1024, 1 - y / 1024)

    def patch(self, stem, center, angle, width, profile, bank, twist):
        """Rows give fractional progress from stem, reach, rise and width scale."""
        self.anchors.append(stem.copy())
        axis = radial(angle)
        cross = radial(angle - tau / 4)
        u0, v0 = self.root
        drift = width * self.jitter(-0.15, 0.15)
        # Roll around the growing shoot, including on vertical willow ribbons.
        direction = (axis * profile[-1][1] + UP * profile[-1][2]).normalized()
        bend = direction.cross(cross)
        # Preserve the UV stem and all outward tips. Fold four triangles
        # around the stem, adding one edge pair on drooping willow ribbons.
        first = len(self.points)
        if self.broadleaf:
            width *= 1.20
        for t, reach, rise, span in profile:
            spine = stem + axis * reach + UP * rise + cross * (drift * t)
            roll = radians(bank + twist * t)
            edge = cross * cos(roll) + bend * sin(roll)
            v = max(0, v0 + (1 - v0) * t)
            for u in ((u0,) if t == 0 else (0, 1)):
                across = (u - u0) * width * span
                # Fold each redwood frond at the lateral rachis to keep area edge-on.
                curl = (0.74 if u < 0.7 else 0.08) if self.feathery else 0.33
                p = spine + edge * across + bend * (abs(across) * curl)
                outer = p - self.center
                outer.z = max(-0.15, outer.z * 0.72 + 0.91)
                outer.normalize()
                local = (p - center + UP * 0.31).normalized()
                normal = outer * 0.6 + local * 0.4
                uv = (v, 1 - u) if self.sideways else (u, v)
                self.vertex(p, uv, normal)
        faces = [(0, 1, 2), (1, 4, 2), (4, 3, 2), (3, 0, 2)]
        if len(profile) == 4:
            faces.append((3, 4, 6, 5))
        self.faces.extend(tuple(first + i for i in face) for face in faces)

    def fan(self, stem, center, angle, width, reach, rise, bank, arch=0.24):
        """Short branch with a lifted midrib and irregular, twisted shoulders."""
        v0 = self.root[1]
        self.patch(
            stem,
            center,
            angle,
            width,
            [
                (-v0 / (1 - v0), -0.21 * reach, -0.21 * rise, 0.69),
                (0, 0, 0, 0.86),
                *([(0.53, 0.55 * reach, 0.53 * rise + arch, 1)] if self.feathery else []),
                (1, reach, rise, self.jitter(0.72, 0.97)),
            ],
            bank,
            self.jitter(-24, 24),
        )

    def ribbon(self, stem, center, angle, width, reach, bottom, bank):
        """Waterfall profile. Each stem turns out first, then falls almost vertically."""
        drop = stem.z - bottom
        v0 = self.root[1]
        self.patch(
            stem,
            center,
            angle,
            width,
            [
                (-v0 / (1 - v0), -0.34 * reach, 0.06, 0.55),
                (0, 0, 0, 0.82),
                (0.24, 0.83 * reach, -drop * 0.21, 1),
                (1, reach, -drop, 0.39),
            ],
            bank,
            self.jitter(-43, 43),
        )


def plane():
    trunk = Surface()
    leaf = Crown("plane", (0, 0, 4.62), 87)
    vary = leaf.jitter
    stem = bole(
        trunk,
        4,
        [
            (0, 0, -0.15, 0.41),
            (0.04, 0, 0.3, 0.24),
            (0.11, -0.05, 1.23, 0.2),
            (0.04, 0.01, 2.02, 0.18),
            (0.02, 0.06, 2.58, 0.172),
            (0.09, 0.09, 2.88, 0.15),
            (0.14, 0.01, 3.3, 0.132),
            (0.07, -0.08, 3.84, 0.108),
            (0.23, -0.04, 4.39, 0.092),
        ],
    )
    # Interleave opposite sides up the trunk. Neighboring cutouts leave 0.6–1 m
    # between boughs, including the shoots that lean back towards the center.
    # Bearing, radius, height, sweep of elbow, pitch of the leading shoot.
    boughs = [
        (199, 2.28, 3.20, 0.25, 0.52),
        (-16, 2.13, 3.80, -0.29, 0.8),
        (117, 2.26, 4.50, -0.22, 0.64),
        (269, 2.02, 5.20, 0.28, 0.82),
        (42, 2.13, 5.80, 0.26, 1.18),
    ]
    for i, (bearing, radius, z, sweep, pitch) in enumerate(boughs):
        a = radians(bearing)
        outward, across = radial(a), radial(a + tau / 4)
        base = stem[4 + i]
        tip = outward * radius + UP * z
        joint = base.lerp(tip, 0.68) - across * (sweep * 0.16) + UP * sweep * 0.23
        wood(
            trunk,
            3,
            [
                (base, 0.14 - i * 0.012),
                (joint, 0.067),
                (tip, 0.044),
            ],
        )
        center = tip + UP * 0.43
        leaf.fan(tip, center, a + sweep, 1.83, 1.21, pitch, vary(-30, 30))
        for side in (-1, 1):
            fork = tip + across * (0.41 * side) - outward * vary(0.18, 0.42)
            fork.z += vary(0.06, 0.46)
            crook = (
                joint.lerp(fork, 0.52)
                + across * (0.14 * side)
                + UP * (0.35 if i >= 2 else 0.13)
            )
            wood(trunk, 3, [(joint, 0.054), (fork, 0.014)])
            leaf.fan(
                fork,
                center,
                a + side * 1.14,
                vary(1.63, 1.96),
                vary(0.98, 1.29),
                vary(0.14, 0.75),
                34 * side,
            )
            leaf.fan(
                crook,
                center,
                a + side * 2.04,
                1.63,
                vary(0.59, 1.02),
                vary(0.79, 1.29),
                12 * side if i >= 2 else -32 * side,
            )
        # A high fork leans back over the crotch without capping the crown.
        spur = joint + outward * 0.09 + across * sweep + UP * 0.53
        wood(trunk, 3, [(joint, 0.051), (spur, 0.018)])
        leaf.fan(joint, center, a - 1.27, 2.03, 1.22, 0.84, 24)
        leaf.fan(spur, center, a + 3.04, 1.62, 0.91, 1.53 if i == 4 else 0.81, -4)
        leaf.fan(tip, center, a - 2.4 * sweep, 1.13, 1.32, vary(-0.27, 0.35), -43)
    return trunk, leaf


def willow():
    trunk = Surface()
    leaf = Crown("willow", (0.68, 0.06, 4.68), 712)
    vary = leaf.jitter
    stem = bole(
        trunk,
        4,
        [
            (0, 0, -0.15, 0.44),
            (0.06, 0, 0.28, 0.251),
            (0.41, -0.09, 1.21, 0.207),
            (0.79, 0.08, 2.66, 0.18),
            (0.74, 0.16, 3.13, 0.154),
            (0.56, 0.11, 3.79, 0.125),
            (0.8, 0, 4.41, 0.105),
        ],
    )
    axis = Vector((0.64, 0.05, 0))
    for i, (bearing, height, radius) in enumerate(
        [(163, 5.05, 2.29), (14, 5.51, 2.26), (238, 6.15, 2.03), (314, 6.85, 1.72)]
    ):
        a = radians(bearing)
        outward, across = radial(a), radial(a + tau / 4)
        start = stem[3 + i]
        high = axis + outward * (0.67 * radius) + UP * height
        outer = axis + outward * radius + UP * (height - vary(0.26, 0.58))
        elbow = start.lerp(high, 0.64) + across * vary(-0.36, 0.26) + UP * 0.47
        wood(
            trunk,
            3,
            [(start, 0.125 - i * 0.012), (elbow, 0.09), (high, 0.057), (outer, 0.022)],
        )
        center = outer - UP * 0.87
        leaf.ribbon(outer, center, a, 0.92, 1.12, vary(1.08, 1.51), -16)
        for sign in (-1, 1):
            side = outer + across * (sign * vary(0.49, 0.74)) - outward * 0.28
            side.z += vary(-0.22, 0.36)
            fork = high.lerp(side, 0.58) + UP * 0.18
            wood(trunk, 3, [(high, 0.042), (side, 0.013)])
            leaf.ribbon(
                side,
                center,
                a + 0.33 * sign,
                0.77,
                vary(0.73, 1.18),
                vary(1.1, 1.76),
                31 * sign,
            )
            leaf.ribbon(
                fork,
                center,
                a + 0.97 * sign,
                1.09,
                vary(0.79, 1.08),
                vary(1.52, 2.37),
                -28 * sign,
            )
            leaf.fan(high, high, a + sign * 0.97, 1.57, 1.38, -0.65, sign * 27, 0.49)
        leaf.fan(high, high, a + 2.95, 1.62, 1.27, 0.68, -18, 0.41)
        leaf.fan(elbow, high, a + 0.44, 1.58, 1.2, 0.74, 32, 0.28)
    return trunk, leaf


def autumn():
    trunk = Surface()
    leaf = Crown("autumn", (0.09, 0.02, 4.95), 148)
    vary = leaf.jitter
    stem = bole(
        trunk,
        4,
        [
            (0, 0, -0.15, 0.31),
            (0.02, 0, 0.26, 0.169),
            (-0.08, 0.06, 1.44, 0.14),
            (0.07, 0.02, 2.23, 0.122),
            (-0.04, 0.08, 2.81, 0.106),
            (0.11, -0.03, 3.34, 0.089),
            (-0.04, -0.09, 4.16, 0.074),
            (0.19, 0.01, 4.84, 0.062),
            (0.12, 0.12, 5.59, 0.049),
            (0.28, 0.09, 6.29, 0.028),
        ],
    )
    # Seven rising forks and a split leader. Each twig carries just one spray.
    # Stagger both ends of each V in elevation as well as azimuth.
    forks = [
        # collar, degrees, reach, height, hand, shoot rise
        (3, 197, 1.42, 3.39, 1, 0.74),
        (3, 13, 1.54, 3.56, -1, 0.83),
        (4, 102, 1.47, 4.29, -1, 0.63),
        (5, 286, 1.49, 4.46, 1, 0.95),
        (5, 161, 1.35, 5.06, 1, 0.78),
        (6, 44, 1.18, 5.42, -1, 1.04),
        (7, 226, 0.94, 5.99, 1, 1.21),
    ]
    for collar, bearing, radius, height, hand, pitch in forks:
        base = stem[collar]
        a = radians(bearing)
        tangent = radial(a + tau / 4) * hand
        tip = radial(a) * radius + UP * height
        joint = base.lerp(tip, 0.67) + tangent * 0.08 + UP * 0.14
        other = joint + tangent * vary(0.28, 0.58) + UP * vary(0.42, 0.75)
        wood(
            trunk,
            3,
            [
                (base, 0.088 - 0.006 * collar),
                (joint, 0.037),
                (tip, 0.014),
            ],
        )
        wood(trunk, 3, [(joint, 0.033), (other, 0.015)])
        center = tip.lerp(other, 0.5) + UP * 0.18
        leaf.fan(
            tip,
            center,
            a - 0.43 * hand,
            vary(1.79, 2.08),
            vary(1.12, 1.37),
            pitch,
            hand * 26,
            0.13,
        )
        leaf.fan(
            other,
            center,
            a + hand * 0.96,
            vary(1.64, 1.94),
            vary(0.67, 1.16),
            vary(0.85, 1.32),
            -hand * 38,
            0.16,
        )

    for bearing, reach, rise, bank in [
        (93, 0.83, 1.02, -32),
        (309, 0.79, 0.87, 35),
        (134, 0.47, 1.37, 11),
        (279, 0.44, 1.12, -10),
    ]:
        a = radians(bearing)
        base = stem[-2] if reach > 0.7 else stem[-1]
        twig = base + radial(a) * (0.55 * reach) + UP * 0.22
        wood(trunk, 3, [(base, 0.03), (twig, 0.013)])
        leaf.fan(twig, stem[-1], a, 1.52, reach, rise, bank, 0.09)
    return trunk, leaf


def pine():
    trunk = Surface()
    leaf = Crown("pine", (0, 0, 4.52), 500)
    vary = leaf.jitter
    stem = bole(
        trunk,
        4,
        [
            (0, 0, -0.15, 0.34),
            (0, 0, 0.26, 0.21),
            (0.035, 0, 2.23, 0.163),
            (-0.02, 0, 3.52, 0.14),
            (0.035, 0.02, 4.73, 0.109),
            (0.03, -0.02, 5.87, 0.081),
            (-0.03, -0.01, 6.95, 0.055),
            (0.01, 0.04, 7.91, 0.025),
        ],
    )
    # Each whorl has its own pitch and broken outer perimeter.
    tiers = [(6, 2.39), (5, 2.21), (5, 1.91), (4, 1.56), (4, 1.23), (3, 0.9)]
    for ring, (count, radius) in enumerate(tiers):
        for j in range(count):
            a = tau * j / count + 2.4 * ring + vary(-0.15, 0.15)
            r = radius * vary(0.81, 1.07)
            anchor = stem[ring + 2] + UP * vary(-0.12, 0.12)
            tip = anchor + radial(a) * (r * 0.25) + UP * vary(-0.03, 0.17)
            wood(trunk, 3, [(anchor, 0.061 - ring * 0.008), (tip, 0.013)])
            center = tip + radial(a) * (0.29 * r)
            leaf.fan(
                tip,
                center,
                a,
                r * vary(0.83, 1.06) + 0.18,
                r * 0.79,
                -vary(0.47, 0.72) * r**0.35,
                vary(-27, 27),
                0.29,
            )
            if j == 1:
                leaf.fan(
                    tip,
                    center,
                    a + 0.52,
                    r * 0.81,
                    r * 0.73,
                    vary(0.05, 0.27),
                    -31,
                    0.31,
                )
    for a in (0.32, 1.98):
        leaf.fan(stem[-1], stem[-1], a, 0.83, 0.18, 0.78, 5, 0.05)
    return trunk, leaf


def linear_color(tint):
    return tuple(((v / 255 + 0.055) / 1.055) ** 2.4 for v in bytes.fromhex(tint))


def material(name, color, roughness):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.roughness = roughness
    mat.use_backface_culling = name == "MAT_TREE_BARK"
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return mat


def leaf_preview(mat, species):
    """Apply the same WebPs and cutoffs as the engine to the decoded GLB."""
    family, (x, y), threshold, tint = CUTOUT[species]
    tree = mat.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.74

    def texture(kind):
        node = tree.nodes.new("ShaderNodeTexImage")
        path = ASSETS / f"textures/foliage_{family}_{kind}.webp"
        node.image = bpy.data.images.load(str(path), check_existing=True)
        assert tuple(node.image.size) == (1024, 1024)
        node.extension = "EXTEND"
        return node

    tex = texture("albedo")
    assert tex.image.pixels[4 * ((1023 - y) * 1024 + x) + 3] > threshold
    cutout = tree.nodes.new("ShaderNodeMath")
    cutout.operation = "GREATER_THAN"
    cutout.inputs[1].default_value = threshold
    tree.links.new(tex.outputs["Alpha"], cutout.inputs[0])
    tree.links.new(cutout.outputs[0], shader.inputs["Alpha"])

    color = tex.outputs["Color"]
    if species == "pine":
        # The engine converts redwood to luminance before applying pine tint.
        dot = tree.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        dot.inputs[1].default_value = tuple(c * 1.48 for c in (0.299, 0.587, 0.114))
        tree.links.new(color, dot.inputs[0])
        clamp = tree.nodes.new("ShaderNodeClamp")
        clamp.inputs["Min"].default_value = 0.28
        tree.links.new(dot.outputs["Value"], clamp.inputs["Value"])
        color = clamp.outputs[0]
    if species == "autumn":
        lift = tree.nodes.new("ShaderNodeMixRGB")
        lift.blend_type = "MULTIPLY"
        lift.use_clamp = True
        lift.inputs[0].default_value = 1
        lift.inputs[2].default_value = (1.22, 1.32, 1.05, 1)
        tree.links.new(color, lift.inputs[1])
        color = lift.outputs[0]
    multiply = tree.nodes.new("ShaderNodeVectorMath")
    multiply.operation = "MULTIPLY"
    multiply.inputs[1].default_value = linear_color(tint)
    tree.links.new(color, multiply.inputs[0])
    tree.links.new(multiply.outputs[0], shader.inputs["Base Color"])
    detail = texture("normal")
    detail.image.colorspace_settings.name = "Non-Color"
    normal = tree.nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.55
    tree.links.new(detail.outputs["Color"], normal.inputs["Color"])
    tree.links.new(normal.outputs[0], shader.inputs["Normal"])


def check_stems(mesh, species, anchors):
    """Check the stem UV against the actual branch anchors after Draco decoding."""
    x, y = CUTOUT[species][1]
    stem_uv = Vector((x / 1024, 1 - y / 1024))
    uv = mesh.uv_layers.active.data
    matches = {
        loop.vertex_index
        for loop in mesh.loops
        if (uv[loop.index].uv - stem_uv).length < 0.0001
    }
    assert len(matches) == len(anchors), species
    for point in anchors:
        assert any((mesh.vertices[i].co - point).length < 0.001 for i in matches), (
            species
        )


def preview(anchors):
    """Re-import the compressed asset. Only the QA scene sees the external maps."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if bpy.ops.import_scene.gltf(filepath=str(MODEL), import_shading="NORMALS") != {
        "FINISHED"
    }:
        raise RuntimeError("Cannot decode tree GLB")
    trees = []
    for species in SPECIES:
        trunk, canopy = (
            bpy.data.objects[prefix + species] for prefix in ("TRUNK_", "CANOPY_")
        )
        assert abs(min(v.co.z for v in trunk.data.vertices) + 0.15) < 0.001
        check_stems(canopy.data, species, anchors[species])
        leaf_preview(canopy.active_material, species)
        trees.append((trunk, canopy))
        print(
            f"{species}: {canopy.dimensions.x:.2f} x {canopy.dimensions.y:.2f}, "
            f"height {max(v.co.z for v in canopy.data.vertices):.2f}m"
        )
    scene = bpy.context.scene
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.refresh_devices()
    for dev in prefs.devices:
        dev.use = dev.type == "OPTIX"
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.render.use_persistent_data = True
    scene.cycles.transparent_max_bounces = 48
    scene.cycles.max_bounces = 2
    scene.render.resolution_x, scene.render.resolution_y = 2304, 784
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.world = bpy.data.worlds.new("Sky")
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (0.53, 0.76, 1, 1)
    sky.inputs["Strength"].default_value = 1.08
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.rotation_euler = (radians(42), 0, radians(35))
    sun.data.energy = 3.35
    sun.data.angle = radians(5)
    sun.data.color = (1, 0.94, 0.83)
    bpy.ops.mesh.primitive_plane_add(size=100)
    bpy.context.object.is_shadow_catcher = True
    bpy.ops.object.camera_add()
    camera = bpy.context.object
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 29.7
    scene.camera = camera
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        rows = []
        for yaw, elevation, focus in [(0, 3, 4.19), (45, 19, 4.23), (122, 53, 4.62)]:
            for x, pair in zip((-10.8, -3.65, 4.02, 10.86), trees, strict=True):
                for obj in pair:
                    obj.rotation_euler.z = radians(yaw)
                    obj.location.x = x
            target = UP * focus
            e = radians(elevation)
            camera.location = target + Vector((0, -cos(e), sin(e))) * 40
            camera.rotation_euler = (
                (target - camera.location).to_track_quat("-Z", "Y").to_euler()
            )
            scene.render.filepath = str(Path(tmp) / f"view_{yaw}.png")
            if bpy.ops.render.render(write_still=True) != {"FINISHED"}:
                raise RuntimeError("Failed to render tree sheet")
            rows.append(scene.render.filepath)
        subprocess.run(["magick", *rows, "-append", str(SHEET)], check=True)


def export(trees):
    bpy.ops.object.select_all(action="DESELECT")
    expected = {}
    for species, pair in trees.items():
        counts = []
        for obj in pair:
            obj.select_set(True)
            obj.data.calc_loop_triangles()
            counts.append(len(obj.data.loop_triangles))
            expected[obj.name] = (obj.active_material.name, counts[-1])
        print(
            f"{species}: {counts[0]} bark + {counts[1]} leaves = {sum(counts)} triangles"
        )
        assert 280 <= sum(counts) <= 400
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    result = bpy.ops.export_scene.gltf(
        filepath=str(MODEL),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_extras=True,
        export_animations=False,
        export_image_format="NONE",
        export_normals=True,
        export_texcoords=True,
        export_draco_mesh_compression_enable=True,
        export_draco_mesh_compression_level=7,
        export_draco_position_quantization=16,
        export_draco_texcoord_quantization=14,
        export_draco_normal_quantization=12,
    )
    if result != {"FINISHED"}:
        raise RuntimeError(result)
    glb = MODEL.read_bytes()
    assert len(glb) <= 80_000 and glb[:4] == b"glTF"
    size = struct.unpack_from("<I", glb, 12)[0]
    doc = json.loads(glb[20 : 20 + size])
    assert not doc.get("images") and not doc.get("textures")
    assert len(doc["materials"]) == 5 and len(doc["nodes"]) == len(doc["meshes"]) == 8
    for obj in doc["nodes"]:
        assert not {"matrix", "rotation", "translation", "scale"}.intersection(obj)
        assert obj["extras"]["pickable"] is False
        (primitive,) = doc["meshes"][obj["mesh"]]["primitives"]
        assert "KHR_draco_mesh_compression" in primitive["extensions"]
        assert {"POSITION", "TEXCOORD_0", "NORMAL"} <= primitive["attributes"].keys()
        name, count = expected.pop(obj["name"])
        assert doc["materials"][primitive["material"]]["name"] == name
        assert doc["accessors"][primitive["indices"]]["count"] == count * 3
    assert not expected
    print(f"Verified {MODEL} ({len(glb)} bytes)")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bark = material(
        "MAT_TREE_BARK",
        linear_color("644B3A"),
        0.92,
    )
    trees = {}
    anchors = {}
    for species, (wood_mesh, leaf_mesh) in zip(
        SPECIES, (plane(), willow(), autumn(), pine()), strict=True
    ):
        anchors[species] = leaf_mesh.anchors
        leaf = material("MAT_LEAF_" + species.upper(), (1, 1, 1), 0.74)
        trees[species] = (
            wood_mesh.object("TRUNK_" + species, bark),
            leaf_mesh.object("CANOPY_" + species, leaf),
        )
    export(trees)
    preview(anchors)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - Blender otherwise exits zero on script failure.
        import traceback

        traceback.print_exc()
        sys.exit(1)

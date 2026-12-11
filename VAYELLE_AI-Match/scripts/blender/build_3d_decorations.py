"""Build VAYELLE's physical 3D decoration library in Blender 5.3.1.

Generates 10 high-craft physical 3D decorations (NO flat painted planes):
  1. zardozi_medallion
  2. zardozi_paisley
  3. zardozi_border
  4. floral_embroidery
  5. rhinestone_cluster
  6. pearl_rosette
  7. pearl_band
  8. vayelle_crest_3d
  9. triple_stripe_3d
 10. woven_emboss_patch

Geometry contract for Three.js surface projection:
- Centered on XY (0, 0)
- Underside rests cleanly on Z = 0.0 (no vertices below Z = 0)
- Physical relief extends strictly into +Z (~0.015 - 0.030)
- Exported as GLB with export_yup=False so (x, y) is the tangent base
  and +z is the normal-offset relief directly in the GLB vertex buffer.
- 1,500 - 6,500 triangles per GLB, < 300 KB each, clean Principled BSDF PBR.

Run via:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python scripts/blender/build_3d_decorations.py
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "app" / "static" / "models" / "decorations"
SOURCES_DIR = OUT_DIR / "sources"
RENDER_DIR = REPO_ROOT / "scratch" / "blender_renders" / "decos"
LOGOS_DIR = REPO_ROOT / "app" / "static" / "designs" / "logos"
PREVIEWS_DIR = REPO_ROOT / "app" / "static" / "designs" / "previews_3d"
MANIFEST_PATH = OUT_DIR / "manifest.json"


# ---------------------------------------------------------------------------
# Scene & Material Helpers
# ---------------------------------------------------------------------------
def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_material(
    name: str,
    base_color: Tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.4,
    ior: float = 1.45,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.1,
    sheen_weight: float = 0.0,
    sheen_roughness: float = 0.35,
    transmission_weight: float = 0.0,
    specular_ior_level: float = 0.5,
    anisotropic: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")

    def set_inp(key: str, val) -> None:
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = val

    set_inp("Base Color", base_color)
    set_inp("Metallic", metallic)
    set_inp("Roughness", roughness)
    set_inp("IOR", ior)
    set_inp("Coat Weight", coat_weight)
    set_inp("Coat Roughness", coat_roughness)
    set_inp("Sheen Weight", sheen_weight)
    set_inp("Sheen Roughness", sheen_roughness)
    set_inp("Transmission Weight", transmission_weight)
    set_inp("Specular IOR Level", specular_ior_level)
    set_inp("Anisotropic", anisotropic)
    return mat


def create_material_library() -> Dict[str, bpy.types.Material]:
    return {
        "gold_bullion": make_pbr_material(
            "Mat_Gold_Bullion_Zari",
            base_color=(0.86, 0.67, 0.25, 1.0),
            metallic=0.92,
            roughness=0.22,
            coat_weight=0.15,
            coat_roughness=0.12,
            anisotropic=0.35,
        ),
        "gold_bright": make_pbr_material(
            "Mat_Gold_Bright",
            base_color=(0.94, 0.78, 0.35, 1.0),
            metallic=0.95,
            roughness=0.16,
            coat_weight=0.2,
            coat_roughness=0.08,
        ),
        "champagne_sequin": make_pbr_material(
            "Mat_Champagne_Sequin",
            base_color=(0.93, 0.85, 0.66, 1.0),
            metallic=0.94,
            roughness=0.14,
            coat_weight=0.40,
            coat_roughness=0.06,
        ),
        "ivory_seed_bead": make_pbr_material(
            "Mat_Ivory_Seed_Bead",
            base_color=(0.95, 0.91, 0.82, 1.0),
            metallic=0.06,
            roughness=0.18,
            ior=1.52,
            coat_weight=0.65,
            coat_roughness=0.07,
        ),
        "lustrous_pearl": make_pbr_material(
            "Mat_Lustrous_Pearl",
            base_color=(0.97, 0.94, 0.89, 1.0),
            metallic=0.10,
            roughness=0.13,
            ior=1.55,
            coat_weight=0.85,
            coat_roughness=0.05,
            sheen_weight=0.25,
            sheen_roughness=0.25,
        ),
        "platinum_prong": make_pbr_material(
            "Mat_Platinum_Bezel",
            base_color=(0.86, 0.88, 0.92, 1.0),
            metallic=0.96,
            roughness=0.14,
            coat_weight=0.25,
            coat_roughness=0.06,
        ),
        "crystal_gem": make_pbr_material(
            "Mat_Crystal_Gem",
            base_color=(0.90, 0.95, 1.0, 1.0),
            metallic=0.18,
            roughness=0.04,
            ior=2.15,
            coat_weight=0.90,
            coat_roughness=0.02,
            transmission_weight=0.55,
            specular_ior_level=1.0,
        ),
        "silk_ivory": make_pbr_material(
            "Mat_Silk_Thread_Ivory",
            base_color=(0.93, 0.88, 0.78, 1.0),
            metallic=0.14,
            roughness=0.32,
            sheen_weight=0.75,
            sheen_roughness=0.28,
            anisotropic=0.50,
        ),
        "silk_rose": make_pbr_material(
            "Mat_Silk_Thread_Rose",
            base_color=(0.62, 0.14, 0.22, 1.0),
            metallic=0.12,
            roughness=0.34,
            sheen_weight=0.80,
            sheen_roughness=0.26,
            anisotropic=0.50,
        ),
        "silk_blush": make_pbr_material(
            "Mat_Silk_Thread_Blush",
            base_color=(0.86, 0.54, 0.50, 1.0),
            metallic=0.14,
            roughness=0.32,
            sheen_weight=0.75,
            sheen_roughness=0.28,
            anisotropic=0.50,
        ),
        "silk_sage": make_pbr_material(
            "Mat_Silk_Thread_Sage",
            base_color=(0.24, 0.38, 0.24, 1.0),
            metallic=0.14,
            roughness=0.34,
            sheen_weight=0.70,
            sheen_roughness=0.30,
            anisotropic=0.45,
        ),
        "leather_espresso": make_pbr_material(
            "Mat_Leather_Espresso",
            base_color=(0.11, 0.07, 0.05, 1.0),
            metallic=0.0,
            roughness=0.44,
            coat_weight=0.12,
            coat_roughness=0.38,
            specular_ior_level=0.45,
        ),
        "leather_ivory": make_pbr_material(
            "Mat_Leather_Ivory",
            base_color=(0.87, 0.82, 0.74, 1.0),
            metallic=0.0,
            roughness=0.40,
            coat_weight=0.16,
            coat_roughness=0.32,
        ),
        "leather_burgundy": make_pbr_material(
            "Mat_Leather_Burgundy",
            base_color=(0.24, 0.04, 0.06, 1.0),
            metallic=0.0,
            roughness=0.40,
            coat_weight=0.16,
            coat_roughness=0.30,
        ),
        "stripe_obsidian": make_pbr_material(
            "Mat_Stripe_Obsidian",
            base_color=(0.045, 0.050, 0.060, 1.0),
            metallic=0.02,
            roughness=0.36,
            coat_weight=0.18,
            coat_roughness=0.24,
        ),
        "stripe_champagne": make_pbr_material(
            "Mat_Stripe_Champagne",
            base_color=(0.82, 0.64, 0.30, 1.0),
            metallic=0.72,
            roughness=0.24,
            coat_weight=0.22,
            coat_roughness=0.16,
        ),
        "satin_champagne_rose": make_pbr_material(
            "Mat_Satin_Champagne_Rose",
            base_color=(0.82, 0.36, 0.44, 1.0),
            metallic=0.10,
            roughness=0.23,
            sheen_weight=0.85,
            sheen_roughness=0.22,
            anisotropic=0.65,
            coat_weight=0.18,
            coat_roughness=0.14,
        ),
        "satin_blush_silk": make_pbr_material(
            "Mat_Satin_Blush_Silk",
            base_color=(0.94, 0.74, 0.72, 1.0),
            metallic=0.08,
            roughness=0.21,
            sheen_weight=0.85,
            sheen_roughness=0.20,
            anisotropic=0.65,
            coat_weight=0.18,
            coat_roughness=0.14,
        ),
        "gem_emerald": make_pbr_material(
            "Mat_Gem_Emerald",
            base_color=(0.06, 0.36, 0.30, 1.0),
            metallic=0.14,
            roughness=0.05,
            ior=1.77,
            coat_weight=0.92,
            coat_roughness=0.02,
            transmission_weight=0.45,
            specular_ior_level=0.95,
        ),
        "gem_carnelian": make_pbr_material(
            "Mat_Gem_Carnelian",
            base_color=(0.74, 0.24, 0.08, 1.0),
            metallic=0.12,
            roughness=0.06,
            ior=1.65,
            coat_weight=0.90,
            coat_roughness=0.03,
            transmission_weight=0.40,
            specular_ior_level=0.92,
        ),
        "gem_smoky_quartz": make_pbr_material(
            "Mat_Gem_Smoky_Quartz",
            base_color=(0.24, 0.17, 0.12, 1.0),
            metallic=0.15,
            roughness=0.06,
            ior=1.65,
            coat_weight=0.90,
            coat_roughness=0.03,
            transmission_weight=0.35,
            specular_ior_level=0.92,
        ),
        "gem_citrine": make_pbr_material(
            "Mat_Gem_Citrine",
            base_color=(0.86, 0.56, 0.14, 1.0),
            metallic=0.14,
            roughness=0.05,
            ior=1.65,
            coat_weight=0.92,
            coat_roughness=0.02,
            transmission_weight=0.45,
            specular_ior_level=0.95,
        ),
        "brushed_gunmetal": make_pbr_material(
            "Mat_Brushed_Gunmetal",
            base_color=(0.20, 0.22, 0.25, 1.0),
            metallic=0.92,
            roughness=0.24,
            coat_weight=0.20,
            coat_roughness=0.10,
            anisotropic=0.45,
        ),
        "brushed_champagne_gold": make_pbr_material(
            "Mat_Brushed_Champagne_Gold",
            base_color=(0.86, 0.71, 0.36, 1.0),
            metallic=0.94,
            roughness=0.22,
            coat_weight=0.20,
            coat_roughness=0.10,
            anisotropic=0.45,
        ),
        "logo_satin_obsidian": make_pbr_material(
            "Mat_Logo_Satin_Obsidian",
            base_color=(0.065, 0.070, 0.085, 1.0),
            metallic=0.38,
            roughness=0.28,
            coat_weight=0.26,
            coat_roughness=0.12,
        ),
    }


# ---------------------------------------------------------------------------
# BMesh Craft Primitives
# ---------------------------------------------------------------------------
def _mark_faces(faces, mat_idx: int, smooth: bool) -> None:
    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth


def add_uv_sphere(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    radius: float,
    u_segments: int = 10,
    v_segments: int = 5,
    scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
    rot_euler: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat_idx: int = 0,
    smooth: bool = True,
) -> None:
    mat = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    )
    ret = bmesh.ops.create_uvsphere(
        bm,
        u_segments=u_segments,
        v_segments=v_segments,
        radius=radius,
        matrix=mat,
    )
    verts = set(ret["verts"])
    faces = [f for f in bm.faces if all(v in verts for v in f.verts)]
    _mark_faces(faces, mat_idx, smooth)


def add_seed_bead(
    bm: bmesh.types.BMesh,
    x: float,
    y: float,
    z_bottom: float = 0.0,
    radius: float = 0.0042,
    mat_idx: int = 0,
    squash_z: float = 0.85,
    u_segments: int = 8,
    v_segments: int = 4,
) -> None:
    """Raised rounded seed-bead (moti) resting on z_bottom."""
    rz = radius * squash_z
    add_uv_sphere(
        bm,
        center=(x, y, z_bottom + rz),
        radius=radius,
        u_segments=u_segments,
        v_segments=v_segments,
        scale=(1.0, 1.0, squash_z),
        mat_idx=mat_idx,
        smooth=True,
    )


def add_pearl(
    bm: bmesh.types.BMesh,
    x: float,
    y: float,
    z_bottom: float = 0.0,
    radius: float = 0.010,
    mat_idx: int = 0,
    squash_z: float = 0.88,
    scale_xy: Tuple[float, float] = (1.0, 1.0),
    rot_z: float = 0.0,
    u_segments: int = 14,
    v_segments: int = 8,
) -> None:
    """Lustrous high-detail 3D pearl resting on z_bottom."""
    rz = radius * squash_z
    add_uv_sphere(
        bm,
        center=(x, y, z_bottom + rz),
        radius=radius,
        u_segments=u_segments,
        v_segments=v_segments,
        scale=(scale_xy[0], scale_xy[1], squash_z),
        rot_euler=(0.0, 0.0, rot_z),
        mat_idx=mat_idx,
        smooth=True,
    )


def add_sequin(
    bm: bmesh.types.BMesh,
    x: float,
    y: float,
    z_base: float = 0.001,
    radius: float = 0.0075,
    tilt_rad: float = 0.24,
    yaw_rad: float = 0.0,
    sides: int = 12,
    sequin_mat_idx: int = 0,
    bead_mat_idx: int = 1,
) -> None:
    """Tilted cupped metallic sequin with tiny holding seed-bead."""
    thickness = 0.0010
    cup_z = 0.0011
    rot_m = Euler((tilt_rad, 0.0, yaw_rad), "XYZ").to_matrix().to_4x4()
    # Keep lowest tilted rim >= z_base
    min_tilt_drop = radius * abs(math.sin(tilt_rad))
    center = Vector((x, y, z_base + min_tilt_drop + thickness * 0.6))
    xform = Matrix.Translation(center) @ rot_m

    ring_outer_top = []
    ring_outer_bot = []
    ring_inner_top = []
    ring_inner_bot = []
    inner_r = radius * 0.28

    for i in range(sides):
        a = 2.0 * math.pi * i / sides
        ca, sa = math.cos(a), math.sin(a)
        p_ot = Vector((radius * ca, radius * sa, thickness * 0.5 + cup_z))
        p_ob = Vector((radius * ca, radius * sa, -thickness * 0.5 + cup_z * 0.3))
        p_it = Vector((inner_r * ca, inner_r * sa, thickness * 0.5))
        p_ib = Vector((inner_r * ca, inner_r * sa, -thickness * 0.5))
        ring_outer_top.append(bm.verts.new(xform @ p_ot))
        ring_outer_bot.append(bm.verts.new(xform @ p_ob))
        ring_inner_top.append(bm.verts.new(xform @ p_it))
        ring_inner_bot.append(bm.verts.new(xform @ p_ib))

    created_faces = []
    for i in range(sides):
        j = (i + 1) % sides
        created_faces.append(bm.faces.new((ring_inner_top[i], ring_outer_top[i], ring_outer_top[j], ring_inner_top[j])))
        created_faces.append(bm.faces.new((ring_outer_top[i], ring_outer_bot[i], ring_outer_bot[j], ring_outer_top[j])))
        created_faces.append(bm.faces.new((ring_outer_bot[i], ring_inner_bot[i], ring_inner_bot[j], ring_outer_bot[j])))
        created_faces.append(bm.faces.new((ring_inner_bot[i], ring_inner_top[i], ring_inner_top[j], ring_inner_bot[j])))

    _mark_faces(created_faces, sequin_mat_idx, smooth=True)

    # Tiny holding bead/knot in the center dimple
    bead_pos = xform @ Vector((0.0, 0.0, thickness * 0.5 + radius * 0.14))
    add_uv_sphere(
        bm,
        center=(bead_pos.x, bead_pos.y, bead_pos.z),
        radius=radius * 0.22,
        u_segments=6,
        v_segments=4,
        scale=(1.0, 1.0, 0.75),
        mat_idx=bead_mat_idx,
        smooth=True,
    )


def add_zari_coil(
    bm: bmesh.types.BMesh,
    points: Sequence[Vector],
    radius: float = 0.0024,
    sides: int = 8,
    twist_turns: float = 14.0,
    twist_amp: float = 0.26,
    closed: bool = False,
    mat_idx: int = 0,
    end_caps: bool = True,
) -> None:
    """Sweep a dual-lobed twisted cross-section along points for 3D bullion/zari coil."""
    n = len(points)
    if n < 2:
        return

    # Cumulative arc-length fraction for uniform helical twist
    lengths = [0.0]
    for i in range(1, n):
        lengths.append(lengths[-1] + (points[i] - points[i - 1]).length)
    total_len = lengths[-1] or 1.0

    rings = []
    for i in range(n):
        p = points[i]
        if closed:
            p_prev = points[(i - 1) % n]
            p_next = points[(i + 1) % n]
            tangent = (p_next - p_prev)
        else:
            if i == 0:
                tangent = points[1] - points[0]
            elif i == n - 1:
                tangent = points[-1] - points[-2]
            else:
                tangent = points[i + 1] - points[i - 1]
        if tangent.length < 1e-7:
            tangent = Vector((1.0, 0.0, 0.0))
        tangent.normalize()

        up = Vector((0.0, 0.0, 1.0))
        if abs(tangent.dot(up)) > 0.96:
            up = Vector((0.0, 1.0, 0.0))
        side_vec = tangent.cross(up).normalized()
        binorm = side_vec.cross(tangent).normalized()

        phase = 2.0 * math.pi * twist_turns * (lengths[i] / total_len)
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            # Dual-strand twisted cord profile + subtle helical bead modulation
            r_mod = 1.0 + twist_amp * math.cos(2.0 * ang + phase)
            r = radius * r_mod
            offset = side_vec * (r * math.cos(ang)) + binorm * (r * math.sin(ang))
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    faces = []
    ring_count = len(rings)
    limit = ring_count if closed else ring_count - 1
    for i in range(limit):
        r0 = rings[i]
        r1 = rings[(i + 1) % ring_count]
        for s in range(sides):
            s2 = (s + 1) % sides
            faces.append(bm.faces.new((r0[s], r0[s2], r1[s2], r1[s])))

    if not closed and end_caps:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
        faces.append(bm.faces.new(rings[-1]))

    _mark_faces(faces, mat_idx, smooth=True)


def add_smooth_tube(
    bm: bmesh.types.BMesh,
    points: Sequence[Vector],
    radii: Sequence[float] | float = 0.0018,
    sides: int = 6,
    closed: bool = False,
    mat_idx: int = 0,
) -> None:
    """Sweep a circular/tapered tube along 3D points."""
    n = len(points)
    if n < 2:
        return
    if isinstance(radii, (int, float)):
        rad_list = [float(radii)] * n
    else:
        rad_list = list(radii)

    rings = []
    for i in range(n):
        p = points[i]
        if closed:
            tangent = points[(i + 1) % n] - points[(i - 1) % n]
        elif i == 0:
            tangent = points[1] - points[0]
        elif i == n - 1:
            tangent = points[-1] - points[-2]
        else:
            tangent = points[i + 1] - points[i - 1]
        if tangent.length < 1e-7:
            tangent = Vector((1.0, 0.0, 0.0))
        tangent.normalize()
        up = Vector((0.0, 0.0, 1.0))
        if abs(tangent.dot(up)) > 0.96:
            up = Vector((0.0, 1.0, 0.0))
        side_vec = tangent.cross(up).normalized()
        binorm = side_vec.cross(tangent).normalized()

        r = rad_list[i]
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            offset = side_vec * (r * math.cos(ang)) + binorm * (r * math.sin(ang))
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    faces = []
    limit = n if closed else n - 1
    for i in range(limit):
        r0 = rings[i]
        r1 = rings[(i + 1) % n]
        for s in range(sides):
            s2 = (s + 1) % sides
            faces.append(bm.faces.new((r0[s], r0[s2], r1[s2], r1[s])))
    if not closed:
        faces.append(bm.faces.new(list(reversed(rings[0]))))
        faces.append(bm.faces.new(rings[-1]))
    _mark_faces(faces, mat_idx, smooth=True)


def add_french_knot(
    bm: bmesh.types.BMesh,
    x: float,
    y: float,
    z_bottom: float = 0.0,
    radius: float = 0.0046,
    mat_idx: int = 0,
) -> None:
    """Coiled bullion French-knot cluster."""
    pts = []
    steps = 9
    tube_r = radius * 0.34
    loop_r = radius * 0.65
    z_mid = z_bottom + tube_r * 1.15
    for i in range(steps):
        a = 2.0 * math.pi * i / steps
        pts.append(Vector((
            x + loop_r * math.cos(a),
            y + loop_r * math.sin(a),
            z_mid + tube_r * 0.35 * math.sin(2.0 * a),
        )))
    add_zari_coil(bm, pts, radius=tube_r, sides=5, twist_turns=5.0, twist_amp=0.18, closed=True, mat_idx=mat_idx)
    add_uv_sphere(
        bm,
        center=(x, y, z_bottom + radius * 0.55),
        radius=radius * 0.45,
        u_segments=6,
        v_segments=3,
        scale=(1.0, 1.0, 0.85),
        mat_idx=mat_idx,
        smooth=True,
    )


def add_stitch_dash(
    bm: bmesh.types.BMesh,
    p0: Tuple[float, float, float],
    p1: Tuple[float, float, float],
    radius: float = 0.0010,
    arch_z: float = 0.0018,
    segs: int = 4,
    sides: int = 5,
    mat_idx: int = 0,
) -> None:
    """Arched 3D thread stitch dash dipping cleanly at both ends."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    pts = []
    rads = []
    for i in range(segs + 1):
        t = i / segs
        p = v0.lerp(v1, t)
        p.z += arch_z * math.sin(math.pi * t)
        pts.append(p)
        rads.append(radius * (0.55 + 0.45 * math.sin(math.pi * t)))
    add_smooth_tube(bm, pts, radii=rads, sides=sides, closed=False, mat_idx=mat_idx)


def add_brilliant_gem_in_bezel(
    bm: bmesh.types.BMesh,
    x: float,
    y: float,
    radius: float = 0.015,
    height: float = 0.014,
    sides: int = 10,
    gem_mat_idx: int = 0,
    metal_mat_idx: int = 1,
    aspect_xy: Tuple[float, float] = (1.0, 1.0),
    yaw_rad: float = 0.0,
) -> None:
    """Faceted brilliant-cut crystal gem seated inside a raised 4-prong metallic bezel."""
    rot_m = Matrix.Translation((x, y, 0.0)) @ Euler((0.0, 0.0, yaw_rad), "XYZ").to_matrix().to_4x4()
    sx, sy = aspect_xy

    def pt(px: float, py: float, pz: float) -> Vector:
        return rot_m @ Vector((px * sx, py * sy, pz))

    # Raised metallic bezel seat resting on Z=0
    seat_z0 = 0.0
    seat_z1 = height * 0.48
    girdle_z = height * 0.56
    crown_z = height * 0.94
    culet_z = height * 0.14

    ring_outer_bot = []
    ring_outer_top = []
    ring_inner_top = []
    for i in range(sides):
        a = 2.0 * math.pi * i / sides
        ca, sa = math.cos(a), math.sin(a)
        r_out = radius * 1.06
        r_in = radius * 0.84
        ring_outer_bot.append(bm.verts.new(pt(r_out * 0.88 * ca, r_out * 0.88 * sa, seat_z0)))
        ring_outer_top.append(bm.verts.new(pt(r_out * ca, r_out * sa, seat_z1)))
        ring_inner_top.append(bm.verts.new(pt(r_in * ca, r_in * sa, seat_z1)))

    bezel_faces = []
    for i in range(sides):
        j = (i + 1) % sides
        bezel_faces.append(bm.faces.new((ring_outer_bot[i], ring_outer_bot[j], ring_outer_top[j], ring_outer_top[i])))
        bezel_faces.append(bm.faces.new((ring_outer_top[i], ring_outer_top[j], ring_inner_top[j], ring_inner_top[i])))
    bezel_faces.append(bm.faces.new(list(reversed(ring_outer_bot))))
    _mark_faces(bezel_faces, metal_mat_idx, smooth=True)

    # 4 sculpted metallic prongs arching smoothly over the girdle
    prong_r = radius * 0.135
    for k in range(4):
        pa = yaw_rad + math.pi * 0.25 + k * (math.pi * 0.5)
        ca, sa = math.cos(pa), math.sin(pa)
        p_pts = [
            Vector((x + sx * radius * 0.94 * ca, y + sy * radius * 0.94 * sa, seat_z0 + prong_r * 0.8)),
            Vector((x + sx * radius * 1.04 * ca, y + sy * radius * 1.04 * sa, girdle_z * 0.9)),
            Vector((x + sx * radius * 1.02 * ca, y + sy * radius * 1.02 * sa, height * 0.76)),
            Vector((x + sx * radius * 0.90 * ca, y + sy * radius * 0.90 * sa, height * 0.92)),
            Vector((x + sx * radius * 0.74 * ca, y + sy * radius * 0.74 * sa, crown_z * 1.01)),
        ]
        add_smooth_tube(
            bm,
            p_pts,
            radii=[prong_r * 0.85, prong_r, prong_r * 0.95, prong_r * 0.78, prong_r * 0.52],
            sides=6,
            closed=False,
            mat_idx=metal_mat_idx,
        )

    # Faceted brilliant-cut crystal gem (FLAT shaded!)
    table_r = radius * 0.56
    girdle_r = radius * 0.96
    girdle_bot_z = height * 0.48
    girdle_top_z = height * 0.58

    v_culet = bm.verts.new(pt(0.0, 0.0, culet_z))
    girdle_bot = []
    girdle_top = []
    table_ring = []
    for i in range(sides):
        a = 2.0 * math.pi * i / sides
        a_mid = 2.0 * math.pi * (i + 0.5) / sides
        girdle_bot.append(bm.verts.new(pt(girdle_r * math.cos(a), girdle_r * math.sin(a), girdle_bot_z)))
        girdle_top.append(bm.verts.new(pt(girdle_r * math.cos(a), girdle_r * math.sin(a), girdle_top_z)))
        table_ring.append(bm.verts.new(pt(table_r * math.cos(a_mid), table_r * math.sin(a_mid), crown_z)))

    gem_faces = []
    for i in range(sides):
        j = (i + 1) % sides
        # Pavilion facet
        gem_faces.append(bm.faces.new((v_culet, girdle_bot[j], girdle_bot[i])))
        # Girdle band
        gem_faces.append(bm.faces.new((girdle_bot[i], girdle_bot[j], girdle_top[j], girdle_top[i])))
        # Star/bezel crown facets (triangulated for crisp diamond sparkle)
        gem_faces.append(bm.faces.new((girdle_top[i], girdle_top[j], table_ring[i])))
        gem_faces.append(bm.faces.new((girdle_top[j], table_ring[j], table_ring[i])))
    # Flat octagonal/decagonal table
    gem_faces.append(bm.faces.new(table_ring))
    _mark_faces(gem_faces, gem_mat_idx, smooth=False)


def add_beveled_prism(
    bm: bmesh.types.BMesh,
    poly_xy: Sequence[Tuple[float, float]],
    z_bot: float,
    z_top: float,
    bevel_inset: float = 0.002,
    bevel_drop: float = 0.002,
    mat_idx: int = 0,
    smooth: bool = False,
) -> None:
    """Extrude a 2D convex/star-like polygon with a crisp chamfered top edge."""
    n = len(poly_xy)
    if n < 3:
        return
    cx = sum(p[0] for p in poly_xy) / n
    cy = sum(p[1] for p in poly_xy) / n

    v_bot = []
    v_mid = []
    v_top = []
    for x, y in poly_xy:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        scale = max(0.25, (d - bevel_inset) / d)
        ix, iy = cx + dx * scale, cy + dy * scale
        v_bot.append(bm.verts.new((x, y, z_bot)))
        v_mid.append(bm.verts.new((x, y, max(z_bot + 0.0005, z_top - bevel_drop))))
        v_top.append(bm.verts.new((ix, iy, z_top)))

    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((v_bot[i], v_bot[j], v_mid[j], v_mid[i])))
        faces.append(bm.faces.new((v_mid[i], v_mid[j], v_top[j], v_top[i])))
    faces.append(bm.faces.new(list(reversed(v_bot))))
    faces.append(bm.faces.new(v_top))
    _mark_faces(faces, mat_idx, smooth=smooth)


# ---------------------------------------------------------------------------
# Finalize, Ground, Center, & Export Helper
# ---------------------------------------------------------------------------
def finalize_and_save(
    deco_id: str,
    bm: bmesh.types.BMesh,
    materials: Sequence[bpy.types.Material],
) -> Dict[str, object]:
    """Convert bmesh to a single clean Object, center on XY=(0,0), rest on Z=0, save .blend and .glb."""
    mesh = bpy.data.meshes.new(f"{deco_id}_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    obj = bpy.data.objects.new(deco_id, mesh)
    bpy.context.scene.collection.objects.link(obj)

    # Center XY at (0, 0) and ground min_z exactly to 0.0
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    min_z = min(zs)

    for v in mesh.vertices:
        v.co.x -= cx
        v.co.y -= cy
        v.co.z -= min_z
        if v.co.z < 1e-6:
            v.co.z = 0.0
    mesh.update()

    # Recompute exact stats
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    mesh.calc_loop_triangles()
    tri_count = len(mesh.loop_triangles)

    # Save source .blend
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    blend_path = SOURCES_DIR / f"{deco_id}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    # Select only this object and export GLB with export_yup=False
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    glb_path = OUT_DIR / f"{deco_id}.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        use_selection=True,
        export_yup=False,
        export_apply=True,
        export_materials="EXPORT",
        export_normals=True,
        export_texcoords=True,
        export_draco_mesh_compression_enable=False,
    )

    size_bytes = glb_path.stat().st_size
    return {
        "id": deco_id,
        "glb_path": str(glb_path),
        "blend_path": str(blend_path),
        "triangles": tri_count,
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024.0, 1),
        "bounds": {
            "x": [round(min(xs), 5), round(max(xs), 5)],
            "y": [round(min(ys), 5), round(max(ys), 5)],
            "z": [round(min(zs), 5), round(max(zs), 5)],
        },
        "obj": obj,
    }


# ---------------------------------------------------------------------------
# 10 Physical 3D Decoration Builders
# ---------------------------------------------------------------------------
def build_zardozi_medallion(mats: Dict[str, bpy.types.Material]):
    """1. Luxury Zardozi medallion: bullion coils, double-row seed beads, tilted sequins, French-knot core."""
    bm = bmesh.new()
    used_mats = [
        mats["gold_bullion"],
        mats["ivory_seed_bead"],
        mats["champagne_sequin"],
        mats["gold_bright"],
        mats["lustrous_pearl"],
    ]

    # Outer twisted gold zari frame wire resting at Z=0
    base_ring_pts = [
        Vector((0.072 * math.cos(2 * math.pi * i / 26), 0.072 * math.sin(2 * math.pi * i / 26), 0.0024))
        for i in range(26)
    ]
    add_zari_coil(bm, base_ring_pts, radius=0.0025, sides=5, twist_turns=22.0, twist_amp=0.26, closed=True, mat_idx=0)

    # Central gold French-knot cluster (1 center + 6 surrounding knots)
    add_french_knot(bm, 0.0, 0.0, z_bottom=0.0, radius=0.0066, mat_idx=3)
    for k in range(6):
        a = 2.0 * math.pi * k / 6
        add_french_knot(bm, 0.0102 * math.cos(a), 0.0102 * math.sin(a), z_bottom=0.0, radius=0.0044, mat_idx=0)

    # Inner ring of 14 ivory seed beads
    for k in range(14):
        a = 2.0 * math.pi * k / 14
        add_seed_bead(bm, 0.0190 * math.cos(a), 0.0190 * math.sin(a), z_bottom=0.0, radius=0.0035, mat_idx=1, u_segments=6, v_segments=3)

    # 8 intertwined 3D metallic gold bullion petal loops (dabka coils)
    num_petals = 8
    for p in range(num_petals):
        base_a = 2.0 * math.pi * p / num_petals
        ca, sa = math.cos(base_a), math.sin(base_a)
        pts = []
        steps = 11
        for s in range(steps):
            t = math.pi * s / (steps - 1)
            u = 0.022 + 0.025 * math.sin(t)
            v = 0.0105 * math.sin(2.0 * t) * 0.72
            z = 0.0028 + 0.0082 * math.sin(t)
            pts.append(Vector((u * ca - v * sa, u * sa + v * ca, z)))
        add_zari_coil(bm, pts, radius=0.0026, sides=5, twist_turns=12.0, twist_amp=0.28, closed=False, mat_idx=0)

        # Tilted champagne sequin nestled inside each bullion loop
        add_sequin(
            bm,
            0.036 * ca,
            0.036 * sa,
            z_base=0.001,
            radius=0.0068,
            tilt_rad=0.25,
            yaw_rad=base_a + 0.4,
            sides=8,
            sequin_mat_idx=2,
            bead_mat_idx=3,
        )

    # Shimmering ring of 14 overlapping tilted champagne sequins
    for k in range(14):
        a = 2.0 * math.pi * (k + 0.5) / 14
        add_sequin(
            bm,
            0.0525 * math.cos(a),
            0.0525 * math.sin(a),
            z_base=0.0015,
            radius=0.0074,
            tilt_rad=0.28,
            yaw_rad=a + math.pi * 0.5,
            sides=8,
            sequin_mat_idx=2,
            bead_mat_idx=1,
        )

    # Double-row raised ivory seed-beads (inner & outer concentric border rows)
    for k in range(24):
        a = 2.0 * math.pi * k / 24
        add_seed_bead(bm, 0.0628 * math.cos(a), 0.0628 * math.sin(a), z_bottom=0.0, radius=0.0036, mat_idx=1, u_segments=6, v_segments=3)
    for k in range(28):
        a = 2.0 * math.pi * (k + 0.5) / 28
        add_seed_bead(bm, 0.0708 * math.cos(a), 0.0708 * math.sin(a), z_bottom=0.0, radius=0.0036, mat_idx=1, u_segments=6, v_segments=3)

    # 8 outer accent pearl studs around the rim
    for k in range(8):
        a = 2.0 * math.pi * k / 8
        add_seed_bead(bm, 0.0775 * math.cos(a), 0.0775 * math.sin(a), z_bottom=0.0, radius=0.0044, mat_idx=4, u_segments=6, v_segments=4)

    return finalize_and_save("zardozi_medallion", bm, used_mats)


def build_zardozi_paisley(mats: Dict[str, bpy.types.Material]):
    """2. Sculpted 3D paisley in twisted gold zari wire, inner bead lattice, sequins, teardrop pearl."""
    bm = bmesh.new()
    used_mats = [
        mats["gold_bullion"],
        mats["ivory_seed_bead"],
        mats["champagne_sequin"],
        mats["lustrous_pearl"],
        mats["gold_bright"],
    ]

    def paisley_pt(t: float, scale: float = 1.0) -> Tuple[float, float]:
        # Classic pinched Mughal paisley silhouette (t in [0, 2*pi])
        # Belly at bottom (-Y), tapered curved hook curling right (+X) at top (+Y)
        s = math.sin(t)
        c = math.cos(t)
        belly = 0.55 + 0.45 * (-c)  # wider at bottom (c=-1 -> 1.0), pinched at top (c=+1 -> 0.10)
        rx = 0.056 * scale * belly
        ry = 0.076 * scale
        x = rx * s
        y = -ry * c
        # Graceful S-curve hook at upper half
        hook = max(0.0, (y / ry + 0.25))
        x += 0.042 * scale * (hook ** 1.8)
        return x, y

    # Outer twisted gold zari outline
    outline_pts = []
    steps = 48
    for i in range(steps):
        t = 2.0 * math.pi * i / steps
        px, py = paisley_pt(t, 1.0)
        outline_pts.append(Vector((px, py, 0.0032 + 0.0014 * math.sin(4 * t))))
    add_zari_coil(bm, outline_pts, radius=0.0028, sides=6, twist_turns=28.0, twist_amp=0.28, closed=True, mat_idx=0)

    # Secondary inner gold zari wire framing the inner cavity
    inner_pts = []
    for i in range(36):
        t = 2.0 * math.pi * i / 36
        px, py = paisley_pt(t, 0.74)
        inner_pts.append(Vector((px * 0.96, py * 0.92 - 0.004, 0.0026)))
    add_zari_coil(bm, inner_pts, radius=0.0020, sides=6, twist_turns=22.0, twist_amp=0.25, closed=True, mat_idx=4)

    # Outer contour raised ivory seed-beads following the paisley contour
    for i in range(28):
        t = 2.0 * math.pi * i / 28
        px, py = paisley_pt(t, 1.12)
        add_seed_bead(bm, px, py, z_bottom=0.0, radius=0.0035, mat_idx=1, u_segments=6, v_segments=4)

    # Raised teardrop pearl centerpiece seated in the belly + gold bullion collar
    pearl_cx, pearl_cy = -0.003, -0.024
    add_pearl(
        bm,
        pearl_cx,
        pearl_cy,
        z_bottom=0.0012,
        radius=0.0155,
        mat_idx=3,
        squash_z=0.72,
        scale_xy=(0.86, 1.24),
        rot_z=-0.18,
    )
    collar_pts = []
    for i in range(22):
        a = 2.0 * math.pi * i / 22
        lx = 0.0155 * math.cos(a)
        ly = 0.0215 * math.sin(a)
        ca, sa = math.cos(-0.18), math.sin(-0.18)
        collar_pts.append(Vector((pearl_cx + lx * ca - ly * sa, pearl_cy + lx * sa + ly * ca, 0.0034)))
    add_zari_coil(bm, collar_pts, radius=0.0021, sides=6, twist_turns=14.0, twist_amp=0.25, closed=True, mat_idx=0)

    # Curved gold zari filigree scroll & bead lattice tucked inside upper paisley cavity
    scroll_pts = [
        Vector((-0.010, 0.006, 0.0024)),
        Vector((-0.006, 0.024, 0.0042)),
        Vector((0.008, 0.042, 0.0044)),
        Vector((0.022, 0.052, 0.0028)),
    ]
    add_zari_coil(bm, scroll_pts, radius=0.0018, sides=5, twist_turns=9.0, twist_amp=0.24, closed=False, mat_idx=0)
    arch_pts = [
        Vector((-0.018, 0.014, 0.0024)),
        Vector((0.002, 0.026, 0.0044)),
        Vector((0.016, 0.016, 0.0024)),
    ]
    add_zari_coil(bm, arch_pts, radius=0.0015, sides=5, twist_turns=6.0, twist_amp=0.22, closed=False, mat_idx=0)

    for lx, ly in [
        (-0.024, -0.014), (-0.020, 0.008), (-0.014, 0.026),
        (0.018, -0.014), (0.016, 0.010), (0.018, 0.032),
        (0.002, 0.020), (0.006, 0.040), (0.026, 0.052),
        (0.000, -0.052), (-0.020, -0.038), (0.020, -0.038),
    ]:
        add_seed_bead(bm, lx, ly, z_bottom=0.0, radius=0.0033, mat_idx=1, u_segments=6, v_segments=4)

    for sx, sy, tilt, yaw in [
        (-0.024, -0.026, 0.25, 0.3),
        (0.020, -0.026, 0.26, -0.4),
        (-0.016, 0.016, 0.24, 0.6),
        (0.018, 0.018, 0.26, -0.6),
        (0.014, 0.044, 0.26, -0.5),
        (0.000, -0.048, 0.22, 0.0),
    ]:
        add_sequin(bm, sx, sy, z_base=0.0012, radius=0.0062, tilt_rad=tilt, yaw_rad=yaw, sides=8, sequin_mat_idx=2, bead_mat_idx=4)

    return finalize_and_save("zardozi_paisley", bm, used_mats)


def build_zardozi_border(mats: Dict[str, bpy.types.Material]):
    """3. Curved scalloped trim strip of metallic gold thread loops, alternating pearls, and overlapping sequins."""
    bm = bmesh.new()
    used_mats = [
        mats["gold_bullion"],
        mats["lustrous_pearl"],
        mats["champagne_sequin"],
        mats["ivory_seed_bead"],
        mats["gold_bright"],
    ]

    # Top curved spine rail in twisted gold zari
    top_pts = []
    for i in range(37):
        t = i / 36.0
        x = -0.098 + 0.196 * t
        y = 0.024 + 0.008 * math.cos(math.pi * (t - 0.5))
        top_pts.append(Vector((x, y, 0.0028)))
    add_zari_coil(bm, top_pts, radius=0.0024, sides=6, twist_turns=24.0, twist_amp=0.25, closed=False, mat_idx=0)

    # Row of ivory seed-beads tucked just below top rail
    for i in range(21):
        t = i / 20.0
        x = -0.094 + 0.188 * t
        y = 0.018 + 0.008 * math.cos(math.pi * (t - 0.5))
        add_seed_bead(bm, x, y, z_bottom=0.0, radius=0.0031, mat_idx=3, u_segments=6, v_segments=4)

    # Continuous 4-scallop gold bullion border along bottom edge (silky smooth curves)
    num_scallops = 4
    scallop_w = 0.196 / num_scallops
    all_scallop_pts = []
    for s in range(num_scallops):
        x0 = -0.098 + s * scallop_w
        cx = x0 + scallop_w * 0.5
        steps = 16
        for k in range(steps if s < num_scallops - 1 else steps + 1):
            u = k / float(steps)
            px = x0 + scallop_w * u
            curve_y = 0.008 * math.cos(math.pi * (px / 0.196))
            py = -0.001 - 0.025 * math.sin(math.pi * u) + curve_y
            pz = 0.0026 + 0.0018 * math.sin(math.pi * u)
            all_scallop_pts.append(Vector((px, py, pz)))

        base_curve_y = 0.008 * math.cos(math.pi * (cx / 0.196))
        add_pearl(bm, cx, -0.010 + base_curve_y, z_bottom=0.0, radius=0.0088, mat_idx=1, squash_z=0.84)
        if s > 0:
            add_seed_bead(bm, x0, -0.001 + 0.008 * math.cos(math.pi * (x0 / 0.196)), z_bottom=0.0, radius=0.0038, mat_idx=4)

    add_zari_coil(bm, all_scallop_pts, radius=0.0023, sides=6, twist_turns=32.0, twist_amp=0.25, closed=False, mat_idx=0)

    # Overlapping shimmering row of 13 tilted champagne sequins along middle band
    for i in range(13):
        t = i / 12.0
        x = -0.088 + 0.176 * t
        y = 0.006 + 0.008 * math.cos(math.pi * (t - 0.5))
        add_sequin(
            bm,
            x,
            y,
            z_base=0.0012,
            radius=0.0072,
            tilt_rad=0.26,
            yaw_rad=-0.35 + 0.08 * math.sin(i * 1.1),
            sides=8,
            sequin_mat_idx=2,
            bead_mat_idx=4,
        )

    return finalize_and_save("zardozi_border", bm, used_mats)


def build_floral_embroidery(mats: Dict[str, bpy.types.Material]):
    """4. Multi-layered physical 3D satin-stitch bundled thread petals, gold French-knot center, stitched leaves."""
    bm = bmesh.new()
    used_mats = [
        mats["silk_rose"],
        mats["silk_blush"],
        mats["silk_ivory"],
        mats["silk_sage"],
        mats["gold_bright"],
    ]

    # 5 layered satin-stitch petals (each made of 7 packed curved silk threads)
    for p in range(5):
        ang = 2.0 * math.pi * p / 5.0 + 0.18
        ca, sa = math.cos(ang), math.sin(ang)

        for strand_idx in range(-3, 4):
            frac = strand_idx / 3.0  # -1 .. +1
            len_petal = 0.068 * (1.0 - 0.20 * (frac ** 2))
            lat_mid = frac * 0.022
            pts = []
            rads = []
            steps = 7
            for s in range(steps + 1):
                u = s / float(steps)
                rad_d = 0.011 + u * (len_petal - 0.011)
                lat_d = lat_mid * math.sin(math.pi * (0.14 + 0.74 * u))
                pz = 0.0015 + 0.0095 * math.sin(math.pi * u) + 0.0020 * (1.0 - abs(frac))
                if s in (0, steps):
                    pz = 0.0012
                pts.append(Vector((rad_d * ca - lat_d * sa, rad_d * sa + lat_d * ca, pz)))
                rads.append(0.0021 * (0.62 + 0.48 * math.sin(math.pi * u)))
            m_idx = 0 if abs(strand_idx) >= 2 else 1
            add_smooth_tube(bm, pts, radii=rads, sides=5, closed=False, mat_idx=m_idx)

        # Inner highlight satin threads near petal throat
        for h_idx in (-1, 1):
            frac = h_idx * 0.45
            pts = []
            rads = []
            for s in range(6):
                u = s / 5.0
                rad_d = 0.012 + u * 0.032
                lat_d = frac * 0.010 * math.sin(math.pi * (0.2 + 0.7 * u))
                pz = 0.0038 + 0.0090 * math.sin(math.pi * u)
                if s in (0, 5):
                    pz = 0.0020
                pts.append(Vector((rad_d * ca - lat_d * sa, rad_d * sa + lat_d * ca, pz)))
                rads.append(0.0016 * (0.6 + 0.4 * math.sin(math.pi * u)))
            add_smooth_tube(bm, pts, radii=rads, sides=5, closed=False, mat_idx=2)

    # Two stitched botanical leaves tucked between petals
    for leaf_ang in (-2.35, 0.80):
        ca, sa = math.cos(leaf_ang), math.sin(leaf_ang)
        stem_pts = [
            Vector((0.030 * ca, 0.030 * sa, 0.0015)),
            Vector((0.054 * ca, 0.054 * sa, 0.0052)),
            Vector((0.078 * ca, 0.078 * sa, 0.0012)),
        ]
        add_smooth_tube(bm, stem_pts, radii=[0.0014, 0.0018, 0.0010], sides=5, closed=False, mat_idx=3)
        for side in (-1.0, 1.0):
            for k in range(5):
                u = 0.14 + 0.17 * k
                base_r = 0.034 + u * 0.034
                tip_r = base_r + 0.010
                lat = side * (0.015 * math.sin(math.pi * u) + 0.003)
                p0 = Vector((base_r * ca, base_r * sa, 0.0020))
                pm = Vector((((base_r + tip_r) * 0.5) * ca - lat * 0.55 * sa, ((base_r + tip_r) * 0.5) * sa + lat * 0.55 * ca, 0.0060))
                p1 = Vector((tip_r * ca - lat * sa, tip_r * sa + lat * ca, 0.0012))
                add_smooth_tube(bm, [p0, pm, p1], radii=[0.0012, 0.0018, 0.0010], sides=5, closed=False, mat_idx=3)

    # Gold French-knot stamen center (1 center + 7 ring)
    add_french_knot(bm, 0.0, 0.0, z_bottom=0.002, radius=0.0062, mat_idx=4)
    for k in range(7):
        a = 2.0 * math.pi * k / 7.0
        add_french_knot(bm, 0.0115 * math.cos(a), 0.0115 * math.sin(a), z_bottom=0.001, radius=0.0044, mat_idx=4)

    return finalize_and_save("floral_embroidery", bm, used_mats)


def build_rhinestone_cluster(mats: Dict[str, bpy.types.Material]):
    """5. Brilliant-cut faceted 3D crystal gems seated inside raised metallic 4-prong bezels."""
    bm = bmesh.new()
    used_mats = [mats["crystal_gem"], mats["platinum_prong"], mats["gold_bright"]]

    # Structural metallic gallery ring underneath resting on Z=0
    gallery_pts = [
        Vector((0.038 * math.cos(2 * math.pi * i / 24), 0.034 * math.sin(2 * math.pi * i / 24), 0.0020))
        for i in range(24)
    ]
    add_smooth_tube(bm, gallery_pts, radii=0.0022, sides=6, closed=True, mat_idx=1)

    # Central hero brilliant-cut crystal gem
    add_brilliant_gem_in_bezel(bm, 0.0, 0.0, radius=0.025, height=0.023, sides=10, gem_mat_idx=0, metal_mat_idx=1)

    # 4 medium halo brilliant gems + 2 elongated marquise-style spray gems
    gems_spec = [
        (-0.036,  0.016, 0.0155, 0.016, (1.0, 1.0), 0.2),
        ( 0.036,  0.016, 0.0155, 0.016, (1.0, 1.0), -0.2),
        (-0.026, -0.028, 0.0145, 0.015, (1.0, 1.0), 0.5),
        ( 0.026, -0.028, 0.0145, 0.015, (1.0, 1.0), -0.5),
        ( 0.000,  0.042, 0.0135, 0.015, (0.85, 1.25), 0.0),
        ( 0.000, -0.042, 0.0125, 0.014, (0.85, 1.22), 0.0),
        (-0.056, -0.006, 0.0105, 0.012, (0.85, 1.20), 1.35),
        ( 0.056, -0.006, 0.0105, 0.012, (0.85, 1.20), -1.35),
    ]
    for gx, gy, gr, gh, asp, yaw in gems_spec:
        # Radial connector bridge from center
        add_smooth_tube(
            bm,
            [Vector((0.0, 0.0, 0.0022)), Vector((gx, gy, 0.0022))],
            radii=0.0022,
            sides=6,
            closed=False,
            mat_idx=1,
        )
        add_brilliant_gem_in_bezel(
            bm,
            gx,
            gy,
            radius=gr,
            height=gh,
            sides=8,
            gem_mat_idx=0,
            metal_mat_idx=1,
            aspect_xy=asp,
            yaw_rad=yaw,
        )

    # Tiny gold accent bead joints between outer gems
    for bx, by in [(-0.022, 0.034), (0.022, 0.034), (-0.042, -0.020), (0.042, -0.020)]:
        add_seed_bead(bm, bx, by, z_bottom=0.0, radius=0.0038, mat_idx=2)

    return finalize_and_save("rhinestone_cluster", bm, used_mats)


def build_pearl_rosette(mats: Dict[str, bpy.types.Material]):
    """6. Central domed lustrous pearl surrounded by graduated 3D pearls and gold spacer seed-beads."""
    bm = bmesh.new()
    used_mats = [mats["lustrous_pearl"], mats["gold_bright"], mats["gold_bullion"]]

    # Delicate gold wire bezel base under center pearl
    ring_pts = [
        Vector((0.022 * math.cos(2 * math.pi * i / 20), 0.022 * math.sin(2 * math.pi * i / 20), 0.0026))
        for i in range(20)
    ]
    add_zari_coil(bm, ring_pts, radius=0.0022, sides=6, twist_turns=12.0, twist_amp=0.22, closed=True, mat_idx=2)

    # Central domed lustrous pearl (capped cleanly under 0.030 relief height)
    add_pearl(bm, 0.0, 0.0, z_bottom=0.001, radius=0.0195, mat_idx=0, squash_z=0.72, u_segments=18, v_segments=10)

    # Inner ring: 8 graduated medium pearls + 8 gold spacer seed-beads
    for k in range(8):
        a = 2.0 * math.pi * k / 8.0
        add_pearl(bm, 0.0355 * math.cos(a), 0.0355 * math.sin(a), z_bottom=0.0, radius=0.0110, mat_idx=0, squash_z=0.84)
        a_sp = a + math.pi / 8.0
        add_seed_bead(bm, 0.0335 * math.cos(a_sp), 0.0335 * math.sin(a_sp), z_bottom=0.0, radius=0.0044, mat_idx=1)

    # Outer ring: 12 smaller pearls + 12 gold spacer beads + subtle gold wire halo
    halo_pts = [
        Vector((0.056 * math.cos(2 * math.pi * i / 30), 0.056 * math.sin(2 * math.pi * i / 30), 0.0020))
        for i in range(30)
    ]
    add_zari_coil(bm, halo_pts, radius=0.0018, sides=5, twist_turns=18.0, twist_amp=0.22, closed=True, mat_idx=2)

    for k in range(12):
        a = 2.0 * math.pi * k / 12.0
        add_pearl(bm, 0.059 * math.cos(a), 0.059 * math.sin(a), z_bottom=0.0, radius=0.0085, mat_idx=0, squash_z=0.84, u_segments=10, v_segments=6)
        a_sp = a + math.pi / 12.0
        add_seed_bead(bm, 0.058 * math.cos(a_sp), 0.058 * math.sin(a_sp), z_bottom=0.0, radius=0.0038, mat_idx=1, u_segments=6, v_segments=4)

    return finalize_and_save("pearl_rosette", bm, used_mats)


def build_pearl_band(mats: Dict[str, bpy.types.Material]):
    """7. Double-row bridal pearl trim with tiny gold spacer beads."""
    bm = bmesh.new()
    used_mats = [mats["lustrous_pearl"], mats["gold_bright"], mats["gold_bullion"]]

    # Twin fine twisted gold zari rails along edges
    for ry in (-0.023, 0.0, 0.023):
        rail_pts = [Vector((-0.098 + 0.196 * (i / 24.0), ry, 0.0020)) for i in range(25)]
        add_zari_coil(bm, rail_pts, radius=0.0018, sides=5, twist_turns=18.0, twist_amp=0.22, closed=False, mat_idx=2)

    # Two parallel rows of 10 pearls each + gold spacer beads between pearls & along centerline
    num_pearls = 10
    span = 0.178
    x_start = -span * 0.5
    step = span / (num_pearls - 1)

    for row_y in (-0.0125, 0.0125):
        for i in range(num_pearls):
            px = x_start + i * step
            add_pearl(bm, px, row_y, z_bottom=0.0, radius=0.0088, mat_idx=0, squash_z=0.88)
            if i < num_pearls - 1:
                add_seed_bead(bm, px + step * 0.5, row_y, z_bottom=0.001, radius=0.0036, mat_idx=1)

    # Centerline alternating tiny gold spacer beads
    for i in range(num_pearls - 1):
        px = x_start + (i + 0.5) * step
        add_seed_bead(bm, px, 0.0, z_bottom=0.0015, radius=0.0040, mat_idx=1)

    return finalize_and_save("pearl_band", bm, used_mats)


def build_vayelle_crest_3d(mats: Dict[str, bpy.types.Material]):
    """8. Embossed metallic/leather shield emblem with beveled V monogram and 3D perimeter topstitch dashes."""
    bm = bmesh.new()
    used_mats = [mats["leather_espresso"], mats["gold_bright"], mats["gold_bullion"], mats["silk_ivory"]]

    # Refined smooth-shouldered shield polygon outline
    shield_outer = [
        ( 0.000, -0.078),
        ( 0.026, -0.064),
        ( 0.046, -0.038),
        ( 0.056, -0.006),
        ( 0.058,  0.038),
        ( 0.052,  0.060),
        ( 0.028,  0.068),
        ( 0.000,  0.072),
        (-0.028,  0.068),
        (-0.052,  0.060),
        (-0.058,  0.038),
        (-0.056, -0.006),
        (-0.046, -0.038),
        (-0.026, -0.064),
    ]
    add_beveled_prism(bm, shield_outer, z_bot=0.0, z_top=0.0085, bevel_inset=0.003, bevel_drop=0.0022, mat_idx=0, smooth=False)

    # Raised metallic gold rim frame around shield perimeter
    rim_pts = [Vector((x * 0.96, y * 0.96, 0.0094)) for x, y in shield_outer]
    add_zari_coil(bm, rim_pts, radius=0.0036, sides=8, twist_turns=0.0, twist_amp=0.0, closed=True, mat_idx=1)

    # Sleek architectural beveled 3D 'V' monogram in center
    v_left = [
        (-0.004, -0.036),
        ( 0.004, -0.036),
        (-0.021,  0.035),
        (-0.031,  0.035),
    ]
    v_right = [
        (-0.004, -0.036),
        ( 0.004, -0.036),
        ( 0.031,  0.035),
        ( 0.021,  0.035),
    ]
    for poly in (v_left, v_right):
        add_beveled_prism(bm, poly, z_bot=0.0075, z_top=0.0170, bevel_inset=0.0018, bevel_drop=0.0022, mat_idx=1, smooth=False)

    # 3D perimeter topstitch dashes inset inside the gold rim
    n = len(shield_outer)
    for i in range(n):
        p0 = Vector(shield_outer[i]) * 0.84
        p1 = Vector(shield_outer[(i + 1) % n]) * 0.84
        seg_len = (p1 - p0).length
        num_dashes = max(1, int(round(seg_len / 0.013)))
        for d in range(num_dashes):
            t0 = (d + 0.16) / num_dashes
            t1 = (d + 0.80) / num_dashes
            a = p0.lerp(p1, t0)
            b = p0.lerp(p1, t1)
            add_stitch_dash(bm, (a.x, a.y, 0.0082), (b.x, b.y, 0.0082), radius=0.0012, arch_z=0.0016, segs=4, sides=5, mat_idx=3)

    return finalize_and_save("vayelle_crest_3d", bm, used_mats)


def build_triple_stripe_3d(mats: Dict[str, bpy.types.Material]):
    """9. Three physically raised beveled athletic side stripes with fine perimeter stitching."""
    bm = bmesh.new()
    used_mats = [mats["stripe_obsidian"], mats["stripe_champagne"], mats["silk_ivory"]]

    tilt = 0.30
    dx = 0.014 * math.sin(tilt)
    dy = 0.044
    stripe_centers_x = [-0.048, 0.0, 0.048]
    stripe_w = 0.0155

    for idx, cx in enumerate(stripe_centers_x):
        poly = [
            (cx - stripe_w - dx, -dy),
            (cx + stripe_w - dx, -dy),
            (cx + stripe_w + dx,  dy),
            (cx - stripe_w + dx,  dy),
        ]
        m_idx = 1 if idx == 1 else 0
        add_beveled_prism(bm, poly, z_bot=0.0, z_top=0.0140, bevel_inset=0.0028, bevel_drop=0.0030, mat_idx=m_idx, smooth=False)

        for edge_x_off in (-stripe_w + 0.0040, stripe_w - 0.0040):
            num_dashes = 8
            for d in range(num_dashes):
                u0 = -0.88 + 1.76 * (d / num_dashes)
                u1 = -0.88 + 1.76 * ((d + 0.62) / num_dashes)
                p0 = (cx + edge_x_off + dx * u0, dy * u0, 0.0138)
                p1 = (cx + edge_x_off + dx * u1, dy * u1, 0.0138)
                add_stitch_dash(bm, p0, p1, radius=0.0010, arch_z=0.0016, segs=3, sides=5, mat_idx=2)

    return finalize_and_save("triple_stripe_3d", bm, used_mats)


def build_woven_emboss_patch(mats: Dict[str, bpy.types.Material]):
    """10. Physical 3D diamond-quilted / basketweave embossed leather relief with raised stitch lines."""
    bm = bmesh.new()
    used_mats = [mats["leather_burgundy"], mats["gold_bullion"], mats["silk_ivory"]]

    # Continuous stitched leather underside backing on Z=0
    pad_half = 0.076
    add_beveled_prism(
        bm,
        [(-pad_half, -pad_half), (pad_half, -pad_half), (pad_half, pad_half), (-pad_half, pad_half)],
        z_bot=0.0,
        z_top=0.0034,
        bevel_inset=0.002,
        bevel_drop=0.001,
        mat_idx=0,
        smooth=False,
    )

    # Raised 3D puffed diamond-quilted leather cushions leaving crisp stitch channels between
    pitch = 0.044
    half_d = 0.0178
    centers = []
    for ix in range(-1, 2):
        for iy in range(-1, 2):
            centers.append((ix * pitch, iy * pitch))
    for ix in (-0.5, 0.5):
        for iy in (-0.5, 0.5):
            centers.append((ix * pitch, iy * pitch))

    for cx, cy in centers:
        diamond_poly = [
            (cx, cy - half_d),
            (cx + half_d, cy),
            (cx, cy + half_d),
            (cx - half_d, cy),
        ]
        add_beveled_prism(bm, diamond_poly, z_bot=0.0030, z_top=0.0155, bevel_inset=0.0050, bevel_drop=0.0055, mat_idx=0, smooth=True)

    # Place exact diagonal stitch segments along the 4 inner valley channels (+/- x +/- y = const)
    for k in (-1.5, -0.5, 0.5, 1.5):
        c_val = k * pitch
        for sign in (-1.0, 1.0):
            # Line y = sign * x + c_val, segmented into 6 clean dashes inside [-0.062, 0.062]
            for s in range(-3, 3):
                t0 = (s + 0.18) * 0.022
                t1 = (s + 0.82) * 0.022
                x0, y0 = t0, sign * t0 + c_val
                x1, y1 = t1, sign * t1 + c_val
                if max(abs(x0), abs(y0), abs(x1), abs(y1)) <= 0.064:
                    add_stitch_dash(bm, (x0, y0, 0.0034), (x1, y1, 0.0034), radius=0.0010, arch_z=0.0020, segs=3, sides=5, mat_idx=2)

    # Outer gold perimeter topstitch dashes
    b_r = 0.072
    corners = [(-b_r, -b_r), (b_r, -b_r), (b_r, b_r), (-b_r, b_r)]
    for i in range(4):
        p0 = Vector(corners[i])
        p1 = Vector(corners[(i + 1) % 4])
        for d in range(10):
            a = p0.lerp(p1, (d + 0.15) / 10.0)
            b = p0.lerp(p1, (d + 0.80) / 10.0)
            add_stitch_dash(bm, (a.x, a.y, 0.0034), (b.x, b.y, 0.0034), radius=0.0012, arch_z=0.0020, segs=3, sides=5, mat_idx=1)

    return finalize_and_save("woven_emboss_patch", bm, used_mats)


# ---------------------------------------------------------------------------
# 8 New Physical 3D Decoration Builders (Wave 1 Expansion)
# ---------------------------------------------------------------------------
def add_lofted_ribbon_strip(
    bm: bmesh.types.BMesh,
    spine_pts: Sequence[Vector],
    half_widths: Sequence[float],
    pleat_amp: float = 0.0014,
    pleat_waves: float = 2.5,
    thickness: float = 0.0018,
    v_segs: int = 8,
    mat_idx: int = 0,
    binorm_override: Vector | None = None,
) -> None:
    """Loft a thick, softly pleated satin ribbon band along a 3D spine curve."""
    n = len(spine_pts)
    if n < 2:
        return

    rings = []
    for i in range(n):
        p = spine_pts[i]
        if i == 0:
            tangent = spine_pts[1] - spine_pts[0]
        elif i == n - 1:
            tangent = spine_pts[-1] - spine_pts[-2]
        else:
            tangent = spine_pts[i + 1] - spine_pts[i - 1]
        if tangent.length < 1e-7:
            tangent = Vector((1.0, 0.0, 0.0))
        tangent.normalize()

        up_ref = binorm_override if binorm_override is not None else Vector((0.0, 0.0, 1.0))
        if abs(tangent.dot(up_ref)) > 0.94:
            up_ref = Vector((0.0, 1.0, 0.0))
        width_vec = tangent.cross(up_ref).normalized()
        normal_vec = width_vec.cross(tangent).normalized()
        if normal_vec.z < 0.0 and binorm_override is None:
            normal_vec = -normal_vec
            width_vec = -width_vec

        hw = half_widths[i]
        t_u = i / max(1, n - 1)
        pinch_fade = math.sin(math.pi * t_u) ** 0.45

        top_row = []
        bot_row = []
        for j in range(v_segs + 1):
            v = -1.0 + 2.0 * (j / v_segs)
            pleat = pleat_amp * pinch_fade * math.cos(pleat_waves * math.pi * v)
            crown = 0.0012 * (1.0 - v * v) * pinch_fade
            edge_roll = -0.0005 * (v * v)
            center_pt = p + width_vec * (v * hw) + normal_vec * (pleat + crown + edge_roll)
            half_t = thickness * 0.5 * (0.65 + 0.35 * (1.0 - v * v))
            top_row.append(bm.verts.new(center_pt + normal_vec * half_t))
            bot_row.append(bm.verts.new(center_pt - normal_vec * half_t))

        ring = top_row + list(reversed(bot_row))
        rings.append(ring)

    ring_len = len(rings[0])
    faces = []
    for i in range(n - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for s in range(ring_len):
            s2 = (s + 1) % ring_len
            faces.append(bm.faces.new((r0[s], r1[s], r1[s2], r0[s2])))
    faces.append(bm.faces.new(list(reversed(rings[0]))))
    faces.append(bm.faces.new(rings[-1]))
    _mark_faces(faces, mat_idx, smooth=True)


def build_satin_ribbon_bow_3d(mats: Dict[str, bpy.types.Material]):
    """11. Sculpted pleated 3D satin/silk ribbon bow with double loops, pinched center knot, and trailing tails."""
    bm = bmesh.new()
    used_mats = [mats["satin_champagne_rose"], mats["satin_blush_silk"], mats["gold_bright"]]

    # Left and right primary sculpted bow loops (figure-8 ribbon arcs rising cleanly in +Z)
    for side in (-1.0, 1.0):
        # Upper outer petal loop
        spine_outer = []
        hw_outer = []
        steps = 26
        for i in range(steps + 1):
            t = i / steps
            ang = t * 2.0 * math.pi
            # Teardrop loop anchored at center (0, 0.010) flaring out to +/- 0.076
            loop_r = 0.074 * (math.sin(0.5 * ang) ** 0.72)
            x = side * (0.008 + loop_r * math.cos(0.32 * math.cos(ang)))
            y = 0.010 + 0.032 * math.sin(ang) * (0.45 + 0.55 * math.sin(0.5 * ang))
            z = 0.0032 + 0.0165 * math.sin(0.5 * ang) * (0.65 + 0.35 * (1.0 - math.cos(ang)) * 0.5)
            spine_outer.append(Vector((x, y, z)))
            hw_outer.append(0.008 + 0.016 * (math.sin(0.5 * ang) ** 0.65))
        add_lofted_ribbon_strip(
            bm, spine_outer, hw_outer,
            pleat_amp=0.0018, pleat_waves=2.0, thickness=0.0022, v_segs=8, mat_idx=0,
        )

        # Secondary tucked inner fold in blush silk sitting cleanly above outer loop
        spine_inner = []
        hw_inner = []
        for i in range(19):
            t = i / 18.0
            ang = t * 2.0 * math.pi
            loop_r = 0.046 * (math.sin(0.5 * ang) ** 0.75)
            x = side * (0.008 + loop_r)
            y = 0.012 + 0.017 * math.sin(ang)
            z = 0.0110 + 0.0125 * math.sin(0.5 * ang)
            spine_inner.append(Vector((x, y, z)))
            hw_inner.append(0.0055 + 0.0095 * math.sin(0.5 * ang))
        add_lofted_ribbon_strip(
            bm, spine_inner, hw_inner,
            pleat_amp=0.0012, pleat_waves=2.0, thickness=0.0018, v_segs=6, mat_idx=1,
        )

    # Trailing gracefully curved ribbon tails extending in -Y with soft drape
    for side in (-1.0, 1.0):
        tail_pts = []
        tail_hw = []
        for i in range(12):
            t = i / 11.0
            x = side * (0.009 + 0.044 * (t ** 0.85) + 0.005 * math.sin(math.pi * t))
            y = 0.004 - 0.070 * t
            z = 0.0095 * (1.0 - t) ** 1.4 + 0.0020 + 0.0025 * math.sin(math.pi * t)
            tail_pts.append(Vector((x, y, z)))
            tail_hw.append(0.0085 + 0.0105 * (t ** 0.7))
        add_lofted_ribbon_strip(
            bm, tail_pts, tail_hw,
            pleat_amp=0.0014, pleat_waves=2.0, thickness=0.0020, v_segs=7, mat_idx=0,
        )
        # Fine gold-thread accent bar seated cleanly inside the tail tip
        tip_p = tail_pts[-2]
        add_stitch_dash(
            bm,
            (tip_p.x - side * 0.0065, tip_p.y + 0.0015, tip_p.z + 0.0020),
            (tip_p.x + side * 0.0065, tip_p.y - 0.0015, tip_p.z + 0.0020),
            radius=0.0010, arch_z=0.0012, segs=4, sides=5, mat_idx=2,
        )

    # Pinched center silk knot wrap arching cleanly over the center
    knot_pts = []
    knot_hw = []
    for i in range(13):
        t = -1.0 + 2.0 * (i / 12.0)
        y = 0.010 + 0.017 * t
        z = 0.0022 + 0.0225 * (1.0 - t * t) ** 0.75
        knot_pts.append(Vector((0.0, y, z)))
        knot_hw.append(0.0125 - 0.0030 * (1.0 - t * t))
    add_lofted_ribbon_strip(
        bm, knot_pts, knot_hw,
        pleat_amp=0.0018, pleat_waves=3.0, thickness=0.0028, v_segs=8, mat_idx=1,
    )

    # Delicate gold clasp ring flanking center knot
    for kx in (-0.0125, 0.0125):
        ring_pts = [
            Vector((kx, 0.010 + 0.013 * math.sin(a), 0.004 + 0.016 * (0.5 + 0.5 * math.cos(a))))
            for a in [math.pi * (-0.5 + i / 8.0) for i in range(9)]
        ]
        add_smooth_tube(bm, ring_pts, radii=0.0015, sides=6, closed=False, mat_idx=2)

    return finalize_and_save("satin_ribbon_bow_3d", bm, used_mats)


def build_crystal_heel_wing_3d(mats: Dict[str, bpy.types.Material]):
    """12. Sculpted silver wing cluster of marquise/teardrop faceted crystal gems (inspired by Shoes/images 19-20)."""
    bm = bmesh.new()
    used_mats = [mats["crystal_gem"], mats["platinum_prong"], mats["lustrous_pearl"]]

    # Sweeping silver filigree vine spine forming an elegant curved wing silhouette
    spine_pts = []
    for i in range(18):
        t = i / 17.0
        x = -0.072 + 0.144 * t
        y = -0.028 + 0.056 * math.sin(math.pi * 0.68 * t) + 0.014 * (t ** 1.6)
        z = 0.0024 + 0.0018 * math.sin(math.pi * t)
        spine_pts.append(Vector((x, y, z)))
    add_smooth_tube(bm, spine_pts, radii=[0.0022 * (1.15 - 0.45 * abs(i / 17.0 - 0.35)) for i in range(18)], sides=6, closed=False, mat_idx=1)

    # Secondary inner filigree scroll branch
    inner_pts = [
        Vector((-0.048 + 0.096 * (i / 11.0), -0.010 + 0.026 * math.sin(math.pi * (i / 11.0)), 0.0022))
        for i in range(12)
    ]
    add_smooth_tube(bm, inner_pts, radii=0.0016, sides=5, closed=False, mat_idx=1)

    # Fanning marquise/teardrop faceted crystal gems in raised 4-prong platinum bezels
    marquise_specs = [
        (-0.058, -0.016, 0.0120, 0.0135, (1.85, 0.72), 0.95),
        (-0.036,  0.002, 0.0140, 0.0155, (1.90, 0.70), 0.72),
        (-0.012,  0.018, 0.0155, 0.0170, (1.95, 0.70), 0.52),
        ( 0.016,  0.028, 0.0150, 0.0165, (1.90, 0.72), 0.32),
        ( 0.044,  0.030, 0.0130, 0.0145, (1.85, 0.72), 0.12),
        ( 0.068,  0.022, 0.0105, 0.0120, (1.75, 0.72), -0.10),
        # Lower radiating wing feathers
        (-0.026, -0.022, 0.0115, 0.0130, (1.75, 0.74), 0.38),
        ( 0.002, -0.012, 0.0125, 0.0140, (1.80, 0.74), 0.16),
        ( 0.030, -0.002, 0.0115, 0.0130, (1.75, 0.74), -0.05),
    ]
    for gx, gy, rad, h, asp, yaw in marquise_specs:
        add_brilliant_gem_in_bezel(
            bm, gx, gy, radius=rad, height=h, sides=10,
            gem_mat_idx=0, metal_mat_idx=1, aspect_xy=asp, yaw_rad=yaw,
        )

    # 4 round accent crystals + platinum micro-beads along wing crevices
    round_accents = [
        (-0.046, -0.024, 0.0072, 0.0095),
        (-0.008, -0.026, 0.0076, 0.0100),
        ( 0.024,  0.012, 0.0080, 0.0105),
        ( 0.056,  0.008, 0.0068, 0.0090),
    ]
    for gx, gy, rad, h in round_accents:
        add_brilliant_gem_in_bezel(
            bm, gx, gy, radius=rad, height=h, sides=8,
            gem_mat_idx=0, metal_mat_idx=1,
        )

    for bx, by in [(-0.068, -0.028), (-0.018, 0.002), (0.046, -0.012), (0.076, 0.014)]:
        add_seed_bead(bm, bx, by, z_bottom=0.001, radius=0.0032, mat_idx=2, u_segments=6, v_segments=4)

    return finalize_and_save("crystal_heel_wing_3d", bm, used_mats)


def build_gemstone_bar_3d(mats: Dict[str, bpy.types.Material]):
    """13. Curved bar of alternating faceted/cabochon gemstones in metallic gold bezels (Shoes/images 16)."""
    bm = bmesh.new()
    used_mats = [
        mats["gold_bright"],
        mats["gem_emerald"],
        mats["gem_carnelian"],
        mats["gem_smoky_quartz"],
        mats["gem_citrine"],
        mats["gold_bullion"],
    ]

    def arc_xy(u: float) -> Tuple[float, float]:
        x = u * 0.088
        y = 0.012 - 0.024 * (u * u)
        return x, y

    # Curved twin gold rail bars underneath the gemstone row
    for dy in (-0.0045, 0.0045):
        rail = [Vector((arc_xy(u)[0], arc_xy(u)[1] + dy, 0.0022)) for u in [(-1.0 + 2.0 * i / 20.0) for i in range(21)]]
        add_smooth_tube(bm, rail, radii=0.0018, sides=6, closed=False, mat_idx=5)

    # 5 alternating gemstones seated in gold bezel cradles along the curved bar
    gem_specs = [
        (-0.80, 0.0155, 0.0145, (1.28, 0.92), 3, 0.24),   # smoky quartz
        (-0.40, 0.0170, 0.0160, (1.35, 0.95), 1, 0.12),   # emerald teal
        ( 0.00, 0.0175, 0.0165, (1.30, 0.95), 4, 0.00),   # golden citrine
        ( 0.40, 0.0170, 0.0160, (1.35, 0.95), 2, -0.12),  # burnt carnelian
        ( 0.80, 0.0155, 0.0145, (1.28, 0.92), 3, -0.24),  # smoky quartz
    ]
    for u, rad, h, asp, gem_mat_idx, yaw in gem_specs:
        gx, gy = arc_xy(u)
        add_brilliant_gem_in_bezel(
            bm, gx, gy, radius=rad, height=h, sides=8,
            gem_mat_idx=gem_mat_idx, metal_mat_idx=0, aspect_xy=asp, yaw_rad=yaw,
        )

    # Gold spacer rings / triple-bead collars between each gemstone
    for u_sp in (-0.60, -0.20, 0.20, 0.60):
        sx, sy = arc_xy(u_sp)
        add_seed_bead(bm, sx, sy, z_bottom=0.0015, radius=0.0044, mat_idx=0, u_segments=8, v_segments=4)
        add_seed_bead(bm, sx, sy + 0.0065, z_bottom=0.0010, radius=0.0030, mat_idx=5, u_segments=6, v_segments=3)
        add_seed_bead(bm, sx, sy - 0.0065, z_bottom=0.0010, radius=0.0030, mat_idx=5, u_segments=6, v_segments=3)

    return finalize_and_save("gemstone_bar_3d", bm, used_mats)


def build_loafer_horsebit_buckle_3d(mats: Dict[str, bpy.types.Material]):
    """14. Classic minimalist brushed-gold double-ring horsebit snaffle bar with stitched leather keeper strap."""
    bm = bmesh.new()
    used_mats = [mats["leather_espresso"], mats["brushed_champagne_gold"], mats["silk_ivory"], mats["brushed_gunmetal"]]

    # Stitched leather keeper strap resting on Z=0
    strap_poly = [
        (-0.086, -0.020), (0.086, -0.020),
        ( 0.088,  0.000), (0.086,  0.020),
        (-0.086,  0.020), (-0.088, 0.000),
    ]
    add_beveled_prism(bm, strap_poly, z_bot=0.0, z_top=0.0055, bevel_inset=0.0022, bevel_drop=0.0018, mat_idx=0, smooth=False)

    # Crisp perimeter topstitch dashes along top and bottom strap borders
    for sy in (-0.0155, 0.0155):
        for d in range(11):
            x0 = -0.078 + 0.156 * (d / 11.0)
            x1 = -0.078 + 0.156 * ((d + 0.62) / 11.0)
            add_stitch_dash(bm, (x0, sy, 0.0053), (x1, sy, 0.0053), radius=0.0009, arch_z=0.0012, segs=3, sides=5, mat_idx=2)

    # Twin small leather keeper loops securing the horsebit rings
    for kx in (-0.068, 0.068):
        k_poly = [(kx - 0.007, -0.022), (kx + 0.007, -0.022), (kx + 0.007, 0.022), (kx - 0.007, 0.022)]
        add_beveled_prism(bm, k_poly, z_bot=0.004, z_top=0.0125, bevel_inset=0.0018, bevel_drop=0.0018, mat_idx=0, smooth=False)

    # Left and right D-ring / oval horsebit loops in brushed champagne gold
    for side in (-1.0, 1.0):
        cx = side * 0.048
        ring_pts = []
        steps = 22
        for i in range(steps):
            a = 2.0 * math.pi * i / steps
            px = cx + 0.022 * math.cos(a)
            py = 0.018 * math.sin(a)
            pz = 0.0085 + 0.0025 * (1.0 - abs(math.cos(a)))
            ring_pts.append(Vector((px, py, pz)))
        add_smooth_tube(bm, ring_pts, radii=0.0036, sides=10, closed=True, mat_idx=1)

    # Central horizontal snaffle crossbar bridging both rings with sculpted center barrel collar
    bar_pts = [Vector((-0.032 + 0.064 * (i / 10.0), 0.0, 0.0110)) for i in range(11)]
    bar_rads = [0.0034 + (0.0016 if abs(i - 5) <= 1 else 0.0) for i in range(11)]
    add_smooth_tube(bm, bar_pts, radii=bar_rads, sides=10, closed=False, mat_idx=1)

    # Twin gunmetal detail rings flanking the central snaffle barrel
    for rx in (-0.010, 0.010):
        collar_pts = [
            Vector((rx, 0.0052 * math.cos(2 * math.pi * s / 10), 0.0110 + 0.0052 * math.sin(2 * math.pi * s / 10)))
            for s in range(10)
        ]
        add_smooth_tube(bm, collar_pts, radii=0.0014, sides=6, closed=True, mat_idx=3)

    return finalize_and_save("loafer_horsebit_buckle_3d", bm, used_mats)


def build_formal_tassel_crest_3d(mats: Dict[str, bpy.types.Material]):
    """15. Sleek minimalist beveled metal keeper bar with subtle embossed geometric crest (for men's formal/loafers)."""
    bm = bmesh.new()
    used_mats = [mats["leather_espresso"], mats["brushed_gunmetal"], mats["brushed_champagne_gold"], mats["silk_ivory"]]

    # Sleek beveled espresso leather under-strap base
    base_poly = [
        (-0.082, -0.022), (0.082, -0.022),
        ( 0.084,  0.000), (0.082,  0.022),
        (-0.082,  0.022), (-0.084, 0.000),
    ]
    add_beveled_prism(bm, base_poly, z_bot=0.0, z_top=0.0048, bevel_inset=0.0020, bevel_drop=0.0014, mat_idx=0, smooth=False)

    # Brushed gunmetal architectural keeper bar resting cleanly on top
    bar_poly = [
        (-0.068, -0.016), (0.068, -0.016),
        ( 0.072,  0.000), (0.068,  0.016),
        (-0.068,  0.016), (-0.072, 0.000),
    ]
    add_beveled_prism(bm, bar_poly, z_bot=0.0040, z_top=0.0105, bevel_inset=0.0024, bevel_drop=0.0022, mat_idx=1, smooth=False)

    # Subtle recessed champagne-gold inlay lines along left/right wings
    for sx in (-1.0, 1.0):
        wing_bar = [
            (sx * 0.026, -0.0032), (sx * 0.058, -0.0032),
            (sx * 0.060,  0.0032), (sx * 0.026,  0.0032),
        ]
        if sx < 0:
            wing_bar = list(reversed(wing_bar))
        add_beveled_prism(bm, wing_bar, z_bot=0.0098, z_top=0.0124, bevel_inset=0.0010, bevel_drop=0.0008, mat_idx=2, smooth=False)

    # Central stepped octagonal/diamond geometric crest medallion
    oct_pts = []
    for k in range(8):
        a = (k + 0.5) * (2.0 * math.pi / 8.0)
        oct_pts.append((0.022 * math.cos(a), 0.022 * math.sin(a)))
    add_beveled_prism(bm, oct_pts, z_bot=0.0085, z_top=0.0138, bevel_inset=0.0022, bevel_drop=0.0016, mat_idx=1, smooth=False)

    # Inner brushed-gold chevron/diamond crest motif
    inner_diamond = [(0.0, -0.0135), (0.0135, 0.0), (0.0, 0.0135), (-0.0135, 0.0)]
    add_beveled_prism(bm, inner_diamond, z_bot=0.0128, z_top=0.0162, bevel_inset=0.0018, bevel_drop=0.0012, mat_idx=2, smooth=False)

    # Twin sleek end-clasp rivets & fine leather end stitches
    for rx in (-0.075, 0.075):
        add_seed_bead(bm, rx, 0.0, z_bottom=0.0040, radius=0.0032, mat_idx=2, squash_z=0.65, u_segments=8, v_segments=4)
        for sy in (-0.014, 0.014):
            add_stitch_dash(bm, (rx - 0.004, sy, 0.0046), (rx + 0.004, sy, 0.0046), radius=0.0008, arch_z=0.0010, segs=3, sides=5, mat_idx=3)

    return finalize_and_save("formal_tassel_crest_3d", bm, used_mats)


def _extract_curve_loops_xy(curve_obj: bpy.types.Object, resolution_u: int = 5) -> List[List[Vector]]:
    """Duplicate a 2D curve with no fill/extrude, convert to mesh, and walk ordered XY edge loops."""
    bpy.ops.object.select_all(action="DESELECT")
    curve_obj.select_set(True)
    bpy.context.view_layer.objects.active = curve_obj
    bpy.ops.object.duplicate()
    tmp = bpy.context.active_object
    tmp.data.fill_mode = "NONE"
    tmp.data.extrude = 0.0
    tmp.data.bevel_depth = 0.0
    tmp.data.resolution_u = resolution_u
    bpy.ops.object.convert(target="MESH")

    mesh = tmp.data
    adj: Dict[int, List[int]] = {i: [] for i in range(len(mesh.vertices))}
    for e in mesh.edges:
        adj[e.vertices[0]].append(e.vertices[1])
        adj[e.vertices[1]].append(e.vertices[0])

    visited = set()
    loops: List[List[Vector]] = []
    for start in range(len(mesh.vertices)):
        if start in visited or not adj[start]:
            continue
        loop = []
        curr = start
        prev = -1
        while curr not in visited:
            visited.add(curr)
            loop.append(mesh.vertices[curr].co.copy())
            nxt = None
            for nb in adj[curr]:
                if nb != prev and nb not in visited:
                    nxt = nb
                    break
            if nxt is None:
                break
            prev = curr
            curr = nxt
        if len(loop) >= 3:
            loops.append(loop)

    bpy.data.objects.remove(tmp, do_unlink=True)
    return loops


def build_svg_logo_3d(
    deco_id: str,
    svg_filename: str,
    target_width: float,
    mats: Dict[str, bpy.types.Material],
):
    """Import canonical Simple Icons SVG via import_curve.svg, normalize to XY=(0,0), bevel-extrude + stitch rim."""
    svg_path = LOGOS_DIR / svg_filename
    bpy.ops.import_curve.svg(filepath=str(svg_path))

    curve_objs = [o for o in bpy.context.scene.objects if o.type == "CURVE"]
    if not curve_objs:
        raise RuntimeError(f"Failed to import SVG curve from {svg_path}")

    if len(curve_objs) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in curve_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = curve_objs[0]
        bpy.ops.object.join()
    curve_obj = curve_objs[0]

    # Measure exact curve bounds using a temporary un-extruded mesh evaluation
    bpy.ops.object.select_all(action="DESELECT")
    curve_obj.select_set(True)
    bpy.context.view_layer.objects.active = curve_obj
    bpy.ops.object.duplicate()
    probe = bpy.context.active_object
    probe.data.fill_mode = "NONE"
    probe.data.extrude = 0.0
    probe.data.bevel_depth = 0.0
    probe.data.resolution_u = 10
    bpy.ops.object.convert(target="MESH")
    xs = [v.co.x for v in probe.data.vertices]
    ys = [v.co.y for v in probe.data.vertices]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    span_x = max(max(xs) - min(xs), 1e-6)
    scale_f = target_width / span_x
    bpy.data.objects.remove(probe, do_unlink=True)

    # Normalize bezier points and handles directly in curve space (preserving exact silhouette)
    for sp in curve_obj.data.splines:
        if sp.type == "BEZIER":
            for bp in sp.bezier_points:
                for attr in ("co", "handle_left", "handle_right"):
                    v = getattr(bp, attr)
                    setattr(bp, attr, Vector(((v.x - cx) * scale_f, (v.y - cy) * scale_f, 0.0)))
        else:
            for pt in sp.points:
                pt.co.x = (pt.co.x - cx) * scale_f
                pt.co.y = (pt.co.y - cy) * scale_f
                pt.co.z = 0.0

    # Extract exact perimeter loops for the raised metallic emboss rim & 3D stitch dashes
    perimeter_loops = _extract_curve_loops_xy(curve_obj, resolution_u=5)

    # Extrude with crisp chamfered bevel (low bevel_resolution keeps tris compact & sharp)
    curve_obj.data.dimensions = "2D"
    curve_obj.data.fill_mode = "BOTH"
    curve_obj.data.resolution_u = 5
    curve_obj.data.extrude = 0.0038
    curve_obj.data.bevel_mode = "ROUND"
    curve_obj.data.bevel_depth = 0.0009
    curve_obj.data.bevel_resolution = 1

    bpy.ops.object.select_all(action="DESELECT")
    curve_obj.select_set(True)
    bpy.context.view_layer.objects.active = curve_obj
    bpy.ops.object.convert(target="MESH")

    bm = bmesh.new()
    bm.from_mesh(curve_obj.data)
    bm.normal_update()
    for v in bm.verts:
        v.co.z += 0.0014
    for f in bm.faces:
        f.material_index = 0
        # Keep top/bottom caps crisp flat and beveled sidewalls smooth
        f.smooth = abs(f.normal.z) < 0.72
    bpy.data.objects.remove(curve_obj, do_unlink=True)

    # Add visible raised perimeter metallic emboss rim + 3D stitch dashes around base collar
    for loop in perimeter_loops:
        rim_pts = [Vector((p.x, p.y, 0.0016)) for p in loop]
        add_smooth_tube(bm, rim_pts, radii=0.0016, sides=5, closed=True, mat_idx=1)

        # Evenly spaced topstitch dashes along outer perimeter collar
        accum = 0.0
        dash_pitch = 0.016
        n_pts = len(loop)
        for i in range(n_pts):
            p0 = loop[i]
            p1 = loop[(i + 1) % n_pts]
            seg_vec = p1 - p0
            seg_len = seg_vec.length
            if seg_len < 0.0040:
                accum += seg_len
                continue
            if accum >= dash_pitch * 0.45:
                d_len = min(seg_len * 0.65, 0.0055)
                mid = p0.lerp(p1, 0.5)
                dir_v = seg_vec.normalized()
                a = mid - dir_v * (d_len * 0.5)
                b = mid + dir_v * (d_len * 0.5)
                add_stitch_dash(
                    bm,
                    (a.x, a.y, 0.0028),
                    (b.x, b.y, 0.0028),
                    radius=0.0008,
                    arch_z=0.0014,
                    segs=2,
                    sides=4,
                    mat_idx=2,
                )
                accum = 0.0
            else:
                accum += seg_len

    used_mats = [mats["logo_satin_obsidian"], mats["platinum_prong"], mats["gold_bright"]]
    return finalize_and_save(deco_id, bm, used_mats)


def build_logo_nike_3d(mats: Dict[str, bpy.types.Material]):
    """16. Canonical Nike Swoosh 3D beveled emblem with raised perimeter stitch/emboss rim."""
    return build_svg_logo_3d("logo_nike_3d", "nike.svg", target_width=0.18, mats=mats)


def build_logo_adidas_3d(mats: Dict[str, bpy.types.Material]):
    """17. Canonical Adidas 3-bar 3D beveled emblem preserving exact Simple Icons geometry."""
    return build_svg_logo_3d("logo_adidas_3d", "adidas.svg", target_width=0.17, mats=mats)


def build_logo_puma_3d(mats: Dict[str, bpy.types.Material]):
    """18. Canonical Puma leaping feline 3D beveled emblem with raised perimeter stitch/emboss rim."""
    return build_svg_logo_3d("logo_puma_3d", "puma.svg", target_width=0.18, mats=mats)


# ---------------------------------------------------------------------------
# Studio Beauty & Transparent 2D Top-Down Preview Renderers
# ---------------------------------------------------------------------------
def render_topdown_preview(info: Dict[str, object], mats: Dict[str, bpy.types.Material]) -> Path:
    """Render a crisp 256x256 transparent top-down orthographic PNG preview for 2D Studio cards/canvas."""
    deco_id = info["id"]
    bounds = info["bounds"]
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 256
    scene.render.resolution_y = 256
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = (
        "AgX"
        if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
        else "Filmic"
    )
    scene.view_settings.look = "None"

    world = bpy.data.worlds.new("Ortho_Preview_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg_node = world.node_tree.nodes.get("Background")
    if bg_node:
        bg_node.inputs["Color"].default_value = (0.95, 0.92, 0.88, 1.0)
        bg_node.inputs["Strength"].default_value = 0.65

    def add_preview_light(name, loc, target, energy, size, color):
        ldata = bpy.data.lights.new(name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lobj)
        return lobj

    l_key = add_preview_light("Prev_Key", (0.24, -0.22, 0.36), (0.0, 0.0, 0.006), 6.2, 0.28, (1.0, 0.96, 0.90))
    l_fill = add_preview_light("Prev_Fill", (-0.28, 0.20, 0.32), (0.0, 0.0, 0.006), 3.4, 0.36, (0.92, 0.95, 1.0))
    l_rim = add_preview_light("Prev_Rim", (0.0, 0.30, 0.20), (0.0, 0.0, 0.006), 3.8, 0.22, (1.0, 0.98, 0.92))

    span_x = bounds["x"][1] - bounds["x"][0]
    span_y = bounds["y"][1] - bounds["y"][0]
    ortho_span = max(span_x, span_y, 0.12) * 1.16

    cam_data = bpy.data.cameras.new("Ortho_Top_Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = ortho_span
    cam_data.clip_start = 0.01
    cam_data.clip_end = 5.0
    cam_obj = bpy.data.objects.new("Ortho_Top_Cam", cam_data)
    cam_obj.location = (0.0, 0.0, 1.0)
    cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    out_png = PREVIEWS_DIR / f"{deco_id}.png"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)

    # Clean up temporary preview lights/camera so render_beauty_shot starts fresh
    for o in (l_key, l_fill, l_rim, cam_obj):
        bpy.data.objects.remove(o, do_unlink=True)
    scene.render.film_transparent = False
    scene.render.image_settings.color_mode = "RGB"
    return out_png
def render_beauty_shot(info: Dict[str, object], mats: Dict[str, bpy.types.Material]) -> Path:
    """Render an angled 3/4 macro close-up beauty shot of the decoration under warm studio light."""
    deco_id = info["id"]
    obj = info["obj"]
    bounds = info["bounds"]

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.look = "None"

    # Temporary warm linen/sandstone studio backdrop plane at Z = -0.0002
    bm_bg = bmesh.new()
    bmesh.ops.create_grid(bm_bg, x_segments=1, y_segments=1, size=0.60)
    bg_mesh = bpy.data.meshes.new("Studio_Backdrop_Mesh")
    bm_bg.to_mesh(bg_mesh)
    bm_bg.free()
    bg_mat = make_pbr_material(
        "Studio_Warm_Linen",
        base_color=(0.36, 0.28, 0.21, 1.0),
        metallic=0.0,
        roughness=0.82,
        sheen_weight=0.25,
    )
    bg_mesh.materials.append(bg_mat)
    bg_obj = bpy.data.objects.new("Studio_Backdrop", bg_mesh)
    bg_obj.location = (0.0, 0.0, -0.0002)
    scene.collection.objects.link(bg_obj)

    # Warm ambient world
    world = bpy.data.worlds.new("Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg_node = world.node_tree.nodes.get("Background")
    if bg_node:
        bg_node.inputs["Color"].default_value = (0.18, 0.15, 0.12, 1.0)
        bg_node.inputs["Strength"].default_value = 0.45

    # Studio lights: balanced warm key, soft fill, crisp specular rim
    def add_area_light(name, loc, target, energy, size, color):
        ldata = bpy.data.lights.new(name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lobj)
        return lobj

    add_area_light("Key_Warm", (0.28, -0.26, 0.26), (0.0, 0.0, 0.006), 4.8, 0.24, (1.0, 0.93, 0.82))
    add_area_light("Fill_Soft", (-0.34, -0.18, 0.20), (0.0, 0.0, 0.006), 1.6, 0.36, (0.88, 0.92, 1.0))
    add_area_light("Rim_Crisp", (-0.12, 0.32, 0.18), (0.0, 0.0, 0.006), 4.2, 0.16, (1.0, 0.97, 0.90))

    # Macro 3/4 camera framed cleanly on object footprint
    span_x = bounds["x"][1] - bounds["x"][0]
    span_y = bounds["y"][1] - bounds["y"][0]
    span = max(span_x, span_y, 0.14)
    cam_dist = span * 1.95
    cam_data = bpy.data.cameras.new("Macro_Cam")
    cam_data.lens = 72.0
    cam_data.clip_start = 0.01
    cam_data.clip_end = 10.0
    cam_obj = bpy.data.objects.new("Macro_Cam", cam_data)
    cam_pos = Vector((cam_dist * 0.48, -cam_dist * 0.92, cam_dist * 0.72))
    cam_obj.location = cam_pos
    aim = Vector((0.0, 0.0, bounds["z"][1] * 0.35))
    cam_obj.rotation_euler = (aim - cam_pos).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    out_png = RENDER_DIR / f"{deco_id}.png"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    return out_png


# ---------------------------------------------------------------------------
# Manifest Definitions (Version 2 - 18 Physical 3D Decorations)
# ---------------------------------------------------------------------------
MANIFEST_ENTRIES = [
    {
        "id": "zardozi_medallion",
        "name": "Zardozi Gold Medallion",
        "category": "zardozi",
        "glb_url": "/static/models/decorations/zardozi_medallion.glb",
        "preview_2d_url": "/static/designs/previews_3d/zardozi_medallion.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Hand-sculpted Zardozi medallion with intertwined 3D metallic gold bullion coils, double-row ivory seed-beads, tilted champagne sequins, and a French-knot core.",
        "supports_tint": True,
        "material_preset": "zardozi_gold",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "zardozi_paisley",
        "name": "Zardozi Paisley Motif",
        "category": "zardozi",
        "glb_url": "/static/models/decorations/zardozi_paisley.glb",
        "preview_2d_url": "/static/designs/previews_3d/zardozi_paisley.png",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Sculpted 3D paisley outline in twisted gold zari wire, inner seed-bead lattice, scattered sequins, and raised teardrop pearl centerpiece.",
        "supports_tint": True,
        "material_preset": "zardozi_gold",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "zardozi_border",
        "name": "Zardozi Scalloped Trim",
        "category": "zardozi",
        "glb_url": "/static/models/decorations/zardozi_border.glb",
        "preview_2d_url": "/static/designs/previews_3d/zardozi_border.png",
        "default_scale": 1.0,
        "default_zone": "midsole_trim",
        "description": "Curved scalloped couture trim of metallic gold zari loops, alternating lustrous pearls, and overlapping champagne sequins.",
        "supports_tint": True,
        "material_preset": "zardozi_champagne",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "floral_embroidery",
        "name": "3D Satin-Stitch Floral",
        "category": "embroidery",
        "glb_url": "/static/models/decorations/floral_embroidery.glb",
        "preview_2d_url": "/static/designs/previews_3d/floral_embroidery.png",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Multi-layered 3D satin-stitch bundled silk thread petals, botanical leaves, and gold French-knot stamen center.",
        "supports_tint": True,
        "material_preset": "silk_embroidery",
        "compatibility": ["women_heels", "women_flats_sandals", "women_sneakers"],
    },
    {
        "id": "rhinestone_cluster",
        "name": "Bridal Crystal Cluster",
        "category": "rhinestones",
        "glb_url": "/static/models/decorations/rhinestone_cluster.glb",
        "preview_2d_url": "/static/designs/previews_3d/rhinestone_cluster.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Brilliant-cut faceted 3D crystal gems seated inside raised metallic 4-prong platinum bezels with crisp specular facets.",
        "supports_tint": True,
        "material_preset": "crystal_platinum",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "pearl_rosette",
        "name": "Lustrous Pearl Rosette",
        "category": "pearls",
        "glb_url": "/static/models/decorations/pearl_rosette.glb",
        "preview_2d_url": "/static/designs/previews_3d/pearl_rosette.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Central domed lustrous nacre pearl surrounded by graduated 3D pearls and gold spacer seed-beads.",
        "supports_tint": False,
        "material_preset": "bridal_pearl",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "pearl_band",
        "name": "Double-Row Pearl Band",
        "category": "pearls",
        "glb_url": "/static/models/decorations/pearl_band.glb",
        "preview_2d_url": "/static/designs/previews_3d/pearl_band.png",
        "default_scale": 1.0,
        "default_zone": "heel_counter",
        "description": "Double-row bridal pearl trim framed by twisted gold zari rails and tiny gold spacer seed-beads.",
        "supports_tint": False,
        "material_preset": "bridal_pearl",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "vayelle_crest_3d",
        "name": "VAYELLE 3D Heritage Crest",
        "category": "logos",
        "glb_url": "/static/models/decorations/vayelle_crest_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/vayelle_crest_3d.png",
        "default_scale": 1.0,
        "default_zone": "tongue",
        "description": "Embossed leather and gold shield emblem featuring a beveled 3D V monogram and raised perimeter topstitch dashes.",
        "supports_tint": True,
        "material_preset": "heritage_leather_gold",
        "compatibility": ["shared"],
    },
    {
        "id": "triple_stripe_3d",
        "name": "Beveled Triple Side Stripe",
        "category": "patterns",
        "glb_url": "/static/models/decorations/triple_stripe_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/triple_stripe_3d.png",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Three physically raised beveled athletic side stripes with fine 3D perimeter topstitching.",
        "supports_tint": True,
        "material_preset": "sport_leather",
        "compatibility": ["men_sneakers", "women_sneakers", "unisex_sneakers"],
    },
    {
        "id": "woven_emboss_patch",
        "name": "Diamond Quilted Emboss Patch",
        "category": "patterns",
        "glb_url": "/static/models/decorations/woven_emboss_patch.glb",
        "preview_2d_url": "/static/designs/previews_3d/woven_emboss_patch.png",
        "default_scale": 1.0,
        "default_zone": "heel_counter",
        "description": "Physical 3D diamond-quilted embossed leather relief cushions with raised diagonal stitch channels.",
        "supports_tint": True,
        "material_preset": "quilted_leather",
        "compatibility": ["shared"],
    },
    {
        "id": "satin_ribbon_bow_3d",
        "name": "Pleated Satin Ribbon Bow",
        "category": "bows",
        "glb_url": "/static/models/decorations/satin_ribbon_bow_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/satin_ribbon_bow_3d.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Sculpted 3D silk/satin double-loop bow with soft fabric pleats, pinched center knot wrap, and curved trailing ribbons.",
        "supports_tint": True,
        "material_preset": "satin_silk",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "crystal_heel_wing_3d",
        "name": "Crystal Heel Wing Cluster",
        "category": "rhinestones",
        "glb_url": "/static/models/decorations/crystal_heel_wing_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/crystal_heel_wing_3d.png",
        "default_scale": 1.0,
        "default_zone": "heel_counter",
        "description": "Sculpted platinum filigree wing set with fanning marquise and round faceted crystal gems for couture heels and straps.",
        "supports_tint": True,
        "material_preset": "crystal_platinum",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "gemstone_bar_3d",
        "name": "Multi-Gemstone Bezel Bar",
        "category": "rhinestones",
        "glb_url": "/static/models/decorations/gemstone_bar_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/gemstone_bar_3d.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Curved gold bar showcasing alternating emerald, carnelian, smoky quartz, and citrine gemstones in metallic bezel frames.",
        "supports_tint": True,
        "material_preset": "gemstone_gold",
        "compatibility": ["women_heels", "women_flats_sandals"],
    },
    {
        "id": "loafer_horsebit_buckle_3d",
        "name": "Loafer Horsebit Buckle",
        "category": "formal",
        "glb_url": "/static/models/decorations/loafer_horsebit_buckle_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/loafer_horsebit_buckle_3d.png",
        "default_scale": 1.0,
        "default_zone": "toe_box",
        "description": "Classic minimalist brushed-gold double-ring horsebit snaffle bar anchored over a fine-stitched espresso leather keeper strap.",
        "supports_tint": True,
        "material_preset": "brushed_gold_leather",
        "compatibility": ["men_loafers_formal", "women_flats_sandals"],
    },
    {
        "id": "formal_tassel_crest_3d",
        "name": "Formal Beveled Metal Keeper",
        "category": "formal",
        "glb_url": "/static/models/decorations/formal_tassel_crest_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/formal_tassel_crest_3d.png",
        "default_scale": 1.0,
        "default_zone": "tongue",
        "description": "Sleek minimalist brushed-gunmetal and champagne-gold beveled keeper bar with an embossed octagonal geometric crest.",
        "supports_tint": True,
        "material_preset": "brushed_gunmetal_gold",
        "compatibility": ["men_loafers_formal", "women_flats_sandals"],
    },
    {
        "id": "logo_nike_3d",
        "name": "Nike Swoosh 3D Emblem",
        "category": "logos",
        "glb_url": "/static/models/decorations/logo_nike_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/logo_nike_3d.png",
        "svg_url": "/static/designs/logos/nike.svg",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Canonical Nike Swoosh silhouette extruded with a crisp chamfered bevel and raised 3D perimeter stitch rim.",
        "supports_tint": True,
        "material_preset": "logo_metallic_stitch",
        "compatibility": ["men_sneakers", "women_sneakers", "unisex_sneakers"],
    },
    {
        "id": "logo_adidas_3d",
        "name": "Adidas 3-Bar 3D Emblem",
        "category": "logos",
        "glb_url": "/static/models/decorations/logo_adidas_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/logo_adidas_3d.png",
        "svg_url": "/static/designs/logos/adidas.svg",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Canonical Adidas three-bar athletic emblem with beveled 3D relief and raised perimeter stitch trim.",
        "supports_tint": True,
        "material_preset": "logo_metallic_stitch",
        "compatibility": ["men_sneakers", "women_sneakers", "unisex_sneakers"],
    },
    {
        "id": "logo_puma_3d",
        "name": "Puma Leaping 3D Emblem",
        "category": "logos",
        "glb_url": "/static/models/decorations/logo_puma_3d.glb",
        "preview_2d_url": "/static/designs/previews_3d/logo_puma_3d.png",
        "svg_url": "/static/designs/logos/puma.svg",
        "default_scale": 1.0,
        "default_zone": "outer_side",
        "description": "Canonical leaping Puma silhouette extruded with a sculpted chamfered bevel and fine perimeter stitch rim.",
        "supports_tint": True,
        "material_preset": "logo_metallic_stitch",
        "compatibility": ["men_sneakers", "women_sneakers", "unisex_sneakers"],
    },
]

BUILDERS = {
    "zardozi_medallion": build_zardozi_medallion,
    "zardozi_paisley": build_zardozi_paisley,
    "zardozi_border": build_zardozi_border,
    "floral_embroidery": build_floral_embroidery,
    "rhinestone_cluster": build_rhinestone_cluster,
    "pearl_rosette": build_pearl_rosette,
    "pearl_band": build_pearl_band,
    "vayelle_crest_3d": build_vayelle_crest_3d,
    "triple_stripe_3d": build_triple_stripe_3d,
    "woven_emboss_patch": build_woven_emboss_patch,
    "satin_ribbon_bow_3d": build_satin_ribbon_bow_3d,
    "crystal_heel_wing_3d": build_crystal_heel_wing_3d,
    "gemstone_bar_3d": build_gemstone_bar_3d,
    "loafer_horsebit_buckle_3d": build_loafer_horsebit_buckle_3d,
    "formal_tassel_crest_3d": build_formal_tassel_crest_3d,
    "logo_nike_3d": build_logo_nike_3d,
    "logo_adidas_3d": build_logo_adidas_3d,
    "logo_puma_3d": build_logo_puma_3d,
}


def main() -> None:
    report = []
    for entry in MANIFEST_ENTRIES:
        deco_id = entry["id"]
        reset_scene()
        mats = create_material_library()
        info = BUILDERS[deco_id](mats)
        preview_png = render_topdown_preview(info, mats)
        png_path = render_beauty_shot(info, mats)
        info["preview_2d_path"] = str(preview_png)
        info["render_path"] = str(png_path)
        info_clean = {k: v for k, v in info.items() if k != "obj"}
        report.append(info_clean)
        print(
            f"[BUILT] {deco_id}: tris={info['triangles']}, "
            f"size={info['size_kb']} KB, bounds={info['bounds']}"
        )

    manifest_payload = {
        "version": 2,
        "coordinate_frame": {
            "base_plane": "XY",
            "center": [0.0, 0.0],
            "relief_axis": "+Z",
            "export_yup": False,
        },
        "decorations": MANIFEST_ENTRIES,
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")
    print(f"[MANIFEST] Wrote {MANIFEST_PATH} ({len(MANIFEST_ENTRIES)} decorations)")
    print("[SUMMARY_JSON]" + json.dumps(report))


if __name__ == "__main__":
    main()

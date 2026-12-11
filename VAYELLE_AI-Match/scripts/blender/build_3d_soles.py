"""Build VAYELLE's 5 Physical 3D Sole GLBs, Blender sources, and PNG thumbnails.

Canonical GLTF/Three.js coordinate contract (exported with export_yup=False):
- Length along +X: -0.50 (heel) to +0.50 (toe) -> total length = 1.00
- Width along Z:  ~[-0.19, +0.19] -> max forefoot width ~0.38
- Vertical along Y: top mating surface sits cleanly at Y = 0.00 (sole body extends to -Y)
- Clean named Principled PBR materials:
    * Sole_Midsole  (tinted dynamically when user picks a sole color)
    * Sole_Outsole  (contrasting grip outsole rubber)
    * Sole_Accent   (subtle foxing stripe / heel clip / stabilizer detail)

Outputs:
- app/static/models/soles/<slug>.glb
- app/static/models/soles/sources/<slug>.blend
- app/static/models/soles/previews/<slug>.png   (320x240 transparent PNG)
- app/static/models/soles/manifest.json

Run via:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python scripts/blender/build_3d_soles.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import bmesh
import bpy
from mathutils import Vector

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "app" / "static" / "models" / "soles"
SOURCES_DIR = OUT_DIR / "sources"
PREVIEWS_DIR = OUT_DIR / "previews"
MANIFEST_PATH = OUT_DIR / "manifest.json"


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_material(
    name: str,
    base_color: Tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.55,
    coat_weight: float = 0.0,
    coat_roughness: float = 0.18,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = mat.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    for k, v in (
        ("Base Color", base_color),
        ("Metallic", metallic),
        ("Roughness", roughness),
        ("Coat Weight", coat_weight),
        ("Coat Roughness", coat_roughness),
    ):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = v
    return mat


def create_material_library() -> Dict[str, bpy.types.Material]:
    return {
        "midsole": make_pbr_material(
            "Sole_Midsole",
            base_color=(0.88, 0.86, 0.82, 1.0),
            metallic=0.02,
            roughness=0.46,
            coat_weight=0.08,
            coat_roughness=0.25,
        ),
        "outsole": make_pbr_material(
            "Sole_Outsole",
            base_color=(0.10, 0.11, 0.14, 1.0),
            metallic=0.04,
            roughness=0.68,
        ),
        "accent": make_pbr_material(
            "Sole_Accent",
            base_color=(0.78, 0.62, 0.24, 1.0),
            metallic=0.55,
            roughness=0.28,
            coat_weight=0.16,
        ),
    }


def sole_half_width(u: float) -> float:
    """Realistic shoe last half-width profile for u in [-0.5, +0.5] (-0.5 heel, +0.5 toe)."""
    t = max(0.0, min(1.0, u + 0.5))  # 0 at heel, 1 at toe
    # Smooth piecewise anatomical silhouette: heel bulge -> narrow waist -> wide forefoot -> rounded toe
    base = 0.132 + 0.018 * math.sin(t * math.pi)
    heel_swell = 0.024 * math.exp(-((t - 0.16) / 0.13) ** 2)
    waist_cinch = -0.028 * math.exp(-((t - 0.42) / 0.12) ** 2)
    ball_swell = 0.056 * math.exp(-((t - 0.72) / 0.17) ** 2)
    half_w = base + heel_swell + waist_cinch + ball_swell

    # Smooth rounded cap near ends (u -> -0.5 or +0.5)
    cap_margin = 0.105
    if t < cap_margin:
        s = t / cap_margin
        half_w *= math.sqrt(max(0.02, 1.0 - (1.0 - s) ** 2))
    elif t > 1.0 - cap_margin * 1.15:
        s = (1.0 - t) / (cap_margin * 1.15)
        half_w *= math.sqrt(max(0.02, 1.0 - (1.0 - s) ** 2))
    return max(0.018, half_w)


def sole_centerline_z_offset(u: float) -> float:
    """Very mild organic balance curve along length."""
    t = max(0.0, min(1.0, u + 0.5))
    return 0.008 * math.sin(t * math.pi * 1.2)


def add_extruded_footprint_band(
    bm: bmesh.types.BMesh,
    y_top_fn: Callable[[float, float], float],
    y_bot_fn: Callable[[float, float], float],
    width_scale_fn: Callable[[float], float] | None = None,
    mat_index: int = 0,
    u_steps: int = 44,
    v_steps: int = 12,
    u_min: float = -0.495,
    u_max: float = 0.495,
    smooth: bool = True,
) -> None:
    """Create a watertight lofted 3D volume following the shoe last footprint."""
    ring_verts_top: List[List[bmesh.types.BMVert]] = []
    ring_verts_bot: List[List[bmesh.types.BMVert]] = []

    for iu in range(u_steps + 1):
        frac_u = iu / u_steps
        u = u_min + (u_max - u_min) * frac_u
        hw = sole_half_width(u) * (width_scale_fn(u) if width_scale_fn else 1.0)
        z_mid = sole_centerline_z_offset(u)
        row_top: List[bmesh.types.BMVert] = []
        row_bot: List[bmesh.types.BMVert] = []
        for iv in range(v_steps + 1):
            frac_v = -1.0 + 2.0 * (iv / v_steps)  # -1..+1 across width
            z = z_mid + frac_v * hw
            yt = y_top_fn(u, frac_v)
            yb = y_bot_fn(u, frac_v)
            if yb > yt - 0.002:
                yb = yt - 0.002
            row_top.append(bm.verts.new((u, yt, z)))
            row_bot.append(bm.verts.new((u, yb, z)))
        ring_verts_top.append(row_top)
        ring_verts_bot.append(row_bot)

    bm.verts.ensure_lookup_table()

    def make_face(verts: List[bmesh.types.BMVert]) -> None:
        try:
            f = bm.faces.new(verts)
            f.material_index = mat_index
            f.smooth = smooth
        except ValueError:
            pass

    for iu in range(u_steps):
        for iv in range(v_steps):
            # Top surface (+Y outward)
            make_face([
                ring_verts_top[iu][iv],
                ring_verts_top[iu + 1][iv],
                ring_verts_top[iu + 1][iv + 1],
                ring_verts_top[iu][iv + 1],
            ])
            # Bottom surface (-Y outward)
            make_face([
                ring_verts_bot[iu][iv],
                ring_verts_bot[iu][iv + 1],
                ring_verts_bot[iu + 1][iv + 1],
                ring_verts_bot[iu + 1][iv],
            ])

        # Side walls (iv = 0 and iv = v_steps)
        make_face([
            ring_verts_top[iu][0],
            ring_verts_bot[iu][0],
            ring_verts_bot[iu + 1][0],
            ring_verts_top[iu + 1][0],
        ])
        make_face([
            ring_verts_top[iu][v_steps],
            ring_verts_top[iu + 1][v_steps],
            ring_verts_bot[iu + 1][v_steps],
            ring_verts_bot[iu][v_steps],
        ])

    # End caps (heel iu=0 and toe iu=u_steps)
    for iv in range(v_steps):
        make_face([
            ring_verts_top[0][iv],
            ring_verts_top[0][iv + 1],
            ring_verts_bot[0][iv + 1],
            ring_verts_bot[0][iv],
        ])
        make_face([
            ring_verts_top[u_steps][iv],
            ring_verts_bot[u_steps][iv],
            ring_verts_bot[u_steps][iv + 1],
            ring_verts_top[u_steps][iv + 1],
        ])


def add_tread_lug_box(
    bm: bmesh.types.BMesh,
    cx: float,
    cy_top: float,
    cy_bot: float,
    cz: float,
    sx: float,
    sz: float,
    mat_index: int = 1,
    taper: float = 0.84,
) -> None:
    """Add a beveled trapezoidal outsole traction lug extending down to cy_bot."""
    hx, hz = sx * 0.5, sz * 0.5
    hx_b, hz_b = hx * taper, hz * taper
    pts_top = [
        bm.verts.new((cx - hx, cy_top, cz - hz)),
        bm.verts.new((cx + hx, cy_top, cz - hz)),
        bm.verts.new((cx + hx, cy_top, cz + hz)),
        bm.verts.new((cx - hx, cy_top, cz + hz)),
    ]
    pts_bot = [
        bm.verts.new((cx - hx_b, cy_bot, cz - hz_b)),
        bm.verts.new((cx + hx_b, cy_bot, cz - hz_b)),
        bm.verts.new((cx + hx_b, cy_bot, cz + hz_b)),
        bm.verts.new((cx - hx_b, cy_bot, cz + hz_b)),
    ]
    faces = [
        pts_top,
        list(reversed(pts_bot)),
        [pts_top[0], pts_top[1], pts_bot[1], pts_bot[0]],
        [pts_top[1], pts_top[2], pts_bot[2], pts_bot[1]],
        [pts_top[2], pts_top[3], pts_bot[3], pts_bot[2]],
        [pts_top[3], pts_top[0], pts_bot[0], pts_bot[3]],
    ]
    for verts in faces:
        try:
            f = bm.faces.new(verts)
            f.material_index = mat_index
            f.smooth = False
        except ValueError:
            pass


def create_sole_mesh_object(name: str, bm: bmesh.types.BMesh, mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mats["midsole"])
    obj.data.materials.append(mats["outsole"])
    obj.data.materials.append(mats["accent"])

    # Normalize top mating plane cleanly to Y = 0.0, centered X=0, centered Z=0
    verts = obj.data.vertices
    if verts:
        max_y = max(v.co.y for v in verts)
        xs = [v.co.x for v in verts]
        zs = [v.co.z for v in verts]
        cx = 0.5 * (min(xs) + max(xs))
        cz = 0.5 * (min(zs) + max(zs))
        span_x = max(0.001, max(xs) - min(xs))
        scale_x = 1.0 / span_x
        for v in verts:
            v.co.x = (v.co.x - cx) * scale_x
            v.co.y = v.co.y - max_y
            v.co.z = (v.co.z - cz) * scale_x
        obj.data.update()

    return obj


def build_flat_sole(mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    # Sculpted low-profile cupsole midsole
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: 0.0,
        y_bot_fn=lambda u, v: -0.074 - 0.005 * (1.0 - abs(v)),
        width_scale_fn=lambda u: 1.0 + 0.015 * math.sin((u + 0.5) * math.pi),
        mat_index=0,
    )
    # Crisp stitched foxing accent collar near top edge
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.014,
        y_bot_fn=lambda u, v: -0.025,
        width_scale_fn=lambda u: 1.018,
        mat_index=2,
        u_min=-0.47,
        u_max=0.47,
    )
    # Solid grip outsole plate
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.072,
        y_bot_fn=lambda u, v: -0.092,
        width_scale_fn=lambda u: 0.99,
        mat_index=1,
    )
    # Minimalist tread bars
    for i in range(9):
        cx = -0.38 + i * 0.095
        z_mid = sole_centerline_z_offset(cx)
        hw = sole_half_width(cx) * 0.72
        add_tread_lug_box(bm, cx, -0.090, -0.100, z_mid, 0.042, hw * 1.65, mat_index=1)
    return create_sole_mesh_object("Sole_Flat_Classic", bm, mats)


def build_platform_sole(mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    # Upper cupsole rim + deep platform block
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: 0.0,
        y_bot_fn=lambda u, v: -0.138,
        width_scale_fn=lambda u: 1.02 + 0.02 * math.sin((u + 0.5) * math.pi),
        mat_index=0,
    )
    # Recessed pinstripe midsole band
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.056,
        y_bot_fn=lambda u, v: -0.072,
        width_scale_fn=lambda u: 1.036,
        mat_index=2,
        u_min=-0.48,
        u_max=0.48,
    )
    # Thick platform outsole base + micro-ribs
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.136,
        y_bot_fn=lambda u, v: -0.158,
        width_scale_fn=lambda u: 1.015,
        mat_index=1,
    )
    for i in range(11):
        cx = -0.40 + i * 0.080
        z_mid = sole_centerline_z_offset(cx)
        hw = sole_half_width(cx) * 0.78
        add_tread_lug_box(bm, cx, -0.156, -0.170, z_mid, 0.036, hw * 1.7, mat_index=1)
    return create_sole_mesh_object("Sole_Platform", bm, mats)


def build_chunky_sole(mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    # Sculpted organic wavy oversized midsole
    def chunky_width(u: float) -> float:
        t = u + 0.5
        wave = 0.045 * math.sin(t * math.pi * 3.0) ** 2
        return 1.04 + wave

    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: 0.0,
        y_bot_fn=lambda u, v: -0.148 - 0.018 * math.exp(-((u + 0.30) / 0.16) ** 2),
        width_scale_fn=chunky_width,
        mat_index=0,
    )
    # Heel & midfoot stabilizer insert
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.038,
        y_bot_fn=lambda u, v: -0.090,
        width_scale_fn=lambda u: 1.075,
        mat_index=2,
        u_min=-0.44,
        u_max=-0.10,
    )
    # Deep sculpted lugged outsole plate
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.146,
        y_bot_fn=lambda u, v: -0.168,
        width_scale_fn=lambda u: 1.03,
        mat_index=1,
    )
    # Twin rows of aggressive trail lugs
    for i in range(10):
        cx = -0.40 + i * 0.088
        z_mid = sole_centerline_z_offset(cx)
        hw = sole_half_width(cx) * 0.65
        for side in (-1.0, 1.0):
            add_tread_lug_box(
                bm, cx, -0.166, -0.198, z_mid + side * hw * 0.58, 0.056, hw * 0.72, mat_index=1, taper=0.72
            )
    return create_sole_mesh_object("Sole_Chunky_Lugged", bm, mats)


def build_runner_sole(mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    # Sleek tapered EVA performance runner sole (higher cushioned heel, tapered nimble toe)
    def runner_bot_y(u: float, v: float) -> float:
        t = max(0.0, min(1.0, u + 0.5))
        depth = 0.132 - 0.054 * (t ** 1.15)
        sculpt = 0.012 * abs(v) * math.sin(t * math.pi)
        return -(depth - sculpt)

    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: 0.0,
        y_bot_fn=runner_bot_y,
        width_scale_fn=lambda u: 1.02 + 0.03 * math.exp(-((u + 0.25) / 0.20) ** 2),
        mat_index=0,
    )
    # Aerodynamic speed channel stripe along midfoot/heel
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.042,
        y_bot_fn=lambda u, v: -0.068,
        width_scale_fn=lambda u: 1.045,
        mat_index=2,
        u_min=-0.46,
        u_max=0.14,
    )
    # Traction outsole layer + segmented pods
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: runner_bot_y(u, v) + 0.004,
        y_bot_fn=lambda u, v: runner_bot_y(u, v) - 0.014,
        width_scale_fn=lambda u: 1.00,
        mat_index=1,
    )
    for i in range(8):
        cx = -0.36 + i * 0.102
        y_base = runner_bot_y(cx, 0.0) - 0.012
        z_mid = sole_centerline_z_offset(cx)
        hw = sole_half_width(cx) * 0.72
        add_tread_lug_box(bm, cx, y_base, y_base - 0.010, z_mid, 0.050, hw * 1.5, mat_index=1, taper=0.80)
    return create_sole_mesh_object("Sole_Runner_Spring", bm, mats)


def build_wedge_sole(mats: Dict[str, bpy.types.Material]) -> bpy.types.Object:
    bm = bmesh.new()
    # Dramatic sculpted wedge ramp from elevated heel (-0.21) to refined toe (-0.065)
    def wedge_bot_y(u: float, v: float) -> float:
        t = max(0.0, min(1.0, u + 0.5))
        slope = 0.205 * (1.0 - t) + 0.068 * t
        arch_lift = 0.016 * math.exp(-((t - 0.44) / 0.14) ** 2)
        return -(slope - arch_lift)

    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: 0.0,
        y_bot_fn=wedge_bot_y,
        width_scale_fn=lambda u: 1.01,
        mat_index=0,
    )
    # Sculpted champagne bevel collar at upper rim
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: -0.012,
        y_bot_fn=lambda u, v: -0.026,
        width_scale_fn=lambda u: 1.022,
        mat_index=2,
        u_min=-0.47,
        u_max=0.45,
    )
    # Outsole grip layer
    add_extruded_footprint_band(
        bm,
        y_top_fn=lambda u, v: wedge_bot_y(u, v) + 0.005,
        y_bot_fn=lambda u, v: wedge_bot_y(u, v) - 0.014,
        width_scale_fn=lambda u: 0.99,
        mat_index=1,
    )
    return create_sole_mesh_object("Sole_Wedge_Heel", bm, mats)


SOLE_DEFS = [
    {
        "slug": "flat",
        "name": "Flat Classic",
        "builder": build_flat_sole,
        "height_ratio": 0.10,
        "description": "Low-profile cupsole with stitched foxing collar and herringbone tread.",
        "compatible_categories": ["sneaker", "sneakers", "casual", "sport"],
    },
    {
        "slug": "platform",
        "name": "Platform",
        "builder": build_platform_sole,
        "height_ratio": 0.17,
        "description": "Balanced elevated cupsole platform with pinstripe sidewall band.",
        "compatible_categories": ["sneaker", "sneakers", "casual", "sport"],
    },
    {
        "slug": "chunky",
        "name": "Chunky (Lugged)",
        "builder": build_chunky_sole,
        "height_ratio": 0.20,
        "description": "Sculpted maximalist midsole with heel stabilizer and deep traction lugs.",
        "compatible_categories": ["sneaker", "sneakers", "casual", "sport"],
    },
    {
        "slug": "runner",
        "name": "Runner Spring",
        "builder": build_runner_sole,
        "height_ratio": 0.15,
        "description": "Tapered responsive EVA running sole with aerodynamic speed channel.",
        "compatible_categories": ["sneaker", "sneakers", "casual", "sport"],
    },
    {
        "slug": "wedge",
        "name": "Wedge Heel",
        "builder": build_wedge_sole,
        "height_ratio": 0.22,
        "description": "Graduated heel-to-toe wedge lift with sculpted arch contour.",
        "compatible_categories": ["sneaker", "sneakers", "casual", "sport", "wedge"],
    },
]


def render_sole_preview(obj: bpy.types.Object, slug: str) -> Path:
    """Render a clean 320x240 transparent isometric sole thumbnail."""
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 320
    scene.render.resolution_y = 240
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    world = bpy.data.worlds.new("Sole_Preview_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.58, 0.59, 0.62, 1.0)
        bg.inputs["Strength"].default_value = 0.38

    def add_light(name: str, loc: Tuple[float, float, float], energy: float, size: float, col: Tuple[float, float, float]):
        ldata = bpy.data.lights.new(name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = col
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        direction = Vector((0.0, -0.075, 0.0)) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lobj)

    add_light("Key", (0.85, 0.85, 1.05), 34.0, 0.8, (1.0, 0.98, 0.94))
    add_light("Fill", (-1.05, 0.35, 0.95), 14.0, 1.2, (0.85, 0.90, 1.0))
    add_light("Rim", (-0.25, 0.35, -1.05), 26.0, 0.7, (1.0, 0.95, 0.86))
    add_light("UnderBounce", (0.15, -0.85, 0.65), 14.0, 1.1, (0.94, 0.94, 0.96))

    from mathutils import Matrix

    cam_data = bpy.data.cameras.new("SoleCam")
    cam_data.type = "PERSP"
    cam_data.lens = 40.0
    cam_obj = bpy.data.objects.new("SoleCam", cam_data)
    cam_loc = Vector((0.45, -0.34, 1.38))
    cam_target = Vector((0.0, -0.075, 0.0))
    forward = (cam_target - cam_loc).normalized()
    world_up = Vector((0.0, 1.0, 0.0))
    right = forward.cross(world_up).normalized()
    cam_up = right.cross(forward).normalized()
    rot_mat = Matrix((right, cam_up, -forward)).transposed()
    cam_obj.location = cam_loc
    cam_obj.rotation_euler = rot_mat.to_euler()
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    out_png = PREVIEWS_DIR / f"{slug}.png"
    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    return out_png


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)

    manifest_entries: List[Dict[str, object]] = []
    for sdef in SOLE_DEFS:
        slug = str(sdef["slug"])
        reset_scene()
        mats = create_material_library()
        obj = sdef["builder"](mats)

        blend_path = SOURCES_DIR / f"{slug}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        glb_path = OUT_DIR / f"{slug}.glb"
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

        preview_png = render_sole_preview(obj, slug)
        tris = sum(max(1, len(p.vertices) - 2) for p in obj.data.polygons)
        size_kb = round(glb_path.stat().st_size / 1024.0, 2)
        print(f"[SOLE BUILT] {slug}: tris={tris}, size={size_kb} KB, png={preview_png.name}")

        manifest_entries.append(
            {
                "slug": slug,
                "name": sdef["name"],
                "glb_url": f"/static/models/soles/{slug}.glb",
                "preview_url": f"/static/models/soles/previews/{slug}.png",
                "height_ratio": sdef["height_ratio"],
                "description": sdef["description"],
                "compatible_categories": sdef["compatible_categories"],
            }
        )

    manifest_payload = {
        "version": 1,
        "coordinate_frame": {
            "length_axis": "+X",
            "width_axis": "Z",
            "top_mating_y": 0.0,
            "export_yup": False,
        },
        "soles": manifest_entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest_payload, indent=2), encoding="utf-8")
    print(f"[SOLE MANIFEST] Wrote {MANIFEST_PATH} ({len(manifest_entries)} soles)")


if __name__ == "__main__":
    main()

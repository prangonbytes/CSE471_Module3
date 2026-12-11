"""
VAYELLE — Blender 5.3 On-Foot Lifestyle Template Renderer
Generates 6 calibrated editorial lifestyle/foot-wearing background scenes
(3 Men's + 3 Women's, 1280x800 JPG) in app/static/images/on_foot/
and prints exact normalized anchor coordinates for shoe compositing.

Run via:
  "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --python scripts/generate_on_foot_templates.py
"""
import math
import os
import json
import bpy
import bmesh
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
OUT_DIR = os.path.join(PROJECT_ROOT, "app", "static", "images", "on_foot")
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_bsdf_input(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return


def make_principled_mat(name, base_color, roughness=0.5, metallic=0.0, subsurface=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if subsurface > 0:
        set_bsdf_input(bsdf, ["Subsurface Weight", "Subsurface"], subsurface)
        set_bsdf_input(bsdf, ["Subsurface Scale"], 0.015)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def add_procedural_bump(nt, bsdf, scale=80.0, strength=0.06, noise_type="NOISE", detail=4.0):
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.005

    if noise_type == "WAVE":
        tex = nt.nodes.new("ShaderNodeTexWave")
        tex.wave_type = "BANDS"
        tex.bands_direction = "Z"
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Distortion"].default_value = 0.6
        nt.links.new(tex_coord.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
    else:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = detail
        tex.inputs["Roughness"].default_value = 0.6
        nt.links.new(tex_coord.outputs["Object"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])

    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return tex


def make_skin_material(tone=(0.68, 0.47, 0.36, 1.0)):
    mat, nt, bsdf = make_principled_mat("SkinMat", tone, roughness=0.46, subsurface=0.18)
    add_procedural_bump(nt, bsdf, scale=140.0, strength=0.018, detail=3.0)
    return mat


def make_fabric_material(name, color_a, color_b, roughness=0.86, weave_scale=620.0, bump_strength=0.045):
    mat, nt, bsdf = make_principled_mat(name, color_a, roughness=roughness)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = weave_scale * 0.35
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.7
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = weave_scale
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = 0.3
    mix.inputs[6].default_value = color_a
    mix.inputs[7].default_value = color_b
    nt.links.new(tex_coord.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.0025
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_sock_material(color=(0.93, 0.92, 0.89, 1.0)):
    mat, nt, bsdf = make_principled_mat("SockMat", color, roughness=0.90)
    add_procedural_bump(nt, bsdf, scale=220.0, strength=0.06, noise_type="WAVE")
    return mat


def make_floor_material(style):
    if style == "urban_concrete":
        mat, nt, bsdf = make_principled_mat("ConcreteFloor", (0.28, 0.29, 0.30, 1.0), roughness=0.78)
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        n1 = nt.nodes.new("ShaderNodeTexNoise")
        n1.inputs["Scale"].default_value = 9.0
        n1.inputs["Detail"].default_value = 10.0
        n1.inputs["Roughness"].default_value = 0.72
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.30
        ramp.color_ramp.elements[0].color = (0.21, 0.22, 0.23, 1.0)
        ramp.color_ramp.elements[1].position = 0.76
        ramp.color_ramp.elements[1].color = (0.37, 0.38, 0.39, 1.0)
        nt.links.new(tex_coord.outputs["Object"], n1.inputs["Vector"])
        nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.16
        bump.inputs["Distance"].default_value = 0.007
        nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    if style == "travertine":
        mat, nt, bsdf = make_principled_mat("TravertineFloor", (0.64, 0.58, 0.50, 1.0), roughness=0.50)
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.inputs["Scale"].default_value = 3.2
        brick.inputs["Mortar Size"].default_value = 0.012
        brick.inputs["Mortar Smooth"].default_value = 0.3
        brick.inputs["Color1"].default_value = (0.67, 0.61, 0.53, 1.0)
        brick.inputs["Color2"].default_value = (0.60, 0.54, 0.46, 1.0)
        brick.inputs["Mortar"].default_value = (0.45, 0.40, 0.34, 1.0)
        nt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.08
        bump.inputs["Distance"].default_value = 0.004
        nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    if style == "oak_gallery":
        mat, nt, bsdf = make_principled_mat("OakGallery", (0.42, 0.30, 0.20, 1.0), roughness=0.42)
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.inputs["Scale"].default_value = 4.5
        brick.inputs["Row Height"].default_value = 0.22
        brick.inputs["Brick Width"].default_value = 1.6
        brick.inputs["Mortar Size"].default_value = 0.008
        brick.inputs["Color1"].default_value = (0.44, 0.32, 0.21, 1.0)
        brick.inputs["Color2"].default_value = (0.37, 0.26, 0.17, 1.0)
        brick.inputs["Mortar"].default_value = (0.20, 0.14, 0.09, 1.0)
        nt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.06
        bump.inputs["Distance"].default_value = 0.003
        nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    if style == "studio_gray":
        mat, _, _ = make_principled_mat("StudioGray", (0.62, 0.63, 0.66, 1.0), roughness=0.68)
        return mat

    # Warm ivory studio cyclorama
    mat, _, _ = make_principled_mat("StudioIvory", (0.76, 0.72, 0.66, 1.0), roughness=0.66)
    return mat


def create_lofted_tube(name, sections, segments=28, cap_top=True, cap_bottom=True):
    """
    Create a smooth organic lofted mesh from ring definitions:
    sections = [(cx, cy, cz, rx, ry, tilt_y_deg), ...]
    """
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for cx, cy, cz, rx, ry, tilt in sections:
        rad = math.radians(tilt)
        ring = []
        for i in range(segments):
            theta = 2.0 * math.pi * i / segments
            lx = rx * math.cos(theta)
            ly = ry * math.sin(theta)
            # Tilt slightly forward/back in X-Z plane
            wx = cx + lx * math.cos(rad)
            wz = cz - lx * math.sin(rad)
            wy = cy + ly
            ring.append(bm.verts.new((wx, wy, wz)))
        rings.append(ring)

    bm.verts.ensure_lookup_table()
    for r_idx in range(len(rings) - 1):
        r0 = rings[r_idx]
        r1 = rings[r_idx + 1]
        for i in range(segments):
            ni = (i + 1) % segments
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    if cap_bottom and rings:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top and rings:
        bm.faces.new(rings[-1])

    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    return obj


def build_cyclorama_floor(mat, is_studio=True, wall_mat=None):
    # Main ground plane
    bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "GroundFloor"
    floor.data.materials.append(mat)

    if is_studio:
        # Seamless curved backdrop behind (-Y/+Y depending on camera)
        mesh = bpy.data.meshes.new("BackdropCurve")
        bm = bmesh.new()
        steps = 24
        width = 5.0
        for s in range(steps + 1):
            t = s / steps
            angle = t * (math.pi * 0.5)
            y = 1.1 + math.sin(angle) * 0.85
            z = 0.85 - math.cos(angle) * 0.85
            v1 = bm.verts.new((-width * 0.5, y, z))
            v2 = bm.verts.new((width * 0.5, y, z))
            if s > 0:
                pass
        # Simpler: build vertical backdrop strip blended with floor
        bm.free()
        bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0.0, 1.4, 1.5), rotation=(math.radians(90), 0, 0))
        wall = bpy.context.active_object
        wall.name = "BackdropWall"
        wall.data.materials.append(wall_mat or mat)
    else:
        # Architectural curb / baseboard detail in background for depth
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 1.25, 0.14))
        curb = bpy.context.active_object
        curb.scale = (5.0, 0.24, 0.28)
        curb_mat, _, _ = make_principled_mat("BgWall", (0.36, 0.35, 0.33, 1.0), roughness=0.8)
        curb.data.materials.append(wall_mat or curb_mat)

        bpy.ops.mesh.primitive_plane_add(size=6.0, location=(0.0, 1.45, 1.4), rotation=(math.radians(90), 0, 0))
        bg = bpy.context.active_object
        bg_mat, _, _ = make_principled_mat("BgPlaster", (0.62, 0.59, 0.55, 1.0), roughness=0.88)
        bg.data.materials.append(wall_mat or bg_mat)


def build_human_leg_assembly(gender, trouser_mat, sock_mat, skin_mat, show_sock=True, trouser_hem_z=0.19):
    """
    Constructs a natural lower leg/ankle descending from upper-left toward
    the calibrated shoe collar zone at (x=-0.055, y=0.0, z=0.055).
    Also adds a subtle back-foot silhouette slightly behind in depth for editorial balance.
    """
    if gender == "men":
        # Masculine proportions: sculpted ankle curving into heel/instep + tailored trouser cuff
        leg_sections = [
            (-0.025, 0.0, 0.024, 0.056, 0.032, -16),
            (-0.045, 0.0, 0.055, 0.044, 0.033, -9),
            (-0.060, 0.0, 0.110, 0.042, 0.036, -5),
            (-0.072, 0.0, 0.175, 0.048, 0.043, -4),
            (-0.085, 0.0, 0.245, 0.056, 0.051, -4),
            (-0.105, 0.0, 0.360, 0.066, 0.062, -5),
            (-0.130, 0.0, 0.520, 0.072, 0.068, -6),
        ]
        trouser_sections = [
            (-0.070, 0.0, trouser_hem_z,        0.066, 0.060, -4),
            (-0.073, 0.0, trouser_hem_z + 0.025, 0.070, 0.064, -4),
            (-0.090, 0.0, trouser_hem_z + 0.095, 0.081, 0.075, -4),
            (-0.112, 0.0, trouser_hem_z + 0.200, 0.091, 0.085, -5),
            (-0.142, 0.0, trouser_hem_z + 0.360, 0.101, 0.094, -6),
        ]
    else:
        # Women's proportions: slender sculpted ankle curving gracefully into instep
        leg_sections = [
            (-0.022, 0.0, 0.024, 0.048, 0.027, -18),
            (-0.042, 0.0, 0.055, 0.035, 0.027, -10),
            (-0.058, 0.0, 0.112, 0.034, 0.029, -5),
            (-0.070, 0.0, 0.180, 0.039, 0.035, -4),
            (-0.084, 0.0, 0.265, 0.047, 0.044, -4),
            (-0.104, 0.0, 0.380, 0.056, 0.053, -5),
            (-0.128, 0.0, 0.530, 0.061, 0.058, -6),
        ]
        trouser_sections = [
            (-0.078, 0.0, trouser_hem_z,        0.064, 0.058, -4),
            (-0.082, 0.0, trouser_hem_z + 0.022, 0.067, 0.061, -4),
            (-0.098, 0.0, trouser_hem_z + 0.110, 0.077, 0.071, -5),
            (-0.124, 0.0, trouser_hem_z + 0.250, 0.089, 0.083, -6),
            (-0.148, 0.0, trouser_hem_z + 0.380, 0.097, 0.091, -6),
        ]

    leg = create_lofted_tube("ForegroundLeg", leg_sections, segments=32)
    leg.data.materials.append(skin_mat)

    if show_sock:
        if gender == "men":
            sock_sections = [
                (-0.025, 0.0, 0.023, 0.058, 0.034, -16),
                (-0.046, 0.0, 0.055, 0.046, 0.035, -9),
                (-0.061, 0.0, 0.112, 0.044, 0.038, -5),
                (-0.071, 0.0, 0.172, 0.049, 0.044, -4),
                (-0.075, 0.0, 0.195, 0.051, 0.046, -4),
            ]
        else:
            sock_sections = [
                (-0.023, 0.0, 0.023, 0.050, 0.029, -18),
                (-0.044, 0.0, 0.055, 0.037, 0.029, -10),
                (-0.059, 0.0, 0.110, 0.036, 0.031, -5),
            ]
        sock = create_lofted_tube("AnkleSock", sock_sections, segments=32)
        sock.data.materials.append(sock_mat)

    # Trouser cuff / wide hem
    trouser = create_lofted_tube("TrouserLeg", trouser_sections, segments=32, cap_bottom=False)
    trouser.data.materials.append(trouser_mat)
    # Give trouser cuff realistic fabric thickness with Solidify
    sol = trouser.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.0045
    sol.offset = 1.0

    # Softly blurred far/background leg hint for natural walking-stance realism
    bg_sections = [
        (x - 0.17, y + 0.15, z + 0.02, rx * 0.96, ry * 0.96, tilt)
        for (x, y, z, rx, ry, tilt) in trouser_sections
    ]
    bg_trouser = create_lofted_tube("BackgroundTrouserLeg", bg_sections, segments=24, cap_bottom=False)
    bg_trouser.data.materials.append(trouser_mat)
    bg_sol = bg_trouser.modifiers.new("Solidify", "SOLIDIFY")
    bg_sol.thickness = 0.004
    bg_sol.offset = 1.0


def setup_camera_and_lighting(scene_spec):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 800
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 92

    # Filmic / AgX balanced editorial exposure
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = -0.35

    # EEVEE soft shadows
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 48

    # World ambient sky
    world = bpy.data.worlds.new("EditorialWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = scene_spec["world_color"]
        bg.inputs["Strength"].default_value = scene_spec["world_strength"]

    # Camera positioned at low editorial 3/4-side angle matching VAYELLE shoe capture
    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 52.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 0.92
    cam_data.dof.aperture_fstop = 4.2
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_pos = Vector(scene_spec["cam_pos"])
    target = Vector(scene_spec["cam_target"])
    cam_obj.location = cam_pos
    direction = (target - cam_pos).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # Key light from upper-left-front (matching VAYELLE 3D viewer key light)
    key_data = bpy.data.lights.new("KeyLight", type="AREA")
    key_data.energy = scene_spec["key_energy"]
    key_data.size = 0.9
    key_data.color = scene_spec["key_color"]
    key_obj = bpy.data.objects.new("KeyLight", key_data)
    bpy.context.collection.objects.link(key_obj)
    key_obj.location = (-0.7, -0.95, 1.15)
    key_obj.rotation_euler = (Vector((0.0, 0.0, 0.08)) - key_obj.location).normalized().to_track_quat("-Z", "Y").to_euler()

    # Soft cool fill light
    fill_data = bpy.data.lights.new("FillLight", type="AREA")
    fill_data.energy = scene_spec["fill_energy"]
    fill_data.size = 1.6
    fill_data.color = (0.88, 0.93, 1.0)
    fill_obj = bpy.data.objects.new("FillLight", fill_data)
    bpy.context.collection.objects.link(fill_obj)
    fill_obj.location = (0.95, -0.75, 0.75)
    fill_obj.rotation_euler = (Vector((0.0, 0.0, 0.08)) - fill_obj.location).normalized().to_track_quat("-Z", "Y").to_euler()

    # Warm rim light from behind-right
    rim_data = bpy.data.lights.new("RimLight", type="AREA")
    rim_data.energy = scene_spec["rim_energy"]
    rim_data.size = 1.1
    rim_data.color = (1.0, 0.96, 0.89)
    rim_obj = bpy.data.objects.new("RimLight", rim_data)
    bpy.context.collection.objects.link(rim_obj)
    rim_obj.location = (0.55, 0.85, 0.95)
    rim_obj.rotation_euler = (Vector((0.0, 0.0, 0.12)) - rim_obj.location).normalized().to_track_quat("-Z", "Y").to_euler()

    return cam_obj


TEMPLATES = [
    # ── MEN'S TEMPLATES ─────────────────────────────────────────────
    {
        "id": "mens_urban_street",
        "filename": "mens_urban_street.jpg",
        "gender": "men",
        "floor_style": "urban_concrete",
        "is_studio": False,
        "trouser_color_a": (0.09, 0.13, 0.22, 1.0),
        "trouser_color_b": (0.14, 0.19, 0.30, 1.0),
        "sock_color": (0.92, 0.91, 0.88, 1.0),
        "skin_tone": (0.64, 0.44, 0.33, 1.0),
        "show_sock": True,
        "trouser_hem_z": 0.185,
        "cam_pos": (0.06, -0.92, 0.22),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.76, 0.81, 0.88, 1.0),
        "world_strength": 0.75,
        "key_energy": 68.0,
        "key_color": (1.0, 0.97, 0.92),
        "fill_energy": 22.0,
        "rim_energy": 28.0,
    },
    {
        "id": "mens_editorial_studio",
        "filename": "mens_editorial_studio.jpg",
        "gender": "men",
        "floor_style": "studio_gray",
        "is_studio": True,
        "trouser_color_a": (0.14, 0.14, 0.16, 1.0),
        "trouser_color_b": (0.19, 0.19, 0.22, 1.0),
        "sock_color": (0.18, 0.18, 0.20, 1.0),
        "skin_tone": (0.66, 0.46, 0.35, 1.0),
        "show_sock": True,
        "trouser_hem_z": 0.195,
        "cam_pos": (0.05, -0.90, 0.21),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.85, 0.86, 0.88, 1.0),
        "world_strength": 0.90,
        "key_energy": 64.0,
        "key_color": (1.0, 0.99, 0.97),
        "fill_energy": 28.0,
        "rim_energy": 26.0,
    },
    {
        "id": "mens_courtyard_minimal",
        "filename": "mens_courtyard_minimal.jpg",
        "gender": "men",
        "floor_style": "travertine",
        "is_studio": False,
        "trouser_color_a": (0.52, 0.45, 0.36, 1.0),
        "trouser_color_b": (0.58, 0.50, 0.40, 1.0),
        "sock_color": (0.94, 0.92, 0.88, 1.0),
        "skin_tone": (0.60, 0.40, 0.29, 1.0),
        "show_sock": True,
        "trouser_hem_z": 0.185,
        "cam_pos": (0.06, -0.92, 0.22),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.92, 0.88, 0.82, 1.0),
        "world_strength": 0.85,
        "key_energy": 72.0,
        "key_color": (1.0, 0.95, 0.88),
        "fill_energy": 24.0,
        "rim_energy": 30.0,
    },
    # ── WOMEN'S TEMPLATES ───────────────────────────────────────────
    {
        "id": "womens_editorial_studio",
        "filename": "womens_editorial_studio.jpg",
        "gender": "women",
        "floor_style": "studio_ivory",
        "is_studio": True,
        "trouser_color_a": (0.88, 0.85, 0.79, 1.0),
        "trouser_color_b": (0.92, 0.89, 0.84, 1.0),
        "sock_color": (0.96, 0.95, 0.93, 1.0),
        "skin_tone": (0.71, 0.51, 0.40, 1.0),
        "show_sock": False,
        "trouser_hem_z": 0.225,
        "cam_pos": (0.05, -0.90, 0.21),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.92, 0.90, 0.86, 1.0),
        "world_strength": 0.95,
        "key_energy": 62.0,
        "key_color": (1.0, 0.98, 0.95),
        "fill_energy": 28.0,
        "rim_energy": 24.0,
    },
    {
        "id": "womens_city_walkway",
        "filename": "womens_city_walkway.jpg",
        "gender": "women",
        "floor_style": "urban_concrete",
        "is_studio": False,
        "trouser_color_a": (0.28, 0.40, 0.56, 1.0),
        "trouser_color_b": (0.36, 0.49, 0.65, 1.0),
        "sock_color": (0.96, 0.95, 0.93, 1.0),
        "skin_tone": (0.69, 0.49, 0.38, 1.0),
        "show_sock": False,
        "trouser_hem_z": 0.215,
        "cam_pos": (0.06, -0.92, 0.22),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.80, 0.84, 0.90, 1.0),
        "world_strength": 0.80,
        "key_energy": 68.0,
        "key_color": (1.0, 0.97, 0.92),
        "fill_energy": 24.0,
        "rim_energy": 28.0,
    },
    {
        "id": "womens_gallery_lounge",
        "filename": "womens_gallery_lounge.jpg",
        "gender": "women",
        "floor_style": "oak_gallery",
        "is_studio": False,
        "trouser_color_a": (0.48, 0.40, 0.32, 1.0),
        "trouser_color_b": (0.55, 0.46, 0.38, 1.0),
        "sock_color": (0.96, 0.95, 0.93, 1.0),
        "skin_tone": (0.65, 0.45, 0.34, 1.0),
        "show_sock": False,
        "trouser_hem_z": 0.225,
        "cam_pos": (0.06, -0.92, 0.22),
        "cam_target": (0.02, 0.0, 0.145),
        "world_color": (0.90, 0.86, 0.80, 1.0),
        "world_strength": 0.82,
        "key_energy": 66.0,
        "key_color": (1.0, 0.95, 0.87),
        "fill_energy": 25.0,
        "rim_energy": 28.0,
    },
]


def main():
    calibration = {}
    for spec in TEMPLATES:
        clear_scene()
        floor_mat = make_floor_material(spec["floor_style"])
        build_cyclorama_floor(floor_mat, is_studio=spec["is_studio"])

        trouser_mat = make_fabric_material(
            "TrouserMat",
            spec["trouser_color_a"],
            spec["trouser_color_b"],
            roughness=0.86,
            weave_scale=620.0,
        )
        sock_mat = make_sock_material(spec["sock_color"])
        skin_mat = make_skin_material(spec["skin_tone"])

        build_human_leg_assembly(
            gender=spec["gender"],
            trouser_mat=trouser_mat,
            sock_mat=sock_mat,
            skin_mat=skin_mat,
            show_sock=spec["show_sock"],
            trouser_hem_z=spec["trouser_hem_z"],
        )

        cam_obj = setup_camera_and_lighting(spec)
        scene = bpy.context.scene
        out_path = os.path.join(OUT_DIR, spec["filename"])
        scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)

        # Project calibrated world anchors into normalized 2D image coordinates (top-left origin)
        ankle_world = Vector((-0.045, 0.0, 0.032))
        ground_world = Vector((0.025, 0.0, 0.0))
        toe_world = Vector((0.165, 0.0, 0.0))
        ankle_ndc = world_to_camera_view(scene, cam_obj, ankle_world)
        ground_ndc = world_to_camera_view(scene, cam_obj, ground_world)
        toe_ndc = world_to_camera_view(scene, cam_obj, toe_world)

        calibration[spec["id"]] = {
            "ankle_x": round(float(ankle_ndc.x), 4),
            "ankle_y": round(float(1.0 - ankle_ndc.y), 4),
            "ground_x": round(float(ground_ndc.x), 4),
            "ground_y": round(float(1.0 - ground_ndc.y), 4),
            "toe_x": round(float(toe_ndc.x), 4),
            "toe_y": round(float(1.0 - toe_ndc.y), 4),
        }
        print(f"RENDERED {spec['filename']} -> {calibration[spec['id']]}")

    print("CALIBRATION_JSON=" + json.dumps(calibration))


if __name__ == "__main__":
    main()

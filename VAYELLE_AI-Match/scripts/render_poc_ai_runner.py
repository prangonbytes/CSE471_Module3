"""
VAYELLE — Stage 2 & 3 Blender 5.3 Renderer for Men's & Women's AI Lifestyle PoC
Reads ctar0403_shoe.glb (read-only), aligns foreground & rear shoes to measured
landmarks of scene_raw.jpg, applies photographic outdoor lighting + procedural
leather/rubber micro-texture + AO crevice shading, and exports:
  - shoe_render.png (RGBA 1600x1000 with holdout ankle openings)
  - shadow_ground_raw.png (1600x1000 ground contact & directional shadow)
  - collar_ankle_mask.png (RGBA 1600x1000 ankle proxy mask for collar-on-sock shadow)
  - 6 occlusion-exact component masks:
      upper.png, sole.png, laces.png, side_panel_outer.png, toe_cap.png, heel_counter.png

Run via:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python scripts/render_poc_ai_runner.py -- --scene men
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python scripts/render_poc_ai_runner.py -- --scene women
"""
import argparse
import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Euler
from bpy_extras.object_utils import world_to_camera_view

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
GLB_PATH = os.path.join(PROJECT_ROOT, "app", "static", "models", "sneaker", "ctar0403_shoe.glb")
POC_AI_ROOT = os.path.join(PROJECT_ROOT, "app", "static", "images", "on_foot_poc_ai")

W, H = 1600, 1000

SCENE_PRESETS = {
    "men": {
        "dir": os.path.join(POC_AI_ROOT, "mens_urban_street"),
        # Foreground leg in mens_urban_street/scene_raw.jpg is LEFT foot (mirror=True); rear is RIGHT (mirror=False)
        "fg_mirror": True,
        "bg_mirror": False,
        "fg_targets": {"toe": (532.0, 842.0), "heel": (1218.0, 742.0), "collar": (1080.0, 560.0)},
        "bg_targets": {"toe": (232.0, 646.0), "heel": (804.0, 592.0), "collar": (686.0, 444.0)},
        "fg_init": ((0.056, -0.237), 21.5, 1.315),
        "bg_init": ((-0.183, 0.176), 19.0, 1.405),
        "fg_ankle": {"lean_x": 0.015, "lean_y": -0.004, "rx": 0.032, "ry": 0.025},
        "bg_ankle": {"lean_x": 0.012, "lean_y": 0.004, "rx": 0.032, "ry": 0.025},
        "cam_pos": (0.0, -1.30, 0.34),
        "cam_target": (0.0, 0.0, 0.14),
        "cam_lens": 48.0,
        "focus_dist": 1.08,
        "sun_loc": (-1.4, -1.0, 1.4),
        "sun_target": (0.25, 0.25, 0.0),
        "sun_energy": 5.4,
        "sun_color": (1.0, 0.95, 0.87),
        "world_strength": 0.28,
        "exposure": -0.32,
    },
    "women": {
        "dir": os.path.join(POC_AI_ROOT, "womens_editorial_studio"),
        "fg_mirror": True,
        "bg_mirror": False,
        "fg_targets": {"toe": (636.0, 850.0), "heel": (1188.0, 766.0), "collar": (1062.0, 612.0)},
        "bg_targets": {"toe": (352.0, 698.0), "heel": (808.0, 628.0), "collar": (694.0, 505.0)},
        "fg_init": ((0.06, -0.22), 26.0, 1.18),
        "bg_init": ((-0.12, 0.16), 20.0, 1.24),
        "fg_ankle": {"lean_x": 0.012, "lean_y": -0.004, "rx": 0.029, "ry": 0.023},
        "bg_ankle": {"lean_x": 0.010, "lean_y": 0.004, "rx": 0.029, "ry": 0.023},
        "cam_pos": (0.0, -1.30, 0.34),
        "cam_target": (0.0, 0.0, 0.14),
        "cam_lens": 48.0,
        "focus_dist": 1.08,
        "sun_loc": (-1.4, -1.0, 1.4),
        "sun_target": (0.25, 0.25, 0.0),
        "sun_energy": 5.2,
        "sun_color": (1.0, 0.96, 0.89),
        "world_strength": 0.30,
        "exposure": -0.30,
    },
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", choices=list(SCENE_PRESETS.keys()), default="men")
    return parser.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_bsdf_input(bsdf, names, value):
    for n in names:
        if n in bsdf.inputs:
            bsdf.inputs[n].default_value = value
            return


def make_holdout_material(name="HoldoutMat"):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    hold = nt.nodes.new("ShaderNodeHoldout")
    nt.links.new(hold.outputs["Holdout"], out.inputs["Surface"])
    return mat


def make_pure_white_emission_material(name="MaskWhiteMat"):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_micro_bump(nt, bsdf, scale=340.0, strength=0.045):
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.0018
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def import_clean_runner(prefix="FG_", shoe_length=0.30):
    """Import ctar0403_shoe.glb, strip PEEL_OFF_* meshes, and apply realistic outdoor leather/rubber shaders."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=GLB_PATH)
    imported = [o for o in bpy.data.objects if o not in before]

    meshes = []
    empties = []
    for o in imported:
        if o.type == "MESH":
            if o.name.startswith("PEEL_OFF_"):
                bpy.data.objects.remove(o, do_unlink=True)
            else:
                meshes.append(o)
        else:
            empties.append(o)

    root = bpy.data.objects.new(prefix + "Root", None)
    bpy.context.collection.objects.link(root)

    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
        o.name = prefix + o.name

    for o in empties:
        bpy.data.objects.remove(o, do_unlink=True)

    bpy.context.view_layer.update()
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for o in meshes:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                min_v[i] = min(min_v[i], w[i])
                max_v[i] = max(max_v[i], w[i])

    length = max_v.x - min_v.x
    scale = shoe_length / max(0.001, length)
    cx = (min_v.x + max_v.x) * 0.5
    cy = (min_v.y + max_v.y) * 0.5
    z_min = min_v.z

    for o in meshes:
        o.location = (
            (o.location.x - cx) * scale,
            (o.location.y - cy) * scale,
            (o.location.z - z_min) * scale,
        )
        o.scale = (o.scale.x * scale, o.scale.y * scale, o.scale.z * scale)

    # Photographic outdoor leather, rubber, and cotton-lace shading with AO + micro-grain
    for o in meshes:
        for slot in o.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            nt = mat.node_tree
            for node in nt.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    if "Eyelets" in mat.name:
                        base_col = (0.74, 0.75, 0.78, 1.0)
                        set_bsdf_input(node, ["Metallic"], 0.85)
                        set_bsdf_input(node, ["Roughness"], 0.28)
                    elif "Sole" in mat.name:
                        base_col = (0.91, 0.89, 0.85, 1.0)
                        set_bsdf_input(node, ["Roughness"], 0.76)
                        add_micro_bump(nt, node, scale=480.0, strength=0.045)
                    elif "Laces" in mat.name:
                        base_col = (0.95, 0.94, 0.91, 1.0)
                        set_bsdf_input(node, ["Roughness"], 0.90)
                        add_micro_bump(nt, node, scale=600.0, strength=0.05)
                    elif "Insole" in mat.name or "Inside" in mat.name:
                        base_col = (0.78, 0.78, 0.79, 1.0)
                        set_bsdf_input(node, ["Roughness"], 0.88)
                    else:
                        # Slightly warm natural white leather matching outdoor sunlight
                        base_col = (0.92, 0.90, 0.87, 1.0)
                        set_bsdf_input(node, ["Roughness"], 0.42)
                        add_micro_bump(nt, node, scale=360.0, strength=0.04)

                    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
                    ao.samples = 16
                    ao.inputs["Distance"].default_value = 0.045
                    ramp = nt.nodes.new("ShaderNodeValToRGB")
                    ramp.color_ramp.elements[0].position = 0.05
                    ramp.color_ramp.elements[0].color = (0.42, 0.41, 0.40, 1.0)
                    ramp.color_ramp.elements[1].position = 0.96
                    ramp.color_ramp.elements[1].color = base_col
                    nt.links.new(ao.outputs["AO"], ramp.inputs["Fac"])
                    nt.links.new(ramp.outputs["Color"], node.inputs["Base Color"])

    return root, meshes


def mirror_runner_left(meshes):
    """Mirror meshes across local Y so outer side faces camera cleanly."""
    for o in meshes:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        o.scale.y *= -1.0
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()


def project_local_point(scene, cam_obj, root, local_pt):
    bpy.context.view_layer.update()
    world_pt = root.matrix_world @ Vector(local_pt)
    ndc = world_to_camera_view(scene, cam_obj, world_pt)
    return (ndc.x * W, (1.0 - ndc.y) * H)


def fit_shoe_to_landmarks(scene, cam_obj, root, targets, init_pos, init_yaw_deg, init_scale):
    local_toe = Vector((-0.148, 0.0, 0.015))
    local_heel = Vector((0.145, 0.0, 0.022))
    local_collar = Vector((0.065, 0.0, 0.112))

    x, y, yaw, sc = init_pos[0], init_pos[1], init_yaw_deg, init_scale

    def loss(tx, ty, tyaw, tsc):
        root.location = (tx, ty, 0.0)
        root.rotation_euler = Euler((0.0, 0.0, math.radians(tyaw)), "XYZ")
        root.scale = (tsc, tsc, tsc)
        pt_t = project_local_point(scene, cam_obj, root, local_toe)
        pt_h = project_local_point(scene, cam_obj, root, local_heel)
        pt_c = project_local_point(scene, cam_obj, root, local_collar)
        e_t = (pt_t[0] - targets["toe"][0]) ** 2 + (pt_t[1] - targets["toe"][1]) ** 2
        e_h = (pt_h[0] - targets["heel"][0]) ** 2 + (pt_h[1] - targets["heel"][1]) ** 2
        e_c = (pt_c[0] - targets["collar"][0]) ** 2 + (pt_c[1] - targets["collar"][1]) ** 2
        return e_t + e_h + 0.65 * e_c

    best = loss(x, y, yaw, sc)
    steps = [
        (0.08, 0.08, 10.0, 0.10),
        (0.03, 0.03, 4.0, 0.04),
        (0.01, 0.01, 1.5, 0.015),
        (0.003, 0.003, 0.5, 0.005),
    ]
    for dx, dy, dyaw, dsc in steps:
        for _ in range(18):
            improved = False
            for cx, cy, cyaw, csc in [
                (x + dx, y, yaw, sc), (x - dx, y, yaw, sc),
                (x, y + dy, yaw, sc), (x, y - dy, yaw, sc),
                (x, y, yaw + dyaw, sc), (x, y, yaw - dyaw, sc),
                (x, y, yaw, sc + dsc), (x, y, yaw, max(0.4, sc - dsc)),
            ]:
                val = loss(cx, cy, cyaw, csc)
                if val < best:
                    best = val
                    x, y, yaw, sc = cx, cy, cyaw, csc
                    improved = True
            if not improved:
                break

    root.location = (x, y, 0.0)
    root.rotation_euler = Euler((0.0, 0.0, math.radians(yaw)), "XYZ")
    root.scale = (sc, sc, sc)
    bpy.context.view_layer.update()
    print(f"FITTED {root.name}: loc=({x:.4f},{y:.4f},0) yaw={yaw:.2f} scale={sc:.4f} rmse={math.sqrt(best/2.65):.2f}px")


def add_holdout_ankle_proxy(name, root, lean_x=0.014, lean_y=0.004, radius_x=0.032, radius_y=0.025):
    bm = bmesh.new()
    segs = 32
    rings = [
        (0.068, 0.084, radius_x * 0.92, radius_y * 0.90),
        (0.075, 0.105, radius_x * 0.95, radius_y * 0.94),
        (0.082, 0.145, radius_x * 1.02, radius_y * 1.00),
        (0.090, 0.260, radius_x * 1.15, radius_y * 1.10),
    ]
    vert_rings = []
    for cx_off, z, rx, ry in rings:
        ring = []
        for i in range(segs):
            th = 2.0 * math.pi * i / segs
            vx = cx_off + rx * math.cos(th) + lean_x * max(0.0, z - 0.07)
            vy = ry * math.sin(th) + lean_y * max(0.0, z - 0.07)
            ring.append(bm.verts.new((vx, vy, z)))
        vert_rings.append(ring)

    bm.verts.ensure_lookup_table()
    for r in range(len(vert_rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((vert_rings[r][i], vert_rings[r][ni], vert_rings[r + 1][ni], vert_rings[r + 1][i]))
    bm.faces.new(list(reversed(vert_rings[0])))
    bm.faces.new(vert_rings[-1])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for p in obj.data.polygons:
        p.use_smooth = True
    obj.parent = root
    return obj


def setup_scene_and_camera(preset):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = W
    scene.render.resolution_y = H
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 48

    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = preset["cam_lens"]
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = preset["focus_dist"]
    cam_data.dof.aperture_fstop = 4.2
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_pos = Vector(preset["cam_pos"])
    target = Vector(preset["cam_target"])
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = (target - cam_pos).normalized().to_track_quat("-Z", "Y").to_euler()

    world = bpy.data.worlds.new("OutdoorWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.70, 0.78, 0.90, 1.0)
        bg.inputs["Strength"].default_value = preset["world_strength"]

    sun_data = bpy.data.lights.new("SunKey", type="SUN")
    sun_data.energy = preset["sun_energy"]
    sun_data.angle = math.radians(4.5)
    sun_data.color = preset["sun_color"]
    sun_obj = bpy.data.objects.new("SunKey", sun_data)
    bpy.context.collection.objects.link(sun_obj)
    sun_obj.location = Vector(preset["sun_loc"])
    sun_obj.rotation_euler = (Vector(preset["sun_target"]) - sun_obj.location).normalized().to_track_quat("-Z", "Y").to_euler()

    bounce_data = bpy.data.lights.new("ConcreteBounce", type="AREA")
    bounce_data.energy = 12.0
    bounce_data.size = 2.4
    bounce_data.color = (0.88, 0.83, 0.75)
    bounce_obj = bpy.data.objects.new("ConcreteBounce", bounce_data)
    bpy.context.collection.objects.link(bounce_obj)
    bounce_obj.location = (0.4, -0.8, 0.08)
    bounce_obj.rotation_euler = (Vector((0.0, 0.0, 0.08)) - bounce_obj.location).normalized().to_track_quat("-Z", "Y").to_euler()

    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = preset["exposure"]

    return scene, cam_obj


def main():
    args = parse_args()
    preset = SCENE_PRESETS[args.scene]
    out_dir = preset["dir"]
    os.makedirs(out_dir, exist_ok=True)

    clear_scene()
    scene, cam_obj = setup_scene_and_camera(preset)

    fg_root, fg_meshes = import_clean_runner("FG_")
    if preset["fg_mirror"]:
        mirror_runner_left(fg_meshes)

    bg_root, bg_meshes = import_clean_runner("BG_")
    if preset["bg_mirror"]:
        mirror_runner_left(bg_meshes)

    fit_shoe_to_landmarks(scene, cam_obj, fg_root, preset["fg_targets"], *preset["fg_init"])
    fit_shoe_to_landmarks(scene, cam_obj, bg_root, preset["bg_targets"], *preset["bg_init"])

    holdout_mat = make_holdout_material("HoldoutAnkleMat")
    fg_a = preset["fg_ankle"]
    bg_a = preset["bg_ankle"]
    fg_ankle = add_holdout_ankle_proxy("FG_AnkleHoldout", fg_root, fg_a["lean_x"], fg_a["lean_y"], fg_a["rx"], fg_a["ry"])
    bg_ankle = add_holdout_ankle_proxy("BG_AnkleHoldout", bg_root, bg_a["lean_x"], bg_a["lean_y"], bg_a["rx"], bg_a["ry"])
    fg_ankle.data.materials.append(holdout_mat)
    bg_ankle.data.materials.append(holdout_mat)

    # 1. Render shoe_render.png
    scene.render.filepath = os.path.join(out_dir, "shoe_render.png")
    bpy.ops.render.render(write_still=True)

    # 2. Render shadow_ground_raw.png (hide holdout cylinders so socks/sky never darken)
    fg_ankle.hide_render = True
    bg_ankle.hide_render = True
    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, -0.0004))
    ground = bpy.context.active_object
    ground.name = "ShadowPlane"
    ground_mat = bpy.data.materials.new("ShadowPlaneMat")
    ground_mat.use_nodes = True
    for n in ground_mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            set_bsdf_input(n, ["Base Color"], (1.0, 1.0, 1.0, 1.0))
            set_bsdf_input(n, ["Roughness"], 1.0)
    ground.data.materials.append(ground_mat)

    scene.render.film_transparent = False
    scene.render.filepath = os.path.join(out_dir, "shadow_ground_raw.png")
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(ground, do_unlink=True)
    fg_ankle.hide_render = False
    bg_ankle.hide_render = False

    # 3. Render collar_ankle_mask.png
    white_mat = make_pure_white_emission_material("MaskWhiteMat")
    all_shoe_meshes = fg_meshes + bg_meshes
    for o in all_shoe_meshes:
        o.data.materials.clear()
        o.data.materials.append(holdout_mat)
    fg_ankle.data.materials.clear()
    fg_ankle.data.materials.append(white_mat)
    bg_ankle.data.materials.clear()
    bg_ankle.data.materials.append(white_mat)

    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = 0.0
    scene.render.filepath = os.path.join(out_dir, "collar_ankle_mask.png")
    bpy.ops.render.render(write_still=True)

    # Restore ankle proxies to Holdout for the 6 component masks
    fg_ankle.data.materials.clear()
    fg_ankle.data.materials.append(holdout_mat)
    bg_ankle.data.materials.clear()
    bg_ankle.data.materials.append(holdout_mat)

    # 4. Render 6 occlusion-exact component masks
    mask_groups = {
        "upper": ["Upper_Body", "Side_Panel_Outer", "Side_Panel_Inner", "Toe_Cap", "Heel_Counter"],
        "sole": ["Midsole", "Outsole"],
        "laces": ["Laces"],
        "side_panel_outer": ["Side_Panel_Outer"],
        "toe_cap": ["Toe_Cap"],
        "heel_counter": ["Heel_Counter"],
    }

    for mask_name, target_suffixes in mask_groups.items():
        for o in all_shoe_meshes:
            base_name = o.name[3:] if o.name[:3] in ("FG_", "BG_") else o.name
            is_target = base_name in target_suffixes
            if mask_name == "side_panel_outer" and o.name.startswith("BG_"):
                is_target = False
            o.data.materials.clear()
            o.data.materials.append(white_mat if is_target else holdout_mat)
        scene.render.filepath = os.path.join(out_dir, f"{mask_name}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[{args.scene}] Rendered {mask_name}.png")


if __name__ == "__main__":
    main()

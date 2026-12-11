"""
VAYELLE Studio — Blender 5.3.1 3D Shoe Model Separation & Geometry Upgrade Script

Non-destructively reads original backup GLBs from `scratch/model_backups_blender/`,
separates fused meshes into clean, named anatomical components while preserving all UVs
and material names required by `app/static/js/shoe_configs.js`, saves editable `.blend`
sources to `app/static/models/blender_sources/`, exports Draco-compressed GLBs, and
verifies each exported GLB by re-importing it into a fresh empty Blender scene.

Usage:
  blender.exe --background --python scripts/blender/upgrade_shoe_models.py
"""

import os
import sys
import math
import bpy
import bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKUP_DIR = os.path.join(ROOT_DIR, "scratch", "model_backups_blender")
BLEND_OUT_DIR = os.path.join(ROOT_DIR, "app", "static", "models", "blender_sources")
RENDER_OUT_DIR = os.path.join(ROOT_DIR, "scratch", "blender_renders", "shoes")

PATHS = {
    "runner": {
        "in": os.path.join(BACKUP_DIR, "ctar0403_shoe.glb"),
        "blend": os.path.join(BLEND_OUT_DIR, "vayelle_runner_editable.blend"),
        "out": os.path.join(ROOT_DIR, "app", "static", "models", "sneaker", "ctar0403_shoe.glb"),
    },
    "cloud_street": {
        "in": os.path.join(BACKUP_DIR, "natali_pp_model.glb"),
        "blend": os.path.join(BLEND_OUT_DIR, "cloud_street_editable.blend"),
        "out": os.path.join(ROOT_DIR, "app", "static", "models", "sneaker", "natali_pp_model.glb"),
    },
    "heel": {
        "in": os.path.join(BACKUP_DIR, "clover_heel.glb"),
        "blend": os.path.join(BLEND_OUT_DIR, "vayelle_heel_editable.blend"),
        "out": os.path.join(ROOT_DIR, "app", "static", "models", "heel", "clover_heel.glb"),
    },
    "air_jordan_1": {
        "in": os.path.join(BACKUP_DIR, "air_jordan_1.glb"),
        "blend": os.path.join(BLEND_OUT_DIR, "air_jordan_1_editable.blend"),
        "out": os.path.join(ROOT_DIR, "app", "static", "models", "imported", "air_jordan_1.glb"),
    },
}


def ensure_dirs():
    os.makedirs(BLEND_OUT_DIR, exist_ok=True)
    os.makedirs(RENDER_OUT_DIR, exist_ok=True)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def bake_world_transform_to_mesh(obj):
    """Apply object world transform into mesh vertices and reset transform to identity."""
    if obj.type != "MESH":
        return
    mw = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = Matrix.Identity(4)
    if mw != Matrix.Identity(4):
        obj.data.transform(mw)
        obj.data.update()


def create_empty_root(name):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = 0.05
    bpy.context.scene.collection.objects.link(empty)
    return empty


def parent_keep_identity(objs, root):
    for obj in objs:
        obj.parent = root
        obj.matrix_parent_inverse = Matrix.Identity(4)


def separate_by_material(obj):
    """Separate a mesh object by material slot and return dict {mat_name: new_obj}."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type="MATERIAL")
    parts = {}
    for sel in list(bpy.context.selected_objects):
        if sel.type != "MESH" or len(sel.data.polygons) == 0:
            bpy.data.objects.remove(sel, do_unlink=True)
            continue
        # Remove unused material slots on the separated object
        used_idx = {p.material_index for p in sel.data.polygons}
        # Re-map to single active material
        mat = None
        for idx in used_idx:
            if idx < len(sel.data.materials) and sel.data.materials[idx] is not None:
                mat = sel.data.materials[idx]
                break
        if mat is not None:
            sel.data.materials.clear()
            sel.data.materials.append(mat)
            for p in sel.data.polygons:
                p.material_index = 0
            parts[mat.name] = sel
        else:
            parts[sel.name] = sel
    return parts


def bisect_mesh_planes(obj, planes, min_island_faces=250):
    """
    Cleanly bisect large islands (>= min_island_faces) along exact planes so
    subsequent spatial splitting produces razor-straight seams with zero sawtooth
    triangles, while small stitch/logo islands remain untouched.
    `planes`: list of (plane_co_tuple, plane_no_tuple).
    """
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()

    # Identify faces belonging to large islands
    visited = set()
    large_faces = set()
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        comp = []
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        if len(comp) >= min_island_faces:
            for c in comp:
                large_faces.add(c.index)

    for plane_co, plane_no in planes:
        bm.faces.ensure_lookup_table()
        # Re-gather large faces (or all faces if min_island_faces <= 1)
        if min_island_faces <= 1:
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        else:
            # Select faces whose island >= min_island_faces
            visited2 = set()
            geom_set = set()
            for f in bm.faces:
                if f.index in visited2:
                    continue
                stack = [f]
                comp = []
                visited2.add(f.index)
                while stack:
                    cur = stack.pop()
                    comp.append(cur)
                    for e in cur.edges:
                        for lf in e.link_faces:
                            if lf.index not in visited2:
                                visited2.add(lf.index)
                                stack.append(lf)
                if len(comp) >= min_island_faces:
                    for c in comp:
                        geom_set.add(c)
                        for e in c.edges:
                            geom_set.add(e)
                        for v in c.verts:
                            geom_set.add(v)
            geom = list(geom_set)

        if geom:
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                dist=1e-5,
                plane_co=Vector(plane_co),
                plane_no=Vector(plane_no),
                clear_inner=False,
                clear_outer=False,
            )

    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def split_mesh_by_face_classifier(src_obj, classify_fn):
    """
    Split `src_obj` into multiple mesh objects based on `classify_fn(bm, island_faces, island_bbox, face)`.
    Preserves ALL UV layers, normals, and materials cleanly without duplicating or losing triangles.
    Returns dict {group_name: mesh_obj}. Deletes `src_obj`.
    """
    me = src_obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Compute connected face islands
    visited = set()
    islands = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        comp = []
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for lf in e.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)
        pts = [v.co for c in comp for v in c.verts]
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        islands.append((comp, mn, mx))

    # Map every face index -> target group name
    face_groups = {}
    for comp, mn, mx in islands:
        for f in comp:
            grp = classify_fn(bm, comp, (mn, mx), f)
            face_groups.setdefault(grp, set()).add(f.index)
    bm.free()

    created = {}
    col = src_obj.users_collection[0] if src_obj.users_collection else bpy.context.scene.collection

    for grp_name, keep_indices in face_groups.items():
        if not keep_indices:
            continue
        dup = src_obj.copy()
        dup.data = src_obj.data.copy()
        dup.name = grp_name
        dup.data.name = grp_name
        col.objects.link(dup)

        dbm = bmesh.new()
        dbm.from_mesh(dup.data)
        dbm.faces.ensure_lookup_table()
        to_del = [f for f in dbm.faces if f.index not in keep_indices]
        if to_del:
            bmesh.ops.delete(dbm, geom=to_del, context="FACES")
        # Clean loose verts
        loose_v = [v for v in dbm.verts if not v.link_faces]
        if loose_v:
            bmesh.ops.delete(dbm, geom=loose_v, context="VERTS")
        dbm.to_mesh(dup.data)
        dbm.free()
        dup.data.update()
        created[grp_name] = dup

    bpy.data.objects.remove(src_obj, do_unlink=True)
    return created


def export_glb(filepath, draco=True, image_format="AUTO", jpeg_quality=85):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type in ("MESH", "EMPTY"):
            obj.select_set(True)
    kwargs = {
        "filepath": filepath,
        "export_format": "GLB",
        "use_selection": True,
        "export_apply": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_materials": "EXPORT",
        "export_image_format": image_format,
        "export_image_quality": jpeg_quality,
        "export_unused_images": False,
        "export_draco_mesh_compression_enable": draco,
    }
    if draco:
        kwargs.update({
            "export_draco_mesh_compression_level": 6,
            "export_draco_position_quantization": 14,
            "export_draco_normal_quantization": 10,
            "export_draco_texcoord_quantization": 12,
        })
    bpy.ops.export_scene.gltf(**kwargs)


def downscale_images_if_needed(max_dim=1024):
    """Downscale huge packed textures cleanly if larger than max_dim to keep GLB < 8 MB."""
    for img in bpy.data.images:
        w, h = img.size[0], img.size[1]
        if w > max_dim or h > max_dim:
            scale = max_dim / float(max(w, h))
            nw = max(64, int(round(w * scale)))
            nh = max(64, int(round(h * scale)))
            img.scale(nw, nh)
            img.pack()


# ---------------------------------------------------------------------------
# 1. VAYELLE RUNNER (ctar0403_shoe.glb)
# ---------------------------------------------------------------------------
def create_runner_eyelets(_upper_obj):
    """Build 14 metallic grommet rings seated dead-center on the 7 outer (+Y) and 7 inner (-Y) eyestay holes."""
    # Exact hole centers & outward normals measured from the eyestay boundary edge loops
    outer_norm = Vector((-0.30, 0.74, 0.60)).normalized()
    inner_norm = Vector((-0.35, -0.72, 0.59)).normalized()

    outer_holes = [
        Vector((-0.0868, 0.0310, 0.0786)),
        Vector((-0.0688, 0.0302, 0.0907)),
        Vector((-0.0510, 0.0295, 0.1027)),
        Vector((-0.0330, 0.0268, 0.1149)),
        Vector((-0.0150, 0.0243, 0.1270)),
        Vector(( 0.0040, 0.0229, 0.1391)),
        Vector(( 0.0212, 0.0205, 0.1495)),
    ]
    inner_holes = [
        Vector((-0.0955, -0.0436, 0.0704)),
        Vector((-0.0753, -0.0447, 0.0818)),
        Vector((-0.0567, -0.0468, 0.0933)),
        Vector((-0.0381, -0.0489, 0.1048)),
        Vector((-0.0198, -0.0482, 0.1163)),
        Vector((-0.0002, -0.0496, 0.1273)),
        Vector(( 0.0172, -0.0515, 0.1370)),
    ]

    mat = bpy.data.materials.new(name="Eyelets_Metal")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.78, 0.80, 0.84, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.94
        bsdf.inputs["Roughness"].default_value = 0.18

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    major_r = 0.0042
    minor_r = 0.0010
    maj_seg = 16
    min_seg = 8

    for normal, holes in [(outer_norm, outer_holes), (inner_norm, inner_holes)]:
        rot_q = Vector((0.0, 0.0, 1.0)).rotation_difference(normal)
        rot_m = rot_q.to_matrix().to_4x4()
        for hole_ctr in holes:
            loc = hole_ctr + normal * 0.0006
            xform = Matrix.Translation(loc) @ rot_m

            ring_verts = []
            for i in range(maj_seg):
                theta = 2.0 * math.pi * i / maj_seg
                ct, st = math.cos(theta), math.sin(theta)
                tube_ring = []
                for j in range(min_seg):
                    phi = 2.0 * math.pi * j / min_seg
                    cp, sp = math.cos(phi), math.sin(phi)
                    r = major_r + minor_r * cp
                    local_co = Vector((r * ct, r * st, minor_r * sp * 0.65))
                    v = bm.verts.new(xform @ local_co)
                    tube_ring.append(v)
                ring_verts.append(tube_ring)

            for i in range(maj_seg):
                ni = (i + 1) % maj_seg
                for j in range(min_seg):
                    nj = (j + 1) % min_seg
                    f = bm.faces.new((
                        ring_verts[i][j],
                        ring_verts[ni][j],
                        ring_verts[ni][nj],
                        ring_verts[i][nj],
                    ))
                    f.smooth = True
                    for k, loop in enumerate(f.loops):
                        u = (i + (1 if k in (1, 2) else 0)) / maj_seg
                        v_coord = (j + (1 if k in (2, 3) else 0)) / min_seg
                        loop[uv_layer].uv = (u, v_coord)

    me = bpy.data.meshes.new("Eyelets_Hardware")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.update()

    eyelet_obj = bpy.data.objects.new("Eyelets_Hardware", me)
    bpy.context.scene.collection.objects.link(eyelet_obj)
    return eyelet_obj


def upgrade_runner():
    print("\n=== Upgrading vayelle-runner (ctar0403_shoe.glb) ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=PATHS["runner"]["in"])

    for o in list(bpy.data.objects):
        bake_world_transform_to_mesh(o)

    # Rename tongue, tag, laces
    tongue = bpy.data.objects["Shoe Flap.009"]
    tongue.name = "Tongue"
    tongue.data.name = "Tongue"

    tag = bpy.data.objects["Shoe Flap.008"]
    tag.name = "Tongue_Tag"
    tag.data.name = "Tongue_Tag"

    laces = bpy.data.objects["Laces.005"]
    laces.name = "Laces"
    laces.data.name = "Laces"
    # Gentle Decimate 0.40 on Laces only
    mod = laces.modifiers.new(name="DecimateLaces", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = 0.40
    bpy.ops.object.select_all(action="DESELECT")
    laces.select_set(True)
    bpy.context.view_layer.objects.active = laces
    bpy.ops.object.modifier_apply(modifier=mod.name)

    # Separate Nike Air Force Right by material
    main_obj = bpy.data.objects["Nike Air Force Right"]
    mat_parts = separate_by_material(main_obj)

    insole = mat_parts["Insole"]
    insole.name = "Insole"
    insole.data.name = "Insole"

    lining = mat_parts["Main_Shoe_Inside"]
    lining.name = "Inner_Lining"
    lining.data.name = "Inner_Lining"

    # Split Sole into Outsole (bottom tread/cup) and Midsole (upper sole rim)
    sole_src = mat_parts["Sole"]
    bisect_mesh_planes(sole_src, [((0.0, 0.0, -0.017), (0.0, 0.0, 1.0))], min_island_faces=1)

    def classify_sole(_bm, _comp, _bbox, face):
        c = face.calc_center_median()
        return "Outsole" if c.z < -0.017 else "Midsole"

    sole_parts = split_mesh_by_face_classifier(sole_src, classify_sole)
    outsole = sole_parts["Outsole"]
    midsole = sole_parts["Midsole"]

    # Split Main_Body into Upper_Body, Toe_Cap, Heel_Counter, Side_Panel_Outer, Side_Panel_Inner
    body_src = mat_parts["Main_Body"]
    bisect_mesh_planes(
        body_src,
        [
            ((-0.095, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.140, 0.0, 0.0), (1.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.080), (0.0, 0.0, 1.0)),
            ((0.0, 0.0, 0.125), (0.0, 0.0, 1.0)),
            ((0.0, 0.022, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, -0.032, 0.0), (0.0, 1.0, 0.0)),
        ],
        min_island_faces=250,
    )

    def classify_main_body(_bm, comp, bbox, face):
        mn, mx = bbox
        is_large_panel = len(comp) >= 250
        c = face.calc_center_median() if is_large_panel else (mn + mx) * 0.5

        # Rear heel counter & tab (+X end)
        if c.x > 0.140:
            return "Heel_Counter"
        # Front toe cap & mudguard (-X end, lower wrap; keep upper vamp/eyestay in Upper_Body)
        if c.x < -0.095 and c.z < 0.080:
            return "Toe_Cap"
        # Outer (+Y) side panel & Swoosh
        if c.y > 0.022 and -0.095 <= c.x <= 0.140 and c.z < 0.125:
            return "Side_Panel_Outer"
        # Inner (-Y) side panel & Swoosh
        if c.y < -0.032 and -0.095 <= c.x <= 0.140 and c.z < 0.125:
            return "Side_Panel_Inner"
        return "Upper_Body"

    body_parts = split_mesh_by_face_classifier(body_src, classify_main_body)
    upper_body = body_parts["Upper_Body"]

    # Add metallic eyelets along Upper_Body eyestay
    eyelets = create_runner_eyelets(upper_body)

    all_meshes = [
        outsole, midsole, insole, lining,
        upper_body,
        body_parts["Toe_Cap"], body_parts["Heel_Counter"],
        body_parts["Side_Panel_Outer"], body_parts["Side_Panel_Inner"],
        tongue, tag, laces, eyelets,
    ]

    root = create_empty_root("VAYELLE_Runner_Root")
    parent_keep_identity(all_meshes, root)

    # Save editable .blend
    bpy.ops.wm.save_as_mainfile(filepath=PATHS["runner"]["blend"])

    # Export GLB with Draco; keep sharp 1024px JPEG if PNG exceeds 7.5 MB
    export_glb(PATHS["runner"]["out"], draco=True, image_format="AUTO")
    sz = os.path.getsize(PATHS["runner"]["out"])
    print(f"  Initial export size: {sz / (1024*1024):.2f} MB")
    if sz > 7.5 * 1024 * 1024:
        downscale_images_if_needed(max_dim=1024)
        export_glb(PATHS["runner"]["out"], draco=True, image_format="JPEG", jpeg_quality=90)
        sz2 = os.path.getsize(PATHS["runner"]["out"])
        print(f"  Export size after 1024px JPEG q=90: {sz2 / (1024*1024):.2f} MB")


# ---------------------------------------------------------------------------
# 2. CLOUD STREET (natali_pp_model.glb)
# ---------------------------------------------------------------------------
def upgrade_cloud_street():
    print("\n=== Upgrading cloud-street (natali_pp_model.glb) ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=PATHS["cloud_street"]["in"])

    for o in list(bpy.data.objects):
        bake_world_transform_to_mesh(o)

    shoe_obj = bpy.data.objects["Shoe"]
    parts = separate_by_material(shoe_obj)

    rename_map = {
        "mesh": "Upper_Mesh",
        "sole": "Outsole_Midsole",
        "laces": "Laces",
        "caps": "Toe_Cap",
        "inner": "Inner_Lining",
        "stripes": "Side_Stripes",
        "band": "Collar_Band",
        "patch": "Heel_Patch",
    }
    ordered_objs = []
    for mat_name, new_name in rename_map.items():
        obj = parts[mat_name]
        obj.name = new_name
        obj.data.name = new_name
        ordered_objs.append(obj)

    root = create_empty_root("VAYELLE_CloudStreet_Root")
    parent_keep_identity(ordered_objs, root)

    bpy.ops.wm.save_as_mainfile(filepath=PATHS["cloud_street"]["blend"])
    export_glb(PATHS["cloud_street"]["out"], draco=True, image_format="AUTO")
    print(f"  Export size: {os.path.getsize(PATHS['cloud_street']['out']) / 1024:.2f} KB")


# ---------------------------------------------------------------------------
# 3. VAYELLE HEEL (clover_heel.glb)
# ---------------------------------------------------------------------------
def upgrade_heel():
    print("\n=== Upgrading vayelle-heel (clover_heel.glb) ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=PATHS["heel"]["in"])

    objs = []
    for name in ("body", "sole", "inner_base", "inner_side", "shadow_plane"):
        obj = bpy.data.objects.get(name)
        if obj:
            bake_world_transform_to_mesh(obj)
            if name == "shadow_plane":
                obj.hide_render = True
            objs.append(obj)

    root = create_empty_root("VAYELLE_Heel_Root")
    parent_keep_identity(objs, root)

    bpy.ops.wm.save_as_mainfile(filepath=PATHS["heel"]["blend"])
    export_glb(PATHS["heel"]["out"], draco=True, image_format="AUTO")
    print(f"  Export size: {os.path.getsize(PATHS['heel']['out']) / 1024:.2f} KB")


# ---------------------------------------------------------------------------
# 4. AIR JORDAN 1 (air_jordan_1.glb)
# ---------------------------------------------------------------------------
def upgrade_air_jordan_1():
    print("\n=== Upgrading imported-air_jordan_1 (air_jordan_1.glb) ===")
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=PATHS["air_jordan_1"]["in"])

    shoe_obj = bpy.data.objects["shoe_shoe_0"]
    laces_obj = bpy.data.objects["shoelace_shoelace_0"]

    bake_world_transform_to_mesh(shoe_obj)
    bake_world_transform_to_mesh(laces_obj)

    # Remove old Sketchfab empties
    for o in list(bpy.data.objects):
        if o.type == "EMPTY":
            bpy.data.objects.remove(o, do_unlink=True)

    laces_obj.name = "Laces"
    laces_obj.data.name = "Laces"

    # Separate shoe_shoe_0 into Upper_Body, Outsole, Midsole, Toe_Cap, Heel_Counter, Tongue
    # Remember AJ1 is a symmetric pair (left x < 0, right x > 0), -Y = Toe, +Y = Heel, +Z = Up
    bisect_mesh_planes(
        shoe_obj,
        [
            ((0.0, 0.0, -1.85), (0.0, 0.0, 1.0)),
            ((0.0, 0.0, 0.35), (0.0, 0.0, 1.0)),
            ((0.0, -3.20, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 3.50, 0.0), (0.0, 1.0, 0.0)),
            ((0.0, 0.0, 4.20), (0.0, 0.0, 1.0)),
            ((0.0, 0.0, 5.50), (0.0, 0.0, 1.0)),
        ],
        min_island_faces=900,
    )

    def classify_aj1(_bm, comp, bbox, face):
        mn, mx = bbox
        is_large_panel = len(comp) >= 900
        c = face.calc_center_median() if is_large_panel else (mn + mx) * 0.5
        ax = abs(c.x)

        # Bottom outsole tread
        if c.z < -1.85:
            return "Outsole"
        # Midsole sidewall & cupsole base
        if c.z < 0.35 and (mx.z < 1.2 if not is_large_panel else True):
            return "Midsole"
        # Tongue (only dedicated central tongue islands, never cutting large quarter/vamp shells)
        if not is_large_panel and 5.5 <= ax <= 13.3 and -6.9 <= c.y <= 4.1 and mx.z > 8.5 and mn.z > 1.5:
            return "Tongue"
        # Toe Cap (front toe box & mudguard: y < -3.2, z < 4.2)
        if c.y < -3.20 and c.z < 4.20:
            return "Toe_Cap"
        # Heel Counter (rear heel wrap: y > 3.5, z < 5.5)
        if c.y > 3.50 and c.z < 5.50:
            return "Heel_Counter"
        return "Upper_Body"

    parts = split_mesh_by_face_classifier(shoe_obj, classify_aj1)
    ordered = [
        parts[k] for k in ("Upper_Body", "Outsole", "Midsole", "Toe_Cap", "Heel_Counter", "Tongue")
        if k in parts
    ] + [laces_obj]

    root = create_empty_root("VAYELLE_AirJordan1_Root")
    parent_keep_identity(ordered, root)

    bpy.ops.wm.save_as_mainfile(filepath=PATHS["air_jordan_1"]["blend"])
    export_glb(PATHS["air_jordan_1"]["out"], draco=True, image_format="AUTO")
    sz = os.path.getsize(PATHS["air_jordan_1"]["out"])
    print(f"  Export size: {sz / (1024*1024):.2f} MB")


# ---------------------------------------------------------------------------
# 5. VERIFICATION (Re-import into fresh empty scene)
# ---------------------------------------------------------------------------
def verify_all_exports():
    print("\n================ VERIFICATION SUMMARY ================")
    for key, cfg in PATHS.items():
        orig_sz = os.path.getsize(cfg["in"])
        new_sz = os.path.getsize(cfg["out"])

        # Measure original poly count
        reset_scene()
        bpy.ops.import_scene.gltf(filepath=cfg["in"])
        orig_polys = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")

        # Measure upgraded re-imported GLB
        reset_scene()
        bpy.ops.import_scene.gltf(filepath=cfg["out"])
        new_polys = 0
        print(f"\n[{key}] {os.path.basename(cfg['out'])}")
        print(f"  Size: {orig_sz/1024:.2f} KB -> {new_sz/1024:.2f} KB ({new_sz/(1024*1024):.2f} MB)")
        for obj in bpy.data.objects:
            parent_n = obj.parent.name if obj.parent else None
            if obj.type == "MESH":
                p = len(obj.data.polygons)
                new_polys += p
                uvs = [uv.name for uv in obj.data.uv_layers]
                mats = [m.name if m else None for m in obj.data.materials]
                print(f"    MESH '{obj.name}' (parent={parent_n}) | polys={p} | uvs={len(uvs)} {uvs} | mats={mats}")
            else:
                print(f"    {obj.type} '{obj.name}' (parent={parent_n})")
        print(f"  Total Polys: {orig_polys} -> {new_polys}")


# ---------------------------------------------------------------------------
# 6. RENDER ASSEMBLED & EXPLODED PREVIEWS
# ---------------------------------------------------------------------------
def setup_studio_render_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.14, 0.14, 0.16, 1.0)
        bg.inputs[1].default_value = 1.2

    # Key, Fill, Rim lights
    def add_light(name, ltype, loc, energy, size=1.0):
        ldata = bpy.data.lights.new(name=name, type=ltype)
        ldata.energy = energy
        if hasattr(ldata, "size"):
            ldata.size = size
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = loc
        scene.collection.objects.link(lobj)
        return lobj

    add_light("Key", "AREA", (1.2, -1.2, 1.5), 120.0, size=1.5)
    add_light("Fill", "AREA", (-1.5, -1.0, 0.8), 60.0, size=2.0)
    add_light("Rim", "AREA", (0.0, 1.5, 1.2), 80.0, size=1.5)


def look_at(obj, target):
    direction = target - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def render_shoe_preview(glb_path, out_assembled, out_exploded, explode_map, explode_scale=0.10):
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    setup_studio_render_scene()

    meshes = [o for o in bpy.data.objects if o.type == "MESH" and "shadow" not in o.name.lower()]
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (mn + mx) * 0.5
    diag = (mx - mn).length

    # Position lights & camera relative to diag
    for lobj in bpy.data.objects:
        if lobj.type == "LIGHT":
            lobj.location = ctr + lobj.location * (diag * 1.4)
            lobj.data.energy *= (diag * diag) * 3.5
            look_at(lobj, ctr)

    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.location = ctr + Vector((diag * 0.95, -diag * 1.15, diag * 0.55))
    look_at(cam, ctr)

    # 1. Assembled render
    bpy.context.scene.render.filepath = out_assembled
    bpy.ops.render.render(write_still=True)

    # 2. Exploded render with real materials
    for o in meshes:
        vec = explode_map.get(o.name, Vector((0, 0, 0)))
        o.location += vec * (diag * explode_scale)
    bpy.context.scene.render.filepath = out_exploded
    bpy.ops.render.render(write_still=True)


def render_eyelets_closeup(glb_path, out_png):
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    setup_studio_render_scene()
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (mn + mx) * 0.5
    diag = (mx - mn).length
    for lobj in bpy.data.objects:
        if lobj.type == "LIGHT":
            lobj.location = ctr + lobj.location * (diag * 1.4)
            lobj.data.energy *= (diag * diag) * 3.5
            look_at(lobj, ctr)
    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.location = ctr + Vector((-diag * 0.45, diag * 0.55, diag * 0.72))
    look_at(cam, ctr + Vector((-0.03, 0.0, 0.08)))
    bpy.context.scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def render_all_previews():
    print("\n=== Rendering Assembled & Exploded Previews ===")
    runner_explode = {
        "Outsole": Vector((0, 0, -1.6)),
        "Midsole": Vector((0, 0, -0.7)),
        "Insole": Vector((0, 0, 0.7)),
        "Inner_Lining": Vector((0, 0, 1.3)),
        "Upper_Body": Vector((0, 0, 0.2)),
        "Toe_Cap": Vector((-1.4, 0, 0.1)),
        "Heel_Counter": Vector((1.4, 0, 0.2)),
        "Side_Panel_Outer": Vector((0, 1.3, 0.2)),
        "Side_Panel_Inner": Vector((0, -1.3, 0.2)),
        "Tongue": Vector((-0.3, 0, 1.6)),
        "Tongue_Tag": Vector((0.2, 0, 2.2)),
        "Laces": Vector((-0.3, 0, 2.5)),
        "Eyelets_Hardware": Vector((0, 0, 1.9)),
    }
    render_shoe_preview(
        PATHS["runner"]["out"],
        os.path.join(RENDER_OUT_DIR, "vayelle_runner_assembled.png"),
        os.path.join(RENDER_OUT_DIR, "vayelle_runner_exploded.png"),
        runner_explode,
        explode_scale=0.14,
    )
    render_eyelets_closeup(
        PATHS["runner"]["out"],
        os.path.join(RENDER_OUT_DIR, "vayelle_runner_eyelets_closeup.png"),
    )

    cloud_explode = {
        "Outsole_Midsole": Vector((0, 0, -1.3)),
        "Upper_Mesh": Vector((0, 0, 0.1)),
        "Inner_Lining": Vector((0, 0, 1.0)),
        "Toe_Cap": Vector((1.2, 0, 0.1)),
        "Heel_Patch": Vector((-1.3, 0, 0.2)),
        "Side_Stripes": Vector((0, 1.1, 0.1)),
        "Collar_Band": Vector((-0.4, 0, 1.4)),
        "Laces": Vector((0.2, 0, 1.8)),
    }
    render_shoe_preview(
        PATHS["cloud_street"]["out"],
        os.path.join(RENDER_OUT_DIR, "cloud_street_assembled.png"),
        os.path.join(RENDER_OUT_DIR, "cloud_street_exploded.png"),
        cloud_explode,
        explode_scale=0.14,
    )

    aj1_explode = {
        "Outsole": Vector((0, 0, -1.6)),
        "Midsole": Vector((0, 0, -0.7)),
        "Upper_Body": Vector((0, 0, 0.2)),
        "Toe_Cap": Vector((0, -1.4, 0.1)),
        "Heel_Counter": Vector((0, 1.4, 0.2)),
        "Tongue": Vector((0, -0.2, 1.6)),
        "Laces": Vector((0, -0.4, 2.3)),
    }
    render_shoe_preview(
        PATHS["air_jordan_1"]["out"],
        os.path.join(RENDER_OUT_DIR, "air_jordan_1_assembled.png"),
        os.path.join(RENDER_OUT_DIR, "air_jordan_1_exploded.png"),
        aj1_explode,
        explode_scale=0.13,
    )


def main():
    ensure_dirs()
    upgrade_runner()
    upgrade_cloud_street()
    upgrade_heel()
    upgrade_air_jordan_1()
    verify_all_exports()
    render_all_previews()
    print("\nALL DONE.")


if __name__ == "__main__":
    main()

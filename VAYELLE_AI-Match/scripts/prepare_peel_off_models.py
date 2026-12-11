"""
VAYELLE — Blender Peel-Off Overlay Geometry Preparation Script

Run with Blender:
  blender --background --python scripts/prepare_peel_off_models.py

Imports the untouched backup GLBs from app/static/models/backups/pre_peel_off/,
creates separate curved, solidified, UV-unwrapped PEEL_OFF_<Panel> overlay meshes
for the 4 selected sneaker models, saves editable .blend files to
app/static/models/blender_sources/, and exports updated GLBs to their live paths.
"""
import os
import sys
import bpy
import bmesh
import mathutils

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BACKUP_DIR = os.path.join(ROOT_DIR, 'app', 'static', 'models', 'backups', 'pre_peel_off')
BLEND_DIR = os.path.join(ROOT_DIR, 'app', 'static', 'models', 'blender_sources')

MODEL_SPECS = [
    {
        'id': 'vayelle-runner',
        'backup_glb': os.path.join(BACKUP_DIR, 'ctar0403_shoe.glb'),
        'output_glb': os.path.join(ROOT_DIR, 'app', 'static', 'models', 'sneaker', 'ctar0403_shoe.glb'),
        'output_blend': os.path.join(BLEND_DIR, 'vayelle_runner_peel_off.blend'),
        'draco': True,
        'panels': ['Side_Panel_Outer', 'Side_Panel_Inner', 'Toe_Cap', 'Heel_Counter', 'Upper_Body'],
    },
    {
        'id': 'cloud-street',
        'backup_glb': os.path.join(BACKUP_DIR, 'natali_pp_model.glb'),
        'output_glb': os.path.join(ROOT_DIR, 'app', 'static', 'models', 'sneaker', 'natali_pp_model.glb'),
        'output_blend': os.path.join(BLEND_DIR, 'cloud_street_peel_off.blend'),
        'draco': True,
        'panels': ['Upper_Mesh', 'Toe_Cap', 'Side_Stripes', 'Heel_Patch', 'Collar_Band'],
    },
    {
        'id': 'imported-air_jordan_1',
        'backup_glb': os.path.join(BACKUP_DIR, 'air_jordan_1.glb'),
        'output_glb': os.path.join(ROOT_DIR, 'app', 'static', 'models', 'imported', 'air_jordan_1.glb'),
        'output_blend': os.path.join(BLEND_DIR, 'air_jordan_1_peel_off.blend'),
        'draco': True,
        'panels': ['Upper_Body', 'Toe_Cap', 'Heel_Counter', 'Tongue'],
    },
    {
        'id': 'vayelle-atelier',
        'backup_glb': os.path.join(BACKUP_DIR, 'customizer_shoe.glb'),
        'output_glb': os.path.join(ROOT_DIR, 'app', 'static', 'models', 'customizer_shoe.glb'),
        'output_blend': os.path.join(BLEND_DIR, 'vayelle_atelier_editable.blend'),
        'draco': False,
        'panels': ['Sides', 'Front', 'Back', 'Middle_back', 'Cube004_1'],
    },
]


def compute_scene_bounds_info():
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        return 1.0, mathutils.Vector((0.0, 0.0, 0.0))
    pts = [o.matrix_world @ mathutils.Vector(c) for o in meshes for c in o.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    max_dim = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 0.001)
    center = mathutils.Vector(((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, (min(zs) + max(zs)) * 0.5))
    return max_dim, center


def create_peel_off_material(mat_name):
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (0.95, 0.94, 0.91, 1.0)
        bsdf.inputs['Roughness'].default_value = 0.62
        if 'Metallic' in bsdf.inputs:
            bsdf.inputs['Metallic'].default_value = 0.0
    return mat


def create_peel_off_overlay(base_obj, max_dim, shoe_center):
    peel_name = f"PEEL_OFF_{base_obj.name}"
    mat_name = f"MAT_PEEL_OFF_{base_obj.name}"

    peel_mesh = base_obj.data.copy()
    peel_mesh.name = f"{peel_name}_Mesh"
    peel_obj = bpy.data.objects.new(peel_name, peel_mesh)

    # Link into the same collections as the base object
    for col in base_obj.users_collection:
        col.objects.link(peel_obj)
    if not peel_obj.users_collection:
        bpy.context.scene.collection.objects.link(peel_obj)

    peel_obj.parent = base_obj.parent
    peel_obj.matrix_parent_inverse = base_obj.matrix_parent_inverse.copy()
    peel_obj.location = base_obj.location.copy()
    peel_obj.rotation_mode = base_obj.rotation_mode
    peel_obj.rotation_euler = base_obj.rotation_euler.copy()
    peel_obj.rotation_quaternion = base_obj.rotation_quaternion.copy()
    peel_obj.scale = base_obj.scale.copy()

    bpy.context.view_layer.update()

    # Select only peel_obj
    bpy.ops.object.select_all(action='DESELECT')
    peel_obj.select_set(True)
    bpy.context.view_layer.objects.active = peel_obj

    # If the base object has non-uniform scale (e.g. Sides/Front on customizer_shoe),
    # bake scale into the overlay mesh so normal offset & solidify thickness stay uniform.
    sx, sy, sz = peel_obj.scale
    if abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4 or abs(sz - 1.0) > 1e-4:
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    # Account for parent scale if any when converting world max_dim into local units
    parent_scale = 1.0
    if peel_obj.parent:
        ps = peel_obj.parent.matrix_world.to_scale()
        parent_scale = max((abs(ps.x) + abs(ps.y) + abs(ps.z)) / 3.0, 0.001)

    local_dim = max_dim / parent_scale
    world_offset = 0.0028 * max_dim
    solid_thickness = 0.0020 * local_dim

    # Preserve authored face winding unless an open shell's normals point predominantly inward
    bm = bmesh.new()
    bm.from_mesh(peel_obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    boundary_edges = sum(1 for e in bm.edges if e.is_boundary)
    is_open_shell = boundary_edges > 0

    mw = peel_obj.matrix_world
    mw_inv = mw.inverted()
    nm = mw.to_3x3().inverted().transposed()
    dots = []
    for v in bm.verts:
        wv = mw @ v.co
        wn = (nm @ v.normal)
        if wn.length > 1e-8:
            dots.append((wv - shoe_center).dot(wn.normalized()))
    avg_dot = (sum(dots) / len(dots)) if dots else 1.0
    if is_open_shell and avg_dot < -0.05:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    for v in bm.verts:
        wv = mw @ v.co
        wn = (nm @ v.normal)
        if wn.length < 1e-8:
            continue
        wn.normalize()
        v.co = mw_inv @ (wv + wn * world_offset)
    bm.to_mesh(peel_obj.data)
    bm.free()
    peel_obj.data.update()

    # Clean Smart UV Project for crisp, distortion-free decorative prints
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=1.15192, island_margin=0.02, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')

    # Add Solidify thickness only for open shells; closed volumetric meshes already have 3D thickness
    if is_open_shell:
        mod = peel_obj.modifiers.new(name='PeelOffSolidify', type='SOLIDIFY')
        mod.thickness = solid_thickness
        mod.offset = 1.0
        mod.use_rim = True
        mod.use_rim_only = False
        mod.use_even_offset = False
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Assign dedicated material
    peel_obj.data.materials.clear()
    peel_obj.data.materials.append(create_peel_off_material(mat_name))

    return peel_obj


def process_model(spec):
    print(f"\n=== Processing {spec['id']} ===")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(spec['backup_glb']))
    bpy.context.view_layer.update()

    max_dim, shoe_center = compute_scene_bounds_info()
    print(f"Scene max_dim: {max_dim:.4f}, shoe_center: {tuple(round(c, 4) for c in shoe_center)}")

    created = []
    for panel_name in spec['panels']:
        base_obj = bpy.data.objects.get(panel_name)
        if not base_obj or base_obj.type != 'MESH':
            raise RuntimeError(f"Panel mesh {panel_name!r} not found in {spec['backup_glb']}")
        peel_obj = create_peel_off_overlay(base_obj, max_dim, shoe_center)
        created.append(peel_obj.name)
        print(
            f"  Created {peel_obj.name}: verts={len(peel_obj.data.vertices)}, "
            f"polys={len(peel_obj.data.polygons)}, "
            f"uv_layers={[u.name for u in peel_obj.data.uv_layers]}"
        )

    os.makedirs(os.path.dirname(spec['output_blend']), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(spec['output_blend']))
    print(f"  Saved .blend -> {spec['output_blend']}")

    os.makedirs(os.path.dirname(spec['output_glb']), exist_ok=True)
    export_kwargs = {
        'filepath': os.path.abspath(spec['output_glb']),
        'export_format': 'GLB',
        'export_texcoords': True,
        'export_normals': True,
        'export_materials': 'EXPORT',
        'export_apply': False,
    }
    if spec.get('draco'):
        export_kwargs['export_draco_mesh_compression_enable'] = True
        export_kwargs['export_draco_mesh_compression_level'] = 6
        export_kwargs['export_draco_position_quantization'] = 14
        export_kwargs['export_draco_normal_quantization'] = 10
        export_kwargs['export_draco_texcoord_quantization'] = 12
    else:
        export_kwargs['export_draco_mesh_compression_enable'] = False

    bpy.ops.export_scene.gltf(**export_kwargs)
    size_bytes = os.path.getsize(spec['output_glb'])
    print(f"  Exported .glb -> {spec['output_glb']} ({size_bytes} bytes)")
    return created


def main():
    os.makedirs(BLEND_DIR, exist_ok=True)
    for spec in MODEL_SPECS:
        if not os.path.exists(spec['backup_glb']):
            raise FileNotFoundError(f"Missing backup GLB: {spec['backup_glb']}")
        process_model(spec)
    print("\nAll 4 sneaker models prepared successfully.")


if __name__ == '__main__':
    main()

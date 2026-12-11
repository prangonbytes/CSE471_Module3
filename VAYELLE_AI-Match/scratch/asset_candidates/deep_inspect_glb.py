"""
deep_inspect_glb.py — VAYELLE Phase 2 GLB Inspector
Reads the GLB JSON chunk directly using struct, no trimesh required.
Reports: nodes, meshes, primitives, materials, textures, UV presence, Draco flag, triangle/vertex counts.
Usage: python deep_inspect_glb.py <file.glb>
"""

import sys
import json
import struct
import os


def read_glb_json(path):
    with open(path, "rb") as f:
        # Header: magic(4), version(4), length(4)
        magic = f.read(4)
        if magic != b"glTF":
            raise ValueError(f"Not a GLB file: {path}")
        version = struct.unpack("<I", f.read(4))[0]
        total_length = struct.unpack("<I", f.read(4))[0]

        chunks = {}
        while f.tell() < total_length:
            chunk_len_bytes = f.read(4)
            if len(chunk_len_bytes) < 4:
                break
            chunk_len = struct.unpack("<I", chunk_len_bytes)[0]
            chunk_type = f.read(4)
            chunk_data = f.read(chunk_len)
            chunks[chunk_type] = chunk_data

    json_chunk = chunks.get(b"JSON", b"{}")
    gltf = json.loads(json_chunk.decode("utf-8"))
    bin_chunk = chunks.get(b"BIN\x00", b"")
    return gltf, bin_chunk


def inspect(path):
    print(f"\n{'='*70}")
    print(f"FILE: {path}")
    print(f"SIZE: {os.path.getsize(path):,} bytes")
    print(f"{'='*70}")

    gltf, bin_chunk = read_glb_json(path)

    # --- Nodes ---
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    textures = gltf.get("textures", [])
    images = gltf.get("images", [])
    accessors = gltf.get("accessors", [])
    extensions_used = gltf.get("extensionsUsed", [])
    extensions_req = gltf.get("extensionsRequired", [])

    print(f"\nGLTF version: {gltf.get('asset', {}).get('version', 'unknown')}")
    print(f"Extensions used:     {extensions_used}")
    print(f"Extensions required: {extensions_req}")
    draco = "KHR_draco_mesh_compression" in extensions_used or "KHR_draco_mesh_compression" in extensions_req
    print(f"Draco compressed:    {draco}")

    # --- Summary counts ---
    print(f"\nSUMMARY:")
    print(f"  Nodes:     {len(nodes)}")
    print(f"  Meshes:    {len(meshes)}")
    print(f"  Materials: {len(materials)}")
    print(f"  Textures:  {len(textures)}")
    print(f"  Images:    {len(images)}")
    print(f"  Accessors: {len(accessors)}")

    # --- Node hierarchy ---
    print(f"\nNODE HIERARCHY:")
    node_children = set()
    for n in nodes:
        for c in n.get("children", []):
            node_children.add(c)
    root_nodes = [i for i in range(len(nodes)) if i not in node_children]
    for scene in gltf.get("scenes", []):
        root_nodes = scene.get("nodes", root_nodes)
        break

    def print_node(idx, depth=0):
        if idx >= len(nodes):
            return
        n = nodes[idx]
        name = n.get("name", f"[{idx}]")
        mesh_idx = n.get("mesh")
        mesh_info = ""
        if mesh_idx is not None and mesh_idx < len(meshes):
            m = meshes[mesh_idx]
            prims = m.get("primitives", [])
            mesh_info = f" → Mesh[{mesh_idx}] '{m.get('name', '')}' ({len(prims)} primitive(s))"
        print("  " + "  " * depth + f"Node[{idx}] '{name}'{mesh_info}")
        for child in n.get("children", []):
            print_node(child, depth + 1)

    for r in root_nodes:
        print_node(r)

    # --- Mesh / Primitive detail ---
    print(f"\nMESH PRIMITIVES:")
    total_prims = 0
    for mi, mesh in enumerate(meshes):
        mname = mesh.get("name", f"mesh_{mi}")
        prims = mesh.get("primitives", [])
        print(f"  Mesh[{mi}] '{mname}' — {len(prims)} primitive(s):")
        for pi, prim in enumerate(prims):
            total_prims += 1
            mat_idx = prim.get("material")
            mat_name = ""
            if mat_idx is not None and mat_idx < len(materials):
                mat_name = materials[mat_idx].get("name", f"mat_{mat_idx}")
            attrs = prim.get("attributes", {})
            has_uv = "TEXCOORD_0" in attrs
            has_uv1 = "TEXCOORD_1" in attrs

            # Vertex count from POSITION accessor
            vcount = "?"
            pos_acc = attrs.get("POSITION")
            if pos_acc is not None and pos_acc < len(accessors):
                vcount = accessors[pos_acc].get("count", "?")

            # Index count from indices accessor
            icount = "?"
            idx_acc = prim.get("indices")
            if idx_acc is not None and idx_acc < len(accessors):
                icount = accessors[idx_acc].get("count", "?")

            is_draco = "KHR_draco_mesh_compression" in prim.get("extensions", {})
            draco_flag = " [DRACO]" if is_draco else ""
            uv_flag = f" UV0={'✓' if has_uv else '✗'} UV1={'✓' if has_uv1 else '✗'}"

            print(f"    Prim[{pi}] mat='{mat_name}' verts={vcount} idx={icount}{uv_flag}{draco_flag}")

    print(f"  Total primitives: {total_prims}")

    # --- Materials detail ---
    print(f"\nMATERIALS ({len(materials)}):")
    for mi, mat in enumerate(materials):
        name = mat.get("name", f"mat_{mi}")
        pbr = mat.get("pbrMetallicRoughness", {})
        base_color_tex = pbr.get("baseColorTexture")
        base_color_factor = pbr.get("baseColorFactor", [1, 1, 1, 1])
        normal_tex = mat.get("normalTexture")
        occlusion_tex = mat.get("occlusionTexture")
        emissive_tex = mat.get("emissiveTexture")
        metal = pbr.get("metallicFactor", 1.0)
        rough = pbr.get("roughnessFactor", 1.0)
        flags = []
        if base_color_tex:
            flags.append("colorTex")
        if normal_tex:
            flags.append("normalTex")
        if occlusion_tex:
            flags.append("occlusionTex")
        if emissive_tex:
            flags.append("emissiveTex")
        flag_str = ", ".join(flags) if flags else "no textures"
        color_str = f"[{','.join(f'{c:.2f}' for c in base_color_factor)}]"
        print(f"  [{mi}] '{name}' | M={metal:.2f} R={rough:.2f} | baseColor={color_str} | {flag_str}")

    # --- Extensions ---
    ext_data = gltf.get("extensions", {})
    if "KHR_materials_variants" in ext_data:
        variants = ext_data["KHR_materials_variants"].get("variants", [])
        print(f"\nKHR_materials_variants: {[v['name'] for v in variants]}")

    print(f"\nINSPECTION COMPLETE: {os.path.basename(path)}")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python deep_inspect_glb.py <file.glb> [file2.glb ...]")
        sys.exit(1)
    for path in sys.argv[1:]:
        try:
            inspect(path)
        except Exception as e:
            print(f"ERROR inspecting {path}: {e}")

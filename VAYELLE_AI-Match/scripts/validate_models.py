import os
import struct
import json

models_dir = r"D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\app\static\models"
files = ["sneaker.glb", "customizer_shoe.glb"]

for fname in files:
    fpath = os.path.join(models_dir, fname)
    print("=" * 60)
    print(f"Checking: {fname}")
    if not os.path.exists(fpath):
        print("  FILE DOES NOT EXIST!")
        continue
    size = os.path.getsize(fpath)
    print(f"  Path: {fpath}")
    print(f"  Size: {size:,} bytes ({size / (1024*1024):.2f} MB)")
    
    with open(fpath, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        print(f"  Header Magic: {magic}")
        print(f"  GLTF Version: {version}")
        print(f"  Header Length: {length:,} bytes")
        if magic != b"glTF" or length != size:
            print(f"  INVALID HEADER! magic={magic}, length={length}, actual_size={size}")
            continue
        
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        print(f"  JSON Chunk Length: {chunk_len:,} bytes, type={chunk_type}")
        json_data = json.loads(f.read(chunk_len).decode("utf-8"))
        
        nodes = json_data.get("nodes", [])
        meshes = json_data.get("meshes", [])
        materials = json_data.get("materials", [])
        textures = json_data.get("textures", [])
        images = json_data.get("images", [])
        
        print(f"  Summary: Nodes={len(nodes)}, Meshes={len(meshes)}, Materials={len(materials)}, Textures={len(textures)}, Images={len(images)}")
        print("  Nodes:")
        for idx, n in enumerate(nodes[:30]):
            mesh_info = f"mesh_idx={n.get('mesh')}" if n.get("mesh") is not None else "group/empty"
            print(f"    [{idx}] {n.get('name')}: {mesh_info}")
            
        print("  Materials:")
        for idx, m in enumerate(materials):
            pbr = m.get("pbrMetallicRoughness", {})
            print(f"    [{idx}] {m.get('name')} | baseColorFactor={pbr.get('baseColorFactor')} | has_texture={'baseColorTexture' in pbr}")
            
        print("  Meshes & Primitives:")
        for idx, m in enumerate(meshes[:20]):
            prims = m.get("primitives", [])
            p_mats = [p.get("material") for p in prims]
            print(f"    [{idx}] {m.get('name')}: {len(prims)} primitive(s), material_indices={p_mats}")

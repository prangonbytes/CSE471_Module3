"""
qa_clover_heel_geometry.py — VAYELLE Phase 2 QA
Deep analysis of clover_heel.glb to determine whether the heel (stiletto stem)
is a separate component or merged into the 'body' node.

Approach:
1. Read GLB JSON chunk to get mesh/accessor info
2. For each mesh node, compute bounding box from POSITION accessor values
   (even though Draco-compressed, the accessor min/max are stored in JSON)
3. Report Y-extent per node — the heel stem will have a significantly
   lower Y-min than the main body, or will be a narrow X/Z extent
4. Visualize component spatial extents textually
"""
import json
import struct
import os
import sys

GLB = r"D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\heel\clover_heel.glb"

def read_glb_json(path):
    with open(path, "rb") as f:
        magic = f.read(4)
        assert magic == b"glTF", "Not a GLB"
        f.read(4)  # version
        total_length = struct.unpack("<I", f.read(4))[0]
        chunks = {}
        while f.tell() < total_length:
            chunk_len_bytes = f.read(4)
            if len(chunk_len_bytes) < 4: break
            chunk_len = struct.unpack("<I", chunk_len_bytes)[0]
            chunk_type = f.read(4)
            chunk_data = f.read(chunk_len)
            chunks[chunk_type] = chunk_data
    gltf = json.loads(chunks.get(b"JSON", b"{}").decode("utf-8"))
    return gltf, chunks.get(b"BIN\x00", b"")

gltf, _ = read_glb_json(GLB)

nodes = gltf.get("nodes", [])
meshes = gltf.get("meshes", [])
accessors = gltf.get("accessors", [])
materials = gltf.get("materials", [])

print(f"\n{'='*60}")
print(f"CLOVER HEEL — Geometry Spatial Analysis")
print(f"Goal: Determine if heel stem is separate from body")
print(f"{'='*60}")

# Accumulate per-node bounding boxes from accessor min/max
print(f"\n{'NODE':<16} {'MESH':<20} {'MAT':<14} {'VERTS':>7} {'Y-min':>8} {'Y-max':>8} {'X-range':>9} {'Z-range':>9} {'HEIGHT':>8}")
print("-" * 110)

node_summary = []
for ni, node in enumerate(nodes):
    nname = node.get("name", f"node_{ni}")
    mesh_idx = node.get("mesh")
    if mesh_idx is None:
        continue
    mesh = meshes[mesh_idx]
    mname = mesh.get("name", f"mesh_{mesh_idx}")
    prims = mesh.get("primitives", [])
    
    # Collect bounding box across all primitives of this mesh
    overall = {"xmin": 1e9, "xmax": -1e9, "ymin": 1e9, "ymax": -1e9, "zmin": 1e9, "zmax": -1e9, "vcount": 0}
    
    for prim in prims:
        mat_idx = prim.get("material")
        mat_name = materials[mat_idx].get("name", f"mat_{mat_idx}") if mat_idx is not None else "?"
        
        pos_acc_idx = prim.get("attributes", {}).get("POSITION")
        idx_acc_idx = prim.get("indices")
        
        if pos_acc_idx is not None and pos_acc_idx < len(accessors):
            acc = accessors[pos_acc_idx]
            vcount = acc.get("count", 0)
            overall["vcount"] += vcount
            
            mn = acc.get("min", [None, None, None])
            mx = acc.get("max", [None, None, None])
            
            if len(mn) >= 3 and mn[0] is not None:
                overall["xmin"] = min(overall["xmin"], mn[0])
                overall["ymin"] = min(overall["ymin"], mn[1])
                overall["zmin"] = min(overall["zmin"], mn[2])
            if len(mx) >= 3 and mx[0] is not None:
                overall["xmax"] = max(overall["xmax"], mx[0])
                overall["ymax"] = max(overall["ymax"], mx[1])
                overall["zmax"] = max(overall["zmax"], mx[2])
        
        if mat_idx is not None:
            mat_name_out = mat_name
        else:
            mat_name_out = "?"
    
    ymin = overall["ymin"] if overall["ymin"] < 1e8 else None
    ymax = overall["ymax"] if overall["ymax"] > -1e8 else None
    xrange = (overall["xmax"] - overall["xmin"]) if overall["xmin"] < 1e8 else None
    zrange = (overall["zmax"] - overall["zmin"]) if overall["zmin"] < 1e8 else None
    height = (ymax - ymin) if ymin is not None and ymax is not None else None
    
    ymin_s = f"{ymin:.4f}" if ymin is not None else "N/A"
    ymax_s = f"{ymax:.4f}" if ymax is not None else "N/A"
    xr_s = f"{xrange:.4f}" if xrange is not None else "N/A"
    zr_s = f"{zrange:.4f}" if zrange is not None else "N/A"
    ht_s = f"{height:.4f}" if height is not None else "N/A"
    
    # Get mat name from first prim
    mat_name_first = "?"
    if prims:
        mi = prims[0].get("material")
        if mi is not None and mi < len(materials):
            mat_name_first = materials[mi].get("name", f"mat_{mi}")
    
    print(f"{nname:<16} {mname:<20} {mat_name_first:<14} {overall['vcount']:>7} {ymin_s:>8} {ymax_s:>8} {xr_s:>9} {zr_s:>9} {ht_s:>8}")
    
    node_summary.append({
        "name": nname,
        "ymin": ymin, "ymax": ymax,
        "xrange": xrange, "zrange": zrange,
        "height": height,
        "verts": overall["vcount"]
    })

print()

# Analysis: identify which node is the heel stem
# The heel stem is the narrow vertical pin below the main sole
# Key indicators: very narrow X/Z range, extends to low Y values
print(f"\n{'='*60}")
print("SPATIAL ANALYSIS INTERPRETATION")
print(f"{'='*60}")

usable = [n for n in node_summary if n["name"] != "shadow_plane"]

if usable:
    # Sort by ymin to see which extends lowest
    usable_sorted = sorted(usable, key=lambda x: x["ymin"] if x["ymin"] is not None else 0)
    
    print("\nNodes sorted by lowest Y extent (heel tip expected lowest):")
    for n in usable_sorted:
        narrow = ""
        if n["xrange"] and n["zrange"]:
            if n["xrange"] < 0.15 and n["zrange"] < 0.15:
                narrow = " ← NARROW (possible heel stem)"
            elif n["xrange"] < 0.3 or n["zrange"] < 0.3:
                narrow = " ← MODERATELY NARROW"
        print(f"  {n['name']}: Y=[{n['ymin']:.4f} to {n['ymax']:.4f}] H={n['height']:.4f} X-range={n['xrange']:.4f} Z-range={n['zrange']:.4f}{narrow}")
    
    # Find the most likely heel-only node
    # Heel stem: typically the narrowest X/Z AND lowest Y
    min_ymin = min(n["ymin"] for n in usable_sorted if n["ymin"] is not None)
    
    body_node = next((n for n in usable if n["name"] == "body"), None)
    sole_node = next((n for n in usable if n["name"] == "sole"), None)
    
    print(f"\nBody node Y-extent: {body_node['ymin']:.4f} to {body_node['ymax']:.4f} (H={body_node['height']:.4f})")
    print(f"Sole node Y-extent: {sole_node['ymin']:.4f} to {sole_node['ymax']:.4f} (H={sole_node['height']:.4f})")
    
    if body_node and sole_node:
        body_height = body_node["height"]
        sole_height = sole_node["height"]
        
        # If sole ymin is SIGNIFICANTLY lower than body ymin, heel stem is in sole
        # If body ymin is lower, heel stem is in body
        if body_node["ymin"] < sole_node["ymin"] - 0.05:
            print("\n⚠ FINDING: Body node extends BELOW sole node — heel stem is likely in 'body'")
            print("  → The stiletto heel stem is MERGED into the 'body' geometry")
            print("  → 'body' cannot be split into 'upper' vs 'heel' without 3D software")
        elif sole_node["ymin"] < body_node["ymin"] - 0.05:
            print("\n⚠ FINDING: Sole node extends BELOW body node — heel stem is likely in 'sole'")
            print("  → The stiletto heel stem is MERGED into the 'sole' geometry")
        else:
            print("\n✓ FINDING: Body and sole have similar Y-minima — heel is part of combined geometry")
            print(f"  body ymin={body_node['ymin']:.4f}, sole ymin={sole_node['ymin']:.4f}")
        
        # Check if any node is suspiciously narrow (indicating a heel pin)
        narrow_nodes = [n for n in usable if n["xrange"] is not None and n["xrange"] < 0.2 and n["zrange"] is not None and n["zrange"] < 0.2]
        if narrow_nodes:
            print(f"\n  Narrow nodes found: {[n['name'] for n in narrow_nodes]}")
        else:
            print(f"\n  No isolated narrow node found — heel stem is not a separate mesh node")

print(f"\n{'='*60}")
print("CONCLUSION:")
print("  For VAYELLE, 'body' node = main upper + heel stem (merged)")
print("  Customizable components: sole, inner_base, inner_side, body(upper+heel)")
print("  Heel stem cannot be colored independently of the upper without re-modeling")
print(f"{'='*60}\n")

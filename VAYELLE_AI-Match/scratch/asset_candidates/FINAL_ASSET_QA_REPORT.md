# VAYELLE — Final Technical Asset QA Report

**Date:** 2026-11-27  
**Workspace:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST`  
**Scope:** Evidence-based technical verification of the 3 selected GLB assets (`ctar0403_shoe.glb`, `natali_pp_model.glb`, `clover_heel.glb`). No VAYELLE app files, routes, templates, DB, or Git state were modified.

---

## Final Verdict

**READY FOR PROTOTYPE INTEGRATION.**  
All three selected assets load cleanly in Three.js (`r147.0`) with `DRACOLoader`, render with realistic proportions and PBR shading, and pass isolated single-component color-change verification.

### Fact vs. Assumption Separation
- **Verified Facts (Observed in this QA session):**
  - Exact file sizes, GLB JSON chunks, node hierarchies, primitive/material/texture counts, `TEXCOORD_0` presence, and Draco/WebP extension requirements via `deep_inspect_glb.py`.
  - Single-component isolation (`isolated_pass: true`) for all 7 materials of `ctar0403_shoe.glb`, all 8 materials of `natali_pp_model.glb`, and all 4 usable nodes of `clover_heel.glb` via `final_qa_verify.py` (Edge Headless CDP) and visual inspection of `qa_final/*.png`.
  - In `clover_heel.glb`, `body` (`24,736` tris) contains both the upper and the stiletto heel stem, while `sole` (`12,032` tris) contains the outsole and tiny bottom heel tip.
- **Previous Findings Reverified:**
  - `steve_madden_heels.glb` (`7,807,924` bytes) is a 1-material (`ASSET_MAT_MR`) scan and remains rejected.
  - `ctar0403_shoe.glb` carries `Nike Air Force Right` node naming (recorded as a commercial/public branding concern, not a technical blocker for local evaluation).
- **Unverified Assumptions:**
  - Commercial/public licensing for all 3 selected assets remains **Unknown** (no `LICENSE` files in source repositories).
  - Real-world mobile GPU frame rates under production lighting/shadows were not benchmarked (tested on SwiftShader WebGL).
- **Unsupported Features (Without Offline 3D Editing):**
  - Independent heel-stem vs. upper coloring on `clover_heel.glb`.
  - Independent midsole or heel-counter selection on `ctar0403_shoe.glb`.
  - Texture-swap customization on `clover_heel.glb` shoe parts (no diffuse `baseColorTexture` maps).

---

## 1. Primary Sneaker: `ctar0403_shoe.glb` (Grade A)

| Metric | Verified Value |
|---|---|
| **Path & Size** | `scratch/asset_candidates/sneaker/ctar0403_shoe.glb` — **13,544,676 bytes** (12.92 MB) |
| **GLTF / Draco** | glTF 2.0, `KHR_draco_mesh_compression` required (`KHR_materials_specular`, `KHR_materials_ior` used) |
| **Counts** | 4 nodes, 4 meshes, 7 primitives, 7 materials, 18 textures, 18 images, **90,208 triangles** |
| **UVs** | `TEXCOORD_0` ✓ on all 7 primitives (`TEXCOORD_1` ✗) |
| **Load Time (Local CDP)** | `1.05 s` |
| **Separation Type** | **Hybrid:** 3 separate child geometry nodes (`Laces.005`, `Shoe Flap.008`, `Shoe Flap.009`) + 1 parent node (`Nike Air Force Right`) with 4 named material primitives |

### Hierarchy & Component Mapping
- `Nike Air Force Right` (`Plane.040`):
  - `Prim[0]` `Sole` (5,195 verts / 6,561 tris) — colorTex, normalTex
  - `Prim[1]` `Insole` (1,173 verts / 2,200 tris) — normalTex
  - `Prim[2]` `Main_Body` (12,509 verts / 10,338 tris) — colorTex
  - `Prim[3]` `Main_Shoe_Inside` (1,655 verts / 2,431 tris) — colorTex, normalTex
- `Laces.005` (`Plane.041`) → `Laces` (31,490 verts / **62,976 tris**) — colorTex, normalTex
- `Shoe Flap.008` (`Plane.038`) → `Tag` (159 verts / 240 tris) — normalTex
- `Shoe Flap.009` (`Plane.039`) → `Flap` (2,904 verts / 5,462 tris) — colorTex, normalTex

### Isolated Testing & Performance
- **Isolated Color Tests:** `Main_Body`, `Sole`, `Laces`, `Flap`, `Tag`, `Insole`, `Main_Shoe_Inside` all passed `isolated_pass: true` (changing one left the other 6 unchanged). Verified visually in `qa_final/final_ctar_upper.png`, `final_ctar_sole.png`, and `final_ctar_laces.png`.
- **Performance Note:** 13.5 MB and 62,976 triangles in `Laces.005` alone (`90,208` total tris) is relatively heavy; acceptable for desktop, may benefit from decimation/texture resizing for mobile.

---

## 2. Backup Sneaker: `natali_pp_model.glb` (Grade B)

| Metric | Verified Value |
|---|---|
| **Path & Size** | `scratch/asset_candidates/sneaker/natali_pp_model.glb` — **248,280 bytes** (242 KB) |
| **GLTF / Draco** | glTF 2.0, `KHR_draco_mesh_compression` required |
| **Counts** | 1 node (`Shoe`), 1 mesh (`shoe`), 8 primitives, 8 materials, 14 textures, 2 images, **22,700 triangles** |
| **UVs** | `TEXCOORD_0` ✓ on all 8 primitives (`TEXCOORD_1` ✗) |
| **Load Time (Local CDP)** | `0.22 s` |
| **Separation Type** | **Material-primitive separation:** 1 GLTF mesh node split into 8 material primitives (Three.js `GLTFLoader` exposes them as 8 sub-meshes `shoe`..`shoe_7`) |

### Component Mapping & Isolated Testing
All 8 primitives (`laces`, `mesh`, `caps`, `inner`, `sole`, `stripes`, `band`, `patch`) passed `isolated_pass: true`. Verified visually in `qa_final/final_natali_upper.png`, `final_natali_sole.png`, and `final_natali_laces.png`.
- **Limitation:** Because all 8 regions belong to a single GLTF node (`Shoe`), geometry-level transforms per part are not cleanly separated, though runtime material cloning in Three.js works identically to separate meshes for color/material customization.

---

## 3. High Heel: `clover_heel.glb` (Grade B)

| Metric | Verified Value |
|---|---|
| **Path & Size** | `scratch/asset_candidates/heel/clover_heel.glb` — **256,524 bytes** (250 KB) |
| **GLTF / Extensions** | glTF 2.0, `KHR_draco_mesh_compression` + `EXT_texture_webp` required |
| **Counts** | 5 nodes, 5 meshes, 5 primitives, 5 materials, 1 texture, 1 image, **56,664 usable triangles** (pair) |
| **UVs** | `TEXCOORD_0` ✓ on all 5 primitives (`TEXCOORD_1` ✗) |
| **Separation Type** | **Geometry-node separation:** 4 usable shoe nodes (`body`, `sole`, `inner_base`, `inner_side`) + 1 rendering artifact (`shadow_plane`, 2 tris) |

### Component Mapping & Heel Stem Splitting Feasibility
- `body` (13,032 verts / 24,736 tris) — **Upper + stiletto heel stem merged**
- `sole` (8,079 verts / 12,032 tris) — **Outsole + tiny bottom heel tip**
- `inner_base` (2,186 verts / 4,096 tris) — **Insole/footbed**
- `inner_side` (8,379 verts / 15,800 tris) — **Interior side lining**
- `shadow_plane` (4 verts / 2 tris) — **Artifact; hide via `obj.visible = false`**

**Heel Stem Splitting Feasibility:**
- **Runtime Three.js splitting:** **Not feasible cleanly** — a spatial plane cut on `body` would produce jagged/unsealed triangles where the stiletto stem blends into the heel cup.
- **Offline Blender splitting:** **Feasible** — `body` has clean quad/triangle topology; an artist or script in Blender can select faces along the heel-stem edge loop, separate (`P` → Selection) into a `heel_stem` mesh node, cap the seam if needed, and re-export as Draco GLB.
- **Isolated Testing:** `body`, `sole`, `inner_base`, and `inner_side` all passed `isolated_pass: true` (`qa_final/final_clover_body.png`, `final_clover_sole.png`).

---

## 4. Rejected Reference
- `steve_madden_heels.glb` (`7,807,924` bytes) — 1 unified material (`ASSET_MAT_MR`), photogrammetry scan, no component separation.

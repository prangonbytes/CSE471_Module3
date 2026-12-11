# VAYELLE — Phase 1 Download Inventory (Handoff to Claude)

**Workspace:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST`  
**Staging Directory:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates`  
**Date:** 2026-11-27

## 1. Summary of Candidate Assets

| Category | Candidate Name | Origin | Filename | Size (bytes) | License Status | Component Clues |
|---|---|---|---|---:|---|---|
| **Sneaker** | Natali-PP Sneaker (`shoe-draco`) | Reused existing | `natali_pp_model.glb` | 248,280 | Unknown | 1 mesh, 8 primitives/materials (`laces`, `mesh`, `caps`, `inner`, `sole`, `stripes`, `band`, `patch`), 14 textures, Draco |
| **Sneaker** | ctar0403 Air Force Sneaker | New download | `ctar0403_shoe.glb` | 13,544,676 | Unknown | 4 meshes (`Laces.005`, `Shoe Flap.008`, `Shoe Flap.009`, `Nike Air Force Right`), 7 materials (`Laces`, `Tag`, `Flap`, `Sole`, `Insole`, `Main_Body`, `Main_Shoe_Inside`), 18 textures, Draco |
| **Sneaker** | AKmahim `Main.glb` | New download | `akmahim_main_sneaker.glb` | 177,144 | Unknown | 1 node (`Cube`), 1 mesh, 1 primitive, 1 material (`Material`), 1 texture |
| **Women's High Heel** | Clover Interactive 3D Heel | New download | `clover_heel.glb` | 256,524 | Unknown | 5 meshes/nodes (`sole`, `inner_base`, `inner_side`, `body`, `shadow_plane`), 5 named materials, 1 texture, Draco |
| **Women's High Heel** | Poly Pizza Platform Heel | New download | `polypizza_platform_heel.glb` | 300,324 | Verified (CC-BY 3.0, Marisha) | 10 meshes/nodes, 13 primitives, 2 materials (`mat23`, `mat22`), 0 textures |

---

## 2. Detailed Candidate Inventory

### Sneaker Candidates

1. **`natali_pp_model.glb`** *(Reused Existing — Primary Lightweight Sneaker)*
   - **Absolute Path:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\natali_pp_model.glb`
   - **Source URL:** `https://raw.githubusercontent.com/Natali-PP/3D-shoe-customizer/main/public/model.glb` (SHA-256 identical to `drcmda/floating-shoe/public/shoe-draco.glb`)
   - **Download Status:** Existing file preserved (248,280 bytes)
   - **License Status:** `Unknown` (neither repository contains a `LICENSE` file; local evaluation only)
   - **Description:** White knit/mesh athletic sneaker with laces, stripes, heel band/patch, inner lining, toe/heel caps, and sculpted sole.
   - **Limitations:** Uses `KHR_draco_mesh_compression`. Single mesh node with 8 primitives; needs Claude's visual/material customization verification.

2. **`ctar0403_shoe.glb`** *(Newly Downloaded — High-Detail Multi-Mesh Sneaker)*
   - **Absolute Path:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\ctar0403_shoe.glb`
   - **Source URL:** `https://raw.githubusercontent.com/ctar0403/3D-Shoe-Customization/main/public/models/shoe.glb`
   - **Download Status:** Downloaded & verified on disk (13,544,676 bytes)
   - **License Status:** `Unknown` (no `LICENSE` file in repository; local evaluation only)
   - **Description:** Detailed Air Force style low-top sneaker with separate lace/tongue/body meshes and 18 PBR textures.
   - **Limitations:** Large file size (~13.5 MB), Draco-compressed, and contains `Nike Air Force Right` node naming (trademark consideration for any non-prototype use).

3. **`akmahim_main_sneaker.glb`** *(Newly Downloaded — Low-Priority Backup)*
   - **Absolute Path:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\akmahim_main_sneaker.glb`
   - **Source URL:** `https://raw.githubusercontent.com/AKmahim/react-three-fiber-custom-shoe-designer/main/public/Main.glb`
   - **Download Status:** Downloaded & verified on disk (177,144 bytes)
   - **License Status:** `Unknown`
   - **Description:** Single-node (`Cube`) / single-material (`Material`) GLB bundled in a shoe designer repo; likely unified/unsuitable for part-level customization.

### Women's High-Heel Candidates

1. **`clover_heel.glb`** *(Newly Downloaded — Strongest Women's High-Heel Candidate)*
   - **Absolute Path:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\heel\clover_heel.glb`
   - **Source URL:** `https://raw.githubusercontent.com/sudhir9297/clover/main/public/heel.glb`
   - **Download Status:** Downloaded & verified on disk (256,524 bytes)
   - **License Status:** `Unknown` (no `LICENSE` file in `sudhir9297/clover`; local evaluation only)
   - **Description:** Women's high-heel pump built for an interactive 3D heel product configurator (`sole`, `inner_base`, `inner_side`, `body`, `shadow_plane`).
   - **Limitations:** Draco-compressed (`KHR_draco_mesh_compression`); includes a `shadow_plane` mesh that should be hidden/ignored in viewer verification.

2. **`polypizza_platform_heel.glb`** *(Newly Downloaded — CC-BY Backup)*
   - **Absolute Path:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\heel\polypizza_platform_heel.glb`
   - **Source URL:** `https://static.poly.pizza/e5daf492-27e6-49c6-96da-b354c4eb034b.glb` (Page: `https://poly.pizza/m/1BQ8a5WQ9o_`)
   - **Download Status:** Downloaded & verified on disk (300,324 bytes)
   - **License Status:** `Verified` — CC-BY 3.0 by Marisha
   - **Description:** Multi-mesh platform heel (10 meshes, 13 primitives, 4,168 triangles).
   - **Limitations:** Untextured (`0` textures, 2 generic materials `mat23`/`mat22`) and lower-poly stylized geometry.

---

## 3. Preserved Prior Files & Rejected Assets

- `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\mint_white_leather_sneaker.glb` (1,641,524 bytes) — previously rejected (Grade C, single mesh).
- `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\verify_natali_sneaker.html` (4,116 bytes) — existing Three.js verification page.
- `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\natali_default.png` (55,969 bytes) — existing default render screenshot.
- `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\sneaker\natali_customized.png` (7,234 bytes) — incomplete screenshot from prior run.

---

## 4. Sources Checked That Failed or Were Unsuitable

- **Sketchfab:** Download requires login authentication.
- **CGTrader:** Public-domain sneaker search URL returned 404.
- **Free3D:** Returned HTTP 403 Forbidden; prior candidate was Editorial-Only.
- **Amazon Berkeley Objects (ABO):** Checked first 10 MB of `listings.json` (1,485 3D items); contains furniture/home goods (e.g., shoe cabinets), not wearable footwear.
- **Internet Archive:** 0 results for high-heel GLB/glTF.
- **Gazebo Fuel (Google Scanned Objects):** Contains CC-BY 4.0 single-mesh scanned sneakers/boat shoes, no women's high heels.
- **Poly Pizza (other 7 heel search results):** Low-poly/stylized boots, sandals, stiletto (154–2,032 tris) or unrelated (`Master Sword`).

---

## 5. Recommendations for Claude (Phase 2)

1. **Inspect `clover_heel.glb` first** for the Women's High Heel slot: decode Draco geometry, inspect proportions/realism/UVs across `sole`, `inner_base`, `inner_side`, `body`, and verify browser rendering + independent part coloring.
2. **Inspect `ctar0403_shoe.glb` and `natali_pp_model.glb`** for the Sneaker slot: compare `ctar0403_shoe.glb` (richer 4-mesh / 18-texture retail look, 13.5 MB) vs. `natali_pp_model.glb` (compact 248 KB, 8 primitives, already confirmed visually realistic in `natali_default.png`), and test independent component customization on both.

---

## 6. Safety & Integrity Confirmation

- Main VAYELLE application files, routes, templates, JavaScript, CSS, and MongoDB database were **not modified**.
- No Git operations were performed and Blender was not installed.
- All Phase 1 downloads and inventory files reside strictly inside `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST\scratch\asset_candidates\`.

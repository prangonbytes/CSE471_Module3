# VAYELLE — Phase 2: 3D GLB Optimization & Cloudinary Migration Report

**Date:** 2026-12-03  
**Database:** `vayelle_db` (collection: `shoes`)  
**Cloudinary Folder:** `vayelle/models/shoes` (`resource_type="image"`, untransformed)  
**Optimized Output Directory:** `scratch/optimized_glb/` (all 5 original GLB files remain untouched)

---

## 1. Optimization Summary Table

| Model | Original Size | Optimized Size | Reduction | Cloudinary Status | Structural / Visual Check |
|---|---:|---:|---:|---|---|
| `vayelle-runner` (`ctar0403_shoe.glb`) | `13,544,676` B (`12.92 MiB`) | `3,515,372` B (`3.35 MiB`) | **-74.0%** | Uploaded (`vayelle/models/shoes/vayelle-runner_71dad2573a6e`) | Meshes 4==4, Mats/Nodes exact, `bbox_max_delta=0.000e+0` |
| `vayelle-atelier` (`customizer_shoe.glb`) | `10,508,240` B (`10.02 MiB`) | `4,107,032` B (`3.92 MiB`) | **-60.9%** | Uploaded (`vayelle/models/shoes/vayelle-atelier_f0e10c4de675`) | Meshes 20==20, Tris 311,998==311,998, `bbox_max_delta=0.000e+0` |
| `imported-adidas_etrusco_libero` (`adidas_etrusco_libero.glb`) | `11,527,848` B (`10.99 MiB`) | `3,990,532` B (`3.81 MiB`) | **-65.4%** | Uploaded (`vayelle/models/shoes/imported-adidas_etrusco_libero_099e43754b25`) | Meshes 2==2, Tris 228,060==228,060, `bbox_max_delta=4.181e-3` |
| `imported-free_shoe_model` (`free_shoe_model.glb`) | `10,938,976` B (`10.43 MiB`) | `1,782,864` B (`1.70 MiB`) | **-83.7%** | Uploaded (`vayelle/models/shoes/imported-free_shoe_model_dc82cc114af1`) | Meshes 4==4, Tris 327,600==327,600, `bbox_max_delta=9.441e-5` |
| `imported-sneaker_b33` (`sneaker_b33.glb`) | `23,241,992` B (`22.17 MiB`) | `4,480,768` B (`4.27 MiB`) | **-80.7%** | Uploaded (`vayelle/models/shoes/imported-sneaker_b33_e6d9a6e16283`) | Meshes 10==10, Tris 99,428==99,428, `bbox_max_delta=0.000e+0` |

**Models that could not safely reach 10 MiB:** None — all 5 models reached `1.70 MiB – 4.27 MiB` without mesh decimation or texture downscaling.

---

## 2. Optimization Method & Technical Details

Using an isolated `@gltf-transform/cli` + `sharp` + `draco3dgltf` installation in `scratch/gltf_tools/` (no project-wide `package.json` changes):

1. **Geometry-Heavy Models (`vayelle-atelier`, `imported-adidas_etrusco_libero`, `imported-free_shoe_model`):**
   - Applied `gltf-transform draco` (`KHR_draco_mesh_compression`) only.
   - Zero texture modifications; all original JPEG/PNG textures, UV coordinates, material names, and node names (including `vayelle-atelier` `hiddenNodes`) were preserved verbatim.
2. **Texture-Heavy Model (`vayelle-runner` — already Draco-compressed, 18 × `1229x1229` PNGs):**
   - Applied `gltf-transform webp --quality 90` at full `1229x1229` resolution (`EXT_texture_webp`), followed by `gltf-transform draco` (`KHR_draco_mesh_compression`).
3. **Combined Geometry + Texture-Heavy Model (`imported-sneaker_b33` — 6.45 MiB geometry + 15.69 MiB of 31 PNGs):**
   - Applied `gltf-transform webp --quality 90` at full original texture dimensions (`EXT_texture_webp`), followed by `gltf-transform draco` (`KHR_draco_mesh_compression`).

### Three.js Loader & Compatibility Updates

- `app/static/js/GLTFLoader.js` (Three.js r128) natively supports both `KHR_draco_mesh_compression` and `EXT_texture_webp`.
- Because `vayelle-atelier`, `imported-adidas_etrusco_libero`, `imported-free_shoe_model`, and `imported-sneaker_b33` had `"draco": false` in `shoe_configs.js`, `DRACOLoader` attachment in `app/templates/studio.html`, `app/templates/viewer.html`, and `app/static/js/vayelle_3d_viewer.js` was updated to always attach `THREE.DRACOLoader` whenever available (so both Draco-compressed Cloudinary GLBs and non-Draco local fallbacks decode seamlessly).

---

## 3. Cloudinary & MongoDB Atlas Results

- **Cloudinary Uploads:** All 5 optimized GLBs uploaded to `vayelle/models/shoes` with `resource_type="image"` and no transformations; the 17 previously uploaded models were not re-uploaded.
- **MongoDB Atlas (`vayelle_db.shoes`):**
  - Updated existing documents: `Urban Runner` (`6af34e8d8b606f2441dea532`), `Retro Flex` (`6af34e8d8b606f2441dea535`) — both sharing `vayelle-runner`.
  - Inserted/updated remaining canonical 3D records: `VAYELLE Runner`, `VAYELLE Atelier`, `Adidas Etrusco Libero`, `Free Shoe Model`, `Sneaker B33`.
  - **Total 3D-backed documents with `model_url` in `vayelle_db.shoes`:** `25` (referencing **all 22 unique configured GLB models**).
  - Existing `_id`s, product images, prices, categories, and Manager-uploaded custom models were preserved.

---

## 4. Verification & Test Results

- **Pytest (`py -3.13 -m pytest tests/test_cloudinary_3d_sync.py tests/test_cloudinary_service.py tests/test_shared_catalog_migration.py tests/test_vayelle_3d_integration.py -q`):** **68 passed**, 0 failed (20 subtests passed).
- **Live Cloudinary GLB Binary Verification (all 22 unique URLs):** HTTP `200`/`206`, `Content-Type: model/gltf-binary`, valid `b'glTF'` header for **22 / 22** URLs.
- **Draco Decode & Bounding-Box Parity (`@gltf-transform/core` + `draco3dgltf`):** All 5 optimized GLBs decoded cleanly with exact material/node/mesh counts and `bbox_max_delta <= 4.181e-3`.
- **Flask Route Verification (`/studio` and `/viewer`):** Returned HTTP `200` with the corresponding Cloudinary `model_url` injected for all 5 newly optimized models.

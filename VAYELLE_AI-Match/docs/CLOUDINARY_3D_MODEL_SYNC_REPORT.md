# VAYELLE — Cloudinary 3D GLB Model Sync Report

**Date:** 2026-12-03  
**Database:** `vayelle_db` (collection: `shoes`)  
**Cloudinary Cloud:** `jrhwnxlz`  
**Cloudinary Folder:** `vayelle/models/shoes`  
**Cloudinary Resource Type:** `image` (untransformed; no `f_auto`, `q_auto`, or resize transformations)

---

## 1. Discovered Model Inventory

`app/static/js/shoe_configs.js` (`VAYELLE_SHOE_CONFIGS`) defines **22 unique configured GLB models** (150.95 MiB total):

- **5 legacy/base models:** `vayelle-runner`, `cloud-street`, `vayelle-heel`, `vayelle-atelier`, `vayelle-court`
- **17 imported models:** `imported-adidas_etrusco_libero` through `imported-zapato_de_salon_slingback`

### Duplicate & Unconfigured Files

- **Duplicate binary files skipped (2):**
  - `app/static/assets/shoes/6af34e8d8b606f2441dea532/model.glb` (identical SHA-256 `3e4c87bfd170...` to `app/static/models/customizer_shoe.glb`)
  - `app/static/models/sneaker_realistic/MaterialsVariantsShoe.glb` (identical SHA-256 `e1d7cb190382...` to `app/static/models/sneaker.glb`)
- **Unconfigured preview-only GLB reported separately (not added to catalog):**
  - `app/static/models/heel_realistic/black-high-heel-shoe.glb` (`1,225,104` bytes)

---

## 2. Cloudinary Upload Summary

| Metric | Count |
|---|---|
| Total unique configured GLB files | 22 |
| Uploaded successfully to Cloudinary | 17 |
| Existing Cloudinary assets reused | 0 (initial run) |
| Duplicate files skipped | 2 |
| Failed uploads (exceeded Cloudinary Free plan 10 MiB limit) | 5 |

### Uploaded Models (17)

1. `cloud-street` → `vayelle/models/shoes/cloud-street_4c9fffdbe51a`
2. `vayelle-heel` → `vayelle/models/shoes/vayelle-heel_2fdae02086f7`
3. `vayelle-court` → `vayelle/models/shoes/vayelle-court_e1d7cb190382`
4. `imported-air_jordan_1` → `vayelle/models/shoes/imported-air_jordan_1_eaccb9175b08`
5. `imported-ankle_strap_sandal_high_heels` → `vayelle/models/shoes/imported-ankle_strap_sandal_high_heels_fc55f2e3b62a`
6. `imported-caged_heels_v1` → `vayelle/models/shoes/imported-caged_heels_v1_cf82b5716971`
7. `imported-cat_shoe_-_left` → `vayelle/models/shoes/imported-cat_shoe_-_left_5ec99110e5ce`
8. `imported-chain_strap_high_heels` → `vayelle/models/shoes/imported-chain_strap_high_heels_e44bd3263c42`
9. `imported-curvy_sandal_high_heels` → `vayelle/models/shoes/imported-curvy_sandal_high_heels_1d8a8d6df2f7`
10. `imported-duinn_shoes_womens_hiking_sandal_sport` → `vayelle/models/shoes/imported-duinn_shoes_womens_hiking_sandal_sport_a4a5de959e3e`
11. `imported-leather_jewel` → `vayelle/models/shoes/imported-leather_jewel_097375156329`
12. `imported-leather_shoes` → `vayelle/models/shoes/imported-leather_shoes_23a4d2edc9c1`
13. `imported-nike_east_k_75_low_poly_freebie` → `vayelle/models/shoes/imported-nike_east_k_75_low_poly_freebie_b4d3914910cd`
14. `imported-skechers_shoe` → `vayelle/models/shoes/imported-skechers_shoe_b228520c96da`
15. `imported-used_canguro_shoes_____free` → `vayelle/models/shoes/imported-used_canguro_shoes_____free_8f56a2cdda91`
16. `imported-ysl_high_heels` → `vayelle/models/shoes/imported-ysl_high_heels_c56c7fd2f82b`
17. `imported-zapato_de_salon_slingback` → `vayelle/models/shoes/imported-zapato_de_salon_slingback_02cf542f5cac`

### Failed Uploads (5 — Cloudinary Free Plan 10 MiB Limit)

Cloudinary's Free plan enforces a `10,485,760` byte (10 MiB) maximum per `resource_type="image"` upload. The following 5 models exceeded this limit and were **not** written to MongoDB (`model_url` remains unset so they safely fall back to their local `/static/models/...` paths):

1. `vayelle-runner` (`ctar0403_shoe.glb` — `13,544,676` bytes)
2. `vayelle-atelier` (`customizer_shoe.glb` — `10,508,240` bytes)
3. `imported-adidas_etrusco_libero` (`adidas_etrusco_libero.glb` — `11,527,848` bytes)
4. `imported-free_shoe_model` (`free_shoe_model.glb` — `10,938,976` bytes)
5. `imported-sneaker_b33` (`sneaker_b33.glb` — `23,241,992` bytes)

---

## 3. MongoDB Atlas Migration Summary

- **Collection modified:** `vayelle_db.shoes`
- **Pre-migration backup:** `scratch/backups/shoes_backup_20261203_165846.json` (14 original documents)
- **Existing product records updated (`$set`):** 2 (`Cloud Street`, `Mono Classic` — both sharing the `cloud-street` Cloudinary URL)
- **New imported/3D product records inserted:** 16 (`vayelle-heel`, `vayelle-court`, and 14 imported models)
- **Total documents in `vayelle_db.shoes` after sync:** 30
- **Conflicts / Manager-uploaded custom models overwritten:** 0
- **Idempotency:** Yes — deterministic `public_id`s (`vayelle/models/shoes/<model_config_id>_<sha256[:12]>`) and stable product matching ensure re-running `--execute` reuses existing Cloudinary assets and creates zero duplicate MongoDB documents.

---

## 4. Files Added & Modified

- **Backend / Migration:**
  - `app/cloudinary_service.py` — added `validate_glb_file()`, `calculate_file_sha256()`, `build_model_public_id()`, and `upload_shoe_model()` (existing image upload functions untouched).
  - `scripts/sync_3d_models_to_atlas.py` — dedicated `--dry-run` / `--execute` 3D GLB migration script with Atlas verification, pre-mutation backup, SHA-256 deduplication, and `$set`-only updates.
  - `app/routes/main.py` — added `_find_db_shoe()` so `/shoe/<shoe_id>`, `/studio`, and `/viewer` resolve Atlas documents (including `model_url`) by ObjectId, string `_id`, `shoe_id`, or `shoe_name`.
- **Frontend:**
  - `app/templates/studio.html` — added `resolveProductModelConfig()` to override `cfg.modelPath` with `model_url` / `cloudinary_model.secure_url` on initial load and product switching, with automatic fallback to local `modelPath`.
  - `app/templates/viewer.html` — resolves `SERVER_SHOE.model_url` / `cloudinary_model.secure_url` before `loadVayelleGLB()`, preserving Manager-uploaded `model.path` handling and local fallback.
- **Tests:**
  - `tests/test_cloudinary_3d_sync.py` — unit & integration tests for GLB validation/upload, Atlas migration idempotency, conflict preservation, and Studio/Viewer route injection.

---

## 5. Verification & Test Results

- **Pytest (`py -3.13 -m pytest tests/test_cloudinary_3d_sync.py tests/test_cloudinary_service.py tests/test_shared_catalog_migration.py tests/test_vayelle_3d_integration.py -q`):**
  - **68 passed**, 0 failed (20 subtests passed).
- **Live Cloudinary HTTP & GLB binary verification:**
  - HTTP `Range: bytes=0-15` request to `vayelle-heel` `model_url` returned HTTP `206`, `Content-Type: model/gltf-binary`, magic bytes `b'glTF'`.
- **Live Flask route verification against Atlas (`vayelle_db.shoes`):**
  - `/studio?shoe_id=vayelle-heel` → `200`, injects Cloudinary `.glb` URL.
  - `/studio?shoe_id=imported-air_jordan_1` → `200`, injects Cloudinary `.glb` URL.
  - `/viewer?shoe_id=vayelle-heel` → `200`, injects Cloudinary `.glb` URL.
  - `/studio?shoe_id=vayelle-runner` → `200`, falls back cleanly to local `/static/models/sneaker/ctar0403_shoe.glb`.

---

## 6. Remaining Limitations

1. **5 models > 10 MiB:** Because Cloudinary's Free plan caps `resource_type="image"` uploads at 10 MiB (`10,485,760` bytes), the 5 models listed in Section 2 remain served from their local `/static/models/...` paths until either the Cloudinary plan limit is raised or those 5 GLBs are further Draco/mesh-compressed below 10 MiB and `sync_3d_models_to_atlas.py --execute` is re-run.
2. **Browser WebGL verification:** Route HTML injection and live Cloudinary GLB binary delivery were verified via Flask test client and HTTP requests; interactive WebGL canvas rendering in a desktop browser was not executed in this headless run.

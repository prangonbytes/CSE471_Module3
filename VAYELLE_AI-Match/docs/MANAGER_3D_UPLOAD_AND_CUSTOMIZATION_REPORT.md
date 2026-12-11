# VAYELLE — Manager 3D GLB Upload & Dynamic Customization Report

**Date:** 2026-12-03  
**Database:** `vayelle_db` (collection: `shoes`)  
**Cloudinary Folders:**
- **3D GLB Models:** `vayelle/models/shoes` (`resource_type="image"`, untransformed)
- **6-Angle Model Previews:** `vayelle/models/previews` (`resource_type="image"`, PNG)
- **Product Cover Images:** `vayelle/shoes` (existing pipeline preserved)

---

## 1. What Was Implemented

### 1.1 Cloudinary-Based Manager GLB & Preview Storage
- **`app/cloudinary_service.py`**:
  - Added `DEFAULT_PREVIEW_FOLDER = "vayelle/models/previews"`.
  - Added `upload_shoe_model_preview(image_bytes, preview_prefix, view_key, folder=DEFAULT_PREVIEW_FOLDER)` to upload generated PNG views with deterministic SHA-256-prefixed `public_id`s and idempotent reuse.
  - Added `delete_cloudinary_asset(public_id, resource_type="image")` for best-effort rollback of newly uploaded assets on partial failure.
- **`app/routes/manager.py` (`POST /manager/shoes/add`)**:
  - Validates the GLB v2 binary/mesh structure (`validate_glb_bytes()`), all 6 PNG previews (`_valid_preview_file()`), and the cover image before any Cloudinary upload.
  - Blocks duplicate product names (case-insensitive) and duplicate GLB SHA-256 hashes before uploading.
  - Streams the GLB via a temporary file to `upload_shoe_model()` (`vayelle/models/shoes`) and immediately deletes the temporary file in a `finally:` block — **no permanent local `.glb` or `.png` files are written under `app/static/uploads/`**.
  - Uploads all 6 generated previews to `vayelle/models/previews`.
  - Tracks newly created `public_id`s and rolls them back via `delete_cloudinary_asset()` if any preview upload or MongoDB `insert_one()` fails.

### 1.2 Dynamic 3D Component Mapping System
- **`app/static/js/glb_preview_generator.js`**:
  - Extracted shared `parseGLBFile(file)` and added `inspect(file)` + `extractComponents(model)` + `suggestCategory(meshName, materialName)`.
- **`app/templates/manager/dashboard.html`**:
  - Selecting a `.glb` file triggers `VAYELLEPreviewGenerator.inspect(file)` and displays `#glbComponentMappingSection` with each detected mesh and material.
  - Admins can assign each component to: `Upper`, `Sole / Outsole`, `Midsole`, `Heel`, `Laces`, `Tongue`, `Straps`, `Other Customizable Part`, or `Preserve Original (Non-editable)`.
  - Multiple meshes/materials can be assigned to the same category.
  - On submit, `serializeComponentMapping()` writes the structured mapping to `component_mapping_json`.
- **`app/routes/manager.py`**:
  - `_parse_component_mapping()` sanitizes `component_mapping_json` and derives `editable_components` from the assigned category labels.

### 1.3 Studio, Viewer & Catalog Integration
- **`app/catalog_utils.py`**:
  - `product_shoe_type()` recognizes `model_url` as a 3D model indicator.
  - `enrich_product()` accepts `https://` / `http://` Cloudinary URLs in `preview_images['three_quarter']` when populating `image_url`.
- **`app/templates/studio.html` & `app/templates/viewer.html`**:
  - Added `buildDynamicConfigFromMapping(product)` / `buildViewerDynamicConfig(product)` to convert `product.component_mapping` + `product.model_url` into a `VAYELLE_SHOE_CONFIGS`-compatible configuration at runtime.
  - Only categories actually mapped in `component_mapping` are rendered in the customization UI (`supportsSoleProfile` is enabled only when `sole` is mapped).
  - Existing 22 curated models (`shoe_configs.js`) and older Manager-uploaded records with local `model.path` / `model_path` remain fully supported via fallback.

---

## 2. MongoDB Document Structure (Manager 3D Uploads)

Newly uploaded customizable shoes in `vayelle_db.shoes` store:
- `model_url`: Cloudinary `secure_url` for the `.glb` asset
- `cloudinary_model`: `{ provider, resource_type, format, public_id, asset_id, secure_url, version, bytes, sha256, original_filename }`
- `preview_images`: `{ three_quarter, side, front, rear, top, bottom }` (all Cloudinary URLs)
- `cloudinary_previews`: per-view Cloudinary metadata (`public_id`, `asset_id`, `secure_url`, `version`, `bytes`, `format`)
- `component_mapping`: `{ categories: { <catKey>: { key, label, meshes: [...], materials: [...] } } }`
- `editable_components`: list of assigned category labels
- `model`: `None`, `model_path`: `None` (preserving `model.path` / `model_path` only for legacy local uploads)

---

## 3. Automated Test Results

Executed `py -3.13 -m pytest tests/test_manager_3d_upload.py tests/test_cloudinary_3d_sync.py tests/test_cloudinary_service.py tests/test_shared_catalog_migration.py tests/test_vayelle_3d_integration.py tests/test_integrated_features.py -q`:

- **81 passed**, 0 failed (20 subtests passed).
- Covered in `tests/test_manager_3d_upload.py`:
  - Cloudinary upload of GLB (`vayelle/models/shoes`) and 6 previews (`vayelle/models/previews`) with `component_mapping` saved in MongoDB and rendered in `/explore`, `/studio`, and `/viewer`.
  - Rollback of newly uploaded Cloudinary assets when a partial preview upload fails (no orphaned DB record).
  - Duplicate product name blocking before Cloudinary upload.

---

## 4. Remaining Limitations

- **Cloudinary Free plan 10 MiB limit:** While `validate_glb_bytes()` allows up to 50 MB, Cloudinary Free plan rejects `resource_type="image"` uploads larger than `10,485,760` bytes (10 MiB) unless the GLB is Draco/WebP-optimized beforehand or the Cloudinary plan limit is raised.
- **Browser WebGL interaction:** Server-side routes, HTML/JS injection, and MongoDB/Cloudinary integration were verified via `pytest` and Flask test client; interactive mouse-driven rendering of a newly uploaded Manager GLB in a live browser was not executed in this headless run.

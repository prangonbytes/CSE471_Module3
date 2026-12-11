# VAYELLE — Targeted High-Heel Asset Search Handoff

**Date:** 2026-11-27  
**Workspace:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST`  
**Scope:** Targeted search for a realistic women's high-heel GLB with an **independently selectable heel stem** (separate from upper/body and outsole).

---

## Executive Summary

Targeted searches across GitHub footwear configurators, Poly Pizza, Hugging Face, Creazilla, GitLab, and Clara.io did **not** yield a publicly downloadable, unauthenticated GLB with a genuinely separate heel-stem mesh that outperforms the existing fallback [`clover_heel.glb`](file:///D:/Cse%20471%20project%20test/VAYELLE_INTEGRATION_TEST/scratch/asset_candidates/heel/clover_heel.glb).

One new realistic high-heel GLB (`steve_madden_heels.glb`) was downloaded and validated, but lightweight GLB inspection confirmed it is a single-material photogrammetry scan (`ASSET_MAT_MR`) with no component separation.

---

## Newly Downloaded & Validated Candidate

### `steve_madden_heels.glb`
- **Source Repo:** https://github.com/PathumiJayasiri/3D-online-footweare-system
- **Direct Download URL:** https://raw.githubusercontent.com/PathumiJayasiri/3D-online-footweare-system/main/public/heels_shoes_steve_madden_womens.glb
- **Local Path:** `scratch/asset_candidates/heel/steve_madden_heels.glb`
- **File Size:** 7,807,924 bytes (7.45 MB)
- **Download Status:** Downloaded and validated (`deep_inspect_glb.py`)
- **License Status:** Unknown (Sketchfab-origin FBX conversion re-hosted in GitHub repo without a LICENSE file)
- **Visual Description:** Realistic women's high-heel shoe (3D photogrammetry scan).
- **Nodes / Meshes:** `Sketchfab_model` → `5eece2bde1d5483db41d7d8c3c5048a7.fbx` → `RootNode` → `Steve_Madden` → 2 vertex-split meshes (`Steve_Madden_ASSET_MAT_MR_0`, 65,532 + 24,500 vertices)
- **Materials / Textures:** 1 material (`ASSET_MAT_MR`), 3 textures (color, normal, occlusion)
- **Separate Heel Mesh?** **No**
- **Separate Upper / Outsole?** **No**
- **Limitations:** Single unified material scan; cannot customize heel, upper, outsole, or insole independently without manual 3D mesh segmentation.

---

## Sources Checked & Ruled Out

- **GitHub (19+ configurator repos & stiletto/heel queries):** Almost all configurators reuse sneaker models (`shoe-draco.glb`). `d3dx13/Stiletto-3D-Model` contains only SolidWorks `.SLDASM` files (no GLB).
- **Poly Pizza (`high+heel`, `stiletto`, `heels`, `pump`):** Inspected 14 models via GLB header Range requests; all were tiny low-poly assets (8–56 KB, 1–2 primitives) or mismatched objects (e.g., `d1ObkvlzSk-` is "Master Sword").
- **Creazilla (`3831776-set-of-heels-3d-model`):** Returned HTTP 403 Forbidden.
- **Clara.io API:** Connection timed out.
- **Hugging Face (GSO / ABO):** Single-mesh photogrammetry scans without separated components.

---

## Recommendation for Next Step

- **Do not** use `steve_madden_heels.glb` for component customization (1 unified material).
- **Retain `clover_heel.glb` (Grade B)** as the best available realistic high-heel candidate (`body`, `sole`, `inner_base`, `inner_side`), and if independent heel-stem customization is strictly required, split the stiletto heel stem from the `body` mesh in Blender/3D software.

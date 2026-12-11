# VAYELLE — Asset Acquisition Final QA Report
## Phase 2: Verified Component Customization, Draco Browser Rendering & Final Grades

**Project:** VAYELLE Custom Shoe Design Platform  
**Workspace:** `D:\Cse 471 project test\VAYELLE_INTEGRATION_TEST`  
**QA Completed:** 2026-11-27  
**Scope:** Targeted Final QA Audit (all files confined to `scratch/asset_candidates/`, no VAYELLE app/DB/Git changes)

---

## Grading Criteria

| Grade | Requirement |
|-------|-------------|
| **A** | Meaningful separate geometry with demonstrated independent customization meeting category requirements |
| **B** | Meaningful primitive/material-region or partial-node customization demonstrated, with documented component limitations |
| **C** | No meaningful independent customization or non-shoe asset — **REJECT** |

---

## Key QA Corrections & Findings

1. **Clover High Heel (`clover_heel.glb`) — Downgraded from A to B:**  
   Visual node-isolation tests (`qa_clover_sole_only.png` and `qa_clover_body_only.png`) proved that the stiletto heel stem is **merged into the `body` mesh**. The `sole` mesh (whose `Y-min = 0.0022`) contains only the outsole and the tiny bottom heel tip/cap. Therefore, `body`, `sole`, `inner_base`, and `inner_side` are independently customizable, **but the heel stem cannot be customized independently from the upper without modifying the GLB**.
2. **Draco Browser Rendering — Fixed & Verified via Edge CDP (`qa_cdp_verify.py`):**  
   Previous `--virtual-time-budget` captures terminated before remote Draco WASM decoding finished. Switching to Edge Headless + Chrome DevTools Protocol polling `window.__MODEL_LOADED__` produced complete, verified renders (57–103 KB) for all three Draco candidates in default, targeted-customized, and rainbow states.
3. **CTAR0403 Sneaker (`ctar0403_shoe.glb`) — Reassessed as Grade A (Private Local Evaluation):**  
   Tested objectively without rejecting for node naming. Independent customization of `Main_Body` (upper), `Sole`, and `Laces` was demonstrated while `Insole`, `Main_Shoe_Inside`, `Tag`, and `Flap` remained unchanged. Branding concern (`Nike Air Force Right` node name) is recorded separately for future public/commercial release.
4. **PolyPizza "Platform Heel" (`polypizza_platform_heel.glb`) — Rejected (Grade C):**  
   Visual inspection of `qa_polypizza_default.png` revealed the model is an industrial **scaffolding/platform structure**, not a women's high-heel shoe.

---

## Final Summary Table

| Candidate | Category | Grade | Nodes / Prims / Mats | Customization Verified | Branding / License Note | Recommendation |
|-----------|----------|-------|----------------------|------------------------|-------------------------|----------------|
| `ctar0403_shoe.glb` | Sneaker | **A** | 4 / 7 / 7 | Upper, Sole, Laces + separate nodes | Node named `Nike Air Force Right`; license unknown | ✅ **PRIMARY (Local Eval)** |
| `natali_pp_model.glb` | Sneaker | **B** | 1 / 8 / 8 | 8 named material primitives | Non-branded; license unknown | ✅ **CLEAN ALTERNATIVE** |
| `akmahim_main_sneaker.glb` | Sneaker | **C** | 1 / 1 / 1 | 24-vertex cube placeholder | — | ❌ **REJECTED** |
| `clover_heel.glb` | Heel | **B** | 5 / 5 / 5 (4 usable) | `body`, `sole`, `inner_base`, `inner_side` (heel stem merged into `body`) | Non-branded; license unknown | ✅ **BEST AVAILABLE HEEL** |
| `polypizza_platform_heel.glb` | Heel | **C** | 10 / 13 / 2 | Scaffolding platform, not a shoe | CC-BY 3.0 | ❌ **REJECTED** |

---

## Detailed QA Results

### 1. `ctar0403_shoe.glb` — Grade A (Recommended Sneaker for Local Evaluation)
- **File:** `scratch/asset_candidates/sneaker/ctar0403_shoe.glb` (13,544,676 bytes, Draco)
- **Structure:** 4 separate mesh nodes (`Nike Air Force Right` [4 primitives: `Sole`, `Insole`, `Main_Body`, `Main_Shoe_Inside`], `Laces.005` [`Laces`], `Shoe Flap.008` [`Tag`], `Shoe Flap.009` [`Flap`]), 18 PBR textures.
- **Customization Test (`qa_ctar0403_customized.png`):**
  - Modified `Main_Body` → `#cc2222` (red), `Sole` → `#111111` (dark), `Laces` → `#2266dd` (blue).
  - Verified unchanged: `Insole` (`#cccccc`), `Main_Shoe_Inside` (`#ffffff`), `Tag` (`#cccccc`), `Flap` (`#ffffff`).
- **Screenshots:** `sneaker/qa_ctar0403_default.png` (67,570 B), `sneaker/qa_ctar0403_customized.png` (94,426 B), `sneaker/qa_ctar0403_rainbow.png` (96,722 B).
- **Branding Note (Separate):** Node `Nike Air Force Right` references a trademarked Nike product; legal clearance or model replacement is required before public/commercial deployment.

### 2. `natali_pp_model.glb` — Grade B (Clean Non-Branded Sneaker Alternative)
- **File:** `scratch/asset_candidates/sneaker/natali_pp_model.glb` (248,280 bytes, Draco)
- **Structure:** 1 mesh node (`Shoe`), 8 named material primitives (`laces`, `mesh`, `caps`, `inner`, `sole`, `stripes`, `band`, `patch`), 14 textures.
- **Customization Test (`qa_natali_customized.png`):**
  - Modified `mesh` (upper) → `#cc2222` (red), `sole` → `#111111` (dark), `laces` → `#2266dd` (blue).
  - Verified unchanged: `stripes`, `band`, `patch`, `caps`, `inner` (all remained `#ffffff`).
- **Screenshots:** `sneaker/qa_natali_default.png` (65,069 B), `sneaker/qa_natali_customized.png` (103,582 B), `sneaker/qa_natali_rainbow.png` (101,644 B).

### 3. `clover_heel.glb` — Grade B (Best Available Heel, with Heel-Stem Limitation)
- **File:** `scratch/asset_candidates/heel/clover_heel.glb` (256,524 bytes, Draco + `EXT_texture_webp`)
- **Structure:** 5 mesh nodes (`body`, `sole`, `inner_base`, `inner_side`, plus `shadow_plane` artifact hidden in UI).
- **Heel-Stem Geometry Verification:**
  - `qa_clover_sole_only.png` (33,233 B): Shows `sole` consists only of the curved outsole and the tiny bottom heel tip (`Y-min = 0.0022`).
  - `qa_clover_body_only.png` (57,677 B): Shows `body` contains both the upper and the entire stiletto heel stem as a single merged mesh.
  - **Conclusion:** Heel stem is merged into `body` and **cannot** be customized independently of the upper without editing the original GLB.
- **Customization Test (`qa_clover_customized.png`):**
  - Modified `body` → `#1a3a99` (blue), `sole` → `#e0a020` (gold), `inner_base` → `#22aa66` (green).
  - Verified unchanged: `inner_side` (`#cccccc`).
- **Screenshots:** `heel/qa_clover_default.png` (57,950 B), `heel/qa_clover_customized.png` (57,641 B), `heel/qa_clover_sole_only.png` (33,233 B), `heel/qa_clover_body_only.png` (57,677 B).

### 4. Rejected Candidates
- `akmahim_main_sneaker.glb` — **Grade C**: 24-vertex cube placeholder, not a shoe.
- `polypizza_platform_heel.glb` — **Grade C**: Visual render (`heel/qa_polypizza_default.png`) shows an industrial scaffolding/platform, not footwear.
- Previously rejected: `MaterialsVariantsShoe.glb` (Grade C), `black-high-heel-shoe.glb` (Grade C), `mint_white_leather_sneaker.glb` (Grade C).

---

*QA Report finalized autonomously inside `scratch/asset_candidates/`. No main VAYELLE files modified.*

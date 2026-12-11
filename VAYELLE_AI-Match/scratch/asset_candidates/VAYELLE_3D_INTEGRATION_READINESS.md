# VAYELLE — 3D Integration Readiness & Implementation Handoff

**Target:** VAYELLE Custom Shoe Design Platform  
**Status:** ✅ **READY FOR PROTOTYPE INTEGRATION**  
**Prepared:** 2026-11-27

---

## 1. Selected Asset Lineup

| Role | File (in `scratch/asset_candidates/`) | Size | Grade | Notes |
|---|---|---|---|---|
| **Primary Sneaker** | `sneaker/ctar0403_shoe.glb` | 13.54 MB | **A** | Best visual detail & hybrid node/material separation. Record `Nike Air Force Right` branding concern for pre-launch review. |
| **Backup Sneaker** | `sneaker/natali_pp_model.glb` | 248 KB | **B** | Lightweight, fast (`0.22 s`), zero branding, 8 customizable material primitives. Ideal fallback for mobile/fast load. |
| **High Heel** | `heel/clover_heel.glb` | 256 KB | **B** | Best available realistic heel (pair). 4 customizable nodes; heel stem is merged into `body` unless split offline in Blender. |

---

## 2. Recommended Component IDs & UI Mappings

### Primary Sneaker (`ctar0403_shoe.glb`)
| VAYELLE UI Control | Target Material / Node | Verified Behavior |
|---|---|---|
| `upper` | Material `Main_Body` | Independent color/texture change |
| `sole` | Material `Sole` | Independent color/texture change |
| `laces` | Node `Laces.005` / Material `Laces` | Independent color/texture change |
| `tongue` | Node `Shoe Flap.009` / Material `Flap` | Independent color/texture change |
| `tag` | Node `Shoe Flap.008` / Material `Tag` | Independent color/texture change |
| `insole` | Material `Insole` | Independent color change |
| `lining` | Material `Main_Shoe_Inside` | Independent color/texture change |

### Backup Sneaker (`natali_pp_model.glb`)
| VAYELLE UI Control | Target Material (`mat.name`) | Verified Behavior |
|---|---|---|
| `upper` | `mesh` | Independent color change (preserves normal/AO) |
| `sole` | `sole` | Independent color change |
| `laces` | `laces` | Independent color change |
| `toe_caps` | `caps` | Independent color change |
| `lining` | `inner` | Independent color change |
| `stripes` | `stripes` | Independent color change |
| `collar_band` | `band` | Independent color change |
| `heel_patch` | `patch` | Independent color change |

### High Heel (`clover_heel.glb`)
| VAYELLE UI Control | Target Node (`obj.name`) | Verified Behavior |
|---|---|---|
| `upper` *(+ heel stem)* | `body` | Independent color change (includes stiletto stem) |
| `sole` *(+ heel tip)* | `sole` | Independent color change |
| `insole` | `inner_base` | Independent color change |
| `lining` | `inner_side` | Independent color change |
| *(hidden)* | `shadow_plane` | **Must set `obj.visible = false` on load** |

---

## 3. Three.js & Draco Loading Requirements

All three selected models require `KHR_draco_mesh_compression`. `clover_heel.glb` also uses `EXT_texture_webp` (natively supported in Three.js `r147+` and modern browsers).

1. **Three.js Version:** Verified on `three@0.147.0` (`GLTFLoader` + `DRACOLoader`).
2. **Draco Decoder:** Host `draco_decoder.wasm`, `draco_wasm_wrapper.js`, and `draco_decoder.js` locally under VAYELLE's `app/static/` (or use `https://www.gstatic.com/draco/versioned/decoders/1.5.6/`) so offline/local runs never fail.
3. **Color Customization Rule:**
   - Always `mat.clone()` per target component on load so shared material references never leak across parts.
   - For `ctar0403_shoe.glb`, `Main_Body`, `Sole`, `Laces`, `Flap`, and `Main_Shoe_Inside` have `baseColorTexture` maps; either tint `mat.color` (works well on white textures) or set `mat.map = null` for solid flat colors while keeping `normalMap`.
   - For `natali_pp_model.glb`, there are no `baseColorTexture` maps — setting `mat.color.set(hex)` preserves the knit `normalMap` and `aoMap` automatically!

---

## 4. Known Limitations & Implementation Recommendations

1. **Clover Heel Stem:** Currently merged into `body`. Integrate `body`, `sole`, `inner_base`, `inner_side` now; if product requirements strictly demand separate heel-stem coloring, perform an offline Blender face-loop split of `body` → `body` + `heel_stem` before final release.
2. **Clover Heel Pair:** `clover_heel.glb` renders a left+right pair, whereas the sneakers render a single shoe. Adjust camera framing/target per category in VAYELLE's viewer.
3. **CTAR0403 Size & Branding:** At 13.5 MB / 90k tris, show a loading progress indicator in VAYELLE UI, and flag the `Nike Air Force Right` naming for legal/asset replacement before any public commercial deployment.
4. **Licensing:** All 3 models have `Unknown` licenses; treat as **private/academic prototype assets** unless license clearance is obtained.

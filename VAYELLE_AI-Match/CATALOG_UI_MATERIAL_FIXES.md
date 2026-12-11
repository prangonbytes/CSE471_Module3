# VAYELLE Catalog, Responsive UI, and Material Finish Update

## Catalog and audience behavior

- Product audiences are normalized to Men, Women, Kids, or Unisex.
- Unisex products appear in both Men and Women filters. They remain available in the dedicated Unisex filter and are not included in Kids.
- Old `Streetwear` category values are normalized into the Sneakers footwear category, while the separate `style` field is retained.
- Supported footwear categories are Sneakers, Casual, Formal, Loafers, Keds, Heels, Sandals, Boots, Oxfords, Flats, Slides, Running, and Hiking.

## Product image mapping

Known legacy 3D products now resolve to model-matched GLB preview renders, even when their older database record has no model configuration field:

| Legacy product | GLB preview source |
|---|---|
| Urban Runner | `ctar0403_shoe` |
| Cloud Street | `natali_pp_model` |
| Mono Classic | `natali_pp_model` |
| Retro Flex | `ctar0403_shoe` |
| VAYELLE Runner | `ctar0403_shoe` |
| VAYELLE Heel | `clover_heel` |
| VAYELLE Court | `sneaker` |
| VAYELLE Atelier | `customizer_shoe` |

Daily Canvas and Urban Formal have no matching GLB in this project package. They remain regular image-only catalogue products and retain their own uploaded product photography.

## Preview images

- The project contains 24 GLB models: 17 imported models and 7 existing project models.
- Six model-matched angles are referenced per model: three-quarter, side, front, rear, top, and bottom.
- The preview manifest contains 144 preview references, and all referenced image files exist.
- Each preview passed a basic non-blank image coverage check.
- The imported previews preserve the model's source material/texture colours. White or grey source models are not artificially recoloured.
- Draco-compressed legacy models use the bundled Draco decoder during preview generation where necessary.

## Material and sole capabilities

- All 17 imported models have named GLB material mappings, UV coordinates, component-colour configuration, and grouped surface-finish controls.
- Surface finishes are grouped as Natural (Leather, Suede), Textile (Mesh, Canvas), and Performance (Synthetic). They modify PBR roughness/metalness and procedural surface detail without replacing source albedo textures.
- Sole-profile editing is exposed only when a separate outsole mapping is configured and the model loader detects the mapped outsole. Five imported models support it; other models keep their original sole geometry and hide the profile controls.
- Exact per-model editable component counts are documented in `MODEL_CUSTOMIZATION_CAPABILITIES.md`.

## Responsive layout

Responsive rules cover desktop, tablet, and mobile layouts for the shop/product grid, header navigation, Design Studio workspace/sidebar, and Color Studio gallery. Reduced-motion preferences are respected.

## Validation performed

- Python source compilation checks passed.
- JavaScript syntax checks passed for the shoe configuration and extracted inline template scripts.
- Jinja template parsing passed.
- Model manifest check passed: 24 models, 6 views each, 144 valid image references, no failed model entries.
- Basic preview image coverage check passed for all 144 images.
- Imported component material names were checked against the source GLB material names: 17/17 passed.
- Imported GLB UV coordinate check passed: all imported mesh primitives have `TEXCOORD_0`.
- Static catalogue image paths and known legacy GLB preview mappings passed.
- Live Flask/MongoDB and interactive browser/WebGL tests were not run in this packaging environment; those require the project's local runtime and database configuration.

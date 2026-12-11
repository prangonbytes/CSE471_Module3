# VAYELLE 3D Model Capability Map

This document mirrors `app/static/js/shoe_configs.js` and the model-matched GLB files. It distinguishes a configured option from an option that a source model can safely support.

## Imported model library (17 models)

| Model | Editable colour components | Surface finish | Separate sole profile |
|---|---:|---|---|
| Adidas Etrusco Libero | 1 | Yes | No |
| Air Jordan 1 | 2 | Yes | No |
| Ankle Strap Sandal High Heels | 5 | Yes | Yes |
| Caged Heels V1 | 1 | Yes | No |
| Cat Shoe Left | 1 | Yes | No |
| Chain Strap High Heels | 2 | Yes | Yes |
| Curvy Sandal High Heels | 4 | Yes | Yes |
| Duinn Shoes Womens Hiking Sandal Sport | 1 | Yes | No |
| Free Shoe Model | 1 | Yes | No |
| Leather Jewel | 2 | Yes | No |
| Leather Shoes | 1 | Yes | No |
| Nike East K 75 Low Poly Freebie | 4 | Yes | No |
| Skechers Shoe | 3 | Yes | No |
| Sneaker B33 | 10 | Yes | Yes |
| Used Canguro Shoes Free | 1 | Yes | No |
| Ysl High Heels | 5 | Yes | Yes |
| Zapato De Salon Slingback | 6 | Yes | No |

All 17 imported models have material-matched colour controls and a surface-finish control. Five have a distinct, mapped outsole that supports profile changes.

## Existing VAYELLE models

| Model | Editable colour components | Surface finish | Separate sole profile |
|---|---:|---|---|
| VAYELLE Runner / Urban Runner / Retro Flex | 7 | Yes | No |
| Cloud Street / Mono Classic | 8 | Yes | No |
| VAYELLE Heel | 4 | Yes | No |
| VAYELLE Atelier | 9 | Yes | Yes |
| VAYELLE Court | 1 (whole surface) | Yes | No |

## How the controls work

- Component colour controls target the GLB's configured material or node names. Defaults are derived from the GLB's original `baseColorFactor`; textured surfaces retain the source texture.
- When a configured component groups materials with different source colours, the source GLB colours are left untouched until the customer explicitly chooses a new colour. This prevents a single default swatch from flattening a multi-colour part.
- Surface finishes are organized as **Natural** (Leather, Suede), **Textile** (Mesh, Canvas), and **Performance** (Synthetic). They adjust PBR roughness/metalness and procedural surface detail without replacing the shoe's original base-colour texture.
- Sole profile controls are only exposed when a separate outsole mesh is mapped and detected. They remain hidden when the sole is fused into the upper or the model only has one whole-shoe mesh.
- Previews are rendered from their matching GLB files. The supplied models' original colours are retained; a model authored in white or grey remains white or grey rather than being artificially recoloured.

## Verification status

Configuration and file-reference checks are included with the project. Actual live colour changes, material finishes, sole-profile deformation, and browser rendering should still be verified in the local Flask/browser environment because this packaged-code audit does not execute the user's MongoDB-backed application.

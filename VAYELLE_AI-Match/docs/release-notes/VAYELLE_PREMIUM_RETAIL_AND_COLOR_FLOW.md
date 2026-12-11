# VAYELLE premium retail & customization flow update

## What changed
- Reworked the homepage and Explore collection into a responsive premium retail experience with consistent product cards, filters, product detail, design studio and Color Studio journey.
- Added a premium product detail layout that explains the actual editable capabilities of each base model.
- Added a model selector to Color Studio. Both palette CTAs apply the palette and open the selected shoe directly in Design Studio.
- HEX values in the URL are the source of truth for palette handoff; session/Mongo persistence is best-effort and no longer delays navigation.
- Added VAYELLE Atelier as another component-level sneaker base using an already-included, attributed GLB. It exposes the upper, sole, toe overlay, heel counter, laces, side detail, metal eyelets, lace hardware and stitching as nine separately editable groups; source logo nodes are hidden.
- Added `matchNames` to component matching so one logical part can target multiple GLB material names.
- Added Z-axis-aware sole deformation and front/rear camera directions for the Atelier model; existing X-axis models retain their previous behavior.
- Daily Canvas is explicitly 2D-only rather than being routed through a single-surface 3D model.

## Honest capability boundaries
- Cloud Street: 8 separately editable components in its included GLB.
- VAYELLE Runner: 7 component materials; source asset contains Nike-related naming and needs licensing review before public/commercial deployment.
- VAYELLE Atelier: 9 mapped component groups from the existing Codrops/Kyle Wetton source model. Attribution is retained; this academic prototype asset must not be represented as VAYELLE-owned.
- VAYELLE Court: whole-shoe finish only; independent sole/panel editing is not supported by its single-surface GLB.
- VAYELLE Heel: component colouring is supported; sneaker-style sole profiles remain disabled.
- Daily Canvas: 2D design only.
- Symbols, stickers and custom lettering remain 2D canvas artwork layers, not physical 3D accessories or new 3D geometry.

## Design reference
The layout uses general premium retail patterns visible on adidas product pages: campaign hero, collection discovery, clean product cards, concise product detail, strong product imagery and clear action hierarchy. VAYELLE branding, copy and features remain original; adidas logos, photographs and protected assets were not copied.

## Build verification
Python compilation, JavaScript syntax checks, template parsing (where available), GLB mapping checks and ZIP integrity checks are performed during packaging. A full Flask/browser/pytest run still needs to be completed on the user's PC because the build container does not have the project's Flask/PyMongo dependencies and cannot fetch extra packages in this session.

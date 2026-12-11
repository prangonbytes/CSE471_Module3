# VAYELLE Deco & Text Studio Update

## Scope
This update focuses on the existing Design Studio's Deco and Text workflows. It does not replace the studio or intentionally modify unrelated pages and customization sections.

## Changes

- Added original VAYELLE SVG decoration assets inspired by the supplied reference ZIP: black faux-fur trim, ruby-red glitter inlay, silver glitter inlay, gold crystal strap ornament, and a blue satin surface detail.
- Registered the new assets in `app/static/designs/metadata.json` and added Deco categories for metalwork, trims, and surface finishes.
- Implemented the gold strap ornament as a 3D physical detail with a curved metallic rail and mounted crystal geometry; its 2D asset preview remains available in the Fabric.js panel.
- Improved physical pearl/crystal rendering with rounded pearl geometry, crystal facets, metal settings/prongs, highlights, and a soft contact shadow.
- Improved UV-decal rendering with a lit material, finish-aware contact shading, and a visual selection outline.
- Separated the pending library asset from the already-applied placement selection. Successful placement clears the pending asset and deselects the new canvas object.
- Added 3D hit-testing for applied physical details and UV decals, allowing an existing decoration to be selected and dragged on the 3D shoe.
- Kept a shared placement identity between the 3D record and 2D Fabric.js object so 3D movement updates the 2D counterpart and vice versa through the existing synchronization path.
- Added print, embroidery-style, and heat-transfer text finishes. Text content and finish metadata are retained with saved UV-decal records.
- Updated removal behavior to clear the active 3D selection visual when its placement is deleted.
- Added focused static regression checks in `tests/test_studio_deco_interactions.py`.

## Important rendering limitation
The faux-fur trim, glitter inlays, and satin surface detail are still UV-mapped surface artwork in the current renderer; they are not full 3D fur strands or a replacement PBR material system. The gold strap ornament, pearls, and crystals use physical Three.js geometry. The Text embroidery option is a textured visual treatment, not simulated individual thread geometry. These choices keep the upgrade compatible with the existing studio architecture.

## Checks performed

- Inline JavaScript syntax check with Node.js: passed.
- Python compile check for app and test files: passed.
- Decoration metadata and SVG asset path/XML validation: passed (35 metadata entries checked).
- Focused Deco/Text regression checks: 6 passed.

## Checks not completed

The full project test suite could not be collected in this runtime because project dependencies are missing (`Flask` and `mongomock`). A live Flask/browser/WebGL session was also unavailable, so the updated 3D interactions still need a real browser test with the project's shoe models and lighting setup.

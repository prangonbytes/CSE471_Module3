# VAYELLE Stone & Zardozi Realism Follow-up

## Reference interpretation

The supplied `deco for project.zip` contains shoe photographs/screenshots showing: (1) dense, closely set champagne/clear rhinestones across a wide sandal strap, (2) a silver, densely embellished shoe surface, and (3) a black faux-fur shoe trim. The duplicate silver reference was treated as one source. The images were used as visual references only; browser screenshots were not copied into the product asset library.

## Why the previous result looked artificial

- Stone placements used a generic five-gem cluster with relatively large octahedra, while the references show dense pavé coverage made from many small, closely packed stones.
- Zardozi artwork was rendered as a flat UV decal, so it lacked raised metallic-thread relief, seed beads, sequins, and local highlights.

## Changes in this update

- Reworked the 2D stone assets into dense pavé, multi-row crystal borders, pear-cut halo, faceted cluster, floral crystal, and star crystal previews.
- Reworked the Zardozi artwork with raised-looking metallic cord, layered gold thread highlights, seed beads, and sequin details.
- Added distinct physical styles to `metadata.json` so the 3D renderer knows which motif to build.
- Routed all Stone and Zardozi placements through Three.js physical-detail rendering rather than flat UV artwork.
- Added instanced, small faceted crystals and metallic settings for dense pavé placements to reduce draw calls.
- Added tube-based metallic embroidery cords plus instanced beads/sequins for Zardozi motifs.
- Persisted each asset's `physical_style` in placement records so reloads and moves reproduce the same motif.
- Kept 2D SVG counterparts and existing placement IDs for 2D/3D selection synchronization.

## Validation

- Focused Deco interaction + Stone/Zardozi tests: 11 passed.
- All updated SVG files parsed successfully as XML and rendered to PNG previews using CairoSVG.
- Inline studio JavaScript passed `node --check` after safe substitution of Jinja template values.
- Python source and test compilation passed.
- Full Flask/browser/WebGL runtime was not executed in this environment because Flask and mongomock are not installed here. Actual 3D appearance still needs verification in the user's local app with the real shoe models and scene lighting.
- Added a safe migration attempt for older saved Stone/Zardozi UV decals: the code resolves the saved UV onto the original shoe mesh and converts it to the corresponding physical-detail representation when a matching triangle can be found. If it cannot be resolved, it leaves the old record intact rather than dropping the user's design.
- Preserved physical-style metadata while moving a selected detail, and adjusted the selection ring to fit the larger pavé/embroidery footprint.

## Updated checks

- Focused Deco interaction + Stone/Zardozi tests: 12 passed.
- Inline studio JavaScript: `node --check` passed after safe Jinja-value substitution.
- Python application and test files compiled successfully.

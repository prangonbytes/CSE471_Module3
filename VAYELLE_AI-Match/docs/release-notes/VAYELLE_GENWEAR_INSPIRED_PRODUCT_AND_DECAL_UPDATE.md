# VAYELLE — Premium Product Workspace & Surface Decoration Update

## Product-page presentation
- Reworked the Studio presentation into a premium product-detail composition: large selected-shoe visual/gallery on the left of the main workspace and a right-side product summary card.
- The right card shows the selected shoe name/description, live price, EU shoe-size selector, quantity, palette-safe quick upper swatches, Add to Bag, Save Design and Customize Details actions.
- Product selection refreshes the product name/description and pricing context; Add to Bag posts the selected product, size, quantity, material, sole profile, component colors and decoration/design state to the existing `/cart/add` route.
- The existing left product/control sidebar and the lower full-width customization library remain in place.
- The 2D/3D toggle keeps the six selected-product angle thumbnails available below the Live 3D model. Switching to 3D automatically returns the gallery to Product Views if the internal 2D canvas tab was open.

## Surface-attached decoration
- Design-library artwork is selected from its thumbnail, then dragged to the visible shoe in Product View or Live 3D. A placement is accepted only when Three.js Raycaster hits a mesh with UV coordinates.
- Logos, floral motifs, embroidery-style artwork and prints are stored as UV-coordinate records and rendered through a transparent overlay mesh using the target GLB mesh's geometry/UV map. The underlying shoe material remains visible beneath the artwork.
- Pearls and stones use raised Three.js sphere/octahedron details parented to the intersected mesh, rather than a flat image-only sticker.
- The selected mesh, UV position, model path, product ID, visibility, tint and size/placement metadata are saved with the design state.
- The same placement records are applied in Studio, the six angle snapshots, the standalone 3D Viewer, saved-design restore and the Add to Bag design payload.
- In the 2D artwork canvas, moving/resizing/rotating a linked asset attempts to raycast the same relative center point onto the current product model; invalid placements restore the previous valid canvas position and keep the previous surface attachment.
- Layer visibility, removal and recolouring update the linked 3D UV overlay or physical detail.

## Palette handling
- When Studio/Viewer receives a Color Studio palette, the Viewer component picker uses that palette instead of arbitrary system colour selection.
- URL component values and restored component values are clamped to the selected palette.
- Component color changes in the 3D Viewer update the mapped legacy color values used when returning to Studio.

## Known limitations
- UV artwork is mapped to the GLB mesh UV layout. Quality depends on the model's UV unwrap and material/mesh segmentation; overlapping or mirrored UV islands can cause a motif to repeat or appear in multiple places.
- Pearls and stones are physical 3D details attached at the hit point and oriented to the hit normal; they are not a full artisan embroidery/metalwork simulation.
- Dragging artwork from the Fabric canvas projects its center point back onto the current 3D camera/view. Product View and Live 3D drop placement are the most direct/reliable placement modes.
- No real-browser/WebGL click-and-drag test was possible in this build environment. Run-time verification should be performed locally using the supplied test checklist.

## Verification performed
- Python `compileall`: passed for the application source.
- Jinja parse: passed for all 26 templates.
- Inline JavaScript syntax via Node: passed for Studio, Viewer, Color Studio, Checkout, Home and Shop templates.
- Static JavaScript syntax: passed for shoe configs, customizer state, 3D viewer and main scripts.
- Design SVG XML parsing: passed for all locally stored design assets.
- Bundled GLB header/declared-length checks: passed.
- ZIP CRC/integrity check: passed on the final archive.
- Full Flask route, database persistence and browser/WebGL interaction tests were not run in this container; install the project's requirements and verify those flows locally.

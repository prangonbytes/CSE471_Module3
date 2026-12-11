# VAYELLE Studio – Multi-angle and live 2D/3D update notes

## What changed

- Added a product-angle gallery in the 2D Studio area with three-quarter, side, front/toe, rear/heel, top, and outsole views.
- The angle images are rendered from the currently selected VAYELLE GLB model. They refresh after component-color, surface-material, or sole-profile changes. The existing editable Fabric.js 2D Design Canvas is preserved in its own tab.
- Updated the Studio and full 3D Viewer to use a clean neutral product-display background and improved lighting balance.
- Surface Material now changes roughness/metalness and applies a subtle generated bump-detail pattern on upper components (leather grain, suede nap, mesh, woven canvas, or synthetic micro-detail). These are procedural preview details, not scanned manufacturer PBR maps.
- Runner and Cloud Street now deform their separately mapped GLB Sole geometry when a sole profile is selected. The deformation is reversible from original vertex positions and changes outsole thickness / heel-to-toe profile. Both the Studio 3D preview and full 3D Viewer apply the same profile factors.
- VAYELLE Heel continues to declare `supportsSoleProfile: false`; its geometry is not deformed.
- Product switching now reuses the existing WebGL renderer instead of creating a new renderer/context on the same canvas.
- The full 3D Viewer reads `material` and `sole_style` from the Studio link and restores them from saved design state where present.

## Product-angle UI direction

The multi-image product gallery and thumbnail navigation are inspired by the common product-image gallery pattern on the supplied adidas product page. VAYELLE's own colors, models, components, text, and controls are retained. No adidas logo, product image, model, or page code was copied.

## Existing 3D assets retained

The current Runner and Cloud Street GLB assets were kept because their component materials and separate Sole geometry support the existing customization controls. The alternative model candidates in the project were not substituted because their usable component separation was not suitable for preserving the current controls.

## Verification performed in this editing environment

- Jinja compilation: `studio.html` PASS; `viewer.html` PASS.
- Inline JavaScript syntax: `studio.html` PASS; `viewer.html` PASS (`node --check` after replacing only Flask template expressions for parser validation).
- Static acceptance checks: 10/10 PASS (gallery views, retained Fabric canvas, material and sole handlers, WebGL context reuse, Viewer application, product support flags).
- GLB geometry inspection: Runner and Cloud Street each expose a separate `Sole` material primitive. A vertex-data check confirms profile factors change the lower Y bounds while retaining the upper seam position.

## Verification not performed here

- Full Flask browser run / real Chrome interaction test was not completed in this container because the uploaded project's Python environment was not available here and the test dependencies `Flask` and `mongomock` are missing. Installing dependencies was not possible in this environment. Run the manual browser QA on the target PC after installing `requirements.txt`.
- `pytest tests/` could not be collected: 10 test modules reported missing `mongomock` and/or `flask`. No pytest pass result is claimed for this package.

## Asset licensing note

The existing Runner GLB's project QA notes identify Nike Air Force naming/branding in the model. Treat it as an academic prototype asset only unless the source license and brand permissions are confirmed before public or commercial release.

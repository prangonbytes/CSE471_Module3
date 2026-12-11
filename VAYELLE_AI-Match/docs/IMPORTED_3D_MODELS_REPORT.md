# Imported VAYELLE 3D Shoe Models

- 17 GLB files copied from the user-provided `shue 3d models for project.zip` into `app/static/models/imported/`.
- Each model has six model-derived preview renders: three-quarter, side, front, rear, top, and bottom.
- Total generated preview images: 102.
- Preview images are stored in `app/static/images/model_previews/` and referenced by the static catalog, Shop, Product Details, Design Studio selector, and Color Studio gallery.
- Product configuration exposes only material groups detected in the corresponding GLB. Global surface-material swapping and sole-profile swapping are hidden for these imported models because those capabilities were not verified for the models.
- Three models use a Trimesh geometry fallback because the installed VTK GLTF reader cannot load their required `KHR_materials_pbrSpecularGlossiness` extension. Their six-angle previews were still generated from their actual model geometry. The fallback affects preview rendering only; the original GLB files are preserved for Three.js loading.

## Models

| Model file | Preview status | Editable color groups |
|---|---:|---:|
| `adidas_etrusco_libero.glb` | 6/6 generated | 228,060 triangles in preview geometry |
| `air_jordan_1.glb` | 6/6 generated | 59,512 triangles in preview geometry |
| `ankle_strap_sandal_high_heels.glb` | 6/6 generated | 40,788 triangles in preview geometry |
| `caged_heels_v1.glb` | 6/6 generated | 35,056 triangles in preview geometry |
| `cat_shoe_-_left.glb` | 6/6 generated | 90,040 triangles in preview geometry |
| `chain_strap_high_heels.glb` | 6/6 generated | 159,550 triangles in preview geometry |
| `curvy_sandal_high_heels.glb` | 6/6 generated | 141,692 triangles in preview geometry |
| `duinn_shoes_womens_hiking_sandal_sport.glb` | 6/6 generated | 147,810 triangles in preview geometry |
| `free_shoe_model.glb` | 6/6 generated | 327,600 triangles in preview geometry |
| `leather_jewel.glb` | 6/6 generated | 37,132 triangles in preview geometry |
| `leather_shoes.glb` | 6/6 generated | 39,364 triangles in preview geometry |
| `nike_east_k_75_low_poly_freebie.glb` | 6/6 generated | 21,752 triangles in preview geometry |
| `skechers_shoe.glb` | 6/6 generated | 10,188 triangles in preview geometry |
| `sneaker_b33.glb` | 6/6 generated | 99,428 triangles in preview geometry |
| `used_canguro_shoes_____free.glb` | 6/6 generated | 35,024 triangles in preview geometry |
| `ysl_high_heels.glb` | 6/6 generated | 186,532 triangles in preview geometry |
| `zapato_de_salon_slingback.glb` | 6/6 generated | 44,820 triangles in preview geometry |

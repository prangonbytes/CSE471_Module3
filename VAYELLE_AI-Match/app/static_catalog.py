"""
VAYELLE — Static Catalog Data & Fallbacks
Centralized product data for VAYELLE shoe silhouettes,
materials, soles, and decoration assets.
"""
import re

"""
VAYELLE — Static Catalog Data & Fallbacks
Centralized product data for VAYELLE shoe silhouettes,
materials, soles, and decoration assets.
"""

STATIC_SHOES = [
    {
        '_id': 'urban-runner',
        'shoe_name': 'Urban Runner',
        'category': 'Sneakers',
        'gender': 'Unisex',
        'base_price': 2500.0,
        'style': 'streetwear',
        'image_url': '/static/images/shoe-black-runner.jpg',
        'description': 'High-performance street runner with breathable mesh and reinforced heel. Engineered for everyday durability.',
        'editable_components': ['Upper', 'Sole', 'Laces', 'Tongue', 'Tag', 'Insole', 'Lining'],
        'customization_mode': 'multi-part-3d',
        'has_3d_model': True,
        'model_config_id': 'vayelle-runner',
        'is_customizable': True,
    },
    {
        '_id': 'cloud-street',
        'shoe_name': 'Cloud Street',
        'category': 'Sneakers',
        'gender': 'Unisex',
        'base_price': 3200.0,
        'style': 'casual',
        'image_url': '/static/images/shoe-white.jpg',
        'description': 'A clean everyday sneaker with individually editable upper, sole, laces, toe caps, lining, stripes, collar band and heel patch.',
        'editable_components': ['Upper', 'Sole', 'Laces', 'Toe Caps', 'Lining', 'Stripes', 'Collar Band', 'Heel Patch'],
        'customization_mode': 'multi-part-3d',
        'has_3d_model': True,
        'is_customizable': True,
        'model_config_id': 'cloud-street',
    },
    {
        '_id': 'mono-classic',
        'shoe_name': 'Mono Classic',
        'category': 'Casual',
        'gender': 'Men',
        'base_price': 2800.0,
        'style': 'streetwear',
        'image_url': '/static/images/shoe-black-beige.jpg',
        'description': 'Timeless two-tone design blending refined and urban styling. A modern wardrobe essential.',
        'editable_components': ['Upper', 'Sole', 'Laces', 'Toe Caps', 'Lining', 'Stripes', 'Collar Band', 'Heel Patch'],
        'customization_mode': 'multi-part-3d',
        'has_3d_model': True,
        'model_config_id': 'cloud-street',
        'is_customizable': True,
    },
    {
        '_id': 'retro-flex',
        'shoe_name': 'Retro Flex',
        'category': 'Sneakers',
        'gender': 'Women',
        'base_price': 2950.0,
        'style': 'streetwear',
        'image_url': '/static/images/shoe-retro.jpg',
        'description': 'Nostalgic 90s silhouette with high-contrast accent overlays and responsive energy return.',
        'editable_components': ['Upper', 'Sole', 'Laces', 'Tongue', 'Tag', 'Insole', 'Lining'],
        'customization_mode': 'multi-part-3d',
        'has_3d_model': True,
        'is_customizable': True,
        'model_config_id': 'vayelle-runner',
    },
    {
        '_id': 'urban-formal',
        'shoe_name': 'Urban Formal',
        'category': 'Formal',
        'gender': 'Men',
        'base_price': 4200.0,
        'style': 'formal',
        'image_url': '/static/images/shoe-formal.jpg',
        'description': 'Refined formal silhouette with premium burnished leather finish. Business elegance meets comfort.',
        'is_customizable': False,
    },
    {
        '_id': 'daily-canvas',
        'shoe_name': 'Daily Canvas',
        'category': 'Casual',
        'gender': 'Women',
        'base_price': 1900.0,
        'style': 'casual',
        'image_url': '/static/images/shoe-canvas.jpg',
        'description': 'Lightweight canvas slip-on for effortless everyday styling. Breathable and easy-going.',
        'is_customizable': True,
        'customization_mode': '2d-only',
        'has_3d_model': False,
    },
    # ── New 3D-first entries ────────────────────────────────────────────────
    {
        '_id': 'vayelle-runner',
        'shoe_name': 'VAYELLE Runner',
        'category': 'Sneakers',
        'gender': 'Unisex',
        'base_price': 3500.0,
        'style': 'streetwear',
        'image_url': '/static/images/shoe-black-runner.jpg',
        'description': 'Performance-inspired sneaker with editable upper, sole, laces, tongue, tag, insole and lining components.',
        'editable_components': ['Upper', 'Sole', 'Laces', 'Tongue', 'Tag', 'Insole', 'Lining'],
        'customization_mode': 'multi-part-3d',
        'is_customizable': True,
        'model_config_id': 'vayelle-runner',
        'has_3d_model': True,
    },
    {
        '_id': 'vayelle-heel',
        'shoe_name': 'VAYELLE Heel',
        'category': 'Heels',
        'gender': 'Women',
        'base_price': 3800.0,
        'style': 'heels',
        'image_url': '/static/images/shoe-canvas.jpg',
        'description': "Women's high heel with editable upper/heel, sole, insole and lining. Sole-profile swaps are intentionally unsupported for this geometry.",
        'editable_components': ['Upper + Heel', 'Sole', 'Insole', 'Lining'],
        'customization_mode': 'multi-part-3d',
        'has_3d_model': True,
        'model_config_id': 'vayelle-heel',
        'is_customizable': True,
    },
    {
        '_id': 'vayelle-court',
        'shoe_name': 'VAYELLE Court',
        'category': 'Sneakers',
        'gender': 'Unisex',
        'base_price': 2950.0,
        'style': 'minimal',
        'image_url': '/static/images/shoe-white.jpg',
        'description': 'A minimal court sneaker with a color-editable whole-shoe 3D finish. This model does not expose separate sole or panel meshes.',
        'editable_components': ['Whole Shoe Surface'],
        'is_customizable': True,
        'model_config_id': 'vayelle-court',
        'has_3d_model': True,
        'customization_mode': 'whole-shoe',
    },
    {
        '_id': 'vayelle-atelier',
        'shoe_name': 'VAYELLE Atelier',
        'category': 'Sneakers',
        'gender': 'Unisex',
        'base_price': 3850.0,
        'style': 'streetwear',
        'image_url': '/static/assets/shoes/6af34e8d8b606f2441dea532/base.jpg',
        'description': 'A multi-part sneaker base with editable upper, toe overlay, heel counter, outsole, laces, metal eyelets, lace hardware, side detail and stitching.',
        'is_customizable': True,
        'model_config_id': 'vayelle-atelier',
        'has_3d_model': True,
        'customization_mode': 'multi-part-3d',
        'editable_components': ['Main Upper', 'Outsole', 'Toe Overlay', 'Heel Counter', 'Laces', 'Side Detail', 'Metal Eyelets', 'Lace Hardware', 'Stitching'],
    },
]

# Imported 3D model catalogue: real GLB renders are the primary product images.
IMPORTED_3D_SHOES = [{'_id': 'imported-adidas_etrusco_libero', 'shoe_id': 'imported-adidas_etrusco_libero', 'shoe_name': 'Adidas Etrusco Libero', 'name': 'Adidas Etrusco Libero', 'category': 'formal', 'gender': 'Men', 'base_price': 4200, 'style': 'formal', 'image_url': '/static/images/model_previews/adidas_etrusco_libero_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/adidas_etrusco_libero_three_quarter.png', 'side': '/static/images/model_previews/adidas_etrusco_libero_side.png', 'front': '/static/images/model_previews/adidas_etrusco_libero_front.png', 'rear': '/static/images/model_previews/adidas_etrusco_libero_rear.png', 'top': '/static/images/model_previews/adidas_etrusco_libero_top.png', 'bottom': '/static/images/model_previews/adidas_etrusco_libero_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Material 0'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-adidas_etrusco_libero', 'model_source': 'imported_glb'}, {'_id': 'imported-air_jordan_1', 'shoe_id': 'imported-air_jordan_1', 'shoe_name': 'Air Jordan 1', 'name': 'Air Jordan 1', 'category': 'sneakers', 'gender': 'Men', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/air_jordan_1_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/air_jordan_1_three_quarter.png', 'side': '/static/images/model_previews/air_jordan_1_side.png', 'front': '/static/images/model_previews/air_jordan_1_front.png', 'rear': '/static/images/model_previews/air_jordan_1_rear.png', 'top': '/static/images/model_previews/air_jordan_1_top.png', 'bottom': '/static/images/model_previews/air_jordan_1_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Shoe', 'Shoelace'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-air_jordan_1', 'model_source': 'imported_glb'}, {'_id': 'imported-ankle_strap_sandal_high_heels', 'shoe_id': 'imported-ankle_strap_sandal_high_heels', 'shoe_name': 'Ankle Strap Sandal High Heels', 'name': 'Ankle Strap Sandal High Heels', 'category': 'heels', 'gender': 'Women', 'base_price': 4200, 'style': 'heels', 'image_url': '/static/images/model_previews/ankle_strap_sandal_high_heels_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/ankle_strap_sandal_high_heels_three_quarter.png', 'side': '/static/images/model_previews/ankle_strap_sandal_high_heels_side.png', 'front': '/static/images/model_previews/ankle_strap_sandal_high_heels_front.png', 'rear': '/static/images/model_previews/ankle_strap_sandal_high_heels_rear.png', 'top': '/static/images/model_previews/ankle_strap_sandal_high_heels_top.png', 'bottom': '/static/images/model_previews/ankle_strap_sandal_high_heels_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Velvet Black', 'Toppiece 001', 'Outsole Black', 'Black Cushion', 'Gold Text'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-ankle_strap_sandal_high_heels', 'model_source': 'imported_glb'}, {'_id': 'imported-caged_heels_v1', 'shoe_id': 'imported-caged_heels_v1', 'shoe_name': 'Caged Heels V1', 'name': 'Caged Heels V1', 'category': 'heels', 'gender': 'Women', 'base_price': 4200, 'style': 'heels', 'image_url': '/static/images/model_previews/caged_heels_v1_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/caged_heels_v1_three_quarter.png', 'side': '/static/images/model_previews/caged_heels_v1_side.png', 'front': '/static/images/model_previews/caged_heels_v1_front.png', 'rear': '/static/images/model_previews/caged_heels_v1_rear.png', 'top': '/static/images/model_previews/caged_heels_v1_top.png', 'bottom': '/static/images/model_previews/caged_heels_v1_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Heels V1'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-caged_heels_v1', 'model_source': 'imported_glb'}, {'_id': 'imported-cat_shoe_-_left', 'shoe_id': 'imported-cat_shoe_-_left', 'shoe_name': 'Cat Shoe   Left', 'name': 'Cat Shoe   Left', 'category': 'sneakers', 'gender': 'Unisex', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/cat_shoe_-_left_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/cat_shoe_-_left_three_quarter.png', 'side': '/static/images/model_previews/cat_shoe_-_left_side.png', 'front': '/static/images/model_previews/cat_shoe_-_left_front.png', 'rear': '/static/images/model_previews/cat_shoe_-_left_rear.png', 'top': '/static/images/model_previews/cat_shoe_-_left_top.png', 'bottom': '/static/images/model_previews/cat_shoe_-_left_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Material 0'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-cat_shoe_-_left', 'model_source': 'imported_glb'}, {'_id': 'imported-chain_strap_high_heels', 'shoe_id': 'imported-chain_strap_high_heels', 'shoe_name': 'Chain Strap High Heels', 'name': 'Chain Strap High Heels', 'category': 'heels', 'gender': 'Women', 'base_price': 4200, 'style': 'heels', 'image_url': '/static/images/model_previews/chain_strap_high_heels_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/chain_strap_high_heels_three_quarter.png', 'side': '/static/images/model_previews/chain_strap_high_heels_side.png', 'front': '/static/images/model_previews/chain_strap_high_heels_front.png', 'rear': '/static/images/model_previews/chain_strap_high_heels_rear.png', 'top': '/static/images/model_previews/chain_strap_high_heels_top.png', 'bottom': '/static/images/model_previews/chain_strap_high_heels_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Sole', 'Silver'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-chain_strap_high_heels', 'model_source': 'imported_glb'}, {'_id': 'imported-curvy_sandal_high_heels', 'shoe_id': 'imported-curvy_sandal_high_heels', 'shoe_name': 'Curvy Sandal High Heels', 'name': 'Curvy Sandal High Heels', 'category': 'heels', 'gender': 'Women', 'base_price': 4200, 'style': 'heels', 'image_url': '/static/images/model_previews/curvy_sandal_high_heels_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/curvy_sandal_high_heels_three_quarter.png', 'side': '/static/images/model_previews/curvy_sandal_high_heels_side.png', 'front': '/static/images/model_previews/curvy_sandal_high_heels_front.png', 'rear': '/static/images/model_previews/curvy_sandal_high_heels_rear.png', 'top': '/static/images/model_previews/curvy_sandal_high_heels_top.png', 'bottom': '/static/images/model_previews/curvy_sandal_high_heels_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Black', 'Outsole', 'Top Piece', 'Insole'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-curvy_sandal_high_heels', 'model_source': 'imported_glb'}, {'_id': 'imported-duinn_shoes_womens_hiking_sandal_sport', 'shoe_id': 'imported-duinn_shoes_womens_hiking_sandal_sport', 'shoe_name': 'Duinn Shoes Womens Hiking Sandal Sport', 'name': 'Duinn Shoes Womens Hiking Sandal Sport', 'category': 'sandals', 'gender': 'Women', 'base_price': 4200, 'style': 'sandals', 'image_url': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_three_quarter.png', 'side': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_side.png', 'front': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_front.png', 'rear': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_rear.png', 'top': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_top.png', 'bottom': '/static/images/model_previews/duinn_shoes_womens_hiking_sandal_sport_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Asset Mat Mr'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-duinn_shoes_womens_hiking_sandal_sport', 'model_source': 'imported_glb'}, {'_id': 'imported-free_shoe_model', 'shoe_id': 'imported-free_shoe_model', 'shoe_name': 'Free Shoe Model', 'name': 'Free Shoe Model', 'category': 'sneakers', 'gender': 'Unisex', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/free_shoe_model_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/free_shoe_model_three_quarter.png', 'side': '/static/images/model_previews/free_shoe_model_side.png', 'front': '/static/images/model_previews/free_shoe_model_front.png', 'rear': '/static/images/model_previews/free_shoe_model_rear.png', 'top': '/static/images/model_previews/free_shoe_model_top.png', 'bottom': '/static/images/model_previews/free_shoe_model_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Model'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-free_shoe_model', 'model_source': 'imported_glb'}, {'_id': 'imported-leather_jewel', 'shoe_id': 'imported-leather_jewel', 'shoe_name': 'Leather Jewel', 'name': 'Leather Jewel', 'category': 'formal', 'gender': 'Women', 'base_price': 4200, 'style': 'formal', 'image_url': '/static/images/model_previews/leather_jewel_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/leather_jewel_three_quarter.png', 'side': '/static/images/model_previews/leather_jewel_side.png', 'front': '/static/images/model_previews/leather_jewel_front.png', 'rear': '/static/images/model_previews/leather_jewel_rear.png', 'top': '/static/images/model_previews/leather_jewel_top.png', 'bottom': '/static/images/model_previews/leather_jewel_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Material 001', 'Grill'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-leather_jewel', 'model_source': 'imported_glb'}, {'_id': 'imported-leather_shoes', 'shoe_id': 'imported-leather_shoes', 'shoe_name': 'Leather Shoes', 'name': 'Leather Shoes', 'category': 'formal', 'gender': 'Men', 'base_price': 4200, 'style': 'formal', 'image_url': '/static/images/model_previews/leather_shoes_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/leather_shoes_three_quarter.png', 'side': '/static/images/model_previews/leather_shoes_side.png', 'front': '/static/images/model_previews/leather_shoes_front.png', 'rear': '/static/images/model_previews/leather_shoes_rear.png', 'top': '/static/images/model_previews/leather_shoes_top.png', 'bottom': '/static/images/model_previews/leather_shoes_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Rootnode'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-leather_shoes', 'model_source': 'imported_glb'}, {'_id': 'imported-nike_east_k_75_low_poly_freebie', 'shoe_id': 'imported-nike_east_k_75_low_poly_freebie', 'shoe_name': 'Nike East K 75 Low Poly Freebie', 'name': 'Nike East K 75 Low Poly Freebie', 'category': 'sneakers', 'gender': 'Unisex', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_three_quarter.png', 'side': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_side.png', 'front': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_front.png', 'rear': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_rear.png', 'top': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_top.png', 'bottom': '/static/images/model_previews/nike_east_k_75_low_poly_freebie_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Lace', 'Plastic', 'Left', 'Right'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-nike_east_k_75_low_poly_freebie', 'model_source': 'imported_glb'}, {'_id': 'imported-skechers_shoe', 'shoe_id': 'imported-skechers_shoe', 'shoe_name': 'Skechers Shoe', 'name': 'Skechers Shoe', 'category': 'sneakers', 'gender': 'Unisex', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/skechers_shoe_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/skechers_shoe_three_quarter.png', 'side': '/static/images/model_previews/skechers_shoe_side.png', 'front': '/static/images/model_previews/skechers_shoe_front.png', 'rear': '/static/images/model_previews/skechers_shoe_rear.png', 'top': '/static/images/model_previews/skechers_shoe_top.png', 'bottom': '/static/images/model_previews/skechers_shoe_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Lambert3Sg', 'Lambert4Sg', 'Lambert2Sg'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-skechers_shoe', 'model_source': 'imported_glb'}, {'_id': 'imported-sneaker_b33', 'shoe_id': 'imported-sneaker_b33', 'shoe_name': 'Sneaker B33', 'name': 'Sneaker B33', 'category': 'sneakers', 'gender': 'Unisex', 'base_price': 3500, 'style': 'sneakers', 'image_url': '/static/images/model_previews/sneaker_b33_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/sneaker_b33_three_quarter.png', 'side': '/static/images/model_previews/sneaker_b33_side.png', 'front': '/static/images/model_previews/sneaker_b33_front.png', 'rear': '/static/images/model_previews/sneaker_b33_rear.png', 'top': '/static/images/model_previews/sneaker_b33_top.png', 'bottom': '/static/images/model_previews/sneaker_b33_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Decal 001', 'Decal Pattern', 'Fabric 001', 'Fabric Pattern', 'Leather 001', 'Rubber', 'Stitches Grey', 'Stitches Trio', 'Stitches V 002', 'Stitches White'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-sneaker_b33', 'model_source': 'imported_glb'}, {'_id': 'imported-used_canguro_shoes_____free', 'shoe_id': 'imported-used_canguro_shoes_____free', 'shoe_name': 'Used Canguro Shoes     Free', 'name': 'Used Canguro Shoes     Free', 'category': 'casual', 'gender': 'Men', 'base_price': 4200, 'style': 'casual', 'image_url': '/static/images/model_previews/used_canguro_shoes_____free_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/used_canguro_shoes_____free_three_quarter.png', 'side': '/static/images/model_previews/used_canguro_shoes_____free_side.png', 'front': '/static/images/model_previews/used_canguro_shoes_____free_front.png', 'rear': '/static/images/model_previews/used_canguro_shoes_____free_rear.png', 'top': '/static/images/model_previews/used_canguro_shoes_____free_top.png', 'bottom': '/static/images/model_previews/used_canguro_shoes_____free_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Canguro'], 'customization_mode': 'whole-shoe', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-used_canguro_shoes_____free', 'model_source': 'imported_glb'}, {'_id': 'imported-ysl_high_heels', 'shoe_id': 'imported-ysl_high_heels', 'shoe_name': 'Ysl High Heels', 'name': 'Ysl High Heels', 'category': 'heels', 'gender': 'Women', 'base_price': 4200, 'style': 'heels', 'image_url': '/static/images/model_previews/ysl_high_heels_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/ysl_high_heels_three_quarter.png', 'side': '/static/images/model_previews/ysl_high_heels_side.png', 'front': '/static/images/model_previews/ysl_high_heels_front.png', 'rear': '/static/images/model_previews/ysl_high_heels_rear.png', 'top': '/static/images/model_previews/ysl_high_heels_top.png', 'bottom': '/static/images/model_previews/ysl_high_heels_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Base', 'Black Metal', 'Sole', 'Material 001', 'Toppiece'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-ysl_high_heels', 'model_source': 'imported_glb'}, {'_id': 'imported-zapato_de_salon_slingback', 'shoe_id': 'imported-zapato_de_salon_slingback', 'shoe_name': 'Zapato De Salon Slingback', 'name': 'Zapato De Salon Slingback', 'category': 'sandals', 'style': 'sandals', 'gender': 'Women', 'base_price': 4200, 'image_url': '/static/images/model_previews/zapato_de_salon_slingback_three_quarter.png', 'preview_images': {'three_quarter': '/static/images/model_previews/zapato_de_salon_slingback_three_quarter.png', 'side': '/static/images/model_previews/zapato_de_salon_slingback_side.png', 'front': '/static/images/model_previews/zapato_de_salon_slingback_front.png', 'rear': '/static/images/model_previews/zapato_de_salon_slingback_rear.png', 'top': '/static/images/model_previews/zapato_de_salon_slingback_top.png', 'bottom': '/static/images/model_previews/zapato_de_salon_slingback_bottom.png'}, 'description': 'Imported VAYELLE 3D shoe model with model-matched product views.', 'editable_components': ['Base Mat 006', 'Leather Mat 001', 'Line Mat 002', 'Metal Mat 001', 'Stitches Mat 006', 'Stitches1 Mat 001'], 'customization_mode': 'multi-part-3d', 'has_3d_model': True, 'is_customizable': True, 'shoe_type': 'customizable', 'model_config_id': 'imported-zapato_de_salon_slingback', 'model_source': 'imported_glb'}]
STATIC_SHOES.extend(IMPORTED_3D_SHOES)

# Normalize legacy static records and make their actual GLB render the primary image.
from app.catalog_utils import enrich_product
for _shoe in STATIC_SHOES:
    if _shoe.get('_id') == 'daily-canvas':
        # This legacy item has no associated 3D file in the supplied project.
        _shoe['shoe_type'] = 'regular'
        _shoe['is_customizable'] = False
        _shoe['has_3d_model'] = False
        _shoe.pop('customization_mode', None)
    elif _shoe.get('has_3d_model') or _shoe.get('model_config_id'):
        _shoe['shoe_type'] = 'customizable'
    else:
        _shoe['shoe_type'] = 'regular'
    _shoe.update(enrich_product(_shoe))

for _shoe in IMPORTED_3D_SHOES:
    _shoe['shoe_type'] = 'customizable'
    _shoe['is_customizable'] = True
    _shoe.update(enrich_product(_shoe))


def get_static_shoe(shoe_id: str):
    """Retrieve a static shoe by its catalog ID or slugified display name."""
    clean_id = re.sub(r'[^a-z0-9]+', '-', str(shoe_id or '').strip().lower()).strip('-')
    for shoe in STATIC_SHOES:
        catalog_id = re.sub(r'[^a-z0-9]+', '-', shoe['_id'].strip().lower()).strip('-')
        shoe_name = re.sub(r'[^a-z0-9]+', '-', shoe['shoe_name'].strip().lower()).strip('-')
        if catalog_id == clean_id or shoe_name == clean_id:
            return shoe
    return None


def get_all_static_shoes():
    """Return all static catalog entries."""
    return STATIC_SHOES

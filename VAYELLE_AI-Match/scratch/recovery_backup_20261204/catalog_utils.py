"""Shared catalog normalization helpers for the VAYELLE shop and studio."""
from __future__ import annotations
from pathlib import Path
import re

STATIC_ROOT = Path(__file__).resolve().parent / 'static'
PREVIEW_ROOT = '/static/images/model_previews'

LEGACY_PREVIEW_STEMS = {
    'vayelle-runner': 'ctar0403_shoe',
    'urban-runner': 'ctar0403_shoe',
    'retro-flex': 'ctar0403_shoe',
    'cloud-street': 'natali_pp_model',
    'mono-classic': 'natali_pp_model',
    'vayelle-heel': 'clover_heel',
    'vayelle-court': 'sneaker',
    'vayelle-atelier': 'customizer_shoe',
}
LEGACY_MODEL_CONFIGS = {
    'urban-runner': 'vayelle-runner',
    'cloud-street': 'cloud-street',
    'mono-classic': 'cloud-street',
    'retro-flex': 'vayelle-runner',
    'vayelle-runner': 'vayelle-runner',
    'vayelle-heel': 'vayelle-heel',
    'vayelle-court': 'vayelle-court',
    'vayelle-atelier': 'vayelle-atelier',
}
CATEGORY_ALIASES = {
    'sneaker': 'sneakers', 'trainers': 'sneakers', 'trainer': 'sneakers',
    'loafer': 'loafers', 'boot': 'boots', 'heel': 'heels', 'sandal': 'sandals',
    'flat': 'flats', 'slide': 'slides', 'oxford': 'oxfords', 'oxfords': 'oxfords',
    'running-shoes': 'running', 'hiking-shoes': 'hiking',
    'oxford-shoes': 'oxfords', 'flat-shoes': 'flats', 'slip-ons': 'slides',
    # Older Manager records used Streetwear as a category; keep it in the sneaker family.
    'streetwear': 'sneakers',
    'dress-shoes': 'formal', 'dress': 'formal', 'formal-shoes': 'formal',
    'everyday': 'casual', 'casual-shoes': 'casual', 'keds': 'keds',
}
CATEGORY_LABELS = {
    'sneakers': 'Sneakers', 'casual': 'Casual', 'formal': 'Formal',
    'loafers': 'Loafers', 'keds': 'Keds', 'heels': 'Heels',
    'sandals': 'Sandals', 'boots': 'Boots', 'oxfords': 'Oxfords',
    'flats': 'Flats', 'slides': 'Slides', 'running': 'Running',
    'hiking': 'Hiking', 'streetwear': 'Streetwear',
}

def normalize_gender(value: object) -> str:
    raw = str(value or 'Unisex').strip().lower()
    aliases = {
        'm': 'men', 'male': 'men', 'man': 'men', 'mens': 'men', "men's": 'men',
        'f': 'women', 'female': 'women', 'woman': 'women', 'womens': 'women', "women's": 'women',
        'kid': 'kids', 'children': 'kids', "kid's": 'kids', 'child': 'kids',
        'all': 'unisex', 'unisex': 'unisex', 'both': 'unisex',
    }
    normalized = aliases.get(raw, raw)
    return normalized if normalized in {'men', 'women', 'kids', 'unisex'} else 'unisex'

def gender_matches(product_gender: object, selected_gender: object) -> bool:
    selected = str(selected_gender or 'all').strip().lower()
    if selected in {'', 'all', 'everyone', 'all audiences'}:
        return True
    product = normalize_gender(product_gender)
    if selected in {'men', 'male', 'man'}:
        return product in {'men', 'unisex'}
    if selected in {'women', 'female', 'woman'}:
        return product in {'women', 'unisex'}
    if selected in {'kids', 'kid', 'children'}:
        return product == 'kids'
    if selected == 'unisex':
        return product == 'unisex'
    return product == normalize_gender(selected)

def normalize_category(value: object) -> str:
    raw = re.sub(r'\s+', '-', str(value or '').strip().lower())
    return CATEGORY_ALIASES.get(raw, raw)

def category_for_product(product: dict) -> str:
    """Keep the Heels category limited to products whose names contain Heel(s)."""
    category = product.get('category') or product.get('type') or 'other'
    if normalize_category(category) == 'heels':
        name = str(product.get('shoe_name') or product.get('name') or product.get('title') or '').strip()
        if not re.search(r'\bheels?\b', name, re.IGNORECASE):
            category = 'other'
    return category

def category_label(value: object) -> str:
    normalized = normalize_category(value)
    return CATEGORY_LABELS.get(normalized, normalized.replace('-', ' ').title() if normalized else 'Footwear')

def _legacy_product_stem(product: dict) -> str | None:
    """Resolve older DB/static records to the GLB model used by the current Studio."""
    for field in ('model_config_id', 'shoe_id', 'slug', '_id'):
        value = str(product.get(field) or '').strip().lower()
        if value in LEGACY_PREVIEW_STEMS:
            return LEGACY_PREVIEW_STEMS[value]
    for field in ('shoe_name', 'name', 'title', 'product_name'):
        value = re.sub(r'[^a-z0-9]+', '-', str(product.get(field) or '').strip().lower()).strip('-')
        if value in LEGACY_PREVIEW_STEMS:
            return LEGACY_PREVIEW_STEMS[value]
    return None


def product_shoe_type(product: dict) -> str:
    explicit = str(product.get('shoe_type') or '').strip().lower()
    if explicit in {'regular', 'customizable'}:
        return explicit
    # Known legacy products have a matching GLB even when older MongoDB
    # documents did not store model_config_id/model_path.
    if _legacy_product_stem(product):
        return 'customizable'
    # 2D-only entries cannot open the current 3D-only Studio; keep them as regular.
    if str(product.get('customization_mode') or '').lower() == '2d-only':
        return 'regular'
    model = product.get('model') if isinstance(product.get('model'), dict) else {}
    has_model = bool(
        product.get('has_3d_model') or product.get('model_config_id') or
        product.get('model_url') or product.get('model_path') or
        model.get('path') or model.get('url')
    )
    return 'customizable' if has_model and product.get('is_customizable') is not False else 'regular'

def _static_file_exists(url: str) -> bool:
    if not url or not url.startswith('/static/'):
        return False
    rel = url[len('/static/'):]
    return (STATIC_ROOT / rel).is_file()

def enrich_product(product: dict) -> dict:
    """Attach real GLB-derived previews to both static and DB product records."""
    item = dict(product or {})
    gender = normalize_gender(item.get('gender') or item.get('audience_category'))
    item['gender'] = gender.title()
    item['shoe_type'] = product_shoe_type(item)
    item['is_customizable'] = item['shoe_type'] == 'customizable'
    category = category_for_product(item)
    item['category'] = category_label(category)
    item['category_slug'] = normalize_category(category)

    preview_images = dict(item.get('preview_images') or {})
    config_id = str(item.get('model_config_id') or '').strip()
    if not config_id:
        for field in ('shoe_id', 'slug', '_id', 'shoe_name', 'name', 'title', 'product_name'):
            value = re.sub(r'[^a-z0-9]+', '-', str(item.get(field) or '').strip().lower()).strip('-')
            if value in LEGACY_MODEL_CONFIGS:
                config_id = LEGACY_MODEL_CONFIGS[value]
                item['model_config_id'] = config_id
                break
    stem = LEGACY_PREVIEW_STEMS.get(config_id)
    if not stem:
        stem = _legacy_product_stem(item)
    if stem and item.get('shoe_type') != 'customizable':
        # These named legacy products are backed by known 3D models even when
        # their older MongoDB documents predate the shoe_type/model_path fields.
        item['shoe_type'] = 'customizable'
        item['is_customizable'] = True
    if not stem and config_id.startswith('imported-'):
        stem = config_id[len('imported-'):]
    model = item.get('model') if isinstance(item.get('model'), dict) else {}
    model_ref = item.get('model_path') or model.get('path') or model.get('url') or ''
    if not stem and model_ref:
        stem = Path(str(model_ref).split('?', 1)[0]).stem
    if not stem:
        model_id = str(item.get('model_config_id') or '')
        if model_id.startswith('vayelle-'):
            stem = LEGACY_PREVIEW_STEMS.get(model_id)

    if item['shoe_type'] == 'customizable':
        if stem:
            preview_stems = [stem]
            if config_id and config_id not in preview_stems:
                preview_stems.append(config_id)
            studio_view_map = {
                'three_quarter': 'studio_side',
                'side': 'studio_side',
                'front': 'studio_front',
                'rear': 'studio_rear',
                'top': 'studio_top',
                'bottom': 'studio_outsole',
            }
            for preview_stem in preview_stems:
                for view, studio_view in studio_view_map.items():
                    if preview_images.get(view):
                        continue
                    studio_url = f'{PREVIEW_ROOT}/{preview_stem}_{studio_view}.jpg'
                    if _static_file_exists(studio_url):
                        preview_images[view] = studio_url
            for view in ('three_quarter', 'side', 'front', 'rear', 'top', 'bottom'):
                url = f'{PREVIEW_ROOT}/{stem}_{view}.png'
                if _static_file_exists(url):
                    preview_images.setdefault(view, url)
        three_quarter = preview_images.get('three_quarter')
        if three_quarter and (_static_file_exists(three_quarter) or str(three_quarter).startswith(('https://', 'http://'))):
            item['image_url'] = three_quarter
            item['product_image_source'] = 'glb_preview'
        item['preview_images'] = preview_images
    return item

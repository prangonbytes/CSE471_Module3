"""
VAYELLE — On-Foot Preview Templates, Category/Gender Detection & Cloudinary Delivery Helpers.

Provides:
- Curated Men's and Women's lifestyle/foot-wearing background templates rendered via Blender 5.3.
- Optional Cloudinary CDN URL resolution via ON_FOOT_CLOUDINARY_BASE_URL (never invents URLs).
- Category and gender resolution backed by app.catalog_utils metadata.
"""
from __future__ import annotations

import os
from copy import deepcopy
from app.catalog_utils import category_for_product, normalize_category, normalize_gender


def _get_cloudinary_base_url() -> str:
    """Return configured Cloudinary delivery base URL for on-foot templates, if any."""
    return (
        os.environ.get("ON_FOOT_CLOUDINARY_BASE_URL")
        or os.environ.get("CLOUDINARY_ON_FOOT_BASE_URL")
        or ""
    ).strip().rstrip("/")


ON_FOOT_TEMPLATES = [
    # ── MEN'S TEMPLATES ────────────────────────────────────────────────────────
    {
        "id": "mens_urban_street",
        "gender": "men",
        "name": "Urban Street",
        "subtitle": "Cuffed selvedge denim · Architectural concrete",
        "local_url": "/static/images/on_foot/mens_urban_street.jpg",
        "cloudinary_public_id": "vayelle/on_foot/mens_urban_street",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -16,
            "elevationDeg": 13,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.535,
            "anchorY": 0.862,
            "ankleX": 0.400,
            "ankleY": 0.778,
            "maxWidth": 0.38,
            "maxHeight": 0.27,
            "rotationDeg": 0.5,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.96,
            "shadowScaleY": 0.14,
            "shadowOpacity": 0.38,
            "ambientTint": "rgba(218, 224, 232, 0.05)",
        },
        "heelPlacement": {
            "anchorX": 0.515,
            "anchorY": 0.866,
            "maxWidth": 0.33,
            "maxHeight": 0.32,
            "rotationDeg": 0.0,
            "shadowOpacity": 0.36,
        },
    },
    {
        "id": "mens_editorial_studio",
        "gender": "men",
        "name": "Editorial Studio",
        "subtitle": "Charcoal tailored trouser · Seamless studio floor",
        "local_url": "/static/images/on_foot/mens_editorial_studio.jpg",
        "cloudinary_public_id": "vayelle/on_foot/mens_editorial_studio",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -14,
            "elevationDeg": 12,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.536,
            "anchorY": 0.870,
            "ankleX": 0.397,
            "ankleY": 0.785,
            "maxWidth": 0.38,
            "maxHeight": 0.27,
            "rotationDeg": 0.4,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.94,
            "shadowScaleY": 0.13,
            "shadowOpacity": 0.34,
            "ambientTint": "rgba(230, 232, 236, 0.04)",
        },
        "heelPlacement": {
            "anchorX": 0.516,
            "anchorY": 0.874,
            "maxWidth": 0.33,
            "maxHeight": 0.32,
            "rotationDeg": 0.0,
            "shadowOpacity": 0.34,
        },
    },
    {
        "id": "mens_courtyard_minimal",
        "gender": "men",
        "name": "Warm Minimal",
        "subtitle": "Stone chino cuff · Travertine courtyard",
        "local_url": "/static/images/on_foot/mens_courtyard_minimal.jpg",
        "cloudinary_public_id": "vayelle/on_foot/mens_courtyard_minimal",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -16,
            "elevationDeg": 13,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.535,
            "anchorY": 0.862,
            "ankleX": 0.400,
            "ankleY": 0.778,
            "maxWidth": 0.38,
            "maxHeight": 0.27,
            "rotationDeg": 0.5,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.96,
            "shadowScaleY": 0.14,
            "shadowOpacity": 0.36,
            "ambientTint": "rgba(244, 232, 214, 0.06)",
        },
        "heelPlacement": {
            "anchorX": 0.515,
            "anchorY": 0.866,
            "maxWidth": 0.33,
            "maxHeight": 0.32,
            "rotationDeg": 0.0,
            "shadowOpacity": 0.35,
        },
    },
    # ── WOMEN'S TEMPLATES ──────────────────────────────────────────────────────
    {
        "id": "womens_editorial_studio",
        "gender": "women",
        "name": "Editorial Studio",
        "subtitle": "Ivory wide-leg trouser · Warm studio floor",
        "local_url": "/static/images/on_foot/womens_editorial_studio.jpg",
        "cloudinary_public_id": "vayelle/on_foot/womens_editorial_studio",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -14,
            "elevationDeg": 12,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.530,
            "anchorY": 0.870,
            "ankleX": 0.397,
            "ankleY": 0.785,
            "maxWidth": 0.365,
            "maxHeight": 0.26,
            "rotationDeg": 0.4,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.94,
            "shadowScaleY": 0.13,
            "shadowOpacity": 0.33,
            "ambientTint": "rgba(245, 239, 230, 0.05)",
        },
        "heelPlacement": {
            "anchorX": 0.502,
            "anchorY": 0.874,
            "maxWidth": 0.32,
            "maxHeight": 0.325,
            "rotationDeg": 0.0,
            "shadowOffsetY": 0.006,
            "shadowScaleX": 0.88,
            "shadowScaleY": 0.12,
            "shadowOpacity": 0.34,
        },
    },
    {
        "id": "womens_city_walkway",
        "gender": "women",
        "name": "City Walkway",
        "subtitle": "Cropped indigo denim · Sunlit stone street",
        "local_url": "/static/images/on_foot/womens_city_walkway.jpg",
        "cloudinary_public_id": "vayelle/on_foot/womens_city_walkway",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -16,
            "elevationDeg": 13,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.530,
            "anchorY": 0.862,
            "ankleX": 0.400,
            "ankleY": 0.778,
            "maxWidth": 0.365,
            "maxHeight": 0.26,
            "rotationDeg": 0.5,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.95,
            "shadowScaleY": 0.14,
            "shadowOpacity": 0.37,
            "ambientTint": "rgba(222, 228, 238, 0.05)",
        },
        "heelPlacement": {
            "anchorX": 0.502,
            "anchorY": 0.866,
            "maxWidth": 0.32,
            "maxHeight": 0.325,
            "rotationDeg": 0.0,
            "shadowOffsetY": 0.006,
            "shadowScaleX": 0.88,
            "shadowScaleY": 0.12,
            "shadowOpacity": 0.37,
        },
    },
    {
        "id": "womens_gallery_lounge",
        "gender": "women",
        "name": "Gallery Lounge",
        "subtitle": "Warm linen trouser · Oak plank floor",
        "local_url": "/static/images/on_foot/womens_gallery_lounge.jpg",
        "cloudinary_public_id": "vayelle/on_foot/womens_gallery_lounge",
        "cloudinary_url": "",
        "camera": {
            "yawDeg": -16,
            "elevationDeg": 13,
            "distanceFactor": 2.45,
        },
        "placement": {
            "anchorX": 0.530,
            "anchorY": 0.862,
            "ankleX": 0.400,
            "ankleY": 0.778,
            "maxWidth": 0.365,
            "maxHeight": 0.26,
            "rotationDeg": 0.5,
            "shadowOffsetY": 0.008,
            "shadowScaleX": 0.95,
            "shadowScaleY": 0.14,
            "shadowOpacity": 0.36,
            "ambientTint": "rgba(242, 228, 208, 0.06)",
        },
        "heelPlacement": {
            "anchorX": 0.502,
            "anchorY": 0.866,
            "maxWidth": 0.32,
            "maxHeight": 0.325,
            "rotationDeg": 0.0,
            "shadowOffsetY": 0.006,
            "shadowScaleX": 0.88,
            "shadowScaleY": 0.12,
            "shadowOpacity": 0.36,
        },
    },
]


def resolve_template_image_url(template: dict) -> tuple[str, str]:
    """
    Resolve image delivery URL for an on-foot template.
    Uses configured Cloudinary delivery URL if present; never invents URLs.
    Returns (image_url, source_kind) where source_kind is 'cloudinary' or 'local'.
    """
    explicit = (template.get("cloudinary_url") or "").strip()
    if explicit.startswith("https://") or explicit.startswith("http://"):
        return explicit, "cloudinary"

    base_url = _get_cloudinary_base_url()
    public_id = (template.get("cloudinary_public_id") or "").strip().lstrip("/")
    if base_url and public_id:
        return f"{base_url}/f_auto,q_auto/{public_id}.jpg", "cloudinary"

    return template.get("local_url", ""), "local"


def get_on_foot_templates(gender: str | None = None) -> list[dict]:
    """Return normalized on-foot template definitions, optionally filtered by 'men' or 'women'."""
    target = normalize_gender(gender) if gender else None
    results = []
    for raw in ON_FOOT_TEMPLATES:
        if target in {"men", "women"} and raw["gender"] != target:
            continue
        item = deepcopy(raw)
        image_url, delivery_source = resolve_template_image_url(item)
        item["image_url"] = image_url
        item["delivery_source"] = delivery_source
        results.append(item)
    return results


def resolve_on_foot_context(product: dict | None) -> dict:
    """
    Determine the appropriate Men's / Women's on-foot preview context
    from existing shoe catalog metadata, gender/category fields, and safe fallbacks.
    """
    doc = product if isinstance(product, dict) else {}
    raw_gender = doc.get("gender") or doc.get("audience_category")
    gender_norm = normalize_gender(raw_gender) if raw_gender else ""
    category_raw = category_for_product(doc) if doc else "sneakers"
    category_slug = normalize_category(category_raw or "sneakers") or "sneakers"
    is_heel = category_slug == "heels"

    if gender_norm == "women" or is_heel:
        return {
            "product_gender": "women",
            "default_context": "women",
            "allow_gender_switch": False,
            "category_slug": category_slug,
            "is_heel": is_heel,
            "label": "Women's On-Foot Preview",
        }

    if gender_norm == "men":
        return {
            "product_gender": "men",
            "default_context": "men",
            "allow_gender_switch": False,
            "category_slug": category_slug,
            "is_heel": False,
            "label": "Men's On-Foot Preview",
        }

    # Unisex or missing/unknown gender metadata -> allow switching between Men's and Women's
    return {
        "product_gender": "unisex",
        "default_context": "men",
        "allow_gender_switch": True,
        "category_slug": category_slug,
        "is_heel": False,
        "label": "Unisex On-Foot Preview",
    }

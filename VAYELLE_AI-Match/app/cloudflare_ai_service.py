"""
Cloudflare Workers AI Service — On-Foot Lifestyle Image Generation (Workers Free Plan)
Uses @cf/black-forest-labs/flux-2-klein-4b via multipart/form-data REST inference
with strict Free Tier safeguards (10,000 Neurons/day hard stop, no paid fallback).
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import logging
import math
import os
import re
import struct
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime, timezone

import requests

from config import Config

logger = logging.getLogger(__name__)

CLOUDFLARE_AI_MODEL = '@cf/black-forest-labs/flux-2-klein-4b'
CLOUDFLARE_API_BASE = 'https://api.cloudflare.com/client/v4/accounts'
MAX_REF_IMAGE_DIM = 511  # Reference image inputs must be < 512x512 pixels
MAX_REF_IMAGE_BYTES = 4 * 1024 * 1024
DEFAULT_OUTPUT_WIDTH = 768
DEFAULT_OUTPUT_HEIGHT = 512
DEFAULT_GUIDANCE = 3.5
CF_TIMEOUT_SECONDS = 60

FREE_DAILY_NEURON_LIMIT = 10000
INPUT_TILE_NEURONS = 5.37
OUTPUT_TILE_NEURONS = 26.05

_AI_PREVIEW_CACHE_MAX = 24
_AI_PREVIEW_CACHE: OrderedDict[str, dict] = OrderedDict()
_OUTFIT_CONCEPT_CACHE_MAX = 16
_OUTFIT_CONCEPT_CACHE: OrderedDict[str, dict] = OrderedDict()
_CONCEPT_BY_ID: OrderedDict[str, dict] = OrderedDict()
_STATE_LOCK = threading.Lock()

_DAILY_USAGE_STATE = {
    'utc_date': '',
    'requests_today': 0,
    'neurons_estimated_today': 0.0,
    'quota_exhausted': False,
}

AI_VARIATION_SCENES = {
    'urban_street': (
        'outdoors on a sunlit urban concrete sidewalk with clean architectural steps in the background, '
        'natural daylight and crisp ground-contact shadows'
    ),
    'editorial_studio': (
        'in a minimalist fashion photography studio on a warm neutral seamless cyclorama floor, '
        'softbox studio lighting and clean editorial shadows'
    ),
    'warm_minimal': (
        'in a sunlit architectural travertine courtyard with warm golden-hour side light, '
        'clean stone paving and soft natural shadows'
    ),
}

_DATA_URL_RE = re.compile(r'^data:(image/(?:png|jpeg|jpg|webp));base64,(.+)$', re.DOTALL | re.IGNORECASE)


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime('%Y-%m-%d')


def _sync_daily_window() -> None:
    """Reset the daily Free Tier counter automatically after 00:00 UTC."""
    today = _today_utc()
    if _DAILY_USAGE_STATE['utc_date'] != today:
        _DAILY_USAGE_STATE['utc_date'] = today
        _DAILY_USAGE_STATE['requests_today'] = 0
        _DAILY_USAGE_STATE['neurons_estimated_today'] = 0.0
        _DAILY_USAGE_STATE['quota_exhausted'] = False


def get_cloudflare_account_id() -> str:
    """Return configured Cloudflare Account ID dynamically without exposing it."""
    val = os.getenv('CLOUDFLARE_ACCOUNT_ID')
    if val is None:
        val = getattr(Config, 'CLOUDFLARE_ACCOUNT_ID', '') or ''
    return val.strip()


def get_cloudflare_api_token() -> str:
    """Return configured Cloudflare API token dynamically without exposing it."""
    val = os.getenv('CLOUDFLARE_API_TOKEN')
    if val is None:
        val = getattr(Config, 'CLOUDFLARE_API_TOKEN', '') or ''
    return val.strip()


def get_cloudflare_ai_model() -> str:
    """Return configured Cloudflare Workers AI image model ID."""
    return getattr(Config, 'CLOUDFLARE_AI_IMAGE_MODEL', '') or CLOUDFLARE_AI_MODEL


def is_cloudflare_ai_configured() -> bool:
    """Return True if both Cloudflare Account ID and API Token are configured."""
    return bool(get_cloudflare_account_id() and get_cloudflare_api_token())


def is_daily_quota_exhausted() -> bool:
    """Return True if today's 10,000-Neuron free allocation has been exhausted."""
    _sync_daily_window()
    return bool(_DAILY_USAGE_STATE['quota_exhausted'])


def reset_cloudflare_quota_state() -> None:
    """Reset daily quota lock state (primarily for tests)."""
    _DAILY_USAGE_STATE['utc_date'] = _today_utc()
    _DAILY_USAGE_STATE['requests_today'] = 0
    _DAILY_USAGE_STATE['neurons_estimated_today'] = 0.0
    _DAILY_USAGE_STATE['quota_exhausted'] = False


def clear_cloudflare_preview_cache() -> None:
    """Clear the bounded in-memory AI preview cache."""
    _AI_PREVIEW_CACHE.clear()
    _OUTFIT_CONCEPT_CACHE.clear()
    _CONCEPT_BY_ID.clear()


def get_daily_usage_snapshot() -> dict:
    """Return secret-free daily Free Tier usage counters."""
    _sync_daily_window()
    return {
        'utc_date': _DAILY_USAGE_STATE['utc_date'],
        'requests_today': _DAILY_USAGE_STATE['requests_today'],
        'neurons_estimated_today': round(_DAILY_USAGE_STATE['neurons_estimated_today'], 2),
        'free_daily_limit': FREE_DAILY_NEURON_LIMIT,
        'quota_exhausted': _DAILY_USAGE_STATE['quota_exhausted'],
    }


def _estimate_request_neurons(ref_width: int | None, ref_height: int | None, out_w: int, out_h: int) -> float:
    in_w = ref_width or 480
    in_h = ref_height or 360
    in_tiles = math.ceil(in_w / 512) * math.ceil(in_h / 512)
    out_tiles = math.ceil(out_w / 512) * math.ceil(out_h / 512)
    return round(in_tiles * INPUT_TILE_NEURONS + out_tiles * OUTPUT_TILE_NEURONS, 2)


def _parse_image_dimensions(image_bytes: bytes, mime_type: str) -> tuple[int, int] | None:
    """Read (width, height) from PNG or JPEG headers without external dependencies."""
    if mime_type == 'image/png' and len(image_bytes) >= 24 and image_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        width, height = struct.unpack('>II', image_bytes[16:24])
        return int(width), int(height)

    if mime_type == 'image/jpeg' and len(image_bytes) >= 4 and image_bytes[:2] == b'\xff\xd8':
        idx = 2
        length = len(image_bytes)
        while idx + 4 <= length:
            if image_bytes[idx] != 0xFF:
                idx += 1
                continue
            while idx < length and image_bytes[idx] == 0xFF:
                idx += 1
            if idx >= length:
                break
            marker = image_bytes[idx]
            idx += 1
            if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7) or marker == 0x01:
                continue
            if marker == 0xDA:  # SOS
                break
            if idx + 2 > length:
                break
            seg_len = struct.unpack('>H', image_bytes[idx:idx + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if idx + 7 <= length:
                    height, width = struct.unpack('>HH', image_bytes[idx + 3:idx + 7])
                    return int(width), int(height)
                break
            idx += seg_len
    return None


def _decode_and_validate_reference_image(
    data_url: str,
) -> tuple[bytes | None, str | None, tuple[int, int] | None, str | None, str | None]:
    """
    Validate and decode a base64 image data URL (PNG, JPEG, WEBP) strictly < 512x512 px.
    Returns (image_bytes, mime_type, dims, error_code, error_message).
    """
    if not data_url or not isinstance(data_url, str):
        return None, None, None, 'INVALID_IMAGE', 'Missing customized shoe reference image.'
    match = _DATA_URL_RE.match(data_url.strip())
    if not match:
        return None, None, None, 'INVALID_IMAGE', 'Invalid reference image format. Expected base64 PNG, JPEG, or WEBP.'

    mime_type = match.group(1).lower()
    if mime_type == 'image/jpg':
        mime_type = 'image/jpeg'

    try:
        image_bytes = base64.b64decode(match.group(2).strip(), validate=True)
    except Exception:
        return None, None, None, 'INVALID_IMAGE', 'Could not decode base64 reference image.'

    if not image_bytes:
        return None, None, None, 'INVALID_IMAGE', 'Reference shoe image is empty.'
    if len(image_bytes) > MAX_REF_IMAGE_BYTES:
        return None, None, None, 'INVALID_IMAGE', 'Reference image exceeds 4 MB limit.'

    dims = _parse_image_dimensions(image_bytes, mime_type)
    if dims is not None:
        w, h = dims
        if w > MAX_REF_IMAGE_DIM or h > MAX_REF_IMAGE_DIM:
            return (
                None,
                None,
                dims,
                'REFERENCE_TOO_LARGE',
                f'Reference image dimensions ({w}x{h}) must each be smaller than 512x512 pixels.',
            )

    return image_bytes, mime_type, dims, None, None


_NOISY_TITLE_TOKENS_RE = re.compile(
    r'\b(?:freebie|free|low[-_\s]+poly|used|left|right|v\d+|shoe\s+model|model)\b',
    re.IGNORECASE,
)
_TYPO_SNICKERS_RE = re.compile(r'\bsnickers\b', re.IGNORECASE)

_CATEGORY_FALLBACK_LABELS = {
    'heels': 'custom high heel',
    'sandals': 'custom sandal',
    'formal': 'custom formal dress shoe',
    'loafers': 'custom loafer',
    'casual': 'custom casual shoe',
    'sneakers': 'custom sneaker',
}


def _normalize_footwear_category(category: str, shoe_name: str = '') -> str:
    """Normalize shoe category into heels, sandals, formal, loafers, casual, or sneakers.
    Prefer explicit catalog category before falling back to shoe_name keywords.
    """
    for source in (category or '', shoe_name or ''):
        text = str(source).lower()
        if any(k in text for k in ('heel', 'stiletto', 'pump', 'salon')):
            return 'heels'
        if any(k in text for k in ('sandal', 'slingback', 'slide', 'mule')):
            return 'sandals'
        if any(k in text for k in ('loafer', 'slip-on', 'slip on', 'moccasin')):
            return 'loafers'
        if any(k in text for k in ('formal', 'oxford', 'derby', 'brogue', 'dress shoe')):
            return 'formal'
        if 'casual' in text:
            return 'casual'
        if any(k in text for k in ('sneaker', 'runner', 'trainer', 'court')):
            return 'sneakers'
    return 'sneakers'


def _sanitize_shoe_label(shoe_name: str, category_key: str) -> str:
    """Strip noisy catalog/import tags without inventing brands or removing real shoe names."""
    raw = str(shoe_name or '').replace('_', ' ').replace('\u2013', ' ').replace('-', ' ')
    cleaned = _TYPO_SNICKERS_RE.sub('sneakers', raw)
    cleaned = _NOISY_TITLE_TOKENS_RE.sub(' ', cleaned)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' -_,.;:')
    generic = {'shoe', 'shoes', 'sneaker', 'sneakers', 'mens', 'womens', 'footwear', 'custom'}
    if not cleaned or all(tok.lower() in generic for tok in cleaned.split()):
        return _CATEGORY_FALLBACK_LABELS.get(category_key, 'custom footwear')
    return cleaned


def _build_wearer_context(presentation: str, category_key: str) -> str:
    """Select category-appropriate wardrobe styling for Men's or Women's presentation."""
    is_women = str(presentation).strip().lower() == 'women'
    if category_key == 'formal':
        return (
            'a stylish adult woman wearing tailored formal dress trousers or an elegant midi dress hem, showing lower legs and both feet naturally grounded'
            if is_women
            else 'a stylish adult man wearing tailored formal wool dress trousers with dark dress socks, showing lower legs and both feet naturally grounded'
        )
    if category_key == 'loafers':
        return (
            'a stylish adult woman wearing tailored ankle trousers or a smart-casual midi skirt, showing lower legs and both feet naturally grounded'
            if is_women
            else 'a stylish adult man wearing tailored cropped trousers or smart-casual chinos, showing lower legs and both feet naturally grounded'
        )
    if category_key == 'heels':
        return 'a stylish adult woman wearing elegant tailored slim trousers or an editorial midi dress hem, with natural elevated heel posture on both feet'
    if category_key == 'sandals':
        return (
            'a stylish adult woman wearing relaxed tailored linen trousers or a clean summer midi hem, showing both feet naturally wearing the sandals'
            if is_women
            else 'a stylish adult man wearing relaxed cropped linen trousers, showing both feet naturally wearing the sandals'
        )
    if category_key == 'casual':
        return (
            'a stylish adult woman wearing relaxed cropped trousers or clean ankle-length denim, showing lower legs and both feet naturally grounded'
            if is_women
            else 'a stylish adult man wearing clean straight-leg chinos or casual denim, showing lower legs and both feet naturally grounded'
        )
    return (
        'a stylish adult woman wearing contemporary relaxed cropped trousers or tailored ankle denim, showing lower legs and both feet naturally grounded'
        if is_women
        else 'a stylish adult man wearing cuffed slim-fit denim or tailored casual chinos, showing lower legs and both feet naturally grounded'
    )


def _describe_customization(summary: dict | None) -> str:
    """Summarize active colors, materials, Peel-off skins, Paint Art, and decorations concisely."""
    if not isinstance(summary, dict) or not summary:
        return ''
    parts = []
    merged_colors = {}
    for key in ('colors', 'component_colors'):
        block = summary.get(key)
        if isinstance(block, dict):
            for k, v in block.items():
                if v and k not in merged_colors:
                    merged_colors[k] = v
    if merged_colors:
        color_bits = [f'{k}: {v}' for k, v in list(merged_colors.items())[:8]]
        parts.append('Colors (' + ', '.join(color_bits) + ')')
    if summary.get('material'):
        parts.append(f"Material finish: {summary['material']}")
    if summary.get('sole'):
        parts.append(f"Sole style: {summary['sole']}")
    peel = summary.get('peel_off')
    if isinstance(peel, dict) and peel:
        parts.append('Peel-off overlays on ' + ', '.join(f'{z}={d}' for z, d in list(peel.items())[:5]))
    paint = summary.get('paint_art')
    if isinstance(paint, dict) and paint:
        parts.append('Paint Art on ' + ', '.join(f'{z}={d}' for z, d in list(paint.items())[:5]))
    decos = summary.get('decorations')
    if decos is None:
        decos = summary.get('decos')
    if isinstance(decos, list) and decos:
        labels = []
        for item in decos[:4]:
            if isinstance(item, dict):
                lbl = item.get('name') or item.get('label') or item.get('designId') or item.get('id')
                if lbl:
                    labels.append(str(lbl))
            elif item:
                labels.append(str(item))
        if labels:
            parts.append(f"Decorations ({len(decos)}: {', '.join(labels)})")
        else:
            parts.append(f'{len(decos)} applied decorative accents')
    return '; '.join(parts)


def build_cloudflare_on_foot_prompt(
    shoe_name: str,
    category: str = 'Sneakers',
    presentation: str = 'men',
    variation: str = 'urban_street',
    customization_summary: dict | None = None,
) -> str:
    """Build a category- and gender-aware on-foot lifestyle prompt treating input_image_0 as source of truth."""
    pres = 'women' if str(presentation).strip().lower() == 'women' else 'men'
    category_key = _normalize_footwear_category(category, shoe_name)
    safe_label = _sanitize_shoe_label(shoe_name, category_key)
    wearer_desc = _build_wearer_context(pres, category_key)
    scene_desc = AI_VARIATION_SCENES.get(variation, AI_VARIATION_SCENES['urban_street'])
    custom_note = _describe_customization(customization_summary)
    custom_clause = f' Applied customization summary matching input_image_0: {custom_note}.' if custom_note else ''

    return (
        f'Fashion editorial on-foot lifestyle photograph of {wearer_desc}, wearing a pair of the exact customized '
        f'{safe_label} ({category_key}) shown in input_image_0, captured {scene_desc}. '
        'Treat input_image_0 as the primary visual source of truth: faithfully preserve its exact shoe geometry, silhouette, '
        'panel colors, sole profile, laces or straps, material finish, painted artwork motifs, peel-off textured overlays, '
        'and decorative accents. Only frame from the mid-calf down with natural stance and realistic ground-contact shadows. '
        'Do not redesign the footwear, substitute another style, change colors, or invent brand logos.'
        f'{custom_clause}'
    )


def _response_indicates_quota_exhausted(status_code: int, payload: dict | None, raw_text: str) -> bool:
    if status_code == 429:
        return True
    errors = (payload or {}).get('errors') if isinstance(payload, dict) else None
    if isinstance(errors, list):
        for err in errors:
            if not isinstance(err, dict):
                continue
            if err.get('code') == 4006:
                return True
            msg = str(err.get('message') or '').lower()
            if '10,000 neurons' in msg or 'daily free allocation' in msg or 'quota' in msg:
                return True
    lower = (raw_text or '').lower()
    return '4006' in lower or '10,000 neurons' in lower or 'daily free allocation' in lower


def _detect_output_mime(raw_b64: str) -> str:
    if raw_b64.startswith('iVBOR'):
        return 'image/png'
    if raw_b64.startswith('UklGR'):
        return 'image/webp'
    return 'image/jpeg'


def generate_cloudflare_on_foot_preview(
    *,
    image_data_url: str,
    shoe_name: str = 'VAYELLE Shoe',
    category: str = 'Sneakers',
    presentation: str = 'men',
    variation: str = 'urban_street',
    customization_summary: dict | None = None,
    force_refresh: bool = False,
) -> dict:
    """
    Send the resized (< 512x512) customized shoe render to Cloudflare Workers AI
    (@cf/black-forest-labs/flux-2-klein-4b) and return a base64 lifestyle photo.
    Never upgrades billing, never uses a paid fallback, and stops hard on quota exhaustion.
    """
    _sync_daily_window()
    account_id = get_cloudflare_account_id()
    api_token = get_cloudflare_api_token()
    model = get_cloudflare_ai_model()

    if not account_id or not api_token:
        return {
            'success': False,
            'error_code': 'API_KEY_MISSING',
            'message': (
                'Cloudflare Workers AI credentials are not configured on the server. '
                'Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env to enable AI Preview.'
            ),
            'status_code': 503,
        }

    image_bytes, mime_type, dims, err_code, err_msg = _decode_and_validate_reference_image(image_data_url)
    if not image_bytes or not mime_type:
        return {
            'success': False,
            'error_code': err_code or 'INVALID_IMAGE',
            'message': err_msg or 'Invalid shoe reference image.',
            'status_code': 400,
        }

    pres = 'women' if str(presentation).strip().lower() == 'women' else 'men'
    var = variation if variation in AI_VARIATION_SCENES else 'urban_street'

    hasher = hashlib.sha256()
    hasher.update(image_bytes)
    hasher.update(f'|{model}|{shoe_name}|{category}|{pres}|{var}|{sorted((customization_summary or {}).items())}'.encode('utf-8'))
    cache_key = hasher.hexdigest()

    if not force_refresh and cache_key in _AI_PREVIEW_CACHE:
        _AI_PREVIEW_CACHE.move_to_end(cache_key)
        cached = dict(_AI_PREVIEW_CACHE[cache_key])
        cached['cached'] = True
        cached['status_code'] = 200
        return cached

    if _DAILY_USAGE_STATE['quota_exhausted']:
        return {
            'success': False,
            'error_code': 'QUOTA_EXHAUSTED',
            'quota_exhausted': True,
            'message': (
                "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted. "
                'Generation is paused until 00:00 UTC.'
            ),
            'status_code': 429,
        }

    prompt = build_cloudflare_on_foot_prompt(
        shoe_name=shoe_name,
        category=category,
        presentation=pres,
        variation=var,
        customization_summary=customization_summary,
    )
    ext = 'png' if mime_type == 'image/png' else ('webp' if mime_type == 'image/webp' else 'jpg')
    url = f'{CLOUDFLARE_API_BASE}/{account_id}/ai/run/{model}'
    est_neurons = _estimate_request_neurons(
        dims[0] if dims else None,
        dims[1] if dims else None,
        DEFAULT_OUTPUT_WIDTH,
        DEFAULT_OUTPUT_HEIGHT,
    )

    t0 = time.monotonic()
    try:
        resp = requests.post(
            url,
            headers={'Authorization': f'Bearer {api_token}'},
            data={
                'prompt': prompt,
                'width': str(DEFAULT_OUTPUT_WIDTH),
                'height': str(DEFAULT_OUTPUT_HEIGHT),
                'guidance': str(DEFAULT_GUIDANCE),
            },
            files={'input_image_0': (f'shoe_reference.{ext}', image_bytes, mime_type)},
            timeout=CF_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'error_code': 'TIMEOUT',
            'message': 'Cloudflare AI Preview timed out while rendering your lifestyle image. Please retry.',
            'status_code': 504,
        }
    except requests.exceptions.RequestException:
        return {
            'success': False,
            'error_code': 'NETWORK_ERROR',
            'message': 'Could not reach Cloudflare Workers AI. Please verify your internet connection and retry.',
            'status_code': 502,
        }

    latency_ms = int((time.monotonic() - t0) * 1000)

    try:
        payload = resp.json()
    except ValueError:
        payload = None

    if _response_indicates_quota_exhausted(resp.status_code, payload, getattr(resp, 'text', '') or ''):
        _DAILY_USAGE_STATE['quota_exhausted'] = True
        logger.warning(
            'Cloudflare Workers AI daily free quota exhausted (utc_date=%s, requests_today=%d, est_neurons=%.2f). Halting generation until 00:00 UTC.',
            _DAILY_USAGE_STATE['utc_date'],
            _DAILY_USAGE_STATE['requests_today'],
            _DAILY_USAGE_STATE['neurons_estimated_today'],
        )
        return {
            'success': False,
            'error_code': 'QUOTA_EXHAUSTED',
            'quota_exhausted': True,
            'message': (
                "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted. "
                'Generation is paused until 00:00 UTC.'
            ),
            'status_code': 429,
        }

    if resp.status_code in (401, 403):
        return {
            'success': False,
            'error_code': 'AUTH_FAILED',
            'message': 'Cloudflare API authentication failed. Please verify CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN.',
            'status_code': 502,
        }
    if resp.status_code == 400:
        return {
            'success': False,
            'error_code': 'BAD_REQUEST',
            'message': 'The customized shoe request was rejected by Cloudflare Workers AI. Adjust parameters or retry.',
            'status_code': 400,
        }
    if resp.status_code >= 400 or not isinstance(payload, dict) or payload.get('success') is False:
        return {
            'success': False,
            'error_code': 'UPSTREAM_ERROR',
            'message': 'Cloudflare Workers AI is temporarily unavailable. Please retry in a moment.',
            'status_code': 502,
        }

    result_obj = payload.get('result') if isinstance(payload.get('result'), dict) else payload
    raw_b64 = result_obj.get('image') if isinstance(result_obj, dict) else None
    if not isinstance(raw_b64, str) or not raw_b64.strip():
        return {
            'success': False,
            'error_code': 'NO_IMAGE_RETURNED',
            'message': 'Cloudflare Workers AI did not return an image in its response.',
            'status_code': 502,
        }

    clean_b64 = raw_b64.strip()
    if clean_b64.startswith('data:'):
        generated_data_url = clean_b64
    else:
        out_mime = _detect_output_mime(clean_b64)
        generated_data_url = f'data:{out_mime};base64,{clean_b64}'

    _DAILY_USAGE_STATE['requests_today'] += 1
    _DAILY_USAGE_STATE['neurons_estimated_today'] += est_neurons
    logger.info(
        'Cloudflare AI Preview generated: model=%s shoe=%s pres=%s var=%s latency_ms=%d est_neurons=%.2f total_est_today=%.2f/10000',
        model,
        shoe_name,
        pres,
        var,
        latency_ms,
        est_neurons,
        _DAILY_USAGE_STATE['neurons_estimated_today'],
    )

    result_entry = {
        'success': True,
        'image_data_url': generated_data_url,
        'presentation': pres,
        'variation': var,
        'model': model,
        'provider': 'cloudflare_workers_ai',
        'cached': False,
        'latency_ms': latency_ms,
        'estimated_neurons': est_neurons,
        'daily_requests_today': _DAILY_USAGE_STATE['requests_today'],
    }
    _AI_PREVIEW_CACHE[cache_key] = dict(result_entry)
    while len(_AI_PREVIEW_CACHE) > _AI_PREVIEW_CACHE_MAX:
        _AI_PREVIEW_CACHE.popitem(last=False)

    return {**result_entry, 'status_code': 200}


def get_outfit_concept_by_id(concept_id: str) -> dict | None:
    """Return a cached AI-generated outfit shoe concept by ID, if present."""
    cid = str(concept_id or '').strip()
    if not cid:
        return None
    entry = _CONCEPT_BY_ID.get(cid)
    return dict(entry) if isinstance(entry, dict) else None


def _is_gender_compatible_shoe(shoe: dict, target_gender: str) -> bool:
    """Ensure candidate base shoe matches Men/Women/Unisex appropriately."""
    g = str(shoe.get('gender') or 'Unisex').strip().lower()
    name = str(shoe.get('shoe_name') or shoe.get('name') or '').lower()
    cat = str(shoe.get('category') or '').lower()
    if target_gender == 'Men':
        if g == 'women':
            return False
        if any(tok in name or tok in cat for tok in ('women', 'heel', 'stiletto', 'slingback', 'jewel', 'court shoes')):
            return False
        return g in ('men', 'unisex', '')
    if target_gender == 'Women':
        if g == 'men':
            return False
        if re.search(r"\bmen'?s\b", name):
            return False
        return g in ('women', 'unisex', '')
    return True


def _pick_customizable_base_shoe(
    catalog_shoes: list[dict],
    target_gender: str,
    preferred_keywords: tuple[str, ...],
    exclude_ids: set[str] | None = None,
) -> tuple[str, str]:
    """Select the best gender-appropriate customizable shoe ID and name for Design Studio."""
    excluded = exclude_ids or set()
    candidates = [s for s in (catalog_shoes or []) if _is_gender_compatible_shoe(s, target_gender)]
    if not candidates:
        candidates = list(catalog_shoes or [])

    best = None
    best_score = -9999
    for shoe in candidates:
        sid = str(shoe.get('_id') or shoe.get('shoe_id') or '').strip()
        if not sid:
            continue
        name = str(shoe.get('shoe_name') or shoe.get('name') or 'VAYELLE Shoe')
        cat = str(shoe.get('category') or '').lower()
        style = str(shoe.get('style') or '').lower()
        gender = str(shoe.get('gender') or 'Unisex').lower()
        haystack = f'{sid.lower()} {name.lower()} {cat} {style}'

        score = 0
        if target_gender != 'Unisex' and gender == target_gender.lower():
            score += 25
        for idx, kw in enumerate(preferred_keywords):
            if kw in haystack:
                score += max(8, 30 - idx * 4)
        if sid in excluded:
            score -= 12
        if score > best_score:
            best_score = score
            best = (sid, name)

    return best or ('urban-runner', 'Urban Runner')


VALID_OCCASIONS = ('wedding', 'formal', 'casual', 'regular', 'party', 'sport')
VALID_SHOE_STYLES = ('high_heels', 'semi_heel', 'flat', 'wedge', 'sandal', 'sneaker')
SOUTH_ASIAN_ETHNIC_KEYWORDS = (
    'panjabi', 'punjabi', 'kurta', 'sherwani', 'pathani', 'achkan', 'bandhgala',
    'nehru', 'dhoti', 'salwar', 'kameez', 'kurti', 'saree', 'sari', 'lehenga',
    'anarkali', 'mojri', 'mojari', 'jutti', 'nagra', 'kolhapuri', 'peshawari',
    'ethnic', 'traditional',
)

_SHOE_STYLE_ALIASES = {
    'high_heels': 'high_heels',
    'high heels': 'high_heels',
    'high-heels': 'high_heels',
    'high heel': 'high_heels',
    'stiletto': 'high_heels',
    'semi_heel': 'semi_heel',
    'semi heel': 'semi_heel',
    'semi-heel': 'semi_heel',
    'semi_heels': 'semi_heel',
    'semi heels': 'semi_heel',
    'mid heel': 'semi_heel',
    'mid-heel': 'semi_heel',
    'kitten heel': 'semi_heel',
    'kitten-heel': 'semi_heel',
    'flat': 'flat',
    'flats': 'flat',
    'ballet flat': 'flat',
    'wedge': 'wedge',
    'wedges': 'wedge',
    'platform': 'wedge',
    'sandal': 'sandal',
    'sandals': 'sandal',
    'mule': 'sandal',
    'sneaker': 'sneaker',
    'sneakers': 'sneaker',
    'loafer': 'sneaker',
}


def _normalize_occasion(raw_val: str | None) -> str:
    """Normalize customer occasion preference into a supported occasion or empty string."""
    val = str(raw_val or '').strip().lower()
    if val in VALID_OCCASIONS:
        return val
    return ''


def _normalize_shoe_style(raw_val: str | None) -> str:
    """Normalize women's heel/shoe silhouette choice into a supported style or empty string."""
    val = str(raw_val or '').strip().lower()
    if not val or val in ('auto', 'any', 'all', 'none'):
        return ''
    if val in VALID_SHOE_STYLES:
        return val
    return _SHOE_STYLE_ALIASES.get(val, '')


_ISOLATED_SHOE_SUFFIX = (
    'isolated on a pure plain solid white background (#FFFFFF), clean centered e-commerce packshot, '
    'shoes only, soft minimal contact shadow beneath the sole, crisp studio lighting.'
)


def _short_color_label(name: str, fallback: str = 'Navy') -> str:
    """Keep color names concise (max 2 words) for clean shoe concept titles."""
    words = [w for w in str(name or '').strip().split() if w]
    if not words:
        return fallback
    return ' '.join(words[:2])


def _womens_finish_profile(effective_mode: str) -> dict:
    """Return finish/embellishment metadata for women's shoes across all occasions."""
    if effective_mode == 'wedding':
        return {
            'occ_tag': 'Wedding',
            'material': 'suede',
            'finish': 'rich velvet with ornate silver and gold zardozi and bridal crystal embroidery',
            'decos': ['ref-champagne-beaded-heel-cuff', 'ref-silver-bridal-crystal-band'],
        }
    if effective_mode == 'party':
        return {
            'occ_tag': 'Party',
            'material': 'leather',
            'finish': 'luminous metallic satin with shimmering crystal evening strap accents',
            'decos': ['ref-champagne-evening-crystal-cuff'],
        }
    if effective_mode == 'formal':
        return {
            'occ_tag': 'Formal',
            'material': 'leather',
            'finish': 'sleek polished smooth calfskin leather with minimalist tailored finish',
            'decos': [],
        }
    if effective_mode == 'sport':
        return {
            'occ_tag': 'Sport',
            'material': 'mesh',
            'finish': 'breathable engineered knit mesh with cushioned athletic outsole',
            'decos': [],
        }
    if effective_mode == 'regular':
        return {
            'occ_tag': 'Regular',
            'material': 'leather',
            'finish': 'supple all-day comfort soft leather with cushioned ergonomic footbed',
            'decos': [],
        }
    return {
        'occ_tag': 'Casual',
        'material': 'suede',
        'finish': 'relaxed brushed suede with clean everyday stitching',
        'decos': [],
    }


def _build_womens_styled_specs(
    effective_mode: str,
    effective_shoe_style: str,
    outfit_context: str,
    primary_name: str,
    primary_hex: str,
    secondary_name: str,
    secondary_hex: str,
    accent_hex: str,
) -> list[dict]:
    """Build 3 women's shoe concept specs combining the chosen heel/shoe style with occasion finish."""
    prof = _womens_finish_profile(effective_mode)
    occ_tag = prof['occ_tag']
    mat = prof['material']
    fin = prof['finish']
    decos = prof['decos']

    if effective_shoe_style == 'high_heels':
        return [
            {
                'title': f'{primary_name} {occ_tag} Stiletto High Heel',
                'subtitle': f'Tall stiletto pointed pump in {primary_name.lower()} styled for {occ_tag.lower()} wear with {outfit_context}',
                'style_label': f'{occ_tag} High Heels',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('vayelle-heel', 'vayelle heel', 'jewel', 'caged', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} tall stiletto high-heel pointed pumps "
                    f"crafted in {fin}, slender high heel silhouette, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Strappy {occ_tag} High-Heel Sandal',
                'subtitle': f'Elevated high-heel ankle-strap sandal in {primary_name.lower()}',
                'style_label': f'{occ_tag} High Heels',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('ankle strap', 'chain strap', 'curvy', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} high-heel ankle-strap evening sandals "
                    f"crafted in {fin}, slender tall heel, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Sculpted {occ_tag} High Pump',
                'subtitle': f'Sculpted high-heel court pump in {secondary_name.lower()}',
                'style_label': f'{occ_tag} High Heels',
                'material': 'leather' if effective_mode != 'wedding' else mat,
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('vayelle-heel', 'vayelle heel', 'caged', 'jewel', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} sculpted high-heel court pumps "
                    f"crafted in {fin}, elevated tall heel, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    if effective_shoe_style == 'semi_heel':
        return [
            {
                'title': f'{primary_name} {occ_tag} Semi-Heel Block Pump',
                'subtitle': f'Balanced 2-inch mid block-heel pump in {primary_name.lower()} for {occ_tag.lower()} wear',
                'style_label': f'{occ_tag} Semi Heel',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('slingback', 'salon', 'jewel', 'vayelle-heel', 'formal'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} comfortable 2-inch mid block-heel pumps "
                    f"crafted in {fin}, modest semi-heel height, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Kitten Semi-Heel Slingback',
                'subtitle': f'Low kitten semi-heel slingback with refined strap in {primary_name.lower()}',
                'style_label': f'{occ_tag} Semi Heel',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('slingback', 'salon', 'sandal', 'jewel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} low kitten-heel slingback shoes "
                    f"crafted in {fin}, delicate modest semi-heel, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Mid-Heel {occ_tag} Court Shoe',
                'subtitle': f'Flared low-to-mid semi-heel court silhouette in {secondary_name.lower()}',
                'style_label': f'{occ_tag} Semi Heel',
                'material': 'leather' if effective_mode != 'wedding' else mat,
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('slingback', 'salon', 'jewel', 'vayelle-heel', 'formal'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} mid-height flared semi-heel closed-toe court shoes "
                    f"crafted in {fin}, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    if effective_shoe_style == 'flat':
        flat_first_name = (
            f'{primary_name} Bridal Embroidered Flat Jutti'
            if effective_mode == 'wedding'
            else f'{primary_name} {occ_tag} Pointed-Toe Flat'
        )
        return [
            {
                'title': flat_first_name,
                'subtitle': f'Zero-heel {occ_tag.lower()} flat in {primary_name.lower()} matched to {outfit_context}',
                'style_label': f'{occ_tag} Flat',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('canvas', 'casual', 'loafer', 'cloud'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} flat pointed-toe slip-on shoes "
                    f"crafted in {fin}, completely flat thin sole with zero heel height, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} {occ_tag} Classic Ballet Flat',
                'subtitle': f'Sleek flat-sole ballerina silhouette in {primary_name.lower()}',
                'style_label': f'{occ_tag} Flat',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('canvas', 'casual', 'cloud', 'court'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} classic rounded-toe ballet flats "
                    f"crafted in {fin}, ultra-low flat sole with zero heel, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} {occ_tag} Minimalist Flat Mule',
                'subtitle': f'Effortless zero-heel dress flat loafer in {secondary_name.lower()}',
                'style_label': f'{occ_tag} Flat',
                'material': 'leather' if effective_mode != 'wedding' else mat,
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('canvas', 'casual', 'loafer', 'mono'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} flat slip-on loafer mules "
                    f"crafted in {fin}, completely flat sole without any heel, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    if effective_shoe_style == 'wedge':
        return [
            {
                'title': f'{primary_name} {occ_tag} Sculpted Wedge Sandal',
                'subtitle': f'Supportive wedge-heel silhouette in {primary_name.lower()}',
                'style_label': f'{occ_tag} Wedge',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('slingback', 'sandal', 'heel', 'curvy'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} sculpted continuous wedge-heel sandals "
                    f"crafted in {fin}, solid curved wedge sole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} {occ_tag} Platform Wedge Slingback',
                'subtitle': f'Cushioned platform wedge slingback in {primary_name.lower()}',
                'style_label': f'{occ_tag} Wedge',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('slingback', 'sandal', 'ankle strap'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} cushioned platform wedge slingback shoes "
                    f"crafted in {fin}, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} {occ_tag} Wrapped Wedge Slip-On',
                'subtitle': f'Closed-toe wrapped wedge heel in {secondary_name.lower()}',
                'style_label': f'{occ_tag} Wedge',
                'material': 'leather' if effective_mode != 'wedding' else mat,
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('jewel', 'formal', 'slingback'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} closed-toe wrapped low wedge-heel slip-on shoes "
                    f"crafted in {fin}, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    if effective_shoe_style == 'sandal':
        return [
            {
                'title': f'{primary_name} {occ_tag} Ankle-Strap Sandal',
                'subtitle': f'Delicate strappy sandal in {primary_name.lower()} for {occ_tag.lower()} wear',
                'style_label': f'{occ_tag} Sandal',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('sandal', 'slingback', 'ankle strap'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} ankle-strap open-toe dress sandals "
                    f"crafted in {fin}, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} {occ_tag} Open-Toe Mule Sandal',
                'subtitle': f'Effortless slip-on mule sandal in {primary_name.lower()}',
                'style_label': f'{occ_tag} Sandal',
                'material': mat,
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('sandal', 'slingback', 'curvy'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} open-toe slip-on mule sandals "
                    f"crafted in {fin}, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} {occ_tag} Cross-Strap Sandal',
                'subtitle': f'Cross-band comfort dress sandal in {secondary_name.lower()}',
                'style_label': f'{occ_tag} Sandal',
                'material': 'leather' if effective_mode != 'wedding' else mat,
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': list(decos),
                'keywords': ('sandal', 'chain strap', 'slingback'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} cross-strap flat or low-heel sandals "
                    f"crafted in {fin}, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    # effective_shoe_style == 'sneaker'
    return [
        {
            'title': f'{primary_name} {occ_tag} Low-Top Sneaker',
            'subtitle': f'Clean women\'s low-top sneaker in {primary_name.lower()} for {occ_tag.lower()} wear',
            'style_label': f'{occ_tag} Sneaker',
            'material': mat if effective_mode == 'sport' else 'leather',
            'primary_color': primary_hex,
            'secondary_color': '#F5F5F2',
            'accent_color': accent_hex,
            'recommended_decos': list(decos),
            'keywords': ('cloud', 'court', 'retro', 'atelier', 'runner'),
            'prompt': (
                f"Studio product packshot of a pair of women's {primary_name} low-top lifestyle sneakers "
                f"crafted in {fin} with crisp cushioned sole, three-quarter side view, "
                + _ISOLATED_SHOE_SUFFIX
            ),
        },
        {
            'title': f'{primary_name} {occ_tag} Slip-On Trainer',
            'subtitle': f'Supportive slip-on sneaker in {primary_name.lower()}',
            'style_label': f'{occ_tag} Sneaker',
            'material': mat,
            'primary_color': primary_hex,
            'secondary_color': secondary_hex,
            'accent_color': accent_hex,
            'recommended_decos': list(decos),
            'keywords': ('retro', 'cloud', 'sneaker', 'skechers'),
            'prompt': (
                f"Studio product packshot of a pair of women's {primary_name} cushioned slip-on trainer sneakers "
                f"crafted in {fin}, three-quarter side angle, "
                + _ISOLATED_SHOE_SUFFIX
            ),
        },
        {
            'title': f'{secondary_name} {occ_tag} Court Runner',
            'subtitle': f'Lightweight everyday court runner in {secondary_name.lower()}',
            'style_label': f'{occ_tag} Sneaker',
            'material': 'mesh' if effective_mode in ('sport', 'regular') else 'leather',
            'primary_color': secondary_hex,
            'secondary_color': primary_hex,
            'accent_color': accent_hex,
            'recommended_decos': list(decos),
            'keywords': ('runner', 'atelier', 'retro', 'court'),
            'prompt': (
                f"Studio product packshot of a pair of women's {secondary_name} and {primary_name} court runner sneakers "
                f"crafted in {fin}, three-quarter side view, "
                + _ISOLATED_SHOE_SUFFIX
            ),
        },
    ]


def _build_outfit_concept_specs(
    analysis: dict,
    catalog_shoes: list[dict],
    occasion: str = '',
    shoe_style: str = '',
) -> list[dict]:
    """Build 3 tailored shoe concept prompts and Studio mappings for an analyzed outfit, occasion, and style."""
    occ = _normalize_occasion(occasion)
    target_gender = str(analysis.get('target_gender') or 'Unisex').strip()
    if target_gender not in ('Men', 'Women', 'Unisex'):
        target_gender = 'Unisex'

    # Women's heel/shoe style options only apply to Women / Unisex outfits, never Men's outfits
    effective_shoe_style = '' if target_gender == 'Men' else _normalize_shoe_style(shoe_style)

    outfit_type = str(analysis.get('outfit_type') or '').strip()
    style_cat = str(analysis.get('style_category') or 'Casual').strip()
    traits = [str(t).strip() for t in (analysis.get('style_traits') or []) if str(t).strip()]
    rec_styles = [str(s).strip() for s in (analysis.get('recommended_shoe_styles') or []) if str(s).strip()]
    dom_colors = analysis.get('dominant_colors') or []

    primary = dom_colors[0] if len(dom_colors) >= 1 and isinstance(dom_colors[0], dict) else {}
    secondary = dom_colors[1] if len(dom_colors) >= 2 and isinstance(dom_colors[1], dict) else {}
    tertiary = dom_colors[2] if len(dom_colors) >= 3 and isinstance(dom_colors[2], dict) else {}

    primary_hex = str(primary.get('hex') or '#1C2841').upper()
    primary_name = _short_color_label(primary.get('name'), 'Deep Navy')
    secondary_hex = str(secondary.get('hex') or '#12151C').upper()
    secondary_name = _short_color_label(secondary.get('name'), 'Charcoal')
    if secondary_hex == primary_hex:
        secondary_hex = '#14171F'
        secondary_name = 'Onyx Black'
    accent_hex = str(tertiary.get('hex') or '#D4AF37').upper()

    outfit_context = outfit_type or f'{target_gender} {style_cat} outfit'
    haystack = f"{outfit_type} {style_cat} {' '.join(traits)} {' '.join(rec_styles)}".lower()
    is_south_asian_ethnic = any(k in haystack for k in SOUTH_ASIAN_ETHNIC_KEYWORDS)
    is_traditional_or_formal = is_south_asian_ethnic or any(
        k in haystack
        for k in (
            'formal', 'embroidered', 'velvet', 'suit', 'tuxedo',
        )
    )
    has_embellishment = any(
        k in haystack for k in ('embellish', 'mirror', 'sequin', 'metallic', 'silver', 'zardozi', 'zardouzi', 'festive', 'sherwani')
    )
    if has_embellishment and not tertiary:
        accent_hex = '#C0C8D4'

    effective_mode = occ
    if not effective_mode:
        if 'athletic' in haystack or 'sport' in haystack or 'gym' in haystack:
            effective_mode = 'sport'
        elif is_traditional_or_formal:
            effective_mode = 'wedding' if has_embellishment else 'formal'
        else:
            effective_mode = 'casual'

    wearer_label = "men's" if target_gender == 'Men' else ("women's" if target_gender == 'Women' else 'unisex')

    if effective_shoe_style and target_gender != 'Men':
        raw_specs = _build_womens_styled_specs(
            effective_mode=effective_mode,
            effective_shoe_style=effective_shoe_style,
            outfit_context=outfit_context,
            primary_name=primary_name,
            primary_hex=primary_hex,
            secondary_name=secondary_name,
            secondary_hex=secondary_hex,
            accent_hex=accent_hex,
        )
    elif effective_mode == 'wedding' and target_gender != 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Zardouzi Wedding Loafer',
                'subtitle': f'Ornate {primary_name.lower()} velvet mojari styled for a wedding with {outfit_context}',
                'style_label': 'Wedding Mojari / Loafer',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': ['ref-champagne-mirrorwork-vamp', 'zardozi-paisley', 'crest'],
                'keywords': ('loafer', 'slip-on', 'largo', 'formal', 'leather shoes'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} velvet mojari loafers "
                    f"with intricate silver and gold zardozi embroidery on the vamp, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Regal Velvet Wedding Mojari',
                'subtitle': f'Festive royal velvet slip-on with embroidered crest for wedding wear',
                'style_label': 'Wedding Velvet Mojari',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': ['crest', 'goldflower'],
                'keywords': ('loafer', 'slip-on', 'largo', 'formal', 'leather shoes'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} royal velvet slip-on mojari shoes "
                    f"with silver and gold embroidered crest detail on the toe, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'Royal {secondary_name} Wedding Evening Slip-On',
                'subtitle': f'Glossy evening slip-on with metallic zardozi trim for wedding receptions',
                'style_label': 'Wedding Slip-On',
                'material': 'leather',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': ['zardozi-border', 'zardozi-leaf'],
                'keywords': ('leather shoes', 'formal', 'loafer', 'slip-on', 'oxford'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} and {primary_name} "
                    f"polished leather slip-on dress shoes with subtle metallic zardozi trim, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'wedding' and target_gender == 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Bridal Zardouzi Evening Heel',
                'subtitle': f'Ornate embroidered wedding heel tailored to {outfit_context}',
                'style_label': 'Wedding Heel',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': ['ref-champagne-beaded-heel-cuff', 'ref-silver-bridal-crystal-band'],
                'keywords': ('vayelle-heel', 'vayelle heel', 'jewel', 'formal', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} velvet bridal evening heels "
                    f"with ornate zardozi and crystal embroidery, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Crystal Bridal Strap Sandal',
                'subtitle': f'Embellished bridal dress sandal in {primary_name.lower()}',
                'style_label': 'Wedding Sandal',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': ['ref-silver-bridal-crystal-band'],
                'keywords': ('slingback', 'sandal', 'ankle strap', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} leather strap heeled sandals "
                    f"with shimmering crystal embellishments, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Embellished Wedding Court Pump',
                'subtitle': f'Satin bridal dress pump in {secondary_name.lower()}',
                'style_label': 'Wedding Court Shoe',
                'material': 'leather',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': ['ref-champagne-evening-crystal-cuff'],
                'keywords': ('vayelle-heel', 'vayelle heel', 'jewel', 'caged', 'formal'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} satin pointed court pumps "
                    f"with delicate metallic trim, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'party' and target_gender != 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Velvet Evening Party Loafer',
                'subtitle': f'Statement evening loafer with metallic bit for party nights',
                'style_label': 'Party Loafer',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': ['crest', 'zardozi-border'],
                'keywords': ('loafer', 'leather shoes', 'formal'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} plush velvet evening party loafers "
                    f"with sleek metallic bit detail, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Patent Evening Monk-Strap',
                'subtitle': f'High-shine dress monk-strap crafted for evening celebrations',
                'style_label': 'Party Dress Shoe',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('leather shoes', 'formal', 'oxford'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} glossy patent leather monk-strap dress shoes "
                    f"with polished silver buckle, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Cocktail Reception Slip-On',
                'subtitle': f'Contemporary party-ready dress slip-on in {secondary_name.lower()}',
                'style_label': 'Party Slip-On',
                'material': 'leather',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('leather shoes', 'formal', 'loafer'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} textured metallic-trimmed cocktail slip-on shoes, "
                    f"three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'party' and target_gender == 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Shimmer Party Stiletto',
                'subtitle': f'Glamorous evening heel in {primary_name.lower()} with metallic sheen',
                'style_label': 'Party Heel',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': ['ref-champagne-evening-crystal-cuff'],
                'keywords': ('vayelle-heel', 'vayelle heel', 'caged', 'ankle strap', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} metallic satin party stiletto heels "
                    f"with shimmering evening strap detail, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Crystal Cocktail Strappy Sandal',
                'subtitle': f'Night-out strappy sandal with sparkle accents',
                'style_label': 'Party Sandal',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': ['ref-silver-bridal-crystal-band'],
                'keywords': ('chain strap', 'ankle strap', 'sandal', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} strappy cocktail heeled sandals "
                    f"with delicate crystal trim, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Satin Evening Party Slingback',
                'subtitle': f'Chic mid-to-high evening slingback in {secondary_name.lower()}',
                'style_label': 'Party Slingback',
                'material': 'suede',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('slingback', 'jewel', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} satin party slingback pumps "
                    f"with jewel clasp detail, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'formal' and target_gender != 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Polished Leather Oxford',
                'subtitle': f'Sleek formal calfskin oxford tailored for {outfit_context}',
                'style_label': 'Formal Oxford',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('leather shoes', 'formal', 'oxford', 'derby', 'loafer'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} polished calfskin "
                    f"oxford dress shoes with clean tailored stitching and dark leather sole, no embroidery, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Classic Dress Penny Loafer',
                'subtitle': f'Understated structured formal loafer in {primary_name.lower()}',
                'style_label': 'Formal Loafer',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('loafer', 'slip-on', 'largo', 'formal', 'leather shoes'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} smooth leather "
                    f"classic penny loafers with sleek dark outsole, no ornaments, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Executive Derby Dress Shoe',
                'subtitle': f'Sharp minimalist derby dress shoe in {secondary_name.lower()}',
                'style_label': 'Executive Formal',
                'material': 'leather',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('leather shoes', 'formal', 'loafer', 'oxford'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} burnished leather "
                    f"derby dress shoes with crisp welt and sleek silhouette, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'formal' and target_gender == 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Sleek Pointed Formal Pump',
                'subtitle': f'Tailored formal dress pump in {primary_name.lower()}',
                'style_label': 'Formal Pump',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#18181B',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('vayelle-heel', 'vayelle heel', 'formal', 'jewel', 'heel'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} smooth leather pointed dress pumps, "
                    f"minimalist tailored finish, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Tailored Leather Slingback',
                'subtitle': f'Structured formal slingback silhouette',
                'style_label': 'Formal Slingback',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('slingback', 'formal', 'heel', 'sandal'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} tailored leather slingback heels, "
                    f"clean architectural lines, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Classic Formal Court Shoe',
                'subtitle': f'Polished dress court silhouette in {secondary_name.lower()}',
                'style_label': 'Formal Court',
                'material': 'leather',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('vayelle-heel', 'vayelle heel', 'jewel', 'formal', 'caged'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} polished calfskin court shoes, "
                    f"three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'regular' and target_gender == 'Women':
        raw_specs = [
            {
                'title': f'{primary_name} Regular Daily Comfort Ballet Flat',
                'subtitle': f'Cushioned everyday walking flat in {primary_name.lower()} for regular wear',
                'style_label': 'Regular Daily Flat',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('canvas', 'casual', 'cloud', 'court'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} soft leather everyday comfort ballet flats "
                    f"with flexible cushioned flat sole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Everyday Slip-On Comfort Loafer',
                'subtitle': f'Versatile daily wear slip-on in {primary_name.lower()}',
                'style_label': 'Regular Slip-On',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('canvas', 'casual', 'retro', 'cloud'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {primary_name} supple suede regular daily comfort loafers "
                    f"with ergonomic low sole, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} All-Day Walk Sneaker',
                'subtitle': f'Lightweight regular walking sneaker in {secondary_name.lower()}',
                'style_label': 'Regular Sneaker',
                'material': 'mesh',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('retro', 'cloud', 'runner', 'skechers'),
                'prompt': (
                    f"Studio product packshot of a pair of women's {secondary_name} cushioned everyday walking sneakers "
                    f"for all-day regular comfort, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode in ('casual', 'regular') and is_south_asian_ethnic:
        occ_lbl = 'Regular' if effective_mode == 'regular' else 'Casual'
        if target_gender != 'Women':
            raw_specs = [
                {
                    'title': f'{primary_name} & Espresso Peshawari Leather Sandal',
                    'subtitle': f'Breathable cross-strap leather Peshawari chappal matched to {outfit_context}',
                    'style_label': f'{occ_lbl} Peshawari Sandal',
                    'material': 'leather',
                    'primary_color': primary_hex,
                    'secondary_color': '#2B1E16',
                    'accent_color': '#D4AF37',
                    'recommended_decos': [],
                    'keywords': ('largo', 'loafer', 'slip-on', 'canguro', 'leather shoes'),
                    'prompt': (
                        f"Studio product packshot of a pair of handcrafted dark espresso brown and {primary_name} "
                        f"leather Peshawari chappal sandals with cross-strap upper, antique brass buckle, and slim stitched flat leather sole, "
                        f"no laces, no athletic tread, three-quarter side view, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
                {
                    'title': f'Cognac & {primary_name} Kolhapuri Leather Sandal',
                    'subtitle': f'Handcrafted flat ethnic leather slide sandal for relaxed {occ_lbl.lower()} wear',
                    'style_label': f'{occ_lbl} Ethnic Sandal',
                    'material': 'leather',
                    'primary_color': '#8B4513',
                    'secondary_color': primary_hex,
                    'accent_color': accent_hex,
                    'recommended_decos': [],
                    'keywords': ('largo', 'loafer', 'slip-on', 'canguro', 'leather shoes'),
                    'prompt': (
                        f"Studio product packshot of a pair of handcrafted cognac brown and {primary_name} "
                        f"open-toe flat leather Kolhapuri ethnic slide sandals with woven leather strap and thin flat leather sole, "
                        f"no laces, no rubber tread, three-quarter side angle, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
                {
                    'title': f'{primary_name} {occ_lbl} Suede Ethnic Driving Loafer',
                    'subtitle': f'Soft suede relaxed slip-on nagra moccasin loafer in {primary_name.lower()}',
                    'style_label': f'{occ_lbl} Ethnic Loafer',
                    'material': 'suede',
                    'primary_color': primary_hex,
                    'secondary_color': '#261D17',
                    'accent_color': accent_hex,
                    'recommended_decos': [],
                    'keywords': ('largo', 'loafer', 'slip-on', 'canguro', 'leather shoes'),
                    'prompt': (
                        f"Studio product packshot of a pair of {wearer_label} {primary_name} soft brushed suede "
                        f"relaxed slip-on driving loafers and casual nagra moccasins with slim dark brown stitched leather sole, "
                        f"no laces, no athletic sole, three-quarter side view, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
            ]
        else:
            raw_specs = [
                {
                    'title': f'{primary_name} Handcrafted Kolhapuri Leather Sandal',
                    'subtitle': f'Breathable flat ethnic leather sandal matched to {outfit_context}',
                    'style_label': f'{occ_lbl} Ethnic Sandal',
                    'material': 'leather',
                    'primary_color': primary_hex,
                    'secondary_color': '#8B5A2B',
                    'accent_color': accent_hex,
                    'recommended_decos': [],
                    'keywords': ('rafaella', 'slingback', 'daily', 'luna'),
                    'prompt': (
                        f"Studio product packshot of a pair of women's handcrafted {primary_name} and tan leather "
                        f"Kolhapuri flat ethnic sandals with braided strap and thin leather sole, three-quarter side view, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
                {
                    'title': f'{primary_name} Soft Suede Embroidered Casual Jutti',
                    'subtitle': f'Comfortable slip-on mojari flat in {primary_name.lower()} suede',
                    'style_label': f'{occ_lbl} Jutti Flat',
                    'material': 'suede',
                    'primary_color': primary_hex,
                    'secondary_color': '#261D17',
                    'accent_color': accent_hex,
                    'recommended_decos': [],
                    'keywords': ('rafaella', 'slingback', 'court shoes', 'vayelle-heel'),
                    'prompt': (
                        f"Studio product packshot of a pair of women's {primary_name} brushed suede flat khussa jutti slip-on shoes "
                        f"with delicate tonal threadwork and ultra-flat leather sole, three-quarter side angle, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
                {
                    'title': f'Warm Gold & {primary_name} Low-Block Ethnic Sandal',
                    'subtitle': f'Versatile cushioned low-block ethnic mule sandal for effortless comfort',
                    'style_label': f'{occ_lbl} Block Sandal',
                    'material': 'leather',
                    'primary_color': accent_hex,
                    'secondary_color': primary_hex,
                    'accent_color': '#261D17',
                    'recommended_decos': [],
                    'keywords': ('slingback', 'curvy', 'ankle', 'rafaella'),
                    'prompt': (
                        f"Studio product packshot of a pair of women's minimalist warm gold and {primary_name} leather "
                        f"low-block heel open-toe ethnic sandals with slender strap, three-quarter side view, "
                        + _ISOLATED_SHOE_SUFFIX
                    ),
                },
            ]
    elif effective_mode == 'regular':
        raw_specs = [
            {
                'title': f'{primary_name} Regular Daily Comfort Sneaker',
                'subtitle': f'Versatile all-day comfort sneaker in {primary_name.lower()} for regular wear',
                'style_label': 'Regular Daily Shoe',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('mono', 'cloud', 'court', 'skechers'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} everyday comfort leather sneakers "
                    f"with cushioned neutral sole for regular daily wear, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Everyday Walking Slip-On',
                'subtitle': f'Easy-going breathable slip-on shoe in {primary_name.lower()}',
                'style_label': 'Regular Slip-On',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('canguro', 'mono', 'casual', 'cloud'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} breathable canvas and suede walking slip-ons "
                    f"for daily commuting, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} Soft Suede Commuter Moc-Loafer',
                'subtitle': f'Supple everyday moccasin loafer in {secondary_name.lower()}',
                'style_label': 'Regular Loafer',
                'material': 'suede',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('canguro', 'mono', 'casual', 'atelier'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} soft suede everyday driving moc loafers "
                    f"with flexible comfort sole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    elif effective_mode == 'sport':
        raw_specs = [
            {
                'title': f'{primary_name} Lightweight Mesh Running Shoe',
                'subtitle': f'Breathable high-rebound athletic runner in {primary_name.lower()}',
                'style_label': 'Sport Runner',
                'material': 'mesh',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('runner', 'skechers', 'nike', 'adidas', 'retro'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} breathable engineered mesh running shoes "
                    f"with responsive sculpted athletic foam midsole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Cushioned Performance Trainer',
                'subtitle': f'Dynamic cross-training sport sneaker in {primary_name.lower()}',
                'style_label': 'Sport Trainer',
                'material': 'mesh',
                'primary_color': primary_hex,
                'secondary_color': secondary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('skechers', 'runner', 'atelier', 'retro'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} athletic performance cross-trainer sneakers "
                    f"with grippy rubber traction outsole, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} & {primary_name} Active Gym Runner',
                'subtitle': f'Agile lightweight workout shoe in {secondary_name.lower()}',
                'style_label': 'Sport Active',
                'material': 'mesh',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('runner', 'jordan', 'nike', 'skechers'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} and {primary_name} agile sport gym sneakers "
                    f"with lightweight knit upper and sculpted midsole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]
    else:
        raw_specs = [
            {
                'title': f'{primary_name} Minimalist Everyday Sneaker',
                'subtitle': f'Clean casual sneaker matching {primary_name.lower()} tones',
                'style_label': 'Casual Sneaker',
                'material': 'leather',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': secondary_hex,
                'recommended_decos': [],
                'keywords': ('mono', 'cloud', 'court', 'retro', 'sneaker', 'atelier'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} minimalist leather "
                    f"low-top sneakers with crisp white rubber sole, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{primary_name} Suede Casual Slip-On',
                'subtitle': f'Relaxed everyday suede slip-on in {primary_name.lower()}',
                'style_label': 'Casual Slip-On',
                'material': 'suede',
                'primary_color': primary_hex,
                'secondary_color': '#F5F5F2',
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('canguro', 'mono', 'cloud', 'casual', 'court', 'sneaker'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {primary_name} suede relaxed slip-on "
                    f"casual shoes with cushioned white sole, three-quarter side angle, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
            {
                'title': f'{secondary_name} & {primary_name} Street Runner',
                'subtitle': f'Breathable casual mesh & suede lifestyle sneaker',
                'style_label': 'Casual Runner',
                'material': 'mesh',
                'primary_color': secondary_hex,
                'secondary_color': primary_hex,
                'accent_color': accent_hex,
                'recommended_decos': [],
                'keywords': ('runner', 'atelier', 'retro', 'jordan', 'sneaker'),
                'prompt': (
                    f"Studio product packshot of a pair of {wearer_label} {secondary_name} and {primary_name} "
                    f"breathable mesh and suede runner sneakers, three-quarter side view, "
                    + _ISOLATED_SHOE_SUFFIX
                ),
            },
        ]

    used_ids: set[str] = set()
    for spec in raw_specs:
        base_id, base_name = _pick_customizable_base_shoe(
            catalog_shoes,
            target_gender,
            spec.pop('keywords'),
            exclude_ids=used_ids,
        )
        used_ids.add(base_id)
        spec['base_shoe_id'] = base_id
        spec['base_shoe_name'] = base_name
        spec['target_gender'] = target_gender
        spec['occasion'] = occ or 'auto'
        spec['shoe_style'] = effective_shoe_style or 'auto'
    return raw_specs


def _generate_single_concept_image(
    spec: dict,
    *,
    account_id: str,
    api_token: str,
    model: str,
    output_dir: str,
) -> dict:
    """Invoke Cloudflare Workers AI once for a single outfit-matched shoe concept."""
    url = f'{CLOUDFLARE_API_BASE}/{account_id}/ai/run/{model}'
    t0 = time.monotonic()
    try:
        resp = requests.post(
            url,
            headers={'Authorization': f'Bearer {api_token}'},
            data={
                'prompt': spec['prompt'],
                'width': '512',
                'height': '512',
                'guidance': str(DEFAULT_GUIDANCE),
            },
            timeout=45,
        )
    except requests.exceptions.Timeout:
        return {'success': False, 'status_code': 504, 'error': 'Cloudflare AI timed out generating shoe picture.'}
    except requests.exceptions.RequestException:
        return {'success': False, 'status_code': 502, 'error': 'Could not connect to Cloudflare Workers AI.'}

    latency_ms = int((time.monotonic() - t0) * 1000)
    try:
        payload = resp.json()
    except ValueError:
        payload = None

    if _response_indicates_quota_exhausted(resp.status_code, payload, getattr(resp, 'text', '') or ''):
        with _STATE_LOCK:
            _DAILY_USAGE_STATE['quota_exhausted'] = True
        return {
            'success': False,
            'status_code': 429,
            'quota_exhausted': True,
            'error': "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted.",
        }

    if resp.status_code in (401, 403):
        return {'success': False, 'status_code': 502, 'error': 'Cloudflare API authentication failed.'}
    if resp.status_code >= 400 or not isinstance(payload, dict) or payload.get('success') is False:
        return {'success': False, 'status_code': 502, 'error': f'Cloudflare AI returned HTTP {resp.status_code}.'}

    result_obj = payload.get('result') if isinstance(payload.get('result'), dict) else payload
    raw_b64 = result_obj.get('image') if isinstance(result_obj, dict) else None
    if not isinstance(raw_b64, str) or not raw_b64.strip():
        return {'success': False, 'status_code': 502, 'error': 'Cloudflare AI returned no image data.'}

    clean_b64 = raw_b64.strip()
    if clean_b64.startswith('data:') and ';base64,' in clean_b64:
        header, clean_b64 = clean_b64.split(';base64,', 1)
        out_mime = header.replace('data:', '').strip().lower()
    else:
        out_mime = _detect_output_mime(clean_b64)

    try:
        img_bytes = base64.b64decode(clean_b64)
    except Exception:
        return {'success': False, 'status_code': 502, 'error': 'Invalid base64 image received from Cloudflare AI.'}

    ext = 'png' if out_mime == 'image/png' else ('webp' if out_mime == 'image/webp' else 'jpg')
    concept_id = f'concept_{uuid.uuid4().hex[:12]}'
    filename = f'{concept_id}.{ext}'
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, filename), 'wb') as fh:
        fh.write(img_bytes)

    est_neurons = round(OUTPUT_TILE_NEURONS, 2)
    with _STATE_LOCK:
        _DAILY_USAGE_STATE['requests_today'] += 1
        _DAILY_USAGE_STATE['neurons_estimated_today'] += est_neurons

    concept_record = {
        'id': concept_id,
        'title': spec['title'],
        'subtitle': spec['subtitle'],
        'style_label': spec['style_label'],
        'image_url': f'/static/uploads/ai_concepts/{filename}',
        'base_shoe_id': spec['base_shoe_id'],
        'base_shoe_name': spec['base_shoe_name'],
        'primary_color': spec['primary_color'],
        'secondary_color': spec['secondary_color'],
        'accent_color': spec['accent_color'],
        'material': spec['material'],
        'target_gender': spec['target_gender'],
        'occasion': spec.get('occasion', 'auto'),
        'shoe_style': spec.get('shoe_style', 'auto'),
        'recommended_decos': list(spec.get('recommended_decos') or []),
        'latency_ms': latency_ms,
    }
    return {'success': True, 'concept': concept_record}


def generate_outfit_shoe_concepts(
    analysis: dict,
    catalog_shoes: list[dict],
    output_dir: str,
    outfit_filename: str = '',
    occasion: str = '',
    shoe_style: str = '',
    force_refresh: bool = False,
) -> dict:
    """
    Generate 3 outfit-matched shoe design concept pictures via Cloudflare Workers AI
    that can be selected directly to customize in Design Studio.
    """
    _sync_daily_window()
    account_id = get_cloudflare_account_id()
    api_token = get_cloudflare_api_token()
    model = get_cloudflare_ai_model()
    occ = _normalize_occasion(occasion)
    target_gender = str((analysis or {}).get('target_gender') or 'Unisex').strip()
    sstyle = '' if target_gender == 'Men' else _normalize_shoe_style(shoe_style)

    if not account_id or not api_token:
        return {
            'success': False,
            'status_code': 503,
            'error': 'Cloudflare Workers AI credentials are not configured on the server.',
        }

    if _DAILY_USAGE_STATE['quota_exhausted']:
        return {
            'success': False,
            'status_code': 429,
            'error': "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted.",
        }

    cache_basis = f"v5|{occ}|{sstyle}|{outfit_filename}|{analysis.get('target_gender')}|{analysis.get('style_category')}|{analysis.get('outfit_type')}|{analysis.get('dominant_colors')}"
    cache_key = hashlib.sha256(cache_basis.encode('utf-8')).hexdigest()

    if not force_refresh and cache_key in _OUTFIT_CONCEPT_CACHE:
        cached = dict(_OUTFIT_CONCEPT_CACHE[cache_key])
        concepts = cached.get('concepts') or []
        all_exist = concepts and all(
            os.path.isfile(os.path.join(output_dir, os.path.basename(c.get('image_url', ''))))
            for c in concepts
        )
        if all_exist:
            _OUTFIT_CONCEPT_CACHE.move_to_end(cache_key)
            return {
                'success': True,
                'status_code': 200,
                'concepts': concepts,
                'occasion': occ,
                'shoe_style': sstyle,
                'model': model,
                'cached': True,
            }

    specs = _build_outfit_concept_specs(analysis, catalog_shoes, occasion=occ, shoe_style=sstyle)
    results = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(
                _generate_single_concept_image,
                spec,
                account_id=account_id,
                api_token=api_token,
                model=model,
                output_dir=output_dir,
            )
            for spec in specs
        ]
        for fut in futures:
            results.append(fut.result())

    concepts = [r['concept'] for r in results if r.get('success') and r.get('concept')]
    if not concepts:
        first_err = next((r for r in results if not r.get('success')), {})
        return {
            'success': False,
            'status_code': int(first_err.get('status_code') or 502),
            'error': first_err.get('error') or 'Could not generate outfit-matched shoe pictures.',
        }

    with _STATE_LOCK:
        for c in concepts:
            _CONCEPT_BY_ID[c['id']] = dict(c)
        while len(_CONCEPT_BY_ID) > 64:
            _CONCEPT_BY_ID.popitem(last=False)
        _OUTFIT_CONCEPT_CACHE[cache_key] = {'concepts': concepts}
        while len(_OUTFIT_CONCEPT_CACHE) > _OUTFIT_CONCEPT_CACHE_MAX:
            _OUTFIT_CONCEPT_CACHE.popitem(last=False)

    return {
        'success': True,
        'status_code': 200,
        'concepts': concepts,
        'occasion': occ,
        'shoe_style': sstyle,
        'model': model,
        'cached': False,
    }


def modify_outfit_shoe_concept(
    source_image_path: str,
    instruction: str,
    concept_record: dict,
    output_dir: str,
) -> dict:
    """
    Modify an existing AI-generated shoe concept using input_image_0 image-to-image editing
    so the user edits that exact shoe silhouette and angle rather than replacing it.
    """
    import io
    from PIL import Image

    clean_instruction = str(instruction or '').strip()[:300]
    if not clean_instruction:
        return {
            'success': False,
            'status_code': 400,
            'error': 'Please describe how you want to modify this shoe.',
        }

    _sync_daily_window()
    account_id = get_cloudflare_account_id()
    api_token = get_cloudflare_api_token()
    model = get_cloudflare_ai_model()

    if not account_id or not api_token:
        return {
            'success': False,
            'status_code': 503,
            'error': 'Cloudflare Workers AI credentials are not configured on the server.',
        }

    if _DAILY_USAGE_STATE['quota_exhausted']:
        return {
            'success': False,
            'status_code': 429,
            'error': "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted.",
        }

    if not source_image_path or not os.path.isfile(source_image_path):
        return {
            'success': False,
            'status_code': 404,
            'error': 'Source AI shoe image file was not found.',
        }

    try:
        with Image.open(source_image_path) as img:
            rgb_img = img.convert('RGB')
            rgb_img.thumbnail((480, 480))
            buf = io.BytesIO()
            rgb_img.save(buf, format='JPEG', quality=92)
            ref_bytes = buf.getvalue()
            ref_w, ref_h = rgb_img.size
    except Exception:
        return {
            'success': False,
            'status_code': 400,
            'error': 'Could not read the selected AI shoe image for editing.',
        }

    prompt = (
        f'Edit the exact shoe shown in input_image_0: {clean_instruction}. '
        'Keep the same shoe silhouette angle and identity while applying the requested changes, '
        + _ISOLATED_SHOE_SUFFIX
    )
    url = f'{CLOUDFLARE_API_BASE}/{account_id}/ai/run/{model}'
    est_neurons = _estimate_request_neurons(ref_w, ref_h, 512, 512)

    t0 = time.monotonic()
    try:
        resp = requests.post(
            url,
            headers={'Authorization': f'Bearer {api_token}'},
            data={
                'prompt': prompt,
                'width': '512',
                'height': '512',
                'guidance': str(DEFAULT_GUIDANCE),
            },
            files={'input_image_0': ('concept_ref.jpg', ref_bytes, 'image/jpeg')},
            timeout=CF_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return {'success': False, 'status_code': 504, 'error': 'Cloudflare AI timed out modifying shoe picture.'}
    except requests.exceptions.RequestException:
        return {'success': False, 'status_code': 502, 'error': 'Could not connect to Cloudflare Workers AI.'}

    latency_ms = int((time.monotonic() - t0) * 1000)
    try:
        payload = resp.json()
    except ValueError:
        payload = None

    if _response_indicates_quota_exhausted(resp.status_code, payload, getattr(resp, 'text', '') or ''):
        with _STATE_LOCK:
            _DAILY_USAGE_STATE['quota_exhausted'] = True
        return {
            'success': False,
            'status_code': 429,
            'quota_exhausted': True,
            'error': "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted.",
        }

    if resp.status_code in (401, 403):
        return {'success': False, 'status_code': 502, 'error': 'Cloudflare API authentication failed.'}
    if resp.status_code >= 400 or not isinstance(payload, dict) or payload.get('success') is False:
        return {'success': False, 'status_code': 502, 'error': f'Cloudflare AI returned HTTP {resp.status_code}.'}

    result_obj = payload.get('result') if isinstance(payload.get('result'), dict) else payload
    raw_b64 = result_obj.get('image') if isinstance(result_obj, dict) else None
    if not isinstance(raw_b64, str) or not raw_b64.strip():
        return {'success': False, 'status_code': 502, 'error': 'Cloudflare AI returned no modified image data.'}

    clean_b64 = raw_b64.strip()
    if clean_b64.startswith('data:') and ';base64,' in clean_b64:
        header, clean_b64 = clean_b64.split(';base64,', 1)
        out_mime = header.replace('data:', '').strip().lower()
    else:
        out_mime = _detect_output_mime(clean_b64)

    try:
        img_bytes = base64.b64decode(clean_b64)
    except Exception:
        return {'success': False, 'status_code': 502, 'error': 'Invalid base64 image received from Cloudflare AI.'}

    ext = 'png' if out_mime == 'image/png' else ('webp' if out_mime == 'image/webp' else 'jpg')
    filename = f'concept_{uuid.uuid4().hex[:12]}.{ext}'
    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, filename), 'wb') as fh:
        fh.write(img_bytes)

    with _STATE_LOCK:
        _DAILY_USAGE_STATE['requests_today'] += 1
        _DAILY_USAGE_STATE['neurons_estimated_today'] += est_neurons

    updated = dict(concept_record)
    updated['original_image_url'] = concept_record.get('original_image_url') or concept_record.get('image_url')
    updated['image_url'] = f'/static/uploads/ai_concepts/{filename}'
    updated['last_edit_instruction'] = clean_instruction
    updated['latency_ms'] = latency_ms

    with _STATE_LOCK:
        if updated.get('id'):
            _CONCEPT_BY_ID[updated['id']] = dict(updated)

    return {'success': True, 'status_code': 200, 'concept': updated}

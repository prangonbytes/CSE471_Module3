"""
VAYELLE — Gemini Vision API Service (Diya Zerin — Module 3)
Extracts dominant colors, style classifications, and footwear recommendations
from user-uploaded outfit images via the Google Gemini Vision REST API.
"""

import base64
from collections import OrderedDict
import hashlib
import json
import logging
import os
import re
import time
import requests
from config import Config

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_VISION_MODELS = (
    'gemini-flash-lite-latest',
    'gemini-3.5-flash-lite',
    'gemini-3.8-flash',
    'gemini-3-flash-preview',
)
OUTFIT_ANALYSIS_TIMEOUT_SECONDS = 30
_HEX_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')


def _get_vision_model_candidates() -> list[str]:
    """Return ordered, deduplicated Gemini Vision model names to try."""
    override = (
        os.getenv('GEMINI_VISION_MODEL')
        or getattr(Config, 'GEMINI_VISION_MODEL', '')
        or ''
    ).strip()
    candidates = []
    for name in ([override] if override else []) + list(DEFAULT_GEMINI_VISION_MODELS):
        if name and name not in candidates:
            candidates.append(name)
    return candidates


def _detect_outfit_mime_type(image_bytes: bytes) -> str | None:
    """Detect supported outfit image MIME type from magic bytes."""
    if len(image_bytes) >= 8 and image_bytes[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if len(image_bytes) >= 3 and image_bytes[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    return None


def _extract_text_from_gemini_response(payload: dict) -> str:
    """Extract concatenated non-thought text parts from a Gemini generateContent response."""
    candidates = payload.get('candidates') if isinstance(payload, dict) else None
    if not isinstance(candidates, list):
        return ''
    for cand in candidates:
        content = cand.get('content') if isinstance(cand, dict) else None
        parts = content.get('parts') if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        texts = []
        for part in parts:
            if not isinstance(part, dict) or part.get('thought') is True:
                continue
            text_val = part.get('text')
            if isinstance(text_val, str) and text_val.strip():
                texts.append(text_val.strip())
        if texts:
            return '\n'.join(texts)
    return ''


def _parse_json_object(raw_text: str) -> dict | None:
    """Parse a JSON object from raw Gemini output, stripping code fences if present."""
    if not raw_text or not isinstance(raw_text, str):
        return None
    text = raw_text.strip()
    if '```' in text:
        for block in text.split('```'):
            cleaned = block.strip()
            if cleaned.lower().startswith('json'):
                cleaned = cleaned[4:].strip()
            if cleaned.startswith('{') and cleaned.endswith('}'):
                text = cleaned
                break
    try:
        parsed = json.loads(text)
    except ValueError:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
        except ValueError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_dominant_colors(raw_colors) -> list[dict]:
    """Validate and normalize dominant_colors entries into {hex, name, percentage} dicts."""
    if not isinstance(raw_colors, list):
        return []
    normalized = []
    for item in raw_colors:
        if isinstance(item, dict):
            hex_val = str(item.get('hex') or item.get('color') or '').strip()
            name_val = str(item.get('name') or hex_val).strip()
            raw_pct = item.get('percentage')
        elif isinstance(item, str):
            hex_val = item.strip()
            name_val = hex_val
            raw_pct = None
        else:
            continue
        if hex_val and not hex_val.startswith('#') and len(hex_val) == 6:
            hex_val = '#' + hex_val
        if not _HEX_COLOR_RE.match(hex_val):
            continue
        pct = None
        if raw_pct is not None:
            try:
                pct = max(1, min(100, int(round(float(raw_pct)))))
            except (TypeError, ValueError):
                pct = None
        entry = {'hex': hex_val.upper(), 'name': name_val[:60] or hex_val.upper()}
        if pct is not None:
            entry['percentage'] = pct
        normalized.append(entry)
    return normalized[:6]


def _normalize_str_list(raw_items, limit: int = 8) -> list[str]:
    """Normalize a list of strings, dropping empties and duplicates."""
    if not isinstance(raw_items, list):
        return []
    out = []
    seen = set()
    for item in raw_items:
        text = str(item or '').strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            out.append(text[:60])
        if len(out) >= limit:
            break
    return out


def _normalize_target_gender(raw_val) -> str:
    """Normalize target gender into Men, Women, or Unisex."""
    text = str(raw_val or '').strip().lower()
    if text in ('men', 'man', 'male', 'mens', "men's", 'boys'):
        return 'Men'
    if text in ('women', 'woman', 'female', 'womens', "women's", 'ladies', 'girls'):
        return 'Women'
    return 'Unisex'


def _gemini_error(status_code: int, message: str) -> dict:
    """Build a uniform failed Gemini Vision response."""
    return {
        'success': False,
        'status_code': status_code,
        'source': 'gemini',
        'error': message,
    }


def _extract_upstream_error_message(resp) -> str:
    """Extract a readable message from a Gemini error HTTP response."""
    try:
        err_payload = resp.json()
        err_obj = err_payload.get('error') if isinstance(err_payload, dict) else None
        if isinstance(err_obj, dict) and err_obj.get('message'):
            return str(err_obj['message'])
    except ValueError:
        pass
    return f'Gemini Vision returned HTTP {resp.status_code}.'


def analyze_outfit_image(image_path: str) -> dict:
    """
    Analyze an uploaded outfit image using the Google Gemini Vision REST API.
    Never fabricates fallback colors or styles when Gemini fails.
    """
    if not image_path or not os.path.isfile(image_path):
        return _gemini_error(404, 'Uploaded outfit image file was not found on disk.')

    api_key = get_gemini_api_key()
    if not api_key:
        return _gemini_error(
            503,
            'Gemini API key is not configured on the server. Set GEMINI_API_KEY in .env.',
        )

    try:
        with open(image_path, 'rb') as fh:
            image_bytes = fh.read()
    except OSError as exc:
        return _gemini_error(500, f'Could not read uploaded outfit image: {exc}')

    mime_type = _detect_outfit_mime_type(image_bytes)
    if not mime_type:
        return _gemini_error(400, 'Uploaded outfit file is not a valid JPG or PNG image.')

    prompt = (
        'Analyze this fashion outfit image and respond ONLY with a valid JSON object matching this exact schema:\n'
        '{\n'
        '  "target_gender": "Men | Women | Unisex",\n'
        '  "outfit_type": "Concise outfit description (e.g. Men\'s Embroidered Navy Sherwani)",\n'
        '  "dominant_colors": [\n'
        '    {"hex": "#RRGGBB", "name": "Color Name", "percentage": 45},\n'
        '    {"hex": "#RRGGBB", "name": "Color Name", "percentage": 35},\n'
        '    {"hex": "#RRGGBB", "name": "Color Name", "percentage": 20}\n'
        '  ],\n'
        '  "style_category": "Streetwear | Casual | Formal | Traditional | Smart Casual | Athletic | Minimalist",\n'
        '  "style_traits": ["trait 1", "trait 2", "trait 3"],\n'
        '  "recommended_shoe_styles": ["Mojris", "Formal Loafers"],\n'
        '  "confidence": 0.92,\n'
        '  "styling_notes": "One concise sentence on footwear pairing for this outfit."\n'
        '}\n'
        'Set target_gender accurately from the wearer and garment (e.g. Sherwani/Panjabi/Kurta/Men\'s suit -> Men, Saree/Salwar Kameez/Lehenga/Dress -> Women). '
        'For South Asian ethnic garments such as a Panjabi, Kurta, or Sherwani, set outfit_type explicitly with Panjabi/Kurta/Sherwani and set recommended_shoe_styles to ethnic or smart footwear (e.g. Peshawari Sandals, Leather Ethnic Sandals, Mojari, Formal Loafers) rather than sneakers or keds. '
        'Return 2 to 4 accurate dominant colors with 6-digit #RRGGBB hex codes and percentages summing near 100.'
    )

    request_body = {
        'contents': [
            {
                'parts': [
                    {'text': prompt},
                    {
                        'inlineData': {
                            'mimeType': mime_type,
                            'data': base64.b64encode(image_bytes).decode('ascii'),
                        }
                    },
                ]
            }
        ],
        'generationConfig': {
            'responseMimeType': 'application/json',
        },
    }

    last_status = 502
    last_error = 'Gemini Vision request failed.'

    for model in _get_vision_model_candidates():
        endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        try:
            resp = requests.post(
                endpoint,
                headers={
                    'Content-Type': 'application/json',
                    'x-goog-api-key': api_key,
                },
                json=request_body,
                timeout=OUTFIT_ANALYSIS_TIMEOUT_SECONDS,
            )
        except requests.exceptions.Timeout:
            last_status = 504
            last_error = f'Gemini Vision timed out ({model}).'
            logger.warning('Gemini Vision timeout on model %s', model)
            continue
        except requests.exceptions.RequestException as exc:
            last_status = 502
            last_error = f'Could not connect to Gemini Vision service: {exc}'
            logger.warning('Gemini Vision connection error on model %s: %s', model, exc)
            continue

        if resp.status_code in (401, 403):
            return _gemini_error(502, 'Gemini API authentication failed. Please check GEMINI_API_KEY.')
        if resp.status_code == 429:
            return _gemini_error(429, 'Gemini API rate limit reached. Please wait a moment and try again.')
        if resp.status_code in (404, 503):
            last_status = 502
            last_error = _extract_upstream_error_message(resp)
            logger.warning('Gemini Vision model %s unavailable (%s): %s', model, resp.status_code, last_error)
            continue
        if resp.status_code >= 400:
            last_status = 502
            last_error = _extract_upstream_error_message(resp)
            logger.warning('Gemini Vision error on model %s (%s): %s', model, resp.status_code, last_error)
            continue

        try:
            payload = resp.json()
        except ValueError:
            last_status = 502
            last_error = 'Gemini Vision returned an invalid JSON HTTP body.'
            continue

        raw_text = _extract_text_from_gemini_response(payload)
        parsed = _parse_json_object(raw_text)
        if not parsed:
            return _gemini_error(502, 'Gemini Vision returned an incomplete analysis response.')

        style_category = str(parsed.get('style_category') or '').strip()
        dominant_colors = _normalize_dominant_colors(parsed.get('dominant_colors'))
        if not style_category or not dominant_colors:
            return _gemini_error(502, 'Gemini Vision returned an incomplete analysis response.')

        style_traits = _normalize_str_list(parsed.get('style_traits'))
        recommended_shoe_styles = _normalize_str_list(parsed.get('recommended_shoe_styles'))
        styling_notes = str(parsed.get('styling_notes') or '').strip()[:300]
        target_gender = _normalize_target_gender(parsed.get('target_gender'))
        outfit_type = str(parsed.get('outfit_type') or '').strip()[:80]

        confidence = None
        if parsed.get('confidence') is not None:
            try:
                confidence = round(max(0.0, min(1.0, float(parsed.get('confidence')))), 2)
            except (TypeError, ValueError):
                confidence = None

        return {
            'success': True,
            'status_code': 200,
            'target_gender': target_gender,
            'outfit_type': outfit_type,
            'dominant_colors': dominant_colors,
            'style_category': style_category[:60],
            'style_traits': style_traits,
            'recommended_shoe_styles': recommended_shoe_styles,
            'confidence': confidence,
            'styling_notes': styling_notes,
            'model': model,
            'source': 'gemini',
            'error': None,
        }

    return _gemini_error(last_status, last_error)


# ── Gemini AI On-Foot Lifestyle Image Generation ─────────────────────────────

DEFAULT_GEMINI_IMAGE_MODEL = 'gemini-2.5-flash-image'
MAX_REFERENCE_IMAGE_BYTES = 8 * 1024 * 1024
AI_PREVIEW_TIMEOUT_SECONDS = 60
_AI_PREVIEW_CACHE_MAX = 24
_AI_PREVIEW_CACHE: OrderedDict[str, dict] = OrderedDict()

AI_VARIATION_SCENES = {
    'urban_street': (
        'outdoors on a sunlit urban concrete sidewalk with soft architectural steps in the background, '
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


def get_gemini_api_key() -> str:
    """Return configured Gemini API key dynamically without exposing it."""
    return (os.getenv('GEMINI_API_KEY') or getattr(Config, 'GEMINI_API_KEY', '') or '').strip()


def get_gemini_image_model() -> str:
    """Return configured Gemini image-generation model name."""
    model = (os.getenv('GEMINI_IMAGE_MODEL') or getattr(Config, 'GEMINI_IMAGE_MODEL', '') or '').strip()
    return model or DEFAULT_GEMINI_IMAGE_MODEL


def is_gemini_image_configured() -> bool:
    """Return True if a Gemini API key is configured on the server."""
    return bool(get_gemini_api_key())


def clear_ai_preview_cache() -> None:
    """Clear the bounded in-memory AI preview cache."""
    _AI_PREVIEW_CACHE.clear()


def _decode_reference_image(data_url: str) -> tuple[bytes | None, str | None, str | None]:
    """
    Validate and decode a base64 image data URL (PNG, JPEG, or WEBP) <= 8 MB.
    Returns (image_bytes, mime_type, error_message).
    """
    if not data_url or not isinstance(data_url, str):
        return None, None, 'Missing customized shoe reference image.'
    raw = data_url.strip()
    if ';base64,' not in raw or not raw.startswith('data:image/'):
        return None, None, 'Reference image must be a valid base64 image data URL.'
    header, b64_payload = raw.split(';base64,', 1)
    mime_type = header[len('data:'):].strip().lower()
    if mime_type not in {'image/png', 'image/jpeg', 'image/jpg', 'image/webp'}:
        return None, None, f'Unsupported reference image MIME type: {mime_type}.'
    if mime_type == 'image/jpg':
        mime_type = 'image/jpeg'
    try:
        image_bytes = base64.b64decode(b64_payload, validate=True)
    except Exception:
        return None, None, 'Reference image base64 payload is malformed.'
    if not image_bytes:
        return None, None, 'Reference image is empty.'
    if len(image_bytes) > MAX_REFERENCE_IMAGE_BYTES:
        return None, None, 'Reference image exceeds the 8 MB size limit.'
    # Magic-byte verification
    is_png = image_bytes[:8] == b'\x89PNG\r\n\x1a\n'
    is_jpg = image_bytes[:3] == b'\xff\xd8\xff'
    is_webp = len(image_bytes) >= 12 and image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP'
    if not (is_png or is_jpg or is_webp):
        return None, None, 'Reference image bytes do not match a valid PNG, JPEG, or WEBP image.'
    return image_bytes, mime_type, None


def build_ai_on_foot_prompt(
    shoe_name: str = 'VAYELLE Shoe',
    category: str = 'Sneakers',
    presentation: str = 'men',
    variation: str = 'urban_street',
    customization_summary: dict | None = None,
) -> str:
    """Build a strict fidelity-preserving prompt for Gemini image generation."""
    pres_clean = 'women' if str(presentation or '').strip().lower() == 'women' else 'men'
    wardrobe = (
        "a female model from mid-calf down wearing cropped light-wash denim or tailored trousers and clean ankle/crew socks"
        if pres_clean == 'women'
        else "a male model from mid-calf down wearing cuffed dark indigo denim or tailored casual trousers and clean crew socks"
    )
    scene_desc = AI_VARIATION_SCENES.get(variation, AI_VARIATION_SCENES['urban_street'])

    details = []
    if isinstance(customization_summary, dict):
        mat = customization_summary.get('material')
        sole = customization_summary.get('sole')
        if mat:
            details.append(f"surface material finish: {mat}")
        if sole:
            details.append(f"sole profile: {sole}")
        peel = customization_summary.get('peel_off') or {}
        paint = customization_summary.get('paint_art') or {}
        if peel:
            details.append(f"applied Peel-off decorative panel overlays on {len(peel)} panel(s)")
        if paint:
            details.append(f"applied Paint Art surface artwork on {len(paint)} panel(s)")
        decos = customization_summary.get('decos') or []
        if decos:
            details.append(f"{len(decos)} visible decorative emblem/text accent(s)")
    details_clause = f" Additional customization context: {'; '.join(details)}." if details else ''

    return (
        f"Create a realistic, high-resolution fashion e-commerce lifestyle photograph showing this exact customized "
        f"{shoe_name} ({category}) worn naturally on-foot by {wardrobe}, photographed {scene_desc}. "
        f"Use a low outer-side three-quarter camera angle with both feet visible and the foreground shoe as the sharp focal point. "
        f"STRICT FIDELITY REQUIREMENTS: Preserve the exact shoe type, silhouette, proportions, upper colors, sole color, "
        f"lace color, material textures, Paint Art artwork, Peel-off patterned panels, and decorative details visible in the "
        f"supplied reference shoe image. Do NOT redesign the shoe, do NOT replace it with a generic sneaker or heel, and do NOT "
        f"invent unrelated logos or extra patterns. Ensure realistic anatomy, natural socks tucked inside the shoe collar, "
        f"authentic lighting, and grounded contact shadows on the floor.{details_clause}"
    )


def _extract_image_from_gemini_response(payload: dict) -> tuple[str | None, str | None]:
    """Extract the first inlineData image (mime_type, base64_data) from a Gemini generateContent response."""
    candidates = payload.get('candidates') if isinstance(payload, dict) else None
    if not isinstance(candidates, list):
        return None, None
    for cand in candidates:
        content = cand.get('content') if isinstance(cand, dict) else None
        parts = content.get('parts') if isinstance(content, dict) else None
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict):
                continue
            inline = part.get('inlineData') or part.get('inline_data')
            if isinstance(inline, dict):
                mime = str(inline.get('mimeType') or inline.get('mime_type') or '').strip().lower()
                b64 = str(inline.get('data') or '').strip()
                if mime.startswith('image/') and b64:
                    return mime, b64
    return None, None


def generate_ai_on_foot_preview(
    image_data_url: str,
    shoe_name: str = 'VAYELLE Shoe',
    category: str = 'Sneakers',
    presentation: str = 'men',
    variation: str = 'urban_street',
    customization_summary: dict | None = None,
    force_refresh: bool = False,
) -> dict:
    """
    Generate a realistic 2D lifestyle on-foot preview image using Gemini's
    native image-generation generateContent REST API with the customized shoe
    as the visual reference input.
    """
    image_bytes, mime_type, img_err = _decode_reference_image(image_data_url)
    if img_err:
        return {
            'success': False,
            'status_code': 400,
            'error_code': 'INVALID_IMAGE',
            'message': img_err,
        }

    api_key = get_gemini_api_key()
    if not api_key:
        return {
            'success': False,
            'status_code': 503,
            'error_code': 'API_KEY_MISSING',
            'message': 'Gemini API key is not configured on the server. Set GEMINI_API_KEY in .env to enable AI Preview.',
        }

    model = get_gemini_image_model()
    pres_clean = 'women' if str(presentation or '').strip().lower() == 'women' else 'men'
    var_clean = variation if variation in AI_VARIATION_SCENES else 'urban_street'

    cache_raw = hashlib.sha256(
        image_bytes + f'|{pres_clean}|{var_clean}|{model}'.encode('utf-8')
    ).hexdigest()

    if not force_refresh and cache_raw in _AI_PREVIEW_CACHE:
        _AI_PREVIEW_CACHE.move_to_end(cache_raw)
        cached_entry = dict(_AI_PREVIEW_CACHE[cache_raw])
        cached_entry['cached'] = True
        cached_entry['latency_ms'] = 0
        return cached_entry

    prompt = build_ai_on_foot_prompt(
        shoe_name=shoe_name,
        category=category,
        presentation=pres_clean,
        variation=var_clean,
        customization_summary=customization_summary,
    )

    endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    request_body = {
        'contents': [
            {
                'parts': [
                    {'text': prompt},
                    {
                        'inlineData': {
                            'mimeType': mime_type,
                            'data': base64.b64encode(image_bytes).decode('ascii'),
                        }
                    },
                ]
            }
        ],
        'generationConfig': {
            'responseModalities': ['TEXT', 'IMAGE'],
            'imageConfig': {
                'aspectRatio': '16:9',
            },
        },
    }

    t0 = time.monotonic()
    try:
        resp = requests.post(
            endpoint,
            headers={
                'Content-Type': 'application/json',
                'x-goog-api-key': api_key,
            },
            json=request_body,
            timeout=AI_PREVIEW_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return {
            'success': False,
            'status_code': 504,
            'error_code': 'TIMEOUT',
            'message': 'AI Preview timed out while waiting for Gemini. Please try again.',
        }
    except requests.exceptions.RequestException as exc:
        logger.warning('Gemini AI Preview request error: %s', exc)
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'UPSTREAM_ERROR',
            'message': 'Could not connect to the Gemini image service. Please retry shortly.',
        }

    latency_ms = int((time.monotonic() - t0) * 1000)

    if resp.status_code == 429:
        return {
            'success': False,
            'status_code': 429,
            'error_code': 'RATE_LIMITED',
            'message': 'AI Preview rate limit reached. Please wait a moment and try again.',
        }
    if resp.status_code in (401, 403):
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'AUTH_ERROR',
            'message': 'Gemini API authentication failed. Please check the server GEMINI_API_KEY configuration.',
        }
    if resp.status_code in (400, 404):
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'MODEL_UNSUPPORTED',
            'message': f'Selected Gemini image model ({model}) rejected the image generation request.',
        }
    if resp.status_code >= 400:
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'UPSTREAM_ERROR',
            'message': f'Gemini image service returned HTTP {resp.status_code}. Please retry.',
        }

    try:
        payload = resp.json()
    except ValueError:
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'INVALID_RESPONSE',
            'message': 'Received an invalid response from the Gemini image service.',
        }

    out_mime, out_b64 = _extract_image_from_gemini_response(payload)
    if not out_mime or not out_b64:
        return {
            'success': False,
            'status_code': 502,
            'error_code': 'NO_IMAGE_RETURNED',
            'message': 'Gemini did not return a generated lifestyle image for this request. Please retry.',
        }

    result = {
        'success': True,
        'status_code': 200,
        'image_data_url': f'data:{out_mime};base64,{out_b64}',
        'mime_type': out_mime,
        'presentation': pres_clean,
        'variation': var_clean,
        'model': model,
        'cached': False,
        'latency_ms': latency_ms,
    }

    _AI_PREVIEW_CACHE[cache_raw] = dict(result)
    while len(_AI_PREVIEW_CACHE) > _AI_PREVIEW_CACHE_MAX:
        _AI_PREVIEW_CACHE.popitem(last=False)

    return result


# ── Gemini AI Studio Material Advisor ────────────────────────────────────────

STUDIO_MATERIAL_TIMEOUT_SECONDS = 25


def suggest_studio_materials(
    preferences: str,
    available_materials: list[dict],
    base_price: float = 2500.0,
    sole_cost: float = 0.0,
    max_budget: float | None = None,
    design_context: dict | None = None,
) -> dict:
    """
    Use Gemini API to recommend up to 3 selectable Studio materials tailored to
    the customer's written preferences, budget, and current shoe design.
    """
    pref_text = str(preferences or '').strip()[:600]
    if not pref_text:
        return _gemini_error(400, 'Please describe your preferences (comfort, weather, occasion, or look).')

    if not isinstance(available_materials, list) or not available_materials:
        return _gemini_error(503, 'No selectable materials are currently available in the catalog.')

    api_key = get_gemini_api_key()
    if not api_key:
        return _gemini_error(
            503,
            'Gemini API key is not configured on the server. Set GEMINI_API_KEY in .env.',
        )

    try:
        base_f = max(0.0, float(base_price or 0.0))
    except (TypeError, ValueError):
        base_f = 2500.0
    try:
        sole_f = max(0.0, float(sole_cost or 0.0))
    except (TypeError, ValueError):
        sole_f = 0.0

    budget_f = None
    if max_budget is not None and str(max_budget).strip() != '':
        try:
            budget_f = float(max_budget)
        except (TypeError, ValueError):
            return _gemini_error(400, 'Budget must be a valid number in BDT.')
        if budget_f <= 0:
            return _gemini_error(400, 'Budget must be a positive amount in BDT.')

    margin = (budget_f - base_f - sole_f) if budget_f is not None else None

    catalog_by_slug = {}
    catalog_summary = []
    for item in available_materials:
        if not isinstance(item, dict):
            continue
        slug = str(item.get('slug') or '').strip().lower()
        if not slug or slug in catalog_by_slug:
            continue
        try:
            extra_cost = max(0.0, float(item.get('extra_cost', 0) or 0))
        except (TypeError, ValueError):
            extra_cost = 0.0
        est_total = round(max(1000.0, base_f + sole_f + extra_cost), 2)
        within_budget = True if budget_f is None else (est_total <= budget_f)
        record = {
            'slug': slug,
            'name': str(item.get('name') or slug.title()).strip(),
            'subtitle': str(item.get('subtitle') or '').strip(),
            'group_label': str(item.get('group_label') or item.get('group') or '').strip(),
            'extra_cost': extra_cost,
            'estimated_total': est_total,
            'within_budget': within_budget,
        }
        catalog_by_slug[slug] = record
        catalog_summary.append(record)

    if not catalog_summary:
        return _gemini_error(503, 'No valid selectable materials are currently available in the catalog.')

    ctx = design_context if isinstance(design_context, dict) else {}
    design_payload = {
        'shoe_name': str(ctx.get('shoe_name') or 'VAYELLE Shoe')[:80],
        'category': str(ctx.get('category') or 'Footwear')[:40],
        'current_material': str(ctx.get('current_material') or '')[:40],
        'current_sole': str(ctx.get('current_sole') or '')[:40],
        'colors': ctx.get('colors') if isinstance(ctx.get('colors'), dict) else {},
        'component_colors': ctx.get('component_colors') if isinstance(ctx.get('component_colors'), dict) else {},
        'decorations': (ctx.get('decorations') or [])[:12] if isinstance(ctx.get('decorations'), list) else [],
    }
    budget_payload = {
        'base_price_bdt': base_f,
        'sole_extra_bdt': sole_f,
        'max_budget_bdt': budget_f,
        'remaining_material_margin_bdt': margin,
    }

    prompt = (
        'You are VAYELLE\'s footwear materials advisor. Based on the customer\'s written preferences, '
        'their budget (in BDT), and their current shoe design, rank the best 1 to 3 materials strictly '
        'from the provided catalog list.\n\n'
        f'Customer preferences: {json.dumps(pref_text)}\n'
        f'Budget details: {json.dumps(budget_payload)}\n'
        f'Current shoe design: {json.dumps(design_payload)}\n'
        f'Selectable catalog materials: {json.dumps(catalog_summary)}\n\n'
        'Respond ONLY with a valid JSON object matching this exact schema:\n'
        '{\n'
        '  "summary": "One concise sentence explaining how the picks match their preferences, design, and budget.",\n'
        '  "suggestions": [\n'
        '    {\n'
        '      "slug": "exact slug from Selectable catalog materials",\n'
        '      "match_score": 95,\n'
        '      "reason": "One concise sentence connecting this material to their preferences, design colors/style, and budget."\n'
        '    }\n'
        '  ]\n'
        '}\n'
        'Rules:\n'
        '- Use ONLY exact slugs from Selectable catalog materials.\n'
        '- Return 1 to 3 distinct suggestions ordered from best to third-best.\n'
        '- If max_budget_bdt is provided and at least one material has within_budget=true, prioritize within_budget=true options first. '
        'If none fit within budget, pick the lowest-cost options that best match preferences and clearly note the budget gap in summary/reason.'
    )

    request_body = {
        'contents': [{'parts': [{'text': prompt}]}],
        'generationConfig': {'responseMimeType': 'application/json'},
    }

    last_status = 502
    last_error = 'Gemini material recommendation request failed.'

    for model in _get_vision_model_candidates():
        endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        try:
            resp = requests.post(
                endpoint,
                headers={
                    'Content-Type': 'application/json',
                    'x-goog-api-key': api_key,
                },
                json=request_body,
                timeout=STUDIO_MATERIAL_TIMEOUT_SECONDS,
            )
        except requests.exceptions.Timeout:
            last_status = 504
            last_error = f'Gemini material advisor timed out ({model}).'
            logger.warning('Gemini material advisor timeout on model %s', model)
            continue
        except requests.exceptions.RequestException as exc:
            last_status = 502
            last_error = f'Could not connect to Gemini service: {exc}'
            logger.warning('Gemini material advisor connection error on model %s: %s', model, exc)
            continue

        if resp.status_code in (401, 403):
            return _gemini_error(502, 'Gemini API authentication failed. Please check GEMINI_API_KEY.')
        if resp.status_code == 429:
            return _gemini_error(429, 'Gemini API rate limit reached. Please wait a moment and try again.')
        if resp.status_code in (404, 503):
            last_status = 502
            last_error = _extract_upstream_error_message(resp)
            logger.warning('Gemini material advisor model %s unavailable (%s): %s', model, resp.status_code, last_error)
            continue
        if resp.status_code >= 400:
            last_status = 502
            last_error = _extract_upstream_error_message(resp)
            logger.warning('Gemini material advisor error on model %s (%s): %s', model, resp.status_code, last_error)
            continue

        try:
            payload = resp.json()
        except ValueError:
            last_status = 502
            last_error = 'Gemini returned an invalid JSON HTTP body.'
            continue

        raw_text = _extract_text_from_gemini_response(payload)
        parsed = _parse_json_object(raw_text)
        if not parsed:
            return _gemini_error(502, 'Gemini returned an incomplete material recommendation response.')

        raw_suggestions = parsed.get('suggestions')
        if not isinstance(raw_suggestions, list):
            return _gemini_error(502, 'Gemini returned an incomplete material recommendation response.')

        normalized = []
        seen_slugs = set()
        for entry in raw_suggestions:
            if not isinstance(entry, dict):
                continue
            slug = str(entry.get('slug') or '').strip().lower()
            if slug not in catalog_by_slug or slug in seen_slugs:
                continue
            seen_slugs.add(slug)
            cat_info = catalog_by_slug[slug]
            try:
                score = max(1, min(100, int(round(float(entry.get('match_score', 85))))))
            except (TypeError, ValueError):
                score = 85
            reason = str(entry.get('reason') or '').strip()[:240]
            normalized.append({
                'slug': slug,
                'name': cat_info['name'],
                'subtitle': cat_info['subtitle'],
                'group_label': cat_info['group_label'],
                'extra_cost': cat_info['extra_cost'],
                'estimated_total': cat_info['estimated_total'],
                'within_budget': cat_info['within_budget'],
                'match_score': score,
                'reason': reason or f"Recommended {cat_info['name']} for your preferences and design.",
            })
            if len(normalized) >= 3:
                break

        if not normalized:
            return _gemini_error(502, 'Gemini returned an incomplete material recommendation response.')

        summary = str(parsed.get('summary') or '').strip()[:280]
        return {
            'success': True,
            'status_code': 200,
            'source': 'gemini',
            'model': model,
            'summary': summary,
            'suggestions': normalized,
            'budget_applied': budget_f,
            'error': None,
        }

    return _gemini_error(last_status, last_error)



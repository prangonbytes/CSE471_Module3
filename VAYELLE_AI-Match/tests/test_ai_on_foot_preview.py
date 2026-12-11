"""Tests for Cloudflare Workers AI On-Foot Preview service, Free Tier safeguards, and routes."""
import base64
import struct
import zlib
from unittest.mock import MagicMock, patch
import pytest
import requests

from app import create_app
from app.cloudflare_ai_service import (
    CLOUDFLARE_AI_MODEL,
    build_cloudflare_on_foot_prompt,
    clear_cloudflare_preview_cache,
    reset_cloudflare_quota_state,
)
from app.gemini_service import (
    analyze_outfit_image,
    generate_ai_on_foot_preview,
)


def _make_png(width: int, height: int) -> bytes:
    """Build a valid minimal PNG with arbitrary IHDR dimensions without Pillow."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', crc)

    ihdr = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    raw = b'\x00\x00\x00\x00\x00'
    idat = zlib.compress(raw)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', idat) + chunk(b'IEND', b'')


SAMPLE_PNG_BYTES = _make_png(480, 360)
SAMPLE_PNG_DATA_URL = 'data:image/png;base64,' + base64.b64encode(SAMPLE_PNG_BYTES).decode('ascii')
OVERSIZED_PNG_DATA_URL = 'data:image/png;base64,' + base64.b64encode(_make_png(512, 512)).decode('ascii')
FAKE_GENERATED_B64 = base64.b64encode(
    b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9'
).decode('ascii')


@pytest.fixture(autouse=True)
def reset_state():
    clear_cloudflare_preview_cache()
    reset_cloudflare_quota_state()
    yield
    clear_cloudflare_preview_cache()
    reset_cloudflare_quota_state()


@pytest.fixture
def client():
    app = create_app()
    app.config['TESTING'] = True
    with app.test_client() as c:
        yield c


def test_status_endpoint_does_not_leak_credentials(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'secret-account-id-never-leak')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'secret-cf-token-never-leak')
    res = client.get('/api/ai-preview/status')
    assert res.status_code == 200
    body = res.get_json()
    assert body['configured'] is True
    assert body['provider'] == 'cloudflare_workers_ai'
    assert body['model'] == CLOUDFLARE_AI_MODEL
    assert body['quota_exhausted'] is False
    raw_text = res.get_data(as_text=True)
    assert 'secret-account-id' not in raw_text
    assert 'secret-cf-token' not in raw_text


def test_missing_credentials_returns_503_without_fake_image(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', '')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', '')
    monkeypatch.setattr('app.cloudflare_ai_service.Config.CLOUDFLARE_ACCOUNT_ID', '')
    monkeypatch.setattr('app.cloudflare_ai_service.Config.CLOUDFLARE_API_TOKEN', '')
    with patch('app.cloudflare_ai_service.requests.post') as mock_post:
        res = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'vayelle-runner',
            'shoe_name': 'VAYELLE Runner',
        })
        assert mock_post.call_count == 0
    assert res.status_code == 503
    body = res.get_json()
    assert body['success'] is False
    assert body['error_code'] == 'API_KEY_MISSING'
    assert 'image_data_url' not in body


def test_invalid_and_oversized_reference_rejected_locally(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'acct-test')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'tok-test')

    with patch('app.cloudflare_ai_service.requests.post') as mock_post:
        res_bad = client.post('/api/ai-preview/on-foot', json={'image_data_url': 'not-an-image'})
        assert res_bad.status_code == 400
        assert res_bad.get_json()['error_code'] == 'INVALID_IMAGE'

        res_big = client.post('/api/ai-preview/on-foot', json={'image_data_url': OVERSIZED_PNG_DATA_URL})
        assert res_big.status_code == 400
        assert res_big.get_json()['error_code'] == 'REFERENCE_TOO_LARGE'
        assert mock_post.call_count == 0


def test_cloudflare_multipart_generation_cache_and_gender_routing(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'acct-12345')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'cf-secret-token')

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        'success': True,
        'result': {'image': FAKE_GENERATED_B64},
    }

    with patch('app.cloudflare_ai_service.requests.post', return_value=mock_resp) as mock_post:
        # 1. Unisex shoe allowing Women's lifestyle selection
        res1 = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'vayelle-runner',
            'shoe_name': 'VAYELLE Runner',
            'category': 'Sneakers',
            'gender': 'Unisex',
            'presentation': 'women',
            'variation': 'editorial_studio',
            'customization_summary': {
                'colors': {'upper': '#b91c1c', 'sole': '#f5efe2'},
                'material': 'leather',
                'paint_art': {'Toe_Cap': 'neon-botanical-bloom'},
                'peel_off': {'Side_Panel_Outer': 'comet-terracotta-cutout'},
            },
        })
        assert res1.status_code == 200
        b1 = res1.get_json()
        assert b1['success'] is True
        assert b1['provider'] == 'cloudflare_workers_ai'
        assert b1['model'] == CLOUDFLARE_AI_MODEL
        assert b1['presentation'] == 'women'
        assert b1['variation'] == 'editorial_studio'
        assert b1['cached'] is False
        assert b1['image_data_url'].startswith('data:image/jpeg;base64,')
        assert mock_post.call_count == 1

        called_url = mock_post.call_args.args[0]
        assert called_url == f'https://api.cloudflare.com/client/v4/accounts/acct-12345/ai/run/{CLOUDFLARE_AI_MODEL}'
        sent_headers = mock_post.call_args.kwargs['headers']
        assert sent_headers['Authorization'] == 'Bearer cf-secret-token'
        sent_data = mock_post.call_args.kwargs['data']
        assert 'prompt' in sent_data and 'neon-botanical-bloom' in sent_data['prompt']
        assert sent_data['width'] == '768'
        assert sent_data['height'] == '512'
        assert sent_data['guidance'] == '3.5'
        sent_files = mock_post.call_args.kwargs['files']
        assert 'input_image_0' in sent_files
        assert sent_files['input_image_0'][1] == SAMPLE_PNG_BYTES

        # 2. Identical request hits LRU cache (no extra API call)
        res2 = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'vayelle-runner',
            'presentation': 'women',
            'variation': 'editorial_studio',
            'customization_summary': {
                'colors': {'upper': '#b91c1c', 'sole': '#f5efe2'},
                'material': 'leather',
                'paint_art': {'Toe_Cap': 'neon-botanical-bloom'},
                'peel_off': {'Side_Panel_Outer': 'comet-terracotta-cutout'},
            },
        })
        assert res2.status_code == 200
        assert res2.get_json()['cached'] is True
        assert mock_post.call_count == 1

        # 3. force_refresh bypasses cache
        res3 = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'vayelle-runner',
            'presentation': 'women',
            'variation': 'editorial_studio',
            'force_refresh': True,
        })
        assert res3.status_code == 200
        assert res3.get_json()['cached'] is False
        assert mock_post.call_count == 2

        # 4. Men's catalog shoe locks presentation to men
        res_men = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'mono-classic',
            'presentation': 'women',
        })
        assert res_men.status_code == 200
        assert res_men.get_json()['presentation'] == 'men'

        # 5. Women's heel locks presentation to women
        res_women = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'shoe_id': 'vayelle-heel',
            'presentation': 'men',
        })
        assert res_women.status_code == 200
        assert res_women.get_json()['presentation'] == 'women'


def test_daily_quota_exhaustion_hard_stop_prevents_subsequent_calls(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'acct-free')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'tok-free')

    mock_429 = MagicMock()
    mock_429.status_code = 429
    mock_429.text = '{"errors":[{"code":4006,"message":"you have used up your daily free allocation of 10,000 neurons"}]}'
    mock_429.json.return_value = {
        'success': False,
        'errors': [{'code': 4006, 'message': 'you have used up your daily free allocation of 10,000 neurons'}],
    }

    with patch('app.cloudflare_ai_service.requests.post', return_value=mock_429) as mock_post:
        res1 = client.post('/api/ai-preview/on-foot', json={'image_data_url': SAMPLE_PNG_DATA_URL})
        assert res1.status_code == 429
        b1 = res1.get_json()
        assert b1['error_code'] == 'QUOTA_EXHAUSTED'
        assert b1['quota_exhausted'] is True
        assert mock_post.call_count == 1

        # Second call with force_refresh MUST NOT hit Cloudflare again once hard-stopped
        res2 = client.post('/api/ai-preview/on-foot', json={
            'image_data_url': SAMPLE_PNG_DATA_URL,
            'force_refresh': True,
        })
        assert res2.status_code == 429
        assert res2.get_json()['error_code'] == 'QUOTA_EXHAUSTED'
        assert mock_post.call_count == 1

        status_res = client.get('/api/ai-preview/status').get_json()
        assert status_res['quota_exhausted'] is True


def test_missing_image_and_timeout_handled_gracefully(client, monkeypatch):
    monkeypatch.setenv('CLOUDFLARE_ACCOUNT_ID', 'acct-free')
    monkeypatch.setenv('CLOUDFLARE_API_TOKEN', 'tok-free')

    mock_empty = MagicMock()
    mock_empty.status_code = 200
    mock_empty.json.return_value = {'success': True, 'result': {}}
    with patch('app.cloudflare_ai_service.requests.post', return_value=mock_empty):
        res = client.post('/api/ai-preview/on-foot', json={'image_data_url': SAMPLE_PNG_DATA_URL})
        assert res.status_code == 502
        assert res.get_json()['error_code'] == 'NO_IMAGE_RETURNED'

    with patch('app.cloudflare_ai_service.requests.post', side_effect=requests.exceptions.Timeout()):
        res_to = client.post('/api/ai-preview/on-foot', json={'image_data_url': SAMPLE_PNG_DATA_URL})
        assert res_to.status_code == 504
        assert res_to.get_json()['error_code'] == 'TIMEOUT'


def test_studio_and_peel_off_pages_include_ai_preview(client):
    for url, btn_id in [
        ('/studio?shoe_id=vayelle-runner', 'studioAiPreviewBtn'),
        ('/peel-off/vayelle-runner', 'peelOffAiPreviewBtn'),
    ]:
        res = client.get(url)
        assert res.status_code == 200
        html = res.get_data(as_text=True)
        assert btn_id in html
        assert 'AI Preview' in html
        assert 'vayelle_ai_preview.js' in html
        assert 'vyAiPreviewModal' in html


def test_gemini_backup_and_outfit_analyzer_preserved():
    res = analyze_outfit_image('nonexistent-file.jpg')
    assert res['success'] is False
    assert res.get('error')
    assert callable(generate_ai_on_foot_preview)


def test_customization_summary_colors_decorations_peel_paint_in_prompt():
    prompt = build_cloudflare_on_foot_prompt(
        shoe_name='VAYELLE Runner',
        category='Sneakers',
        presentation='men',
        variation='urban_street',
        customization_summary={
            'colors': {'upper': '#b91c1c', 'sole': '#f5efe2'},
            'component_colors': {'Laces': '#111111'},
            'material': 'leather',
            'sole': 'chunky',
            'decorations': [{'id': 'd1', 'name': 'VAYELLE Crest'}],
            'peel_off': {'Side_Panel_Outer': 'comet-terracotta-cutout'},
            'paint_art': {'Toe_Cap': 'neon-botanical-bloom'},
        },
    )
    assert 'input_image_0' in prompt
    assert '#b91c1c' in prompt
    assert '#f5efe2' in prompt
    assert 'Laces: #111111' in prompt
    assert 'leather' in prompt
    assert 'chunky' in prompt
    assert 'VAYELLE Crest' in prompt
    assert 'comet-terracotta-cutout' in prompt
    assert 'neon-botanical-bloom' in prompt

    legacy_prompt = build_cloudflare_on_foot_prompt(
        shoe_name='VAYELLE Runner',
        customization_summary={'decos': ['legacy-badge']},
    )
    assert 'legacy-badge' in legacy_prompt


def test_category_aware_prompts_and_title_sanitization():
    formal_men = build_cloudflare_on_foot_prompt('Leather Shoes', category='Formal', presentation='men')
    assert '(formal)' in formal_men
    assert 'formal wool dress trousers' in formal_men.lower()
    assert 'denim' not in formal_men.lower()

    formal_women = build_cloudflare_on_foot_prompt('Leather Jewel', category='Formal', presentation='women')
    assert '(formal)' in formal_women
    assert 'formal dress trousers' in formal_women.lower()

    loafers = build_cloudflare_on_foot_prompt("Men's Largo Slip-On – Taupe", category='Loafers', presentation='men')
    assert '(loafers)' in loafers
    assert 'smart-casual' in loafers.lower()

    heels = build_cloudflare_on_foot_prompt('VAYELLE Heel', category='Heels', presentation='women')
    assert '(heels)' in heels
    assert 'elevated heel posture' in heels.lower()

    sandals = build_cloudflare_on_foot_prompt('Zapato De Salon Slingback', category='Sandals', presentation='women')
    assert '(sandals)' in sandals
    assert 'sandals' in sandals.lower()

    casual = build_cloudflare_on_foot_prompt('Used Canguro Shoes     Free', category='Casual', presentation='men')
    assert 'free' not in casual.lower()
    assert 'used' not in casual.lower()
    assert 'Canguro' in casual

    noisy_lp = build_cloudflare_on_foot_prompt('Nike East K 75 Low Poly Freebie', category='Sneakers', presentation='men')
    assert 'low poly' not in noisy_lp.lower()
    assert 'freebie' not in noisy_lp.lower()
    assert 'Nike East K 75' in noisy_lp

    generic_free = build_cloudflare_on_foot_prompt('Free Shoe Model', category='Sneakers', presentation='men')
    assert 'free shoe model' not in generic_free.lower()
    assert 'custom sneaker' in generic_free.lower()

    typo_vans = build_cloudflare_on_foot_prompt('vans snickers', category='Sneakers', presentation='men')
    assert 'snickers' not in typo_vans.lower()
    assert 'vans sneakers' in typo_vans.lower()


def test_studio_html_sends_colors_and_decorations_in_summary(client):
    html = client.get('/studio?shoe_id=vayelle-runner').get_data(as_text=True)
    assert 'colors: Object.assign({}, designState.colors' in html
    assert 'decorations: Array.isArray(designState.decos)' in html

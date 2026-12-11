"""End-to-end tests for the Outfit Upload -> AI Analysis -> Gemini Vision workflow."""

import io
import json
from unittest.mock import Mock, patch

from PIL import Image
import pytest
import requests

from app import create_app
import app.db as app_db


@pytest.fixture
def outfit_client(monkeypatch):
    monkeypatch.setattr(app_db, 'check_db_connection', lambda: (False, 'Test offline'))
    app = create_app()
    app.config['TESTING'] = True
    return app.test_client()


def _make_png_bytes(color=(25, 45, 95)):
    buf = io.BytesIO()
    Image.new('RGB', (32, 32), color).save(buf, format='PNG')
    buf.seek(0)
    return buf


def _mock_gemini_response(payload_obj, status_code=200):
    resp = Mock()
    resp.status_code = status_code
    resp.json.return_value = {
        'candidates': [
            {
                'content': {
                    'parts': [
                        {'text': json.dumps(payload_obj)},
                    ]
                }
            }
        ]
    }
    return resp


def test_upload_page_cta_points_to_outfit_analysis_not_explore(outfit_client):
    res = outfit_client.get('/outfit-upload')
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert 'href="/outfit-analysis"' in html
    assert 'Continue to AI Analysis' in html
    assert 'href="/explore"\n           class="ou-cta' not in html
    assert 'href="/explore" class="ou-cta' not in html


def test_upload_validation_preserved(outfit_client):
    assert outfit_client.post('/outfit-upload', data={}).status_code == 400
    assert outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (io.BytesIO(b'not an image'), 'notes.txt')},
        content_type='multipart/form-data',
    ).status_code == 415
    assert outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (io.BytesIO(b'spoofed png header'), 'bad.png')},
        content_type='multipart/form-data',
    ).status_code == 415


def test_upload_preserves_filename_clears_stale_analysis_and_renders_analysis_page(outfit_client):
    with outfit_client.session_transaction() as sess:
        sess['outfit_analysis'] = {
            'success': True,
            'source': 'gemini',
            'style_category': 'StaleCategory',
            'dominant_colors': [{'hex': '#111111', 'name': 'Old', 'percentage': 100}],
        }

    upload_res = outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (_make_png_bytes(), 'look.png')},
        content_type='multipart/form-data',
    )
    assert upload_res.status_code == 200
    upload_data = upload_res.get_json()
    assert upload_data['success'] is True
    filename = upload_data['filename']

    try:
        with outfit_client.session_transaction() as sess:
            assert sess.get('outfit_filename') == filename
            assert 'outfit_analysis' not in sess

        page_res = outfit_client.get('/outfit-analysis')
        assert page_res.status_code == 200
        html = page_res.get_data(as_text=True)
        assert f'/static/uploads/outfits/{filename}' in html
        assert '/api/outfit/analyze' in html
        assert 'Analyze My Outfit' in html
        assert 'StaleCategory' not in html
    finally:
        outfit_client.post('/outfit-upload/clear')


def test_analyze_outfit_calls_gemini_and_renders_structured_results(outfit_client, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'test-gemini-key')
    upload_res = outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (_make_png_bytes(), 'street.png')},
        content_type='multipart/form-data',
    )
    assert upload_res.status_code == 200

    gemini_payload = {
        'dominant_colors': [
            {'hex': '#1E293B', 'name': 'Slate Navy', 'percentage': 50},
            {'hex': '#F8FAFC', 'name': 'Crisp White', 'percentage': 35},
            {'hex': '#D4AF37', 'name': 'Muted Gold', 'percentage': 15},
        ],
        'style_category': 'Smart Casual',
        'style_traits': ['tailored', 'minimalist', 'clean'],
        'recommended_shoe_styles': ['Loafers', 'Sneakers'],
        'confidence': 0.94,
        'styling_notes': 'Pair with low-profile white leather sneakers or suede loafers.',
    }

    try:
        with patch('app.gemini_service.requests.post', return_value=_mock_gemini_response(gemini_payload)) as mock_post:
            api_res = outfit_client.post('/api/outfit/analyze')

        assert api_res.status_code == 200
        assert mock_post.call_count == 1
        called_url = mock_post.call_args[0][0]
        assert ':generateContent' in called_url

        data = api_res.get_json()
        assert data['success'] is True
        assert data['source'] == 'gemini'
        assert data['style_category'] == 'Smart Casual'
        assert data['dominant_colors'][0]['hex'] == '#1E293B'
        assert data['style_traits'] == ['tailored', 'minimalist', 'clean']
        assert data['recommended_shoe_styles'] == ['Loafers', 'Sneakers']

        # Cached in session and rendered cleanly on GET /outfit-analysis
        page_res = outfit_client.get('/outfit-analysis')
        assert page_res.status_code == 200
        html = page_res.get_data(as_text=True)
        assert 'Smart Casual' in html
        assert 'background:#1E293B;' in html
        assert 'Slate Navy' in html
        assert 'tailored' in html
        assert 'Loafers' in html
        assert '/recommendations' in html
    finally:
        outfit_client.post('/outfit-upload/clear')


def test_analyze_outfit_missing_api_key_returns_503_without_fallback(outfit_client, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', '')
    from config import Config
    monkeypatch.setattr(Config, 'GEMINI_API_KEY', '')

    upload_res = outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (_make_png_bytes(), 'look.png')},
        content_type='multipart/form-data',
    )
    assert upload_res.status_code == 200

    try:
        api_res = outfit_client.post('/api/outfit/analyze')
        assert api_res.status_code == 503
        data = api_res.get_json()
        assert data['success'] is False
        assert 'error' in data and data['error']
        assert 'style_category' not in data

        with outfit_client.session_transaction() as sess:
            assert 'outfit_analysis' not in sess
    finally:
        outfit_client.post('/outfit-upload/clear')


@pytest.mark.parametrize(
    'side_effect_or_resp,expected_status',
    [
        (_mock_gemini_response({'error': {'message': 'Rate limit'}}, status_code=429), 429),
        (_mock_gemini_response({'error': {'message': 'Server error'}}, status_code=503), 502),
        (requests.exceptions.Timeout('timed out'), 504),
    ],
)
def test_analyze_outfit_upstream_failures_never_return_fake_success(
    outfit_client, monkeypatch, side_effect_or_resp, expected_status
):
    monkeypatch.setenv('GEMINI_API_KEY', 'test-gemini-key')
    upload_res = outfit_client.post(
        '/outfit-upload',
        data={'outfit_image': (_make_png_bytes(), 'look.png')},
        content_type='multipart/form-data',
    )
    assert upload_res.status_code == 200

    try:
        if isinstance(side_effect_or_resp, Exception):
            patch_ctx = patch('app.gemini_service.requests.post', side_effect=side_effect_or_resp)
        else:
            if side_effect_or_resp.status_code >= 400:
                side_effect_or_resp.json.return_value = {'error': {'message': 'Upstream failure'}}
            patch_ctx = patch('app.gemini_service.requests.post', return_value=side_effect_or_resp)

        with patch_ctx:
            api_res = outfit_client.post('/api/outfit/analyze')

        assert api_res.status_code == expected_status
        data = api_res.get_json()
        assert data['success'] is False
        assert data.get('error')
        assert 'style_category' not in data

        with outfit_client.session_transaction() as sess:
            assert 'outfit_analysis' not in sess
    finally:
        outfit_client.post('/outfit-upload/clear')

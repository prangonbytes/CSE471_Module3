"""
VAYELLE — End-to-End Workflow Regression Tests for Outfit Upload -> Gemini AI Analysis
Covers:
1. "Continue to AI Analysis" CTA points to /outfit-analysis (never /explore)
2. Full workflow: POST /outfit-upload -> session preservation -> GET /outfit-analysis
   -> POST /api/outfit/analyze (mocked Gemini Vision) -> cached refresh persistence
3. Direct access to /outfit-analysis with no upload or missing file on disk
4. Strict error handling when Gemini fails (never returns fallback/demo results)
5. Existing navigation routes remain functional (HTTP 200)
"""

import base64
import io
import os
import unittest
from unittest.mock import MagicMock, patch

import mongomock
from PIL import Image

from app import create_app
import app.db as app_db
from app.routes.main import _UPLOAD_FOLDER


class TestOutfitAnalysisWorkflow(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client['vayelle_db']
        self.orig_client = app_db._client
        self.orig_db = app_db._db
        self.orig_check = app_db.check_db_connection

        app_db._client = self.mock_client
        app_db._db = self.mock_db
        app_db.check_db_connection = lambda: (True, "Mock DB connected")

        self.created_files = []

    def tearDown(self):
        app_db._client = self.orig_client
        app_db._db = self.orig_db
        app_db.check_db_connection = self.orig_check

        for fname in self.created_files:
            path = os.path.join(_UPLOAD_FOLDER, os.path.basename(fname))
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def _upload_sample_png(self):
        buf = io.BytesIO()
        Image.new('RGB', (40, 40), color=(28, 46, 84)).save(buf, format='PNG')
        buf.seek(0)
        resp = self.client.post(
            '/outfit-upload',
            data={'outfit_image': (buf, 'navy_outfit.png')},
            content_type='multipart/form-data',
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data['success'])
        self.created_files.append(data['filename'])
        return data

    def test_01_continue_button_points_to_outfit_analysis_not_explore(self):
        resp = self.client.get('/outfit-upload')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')
        self.assertIn('href="/outfit-analysis"', html)
        self.assertNotIn('href="/explore"\n           class="ou-cta', html)
        self.assertIn('Continue to AI Analysis', html)

    def test_02_full_upload_to_gemini_analysis_and_refresh_persistence(self):
        upload_data = self._upload_sample_png()
        filename = upload_data['filename']

        # Session preserves uploaded filename
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('outfit_filename'), filename)

        # Revisiting or refreshing /outfit-upload stays clean (no stale preview) with no-store headers,
        # while the session still preserves the uploaded image for /outfit-analysis.
        resp_upload_refresh = self.client.get('/outfit-upload')
        self.assertEqual(resp_upload_refresh.status_code, 200)
        self.assertNotIn(filename, resp_upload_refresh.data.decode('utf-8'))
        self.assertIn('no-store', resp_upload_refresh.headers.get('Cache-Control', ''))

        # Navigating to /outfit-analysis renders the uploaded image and auto-analysis trigger
        resp_analysis_page = self.client.get('/outfit-analysis')
        self.assertEqual(resp_analysis_page.status_code, 200)
        analysis_html = resp_analysis_page.data.decode('utf-8')
        self.assertIn(filename, analysis_html)
        self.assertIn('/api/outfit/analyze', analysis_html)
        self.assertIn('runAnalysis()', analysis_html)

        # Mock Gemini Vision REST response
        gemini_payload = {
            'candidates': [
                {
                    'content': {
                        'parts': [
                            {
                                'text': (
                                    '{"target_gender": "Men",'
                                    '"outfit_type": "Navy Smart Casual Outfit",'
                                    '"dominant_colors": ['
                                    '{"hex": "#1C2E54", "name": "Navy Blue", "percentage": 70},'
                                    '{"hex": "#F5F5F0", "name": "Off White", "percentage": 30}],'
                                    '"style_category": "Smart Casual",'
                                    '"style_traits": ["tailored", "crisp", "versatile"],'
                                    '"recommended_shoe_styles": ["Loafers", "Sneakers"],'
                                    '"confidence": 0.94,'
                                    '"styling_notes": "Clean white leather sneakers or suede loafers complement navy."}'
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = gemini_payload

        with patch('app.gemini_service.get_gemini_api_key', return_value='test-key-placeholder'), \
             patch('app.gemini_service.requests.post', return_value=mock_resp):
            resp_api = self.client.post('/api/outfit/analyze')

        self.assertEqual(resp_api.status_code, 200)
        result = resp_api.get_json()
        self.assertTrue(result['success'])
        self.assertEqual(result['source'], 'gemini')
        self.assertEqual(result['style_category'], 'Smart Casual')
        self.assertEqual(result['dominant_colors'][0]['name'], 'Navy Blue')
        self.assertEqual(result['dominant_colors'][0]['hex'], '#1C2E54')
        self.assertEqual(result['style_traits'], ['tailored', 'crisp', 'versatile'])
        self.assertEqual(result['recommended_shoe_styles'], ['Loafers', 'Sneakers'])

        # Refreshing /outfit-analysis displays cached Gemini results without losing image reference
        resp_refreshed = self.client.get('/outfit-analysis')
        self.assertEqual(resp_refreshed.status_code, 200)
        refreshed_html = resp_refreshed.data.decode('utf-8')
        self.assertIn(filename, refreshed_html)
        self.assertIn('Smart Casual', refreshed_html)
        self.assertIn('Navy Blue', refreshed_html)
        self.assertIn('#1C2E54', refreshed_html)
        self.assertIn('Style Characteristics', refreshed_html)
        self.assertIn('Loafers', refreshed_html)
        self.assertIn('Outfit analyzed successfully with Gemini Vision.', refreshed_html)

    def test_03_direct_access_without_upload_and_with_missing_file(self):
        # No upload in session
        resp_empty = self.client.get('/outfit-analysis')
        self.assertEqual(resp_empty.status_code, 200)
        empty_html = resp_empty.data.decode('utf-8')
        self.assertIn('Upload an outfit photo first to run AI analysis.', empty_html)

        # Stale filename in session whose file does not exist on disk
        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'nonexistent_outfit_123.png'
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'style_category': 'Casual',
            }

        resp_stale = self.client.get('/outfit-analysis')
        self.assertEqual(resp_stale.status_code, 200)
        self.assertIn('Upload an outfit photo first to run AI analysis.', resp_stale.data.decode('utf-8'))
        with self.client.session_transaction() as sess:
            self.assertNotIn('outfit_filename', sess)
            self.assertNotIn('outfit_analysis', sess)

    def test_04_gemini_failures_return_error_without_fallback_data(self):
        self._upload_sample_png()

        # Case A: Missing API key
        with patch('app.gemini_service.get_gemini_api_key', return_value=''):
            resp_no_key = self.client.post('/api/outfit/analyze')
        self.assertEqual(resp_no_key.status_code, 503)
        data_no_key = resp_no_key.get_json()
        self.assertFalse(data_no_key['success'])
        self.assertIn('error', data_no_key)
        self.assertNotIn('dominant_colors', data_no_key)

        # Case B: Rate limited (429)
        mock_429 = MagicMock()
        mock_429.status_code = 429
        mock_429.json.return_value = {'error': {'message': 'Quota exceeded'}}
        with patch('app.gemini_service.get_gemini_api_key', return_value='test-key-placeholder'), \
             patch('app.gemini_service.requests.post', return_value=mock_429):
            resp_429 = self.client.post('/api/outfit/analyze')
        self.assertEqual(resp_429.status_code, 429)
        data_429 = resp_429.get_json()
        self.assertFalse(data_429['success'])
        self.assertNotIn('style_category', data_429)

        # Case C: Upstream 500 error across models
        mock_500 = MagicMock()
        mock_500.status_code = 500
        mock_500.json.return_value = {'error': {'message': 'Internal Gemini error'}}
        with patch('app.gemini_service.get_gemini_api_key', return_value='test-key-placeholder'), \
             patch('app.gemini_service.requests.post', return_value=mock_500):
            resp_500 = self.client.post('/api/outfit/analyze')
        self.assertGreaterEqual(resp_500.status_code, 500)
        data_500 = resp_500.get_json()
        self.assertFalse(data_500['success'])
        self.assertIn('Internal Gemini error', data_500['error'])
        self.assertNotIn('dominant_colors', data_500)

        # Failed calls must not cache any fallback result in session
        with self.client.session_transaction() as sess:
            self.assertNotIn('outfit_analysis', sess)

    def test_05_existing_navigation_routes_remain_functional(self):
        for route in ['/', '/explore', '/studio', '/colors', '/size-guide', '/recommendations', '/budget', '/outfit-upload']:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f'Expected 200 for {route}, got {resp.status_code}')

    def test_06_jpg_jpeg_uppercase_uploads_and_analysis_succeed(self):
        for ext in ('jpg', 'jpeg', 'JPG'):
            buf = io.BytesIO()
            Image.new('RGB', (48, 48), color=(35, 65, 110)).save(buf, format='JPEG')
            buf.seek(0)
            resp = self.client.post(
                '/outfit-upload',
                data={'outfit_image': (buf, f'sample.{ext}')},
                content_type='multipart/form-data',
            )
            self.assertEqual(resp.status_code, 200, f'Failed upload for .{ext}')
            data = resp.get_json()
            self.assertTrue(data['success'])
            self.assertEqual(data['file_type'], 'JPG')
            self.created_files.append(data['filename'])

            with self.client.session_transaction() as sess:
                self.assertEqual(sess.get('outfit_filename'), data['filename'])

        gemini_payload = {
            'candidates': [
                {
                    'content': {
                        'parts': [
                            {
                                'text': (
                                    '{"dominant_colors": [{"hex": "#23416E", "name": "Denim Blue", "percentage": 100}],'
                                    '"style_category": "Casual",'
                                    '"style_traits": ["relaxed", "classic"],'
                                    '"recommended_shoe_styles": ["Sneakers"],'
                                    '"confidence": 0.9}'
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = gemini_payload

        with patch('app.gemini_service.get_gemini_api_key', return_value='test-key-placeholder'), \
             patch('app.gemini_service.requests.post', return_value=mock_resp):
            resp_api = self.client.post('/api/outfit/analyze')
        self.assertEqual(resp_api.status_code, 200)
        res_json = resp_api.get_json()
        self.assertTrue(res_json['success'])
        self.assertEqual(res_json['source'], 'gemini')
        self.assertEqual(res_json['style_category'], 'Casual')

    def test_07_sherwani_recommendations_exclude_womens_and_athletic_shoes(self):
        """Men's Sherwani/Formal analysis must never recommend Leather Jewel or women's heels or cleats."""
        with self.client.session_transaction() as sess:
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Men',
                'outfit_type': "Men's Embroidered Navy Sherwani",
                'style_category': 'Formal',
                'dominant_colors': [
                    {'hex': '#192841', 'name': 'Navy Blue', 'percentage': 70},
                    {'hex': '#0D131F', 'name': 'Dark Navy', 'percentage': 30},
                ],
                'style_traits': ['Traditional', 'Embellished', 'Festive', 'Elegant'],
                'recommended_shoe_styles': ['Mojris', 'Juttis', 'Formal Loafers'],
            }

        resp = self.client.get('/recommendations')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')
        reco_grid_html = html.split('<div class="reco-grid">', 1)[1]
        self.assertNotIn('Leather Jewel', reco_grid_html)
        self.assertNotIn("WOMEN'S COURT SHOES", reco_grid_html)
        self.assertNotIn('Adidas Etrusco Libero', reco_grid_html)
        self.assertNotIn('Mono Classic', reco_grid_html)
        self.assertNotIn('Used Canguro Shoes', reco_grid_html)
        self.assertIn('Urban Formal', reco_grid_html)
        self.assertIn('Leather Shoes', reco_grid_html)

    def test_08_womens_formal_recommendations_exclude_mens_shoes(self):
        """Women's Formal analysis must exclude men's-only shoes and include women's formal/heels."""
        with self.client.session_transaction() as sess:
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Women',
                'outfit_type': "Women's Embroidered Evening Gown",
                'style_category': 'Formal',
                'dominant_colors': [{'hex': '#7F1D1D', 'name': 'Burgundy', 'percentage': 100}],
                'style_traits': ['Elegant', 'Formal'],
                'recommended_shoe_styles': ['Heels', 'Formal Pumps'],
            }

        resp = self.client.get('/recommendations')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')
        reco_grid_html = html.split('<div class="reco-grid">', 1)[1]
        self.assertNotIn('Urban Formal', reco_grid_html)
        self.assertNotIn('Mono Classic', reco_grid_html)
        self.assertIn('Leather Jewel', reco_grid_html)

    def test_09_generate_outfit_shoe_concepts_and_studio_handoff(self):
        """POST /api/outfit/generate-shoe-concepts generates 3 concepts and Studio loads the selected concept."""
        from app.cloudflare_ai_service import clear_cloudflare_preview_cache, reset_cloudflare_quota_state
        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'sherwani_test.jpg'
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Men',
                'outfit_type': "Men's Embroidered Navy Sherwani",
                'style_category': 'Formal',
                'dominant_colors': [
                    {'hex': '#192841', 'name': 'Navy Blue', 'percentage': 70},
                    {'hex': '#0D131F', 'name': 'Dark Navy', 'percentage': 30},
                ],
                'style_traits': ['Traditional', 'Embellished', 'Festive'],
                'recommended_shoe_styles': ['Mojris', 'Formal Loafers'],
            }

        # Error case when Cloudflare credentials missing
        with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value=''), \
             patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value=''):
            err_resp = self.client.post('/api/outfit/generate-shoe-concepts', json={})
        self.assertEqual(err_resp.status_code, 503)
        self.assertFalse(err_resp.get_json()['success'])

        # Success case with mocked Cloudflare image response
        buf = io.BytesIO()
        Image.new('RGB', (64, 64), color=(25, 40, 65)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
             patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
             patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
            ok_resp = self.client.post('/api/outfit/generate-shoe-concepts', json={'force_refresh': True})

        self.assertEqual(ok_resp.status_code, 200)
        payload = ok_resp.get_json()
        self.assertTrue(payload['success'])
        concepts = payload['concepts']
        self.assertEqual(len(concepts), 3)

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        try:
            self.assertEqual(concepts[0]['primary_color'], '#192841')
            self.assertIn('Zardouzi', concepts[0]['title'])
            self.assertIn('Loafer', concepts[0]['title'])
            self.assertTrue(concepts[0].get('recommended_decos'))
            for c in concepts:
                self.assertEqual(c['target_gender'], 'Men')
                self.assertIn(c['primary_color'], ('#192841', '#0D131F'))
                self.assertTrue(c['image_url'].startswith('/static/uploads/ai_concepts/'))
                self.assertTrue(os.path.isfile(os.path.join(concepts_dir, os.path.basename(c['image_url']))))

            first = concepts[0]
            studio_resp = self.client.get(
                f"/studio?shoe_id={first['base_shoe_id']}&concept_id={first['id']}&upper=%23192841"
            )
            self.assertEqual(studio_resp.status_code, 200)
            studio_html = studio_resp.data.decode('utf-8')
            self.assertIn('Outfit AI Concept', studio_html)
            self.assertIn(first['title'], studio_html)
            self.assertIn('Add Zardouzi Motif', studio_html)
            self.assertIn('SERVER_AI_CONCEPT', studio_html)
        finally:
            for c in concepts:
                p = os.path.join(concepts_dir, os.path.basename(c['image_url']))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_10_stale_session_auto_upgrades_on_recommendations(self):
        """Legacy cached analysis without target_gender upgrades from disk on /recommendations."""
        upload_data = self._upload_sample_png()
        with self.client.session_transaction() as sess:
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'outfit_filename': upload_data['filename'],
                'style_category': 'Formal',
                'dominant_colors': [{'hex': '#192841', 'name': 'Navy Blue', 'percentage': 100}],
            }

        upgraded_payload = {
            'candidates': [{
                'content': {
                    'parts': [{
                        'text': (
                            '{"target_gender": "Men",'
                            '"outfit_type": "Men\'s Navy Sherwani",'
                            '"dominant_colors": [{"hex": "#192841", "name": "Navy Blue", "percentage": 100}],'
                            '"style_category": "Formal",'
                            '"style_traits": ["Embroidered", "Traditional"],'
                            '"recommended_shoe_styles": ["Mojris", "Formal Loafers"],'
                            '"confidence": 0.95}'
                        )
                    }]
                }
            }]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = upgraded_payload

        with patch('app.gemini_service.get_gemini_api_key', return_value='test-key-placeholder'), \
             patch('app.gemini_service.requests.post', return_value=mock_resp):
            resp = self.client.get('/recommendations')

        self.assertEqual(resp.status_code, 200)
        reco_grid_html = resp.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
        self.assertNotIn('Leather Jewel', reco_grid_html)
        self.assertNotIn('Mono Classic', reco_grid_html)
        self.assertIn('Leather Shoes', reco_grid_html)

    def test_11_occasion_api_and_strict_occasion_concepts_and_shop_filtering(self):
        """Customer choice (wedding / formal / casual) controls AI shoe concepts and shop recommendations."""
        from app.cloudflare_ai_service import clear_cloudflare_preview_cache, reset_cloudflare_quota_state
        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        # Invalid occasion rejected
        bad = self.client.post('/api/outfit/occasion', json={'occasion': 'beach_party'})
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(bad.get_json()['success'])

        # Valid occasions accepted and persisted
        for occ in ('wedding', 'formal', 'casual', 'auto'):
            ok = self.client.post('/api/outfit/occasion', json={'occasion': occ})
            self.assertEqual(ok.status_code, 200)
            expected = '' if occ == 'auto' else occ
            self.assertEqual(ok.get_json()['occasion'], expected)

        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'sherwani_occ_test.jpg'
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Men',
                'outfit_type': "Men's Embroidered Navy Sherwani",
                'style_category': 'Traditional',
                'dominant_colors': [
                    {'hex': '#192841', 'name': 'Navy Blue', 'percentage': 70},
                    {'hex': '#C5D1DF', 'name': 'Silver Mirror', 'percentage': 30},
                ],
                'style_traits': ['Embroidered', 'Festive'],
                'recommended_shoe_styles': ['Mojris', 'Formal Loafers'],
            }

        buf = io.BytesIO()
        Image.new('RGB', (64, 64), color=(25, 40, 65)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        created_concept_files = []
        try:
            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
                # 1) Wedding concepts + shop filtering
                w_api = self.client.post('/api/outfit/generate-shoe-concepts', json={'occasion': 'wedding', 'force_refresh': True})
                self.assertEqual(w_api.status_code, 200)
                w_concepts = w_api.get_json()['concepts']
                created_concept_files.extend(c['image_url'] for c in w_concepts)
                self.assertIn('Zardouzi Wedding Loafer', w_concepts[0]['title'])
                self.assertTrue(w_concepts[0]['recommended_decos'])

                w_reco = self.client.get('/recommendations?occasion=wedding')
                self.assertEqual(w_reco.status_code, 200)
                w_grid = w_reco.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
                self.assertIn('Leather Shoes', w_grid)
                self.assertNotIn('Mono Classic', w_grid)
                self.assertNotIn('Urban Runner', w_grid)
                self.assertNotIn('Leather Jewel', w_grid)

                # 2) Formal concepts + shop filtering
                f_api = self.client.post('/api/outfit/generate-shoe-concepts', json={'occasion': 'formal', 'force_refresh': True})
                self.assertEqual(f_api.status_code, 200)
                f_concepts = f_api.get_json()['concepts']
                created_concept_files.extend(c['image_url'] for c in f_concepts)
                self.assertIn('Oxford', f_concepts[0]['title'])
                self.assertEqual(f_concepts[0]['recommended_decos'], [])

                f_reco = self.client.get('/recommendations?occasion=formal')
                self.assertEqual(f_reco.status_code, 200)
                f_grid = f_reco.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
                self.assertIn('Urban Formal', f_grid)
                self.assertIn('Leather Shoes', f_grid)
                self.assertNotIn('Mono Classic', f_grid)
                self.assertNotIn('Urban Runner', f_grid)
                self.assertNotIn('Leather Jewel', f_grid)

                # 3a) Ethnic (Sherwani) + Casual generates Peshawari/Kolhapuri/Ethnic Loafer (no sneakers) and excludes sneakers from shop
                c_eth_api = self.client.post('/api/outfit/generate-shoe-concepts', json={'occasion': 'casual', 'force_refresh': True})
                self.assertEqual(c_eth_api.status_code, 200)
                c_eth_concepts = c_eth_api.get_json()['concepts']
                created_concept_files.extend(c['image_url'] for c in c_eth_concepts)
                self.assertIn('Peshawari', c_eth_concepts[0]['title'])
                self.assertNotIn('Sneaker', c_eth_concepts[0]['title'])

                c_eth_reco = self.client.get('/recommendations?occasion=casual')
                self.assertEqual(c_eth_reco.status_code, 200)
                c_eth_grid = c_eth_reco.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
                self.assertNotIn('Urban Runner', c_eth_grid)
                self.assertNotIn('Leather Shoes', c_eth_grid)
                self.assertNotIn('VAYELLE Heel', c_eth_grid)

                # 3b) Non-ethnic Men's Casual Outfit + Casual still generates sneakers & shows Mono Classic + Urban Runner
                with self.client.session_transaction() as sess:
                    sess['outfit_analysis'] = {
                        'success': True,
                        'source': 'gemini',
                        'target_gender': 'Men',
                        'outfit_type': "Men's Linen Shirt and Chinos",
                        'style_category': 'Casual',
                        'style_traits': ['relaxed', 'everyday'],
                        'recommended_shoe_styles': ['Sneakers', 'Slip-On'],
                        'dominant_colors': [
                            {'hex': '#1E3A5F', 'name': 'Steel Navy', 'percentage': 70},
                            {'hex': '#EAE6DF', 'name': 'Off White', 'percentage': 30},
                        ],
                    }
                    sess.pop('outfit_ai_concepts', None)

                c_api = self.client.post('/api/outfit/generate-shoe-concepts', json={'occasion': 'casual', 'force_refresh': True})
                self.assertEqual(c_api.status_code, 200)
                c_concepts = c_api.get_json()['concepts']
                created_concept_files.extend(c['image_url'] for c in c_concepts)
                self.assertIn('Sneaker', c_concepts[0]['title'])

                c_reco = self.client.get('/recommendations?occasion=casual')
                self.assertEqual(c_reco.status_code, 200)
                c_grid = c_reco.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
                self.assertIn('Mono Classic', c_grid)
                self.assertIn('Urban Runner', c_grid)
                self.assertNotIn('Urban Formal', c_grid)
                self.assertNotIn('Leather Shoes', c_grid)
                self.assertNotIn('Leather Jewel', c_grid)
                self.assertNotIn('VAYELLE Heel', c_grid)
        finally:
            for url in created_concept_files:
                p = os.path.join(concepts_dir, os.path.basename(url))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass


        # Validate isolated shoe-only prompts (no clothes/pedestals/backgrounds)
        from app.cloudflare_ai_service import _build_outfit_concept_specs
        for occ in ('wedding', 'formal', 'casual'):
            specs = _build_outfit_concept_specs(
                {
                    'target_gender': 'Men',
                    'outfit_type': "Men's Embroidered Navy Sherwani",
                    'style_category': 'Traditional',
                    'dominant_colors': [{'hex': '#192841', 'name': 'Navy Blue', 'percentage': 100}],
                },
                [],
                occasion=occ,
            )
            for sp in specs:
                self.assertIn('pure plain solid white background', sp['prompt'])
                self.assertNotIn('sherwani', sp['prompt'].lower())
                self.assertNotIn('pedestal', sp['prompt'].lower())

    def test_12_extended_occasions_and_womens_heel_styles(self):
        """Extended occasions (regular, party, sport) and Women's heel/shoe styles control AI concepts and shop recommendations."""
        from app.cloudflare_ai_service import (
            _build_outfit_concept_specs,
            clear_cloudflare_preview_cache,
            reset_cloudflare_quota_state,
        )

        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        # 1) API accepts all 6 occasions + all 6 shoe styles and rejects invalid inputs
        for occ in ('wedding', 'formal', 'casual', 'regular', 'party', 'sport', 'auto'):
            for style in ('high_heels', 'semi_heel', 'flat', 'wedge', 'sandal', 'sneaker', 'auto'):
                resp = self.client.post('/api/outfit/occasion', json={'occasion': occ, 'shoe_style': style})
                self.assertEqual(resp.status_code, 200)
                body = resp.get_json()
                self.assertEqual(body['occasion'], '' if occ == 'auto' else occ)
                self.assertEqual(body['shoe_style'], '' if style == 'auto' else style)

        bad_occ = self.client.post('/api/outfit/occasion', json={'occasion': 'invalid_occ'})
        self.assertEqual(bad_occ.status_code, 400)
        bad_style = self.client.post('/api/outfit/occasion', json={'shoe_style': 'moon_boots'})
        self.assertEqual(bad_style.status_code, 400)

        # 2) Templates render the new pills cleanly
        upload_html = self.client.get('/outfit-upload').data.decode('utf-8')
        for label in ('Wedding', 'Formal', 'Casual', 'Regular', 'Party', 'Sport', 'High Heels', 'Semi Heel', 'Flat', 'Wedge', 'Sandal', 'Sneaker'):
            self.assertIn(label, upload_html)

        # 3) Prompt specs for Men ignore women's heel styles and support regular/party/sport on white background
        men_analysis = {
            'target_gender': 'Men',
            'outfit_type': "Men's Linen Outfit",
            'style_category': 'Casual',
            'dominant_colors': [
                {'hex': '#1E3A5F', 'name': 'Steel Navy', 'percentage': 70},
                {'hex': '#EAE6DF', 'name': 'Warm Ivory', 'percentage': 30},
            ],
        }
        for occ in ('regular', 'party', 'sport'):
            specs = _build_outfit_concept_specs(men_analysis, [], occasion=occ, shoe_style='high_heels')
            self.assertEqual(len(specs), 3)
            for sp in specs:
                self.assertEqual(sp['shoe_style'], 'auto')
                self.assertEqual(sp['occasion'], occ)
                self.assertIn('pure plain solid white background', sp['prompt'])
                self.assertNotIn('stiletto', sp['prompt'].lower())

        # 4) Prompt specs & API generation for Women across all 6 shoe_style options
        women_analysis = {
            'target_gender': 'Women',
            'outfit_type': "Women's Emerald Silk Saree",
            'style_category': 'Traditional',
            'dominant_colors': [
                {'hex': '#0E4D3C', 'name': 'Emerald Green', 'percentage': 75},
                {'hex': '#D4AF37', 'name': 'Champagne Gold', 'percentage': 25},
            ],
        }
        expected_prompt_terms = {
            'high_heels': 'stiletto',
            'semi_heel': 'semi-heel',
            'flat': 'zero heel',
            'wedge': 'wedge',
            'sandal': 'sandal',
            'sneaker': 'sneaker',
        }
        for sstyle, expected_term in expected_prompt_terms.items():
            specs = _build_outfit_concept_specs(women_analysis, [], occasion='wedding', shoe_style=sstyle)
            self.assertEqual(len(specs), 3)
            self.assertTrue(any(expected_term in sp['prompt'].lower() for sp in specs), f'{sstyle} missing {expected_term}')
            for sp in specs:
                self.assertEqual(sp['shoe_style'], sstyle)
                self.assertEqual(sp['occasion'], 'wedding')
                self.assertIn('pure plain solid white background', sp['prompt'])

        # 5) Mocked /api/outfit/generate-shoe-concepts for Women + semi_heel + party
        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'saree_test.jpg'
            sess['outfit_analysis'] = {**women_analysis, 'success': True, 'source': 'gemini'}

        buf = io.BytesIO()
        Image.new('RGB', (64, 64), color=(14, 77, 60)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        created_urls = []
        try:
            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
                gen_resp = self.client.post(
                    '/api/outfit/generate-shoe-concepts',
                    json={'occasion': 'party', 'shoe_style': 'semi_heel', 'force_refresh': True},
                )
            self.assertEqual(gen_resp.status_code, 200)
            payload = gen_resp.get_json()
            self.assertTrue(payload['success'])
            self.assertEqual(payload['occasion'], 'party')
            self.assertEqual(payload['shoe_style'], 'semi_heel')
            concepts = payload['concepts']
            created_urls = [c['image_url'] for c in concepts]
            self.assertEqual(len(concepts), 3)
            self.assertEqual(concepts[0]['shoe_style'], 'semi_heel')
            self.assertEqual(concepts[0]['occasion'], 'party')
            self.assertIn('Semi-Heel', concepts[0]['title'])

            # 6) Strict Women's recommendations for each shoe_style and occasion
            reco_high = self.client.get('/recommendations?gender=Women&occasion=wedding&shoe_style=high_heels').data.decode('utf-8')
            self.assertIn('High Heels', reco_high)
            grid_high = reco_high.split('<div class="reco-grid">', 1)[1]
            self.assertIn('Ysl High Heels', grid_high)
            self.assertNotIn('Daily Canvas', grid_high)

            reco_semi = self.client.get('/recommendations?gender=Women&occasion=party&shoe_style=semi_heel').data.decode('utf-8')
            grid_semi = reco_semi.split('<div class="reco-grid">', 1)[1]
            self.assertIn('Leather Jewel', grid_semi)
            self.assertIn('Zapato De Salon Slingback', grid_semi)
            self.assertNotIn('Ysl High Heels', grid_semi)
            self.assertNotIn('Duinn Shoes Womens Hiking Sandal Sport', grid_semi)

            reco_flat = self.client.get('/recommendations?gender=Women&occasion=regular&shoe_style=flat').data.decode('utf-8')
            grid_flat = reco_flat.split('<div class="reco-grid">', 1)[1]
            self.assertIn('Daily Canvas', grid_flat)
            self.assertNotIn('Ysl High Heels', grid_flat)
            self.assertNotIn('Leather Jewel', grid_flat)

            reco_sport = self.client.get('/recommendations?gender=Women&occasion=sport&shoe_style=auto').data.decode('utf-8')
            grid_sport = reco_sport.split('<div class="reco-grid">', 1)[1]
            self.assertIn('Urban Runner', grid_sport)
            self.assertIn('Duinn Shoes Womens Hiking Sandal Sport', grid_sport)
            self.assertNotIn('Ysl High Heels', grid_sport)
            self.assertNotIn('Leather Jewel', grid_sport)
        finally:
            for url in created_urls:
                p = os.path.join(concepts_dir, os.path.basename(url))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_13_studio_ai_concept_edits_selected_shoe_and_modify_api(self):
        """Selecting an AI shoe into Studio edits that exact AI shoe rather than substituting a different 3D shoe."""
        from app.cloudflare_ai_service import (
            clear_cloudflare_preview_cache,
            reset_cloudflare_quota_state,
        )

        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        # 1) Normal /studio without concept_id keeps catalog shoe and hides AI concept banner
        plain_html = self.client.get('/studio?shoe_id=urban-runner').data.decode('utf-8')
        self.assertIn('Urban Runner', plain_html)
        self.assertNotIn('id="studioAiConceptBanner"', plain_html)

        # 2) Generate mocked AI shoe concept for Women -> high_heels
        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'lehenga_test.jpg'
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Women',
                'outfit_type': "Women's Embellished Lavender Lehenga",
                'style_category': 'Traditional',
                'dominant_colors': [
                    {'hex': '#9B89B3', 'name': 'Lavender', 'percentage': 75},
                    {'hex': '#D4AF37', 'name': 'Gold', 'percentage': 25},
                ],
            }

        buf = io.BytesIO()
        Image.new('RGB', (120, 120), color=(155, 137, 179)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        created_urls = []
        try:
            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
                gen_resp = self.client.post(
                    '/api/outfit/generate-shoe-concepts',
                    json={'occasion': 'wedding', 'shoe_style': 'high_heels', 'force_refresh': True},
                )
            self.assertEqual(gen_resp.status_code, 200)
            concepts = gen_resp.get_json()['concepts']
            created_urls.extend(c['image_url'] for c in concepts)
            picked = concepts[0]

            # 3) Studio displays the selected AI shoe title/banner and editing controls
            studio_html = self.client.get(
                f"/studio?shoe_id={picked['base_shoe_id']}&concept_id={picked['id']}"
            ).data.decode('utf-8')
            self.assertIn('id="studioAiConceptBanner"', studio_html)
            self.assertIn(f'<h1 id="studioSummaryShoeName">{picked["title"]}</h1>', studio_html)
            self.assertIn(f'<h2 id="studioWorkspaceShoeName">{picked["title"]}</h2>', studio_html)
            self.assertIn('id="aiConceptTintColor"', studio_html)
            self.assertIn('id="aiModifyPromptInput"', studio_html)

            # 4) /api/outfit/modify-concept validation errors
            bad_empty = self.client.post('/api/outfit/modify-concept', json={'concept_id': picked['id'], 'instruction': ''})
            self.assertEqual(bad_empty.status_code, 400)
            bad_missing = self.client.post('/api/outfit/modify-concept', json={'concept_id': 'nonexistent', 'instruction': 'make it gold'})
            self.assertEqual(bad_missing.status_code, 404)

            # 5) /api/outfit/modify-concept sends input_image_0 and updates concept & session
            edit_buf = io.BytesIO()
            Image.new('RGB', (120, 120), color=(212, 175, 55)).save(edit_buf, format='JPEG')
            edit_b64 = base64.b64encode(edit_buf.getvalue()).decode('ascii')
            mock_edit_resp = MagicMock()
            mock_edit_resp.status_code = 200
            mock_edit_resp.json.return_value = {'success': True, 'result': {'image': edit_b64}}

            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_edit_resp) as post_spy:
                mod_resp = self.client.post(
                    '/api/outfit/modify-concept',
                    json={'concept_id': picked['id'], 'instruction': 'Change color to champagne gold with pearl ankle strap'},
                )
            self.assertEqual(mod_resp.status_code, 200)
            mod_data = mod_resp.get_json()
            self.assertTrue(mod_data['success'])
            updated = mod_data['concept']
            created_urls.append(updated['image_url'])
            self.assertNotEqual(updated['image_url'], picked['image_url'])
            self.assertEqual(updated['original_image_url'], picked['image_url'])
            self.assertTrue(os.path.isfile(os.path.join(concepts_dir, os.path.basename(updated['image_url']))))
            self.assertIn('input_image_0', post_spy.call_args.kwargs.get('files', {}))

            # Session also reflects modified image URL
            with self.client.session_transaction() as sess:
                stored = next(c for c in sess['outfit_ai_concepts'] if c['id'] == picked['id'])
                self.assertEqual(stored['image_url'], updated['image_url'])
        finally:
            for url in created_urls:
                p = os.path.join(concepts_dir, os.path.basename(url))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_14_ai_shoe_sync_across_2d_live3d_and_full_3d_viewer(self):
        """AI shoe concepts map to closed-toe vayelle-heel for stiletto pumps and sync across Studio and /viewer."""
        from app.cloudflare_ai_service import (
            _build_outfit_concept_specs,
            clear_cloudflare_preview_cache,
            reset_cloudflare_quota_state,
        )
        from app.routes.main import _merge_catalog_products, get_studio_catalog_shoes
        from app.catalog_utils import product_shoe_type

        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        # 1) Closed-toe women's stiletto concept selects vayelle-heel (not imported YSL open-toe sandal)
        with self.app.app_context():
            customizable = [s for s in _merge_catalog_products(get_studio_catalog_shoes()) if product_shoe_type(s) == 'customizable']
        specs = _build_outfit_concept_specs(
            {
                'target_gender': 'Women',
                'outfit_type': "Women's Lavender Lehenga",
                'style_category': 'Traditional',
                'dominant_colors': [
                    {'hex': '#9B89B3', 'name': 'Lavender', 'percentage': 75},
                    {'hex': '#D4AF37', 'name': 'Gold', 'percentage': 25},
                ],
            },
            customizable,
            occasion='wedding',
            shoe_style='high_heels',
        )
        self.assertEqual(specs[0]['base_shoe_id'], 'vayelle-heel')

        # 2) Generate mocked AI concept and verify Studio & /viewer both expose synced AI concept UI
        with self.client.session_transaction() as sess:
            sess['outfit_filename'] = 'lehenga_sync_test.jpg'
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Women',
                'outfit_type': "Women's Lavender Lehenga",
                'style_category': 'Traditional',
                'dominant_colors': [
                    {'hex': '#9B89B3', 'name': 'Lavender', 'percentage': 75},
                    {'hex': '#D4AF37', 'name': 'Gold', 'percentage': 25},
                ],
            }

        buf = io.BytesIO()
        Image.new('RGB', (120, 120), color=(155, 137, 179)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        created_urls = []
        try:
            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
                gen_resp = self.client.post(
                    '/api/outfit/generate-shoe-concepts',
                    json={'occasion': 'wedding', 'shoe_style': 'high_heels', 'force_refresh': True},
                )
            self.assertEqual(gen_resp.status_code, 200)
            picked = gen_resp.get_json()['concepts'][0]
            created_urls = [c['image_url'] for c in gen_resp.get_json()['concepts']]

            studio_html = self.client.get(
                f"/studio?shoe_id={picked['base_shoe_id']}&concept_id={picked['id']}"
            ).data.decode('utf-8')
            self.assertIn('id="studioAiFull3dLink"', studio_html)
            self.assertIn('canvas_editor.js?v=20261210b', studio_html)

            viewer_resp = self.client.get(
                f"/viewer?shoe_id=vayelle-heel&concept_id={picked['id']}&upper=%23B01760"
            )
            self.assertEqual(viewer_resp.status_code, 200)
            viewer_html = viewer_resp.data.decode('utf-8')
            self.assertIn(picked['title'], viewer_html)
            self.assertIn('id="viewerAiConceptCard"', viewer_html)
        finally:
            for url in created_urls:
                p = os.path.join(concepts_dir, os.path.basename(url))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass

    def test_15_panjabi_casual_none_button_and_fresh_upload_reset(self):
        """None heel button, Panjabi casual ethnic sandals/loafers (never keds), and fresh upload/back-page state."""
        import base64
        from unittest.mock import patch, MagicMock
        from app.cloudflare_ai_service import (
            _build_outfit_concept_specs,
            clear_cloudflare_preview_cache,
            reset_cloudflare_quota_state,
        )

        clear_cloudflare_preview_cache()
        reset_cloudflare_quota_state()

        # 1) All three outfit pages render the "None" style pill cleanly
        upload_html = self.client.get('/outfit-upload').data.decode('utf-8')
        self.assertIn('⊘ None', upload_html)
        self.assertNotIn('Any Style', upload_html)
        analysis_pill_html = self.client.get('/outfit-analysis').data.decode('utf-8')
        self.assertIn('⊘ None', analysis_pill_html)
        reco_pill_html = self.client.get('/recommendations').data.decode('utf-8')
        self.assertIn('⊘ None', reco_pill_html)

        # API accepts shoe_style='none'
        none_resp = self.client.post('/api/outfit/occasion', json={'occasion': 'wedding', 'shoe_style': 'none'})
        self.assertEqual(none_resp.status_code, 200)
        self.assertEqual(none_resp.get_json()['shoe_style'], '')

        # 2) Seed prior session with wedding + high_heels, then upload a new Panjabi photo WITHOUT occasion -> wipes prior occasion & heel style
        with self.client.session_transaction() as sess:
            sess['outfit_occasion'] = 'wedding'
            sess['outfit_shoe_style'] = 'high_heels'

        panjabi_up = self._upload_sample_png()
        panjabi_fname = panjabi_up['filename']
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('outfit_filename'), panjabi_fname)
            self.assertEqual(sess.get('outfit_occasion'), '')
            self.assertEqual(sess.get('outfit_shoe_style'), '')
            sess['outfit_analysis'] = {
                'success': True,
                'source': 'gemini',
                'target_gender': 'Men',
                'outfit_type': "Men's Teal Striped Panjabi",
                'style_category': 'Traditional',
                'style_traits': ['ethnic', 'woven', 'minimal'],
                'recommended_shoe_styles': ['Peshawari Sandals', 'Ethnic Loafers'],
                'dominant_colors': [
                    {'hex': '#0F4C5C', 'name': 'Teal Blue', 'percentage': 70},
                    {'hex': '#E8DCC8', 'name': 'Cream', 'percentage': 30},
                ],
                'outfit_filename': panjabi_fname,
            }

        # Back page (/outfit-upload) must NOT display previous image and must send no-store headers
        back_resp = self.client.get('/outfit-upload')
        self.assertEqual(back_resp.status_code, 200)
        back_html = back_resp.data.decode('utf-8')
        self.assertNotIn(panjabi_fname, back_html)
        self.assertIn('no-store', back_resp.headers.get('Cache-Control', ''))
        # No occasion pill pre-selected on fresh upload page
        occ_block = back_html.split('id="ou-occasion-pills"', 1)[1].split('</div>', 1)[0]
        self.assertNotIn('class="ou-occ-pill active"', occ_block)

        # Analysis page must NOT pre-select any occasion pill when customer has not picked one for this photo
        an_resp = self.client.get('/outfit-analysis')
        self.assertEqual(an_resp.status_code, 200)
        an_html = an_resp.data.decode('utf-8')
        an_occ_block = an_html.split('id="analysisOccasionPills"', 1)[1].split('</div>', 1)[0]
        self.assertNotIn('class="occ-pill active"', an_occ_block)

        # 3) Panjabi + casual & regular concepts must be Peshawari/Kolhapuri/Ethnic Loafer (zero sneakers/keds/garment words)
        panjabi_analysis = {
            'target_gender': 'Men',
            'outfit_type': "Men's Teal Striped Panjabi",
            'style_category': 'Traditional',
            'style_traits': ['ethnic', 'festive'],
            'dominant_colors': [{'hex': '#0F4C5C', 'name': 'Teal Blue', 'percentage': 100}],
        }
        for occ in ('casual', 'regular'):
            specs = _build_outfit_concept_specs(panjabi_analysis, [], occasion=occ)
            self.assertEqual(len(specs), 3)
            titles = ' | '.join(sp['title'].lower() for sp in specs)
            self.assertIn('peshawari', titles)
            self.assertIn('kolhapuri', titles)
            self.assertIn('loafer', titles)
            self.assertNotIn('sneaker', titles)
            self.assertNotIn('runner', titles)
            for sp in specs:
                self.assertIn('pure plain solid white background', sp['prompt'])
                self.assertNotIn('panjabi', sp['prompt'].lower())
                self.assertNotIn('sneaker', sp['prompt'].lower())

        # 4) Panjabi + casual recommendations exclude sneakers/keds and keep loafers / leather slip-ons
        buf = io.BytesIO()
        Image.new('RGB', (64, 64), color=(15, 76, 92)).save(buf, format='JPEG')
        fake_b64 = base64.b64encode(buf.getvalue()).decode('ascii')
        mock_cf_resp = MagicMock()
        mock_cf_resp.status_code = 200
        mock_cf_resp.json.return_value = {'success': True, 'result': {'image': fake_b64}}

        concepts_dir = os.path.join(self.app.static_folder, 'uploads', 'ai_concepts')
        created_urls = []
        try:
            with patch('app.cloudflare_ai_service.get_cloudflare_account_id', return_value='acc-test'), \
                 patch('app.cloudflare_ai_service.get_cloudflare_api_token', return_value='tok-test'), \
                 patch('app.cloudflare_ai_service.requests.post', return_value=mock_cf_resp):
                gen_resp = self.client.post('/api/outfit/generate-shoe-concepts', json={'occasion': 'casual', 'force_refresh': True})
            self.assertEqual(gen_resp.status_code, 200)
            concepts = gen_resp.get_json()['concepts']
            created_urls = [c['image_url'] for c in concepts]
            self.assertIn('Peshawari', concepts[0]['title'])

            reco_resp = self.client.get('/recommendations?occasion=casual')
            self.assertEqual(reco_resp.status_code, 200)
            reco_grid = reco_resp.data.decode('utf-8').split('<div class="reco-grid">', 1)[1]
            self.assertNotIn('Urban Runner', reco_grid)
            self.assertNotIn('Air Jordan 1', reco_grid)
            self.assertNotIn('vans snickers', reco_grid)
            self.assertNotIn('Mono Classic', reco_grid)
        finally:
            for url in created_urls:
                p = os.path.join(concepts_dir, os.path.basename(url))
                if os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass


if __name__ == '__main__':
    unittest.main()

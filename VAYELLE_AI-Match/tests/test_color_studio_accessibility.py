"""
Automated verification tests for Color Studio stacked tools bars and
Accessible Mode (Deuteranopia Safe, Protanopia Safe, Tritanopia Safe, Achromatopsia Safe).
"""

import unittest
from unittest.mock import patch, MagicMock
from app import create_app
from app.color_service import get_accessible_palette


class TestColorStudioAccessibilityFeatures(unittest.TestCase):

    def setUp(self):
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def test_colors_page_stacked_bars_and_accessible_mode(self):
        resp = self.client.get('/colors')
        self.assertEqual(resp.status_code, 200)
        html = resp.data.decode('utf-8')

        # Stacked action bars (one over another)
        self.assertIn('id="curated-tools-bar"', html)
        self.assertIn('Click here to explore curated color suggestions', html)
        self.assertIn('id="accessibility-tools-bar"', html)
        self.assertIn('Check the accessibility', html)
        self.assertLess(html.index('id="curated-tools-bar"'), html.index('id="accessibility-tools-bar"'))

        # Original Curated & Contrast sections preserved below their respective bars, hidden initially
        self.assertIn('id="section-curated-suggestions" class="studio-panel" style="display:none;', html)
        self.assertIn('Curated Shoe Color Suggestions', html)
        self.assertIn('id="section-contrast-checker" class="contrast-box" style="display:none;', html)
        self.assertIn('Color Accessibility & Contrast Checker', html)

        # Accessible Mode UI with status & vision options, no Color API filler text
        self.assertIn('Accessible Mode', html)
        self.assertIn('id="cb-mode-status-badge"', html)
        self.assertIn('Deuteranopia Safe', html)
        self.assertIn('Protanopia Safe', html)
        self.assertIn('Tritanopia Safe', html)
        self.assertIn('Achromatopsia Safe', html)
        self.assertNotIn('The Color API', html)
        self.assertNotIn('Color API Verified', html)

    def test_accessible_palette_profiles_have_non_color_markers(self):
        for profile in ('deuteranopia', 'protanopia', 'tritanopia', 'achromatopsia'):
            data = get_accessible_palette('F36B38', profile=profile)
            self.assertEqual(data['profile'], profile)
            self.assertGreaterEqual(len(data['colors']), 6)
            icons = [c['icon'] for c in data['colors']]
            patterns = [c['pattern'] for c in data['colors']]
            self.assertEqual(len(icons), len(set(icons)), f"Icons must be unique in {profile}")
            self.assertEqual(len(patterns), len(set(patterns)), f"Patterns must be unique in {profile}")
            for swatch in data['colors']:
                self.assertTrue(swatch['hex'].startswith('#'))
                self.assertTrue(swatch['name'])
                self.assertTrue(swatch['pattern_label'])
                self.assertTrue(swatch['role_label'])
                self.assertIn(swatch['wcag_badge'], {'AAA', 'AA', 'AA Large', 'Accent'})

    def test_api_accessible_palette_endpoint(self):
        for profile in ('deuteranopia', 'protanopia', 'tritanopia', 'achromatopsia'):
            resp = self.client.get(f'/api/color/accessible-palette?hex=0072B2&profile={profile}')
            self.assertEqual(resp.status_code, 200)
            payload = resp.get_json()
            self.assertTrue(payload['success'])
            self.assertEqual(payload['data']['profile'], profile)
            self.assertGreaterEqual(len(payload['data']['colors']), 6)

    def test_accessible_palette_uses_color_api_when_available(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "hex": {"value": "#0072B2"},
            "name": {"value": "Deep Cerulean"},
            "rgb": {"r": 0, "g": 114, "b": 178, "value": "rgb(0, 114, 178)"},
            "hsl": {"h": 202, "s": 100, "l": 35, "value": "hsl(202, 100%, 35%)"},
            "contrast": {"value": "#ffffff"},
        }
        with patch('app.color_service.requests.get', return_value=mock_resp):
            resp = self.client.get('/api/color/accessible-palette?hex=0072B2&profile=deuteranopia')
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()['data']
            self.assertEqual(data['source'], 'api')
            self.assertEqual(data['colors'][0]['pattern'], 'solid')
            self.assertEqual(data['colors'][0]['icon'], '■')

    def test_other_pages_unchanged_and_healthy(self):
        for path in ('/', '/explore', '/studio', '/budget', '/size-guide'):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"{path} failed")


if __name__ == '__main__':
    unittest.main()

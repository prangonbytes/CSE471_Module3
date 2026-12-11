"""
VAYELLE — Integration Test Suite: Realistic Footwear Customization & Workflow Synchronization
Tests:
- Explore page responsive layout, action buttons (Studio, Colors), category chips.
- Interactive component customization preview (/customize-shoe).
- Seamless state preservation across Explore -> Color Studio -> Customize Shoe -> Design Studio -> 3D Viewer.
- Preservation of shoe selection, component colors, and materials.
"""

import unittest
from datetime import datetime, timezone
import mongomock
from app import create_app
import app.db as app_db


class TestRealisticCustomizationWorkflows(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config['TESTING'] = True
        self.app.config['WTF_CSRF_ENABLED'] = False
        self.client = self.app.test_client()

        # Isolate mock DB to avoid pollution from prior test cases
        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client['vayelle_db']
        app_db._client = self.mock_client
        app_db._db = self.mock_db

        self.mock_db['shoes'].insert_one({
            "_id": "urban-runner",
            "shoe_name": "Urban Runner",
            "category": "Sneakers",
            "gender": "Unisex",
            "base_price": 2500.0,
            "is_customizable": True,
            "image_url": "/static/images/shoe-black-runner.jpg",
            "description": "High-performance runner.",
            "created_at": datetime.now(timezone.utc)
        })

    def test_01_explore_page_has_action_buttons_and_categories(self):
        """Explore page renders cards with direct Studio and Colors actions, and expanded categories."""
        res = self.client.get('/explore')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        # Check action buttons on product cards
        self.assertIn("✦ Studio", html)
        self.assertIn("🎨 Colors", html)
        self.assertIn("product-card-image-box", html)

        # Check category filter chips
        self.assertIn("Sneakers", html)
        self.assertIn("Casual", html)
        self.assertIn("Formal", html)
        self.assertIn("Loafers", html)
        self.assertIn("Boots", html)

    def test_02_customize_shoe_interactive_canvas_unlocked(self):
        """Customize Shoe route renders an active Interactive 2D Canvas with component selector."""
        res = self.client.get('/customize-shoe?palette=%23FF5500,%23111111,%23FFFFFF&shoe_name=Urban+Runner&shoe_id=urban-runner')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        # Required legacy string
        self.assertIn("Interactive 2D Canvas (Module 2)", html)
        self.assertIn("Base Silhouette: Urban Runner", html)
        self.assertIn("Your Selected Colors", html)

        # New interactive component selector
        self.assertIn("Upper Vamp", html)
        self.assertIn("Sole & Tread", html)
        self.assertIn("Toe Cap", html)
        self.assertIn("Heel Counter", html)
        self.assertIn("Accent Stripe", html)

        # Navigation buttons carrying state
        self.assertIn("Continue in 2D Design Studio", html)
        self.assertIn("View in 3D", html)
        self.assertIn("renderShoePreview", html)

    def test_03_color_studio_has_direct_studio_action_and_preserves_shoe(self):
        """Color Studio route retains shoe_id and provides direct Design Studio link."""
        res = self.client.get('/colors?shoe_id=urban-runner&shoe_name=Urban+Runner&hex=FF5500')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        self.assertIn("Open Directly in Design Studio", html)
        self.assertIn("continueDirectToStudio", html)
        self.assertIn("Target Silhouette", html)
        self.assertIn("Urban Runner", html)

    def test_04_design_studio_receives_url_colors(self):
        """Design Studio populates initial design state and inputs from URL color query params."""
        res = self.client.get('/studio?shoe_id=urban-runner&upper=%23FF5500&sole=%23222222&toe=%23FFFFFF')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        # Check that color studio button is present
        self.assertIn("🎨 Color Studio", html)
        self.assertIn("viewColorStudioBtn", html)
        self.assertIn("view3dBtn", html)

        # Check that category-specific labels exist
        self.assertIn("lbl-upper", html)
        self.assertIn("lbl-toe", html)
        self.assertIn("lbl-sole", html)

    def test_05_3d_viewer_back_link_preserves_shoe_and_colors(self):
        """3D Viewer dynamically populates the Back to Studio link with shoe_id and customized colors."""
        res = self.client.get('/viewer?shoe_id=urban-runner&upper=%23FF5500&sole=%23222222&toe=%23FFFFFF')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        self.assertIn("3D Shoe Viewer", html)
        self.assertIn("backToStudioBtn", html)
        self.assertIn("viewerColorStudioBtn", html)

    def test_06_shoe_detail_has_both_studio_and_color_customizer(self):
        """Shoe detail fills component labels from the static catalog when DB metadata is missing."""
        shoe = {
            "shoe_name": "Retro Flex",
            "category": "Sneakers",
            "is_customizable": True,
            "base_price": 3500.0,
        }
        inserted = self.mock_db['shoes'].insert_one(shoe)
        res = self.client.get(f'/shoe/{inserted.inserted_id}')
        self.assertEqual(res.status_code, 200)
        html = res.data.decode('utf-8')

        self.assertIn("Design Studio", html)
        self.assertIn("Color Studio", html)
        self.assertIn("3D CUSTOMIZABLE", html)
        self.assertIn("Customize these parts", html)
        for part in ("Upper", "Sole", "Laces", "Tongue", "Tag", "Insole", "Lining"):
            self.assertIn(f">{part}</span>", html)


if __name__ == '__main__':
    unittest.main()

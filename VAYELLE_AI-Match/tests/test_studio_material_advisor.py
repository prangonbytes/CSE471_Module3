"""
Tests for Design Studio AI Material Advisor (customer preference box + Gemini API
suggesting MongoDB-backed materials based on budget and current shoe design).
"""

import json
import unittest
from unittest.mock import MagicMock, patch

import mongomock

from app import create_app
import app.db as app_db
from scripts.seed_materials_soles import BASELINE_MATERIALS, BASELINE_SOLES, seed_collection


class TestStudioMaterialAdvisor(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["vayelle_db"]
        self.orig_client = app_db._client
        self.orig_db = app_db._db
        self.orig_check = app_db.check_db_connection

        app_db._client = self.mock_client
        app_db._db = self.mock_db
        app_db.check_db_connection = lambda: (True, "Mock DB connected")

        seed_collection(self.mock_db["materials"], BASELINE_MATERIALS, "materials", dry_run=False)
        seed_collection(self.mock_db["soles"], BASELINE_SOLES, "soles", dry_run=False)

    def tearDown(self):
        app_db._client = self.orig_client
        app_db._db = self.orig_db
        app_db.check_db_connection = self.orig_check

    def test_01_studio_renders_preference_box_and_ai_controls(self):
        resp = self.client.get("/studio")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn('id="materialPrefInput"', html)
        self.assertIn('id="materialSuggestBtn"', html)
        self.assertIn('id="materialAiResults"', html)
        self.assertIn("/api/studio/suggest-materials", html)
        self.assertIn("requestAiMaterialSuggestions", html)

    def test_02_empty_preferences_and_invalid_budget_return_400(self):
        r_empty = self.client.post("/api/studio/suggest-materials", json={"preferences": "   "})
        self.assertEqual(r_empty.status_code, 400)
        self.assertFalse(r_empty.get_json()["success"])

        r_bad_budget = self.client.post(
            "/api/studio/suggest-materials",
            json={"preferences": "Breathable daily sneaker", "max_budget": -500},
        )
        self.assertEqual(r_bad_budget.status_code, 400)
        self.assertFalse(r_bad_budget.get_json()["success"])

    def test_03_missing_gemini_key_returns_503_without_fallback(self):
        with patch("app.gemini_service.get_gemini_api_key", return_value=""):
            resp = self.client.post(
                "/api/studio/suggest-materials",
                json={"preferences": "Lightweight breathable summer runner", "max_budget": 2700},
            )
        self.assertEqual(resp.status_code, 503)
        data = resp.get_json()
        self.assertFalse(data["success"])
        self.assertIn("GEMINI_API_KEY", data["error"])

    def test_04_mocked_gemini_returns_budget_and_design_validated_suggestions(self):
        gemini_payload = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps({
                                    "summary": "Mesh and Canvas keep your sneaker airy within your ৳2,700 budget.",
                                    "suggestions": [
                                        {
                                            "slug": "mesh",
                                            "match_score": 96,
                                            "reason": "Ultra-breathable weave that fits your navy runner and stays under ৳2,700.",
                                        },
                                        {
                                            "slug": "canvas",
                                            "match_score": 88,
                                            "reason": "Lightweight zero-extra-cost textile option with crisp casual texture.",
                                        },
                                        {
                                            "slug": "nonexistent-material",
                                            "match_score": 99,
                                            "reason": "Hallucinated slug should be filtered out.",
                                        },
                                    ],
                                })
                            }
                        ]
                    }
                }
            ]
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = gemini_payload

        with patch("app.gemini_service.get_gemini_api_key", return_value="test-key-placeholder"), \
             patch("app.gemini_service.requests.post", return_value=mock_resp) as mock_post:
            resp = self.client.post(
                "/api/studio/suggest-materials",
                json={
                    "preferences": "Breathable daily wear, light weight, easy summer comfort",
                    "max_budget": 2700,
                    "base_price": 2500,
                    "sole_cost": 0,
                    "shoe_id": "urban-runner",
                    "shoe_name": "Urban Runner",
                    "category": "sneaker",
                    "colors": {"upper": "#192841", "sole": "#FFFFFF"},
                    "current_material": "leather",
                    "current_sole": "flat",
                    "decos": [{"asset_name": "Rose Bloom"}],
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["source"], "gemini")
        self.assertEqual(data["budget_applied"], 2700.0)
        slugs = [s["slug"] for s in data["suggestions"]]
        self.assertEqual(slugs, ["mesh", "canvas"])
        self.assertTrue(all(s["within_budget"] for s in data["suggestions"]))
        self.assertEqual(data["suggestions"][0]["estimated_total"], 2600.0)

        sent_prompt = mock_post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        self.assertIn("Breathable daily wear", sent_prompt)
        self.assertIn("2700.0", sent_prompt)
        self.assertIn("#192841", sent_prompt)
        self.assertIn("Rose Bloom", sent_prompt)

    def test_05_malformed_gemini_response_returns_502_without_fake_data(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}

        with patch("app.gemini_service.get_gemini_api_key", return_value="test-key-placeholder"), \
             patch("app.gemini_service.requests.post", return_value=mock_resp):
            resp = self.client.post(
                "/api/studio/suggest-materials",
                json={"preferences": "Waterproof winter boot feel", "max_budget": 3200},
            )

        self.assertEqual(resp.status_code, 502)
        self.assertFalse(resp.get_json()["success"])


if __name__ == "__main__":
    unittest.main()

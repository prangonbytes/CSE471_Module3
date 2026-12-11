"""
Focused integration tests for Module 2 (Athoy):
Material and Sole Selection — MongoDB-to-Studio-to-Server-Pricing flow.
"""

import json
import unittest
from unittest.mock import patch

import mongomock
from bson import ObjectId

from app import create_app
import app.db as app_db
from scripts.seed_materials_soles import BASELINE_MATERIALS, BASELINE_SOLES, seed_collection


class TestMaterialSoleMongoDBIntegration(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

        self.mock_client = mongomock.MongoClient()
        self.mock_db = self.mock_client["vayelle_db"]
        app_db._client = self.mock_client
        app_db._db = self.mock_db

        self.user_id = str(ObjectId())
        self.mock_db["users"].insert_one({
            "_id": ObjectId(self.user_id),
            "name": "Athoy Tester",
            "email": "athoy@example.com",
            "role": "customer",
        })
        self.shoe_id = str(ObjectId())
        self.mock_db["shoes"].insert_one({
            "_id": ObjectId(self.shoe_id),
            "shoe_name": "Urban Runner",
            "category": "Sneakers",
            "gender": "Unisex",
            "base_price": 2500.0,
        })

    def _seed_defaults(self):
        seed_collection(self.mock_db["materials"], BASELINE_MATERIALS, "materials", dry_run=False)
        seed_collection(self.mock_db["soles"], BASELINE_SOLES, "soles", dry_run=False)

    def test_01_seed_is_idempotent_and_preserves_admin_edits(self):
        first = seed_collection(self.mock_db["materials"], BASELINE_MATERIALS, "materials", dry_run=False)
        self.assertEqual(first["inserted"], 5)
        self.assertEqual(first["existing"], 0)

        # Simulate admin updating suede price and availability
        self.mock_db["materials"].update_one(
            {"slug": "suede"},
            {"$set": {"extra_cost": 450.0, "available": False}},
        )

        second = seed_collection(self.mock_db["materials"], BASELINE_MATERIALS, "materials", dry_run=False)
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(second["existing"], 5)
        self.assertEqual(self.mock_db["materials"].count_documents({}), 5)

        suede = self.mock_db["materials"].find_one({"slug": "suede"})
        self.assertEqual(suede["extra_cost"], 450.0)
        self.assertFalse(suede["available"])

    def test_02_studio_renders_db_options_costs_and_unavailable_state(self):
        self._seed_defaults()
        self.mock_db["materials"].update_one(
            {"slug": "suede"},
            {"$set": {"extra_cost": 999.0, "available": False}},
        )
        self.mock_db["soles"].update_one(
            {"slug": "platform"},
            {"$set": {"extra_cost": 777.0, "is_active": False}},
        )

        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            res = self.client.get(f"/studio?shoe_id={self.shoe_id}")

        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("STUDIO_MATERIALS", html)
        self.assertIn("STUDIO_SOLES", html)
        self.assertIn("+৳999", html)
        self.assertIn("+৳777", html)
        self.assertIn("(Unavailable)", html)
        self.assertIn('data-mid="suede"', html)
        self.assertIn('data-sid="platform"', html)

    def test_03_studio_shows_empty_and_error_states_without_hardcoded_fallback(self):
        # Empty collections
        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            res_empty = self.client.get(f"/studio?shoe_id={self.shoe_id}")
        self.assertEqual(res_empty.status_code, 200)
        html_empty = res_empty.get_data(as_text=True)
        self.assertIn('id="materialsEmptyState"', html_empty)
        self.assertIn('id="solesEmptyState"', html_empty)
        self.assertNotIn('data-mid="suede"', html_empty)
        self.assertNotIn('data-sid="platform"', html_empty)

        # DB offline
        with patch("app.db.check_db_connection", return_value=(False, "Connection refused")):
            res_err = self.client.get(f"/studio?shoe_id={self.shoe_id}")
        self.assertEqual(res_err.status_code, 200)
        html_err = res_err.get_data(as_text=True)
        self.assertIn("Database connection unavailable", html_err)
        self.assertNotIn('data-mid="suede"', html_err)

    def test_04_price_calculate_uses_mongodb_and_blocks_spoofing(self):
        self._seed_defaults()
        self.mock_db["materials"].update_one({"slug": "suede"}, {"$set": {"extra_cost": 350.0}})
        self.mock_db["soles"].update_one({"slug": "platform"}, {"$set": {"extra_cost": 450.0}})

        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            # Spoofed material_cost=0 and sole_cost=0 must be ignored
            res = self.client.post(
                "/api/price/calculate",
                data=json.dumps({
                    "shoe_id": self.shoe_id,
                    "base_price": 2500,
                    "material": "suede",
                    "sole": "platform",
                    "material_cost": 0,
                    "sole_cost": 0,
                    "deco_count": 2,
                }),
                content_type="application/json",
            )

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["material_cost"], 350.0)
        self.assertEqual(data["sole_cost"], 450.0)
        self.assertEqual(data["decoration_cost"], 300.0)
        self.assertEqual(data["total_price"], 3600.0)

    def test_05_price_calculate_rejects_unavailable_inactive_and_unknown(self):
        self._seed_defaults()
        self.mock_db["materials"].update_one({"slug": "synthetic"}, {"$set": {"available": False}})
        self.mock_db["soles"].update_one({"slug": "wedge"}, {"$set": {"is_active": False}})

        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            r_unavail = self.client.post(
                "/api/price/calculate",
                json={"base_price": 2500, "material": "synthetic", "sole": "flat"},
            )
            r_inactive = self.client.post(
                "/api/price/calculate",
                json={"base_price": 2500, "material": "mesh", "sole": "wedge"},
            )
            r_unknown = self.client.post(
                "/api/price/calculate",
                json={"base_price": 2500, "material": "dragonscale", "sole": "flat"},
            )

        self.assertEqual(r_unavail.status_code, 400)
        self.assertFalse(r_unavail.get_json()["success"])
        self.assertEqual(r_inactive.status_code, 400)
        self.assertFalse(r_inactive.get_json()["success"])
        self.assertEqual(r_unknown.status_code, 400)
        self.assertFalse(r_unknown.get_json()["success"])

    def test_06_cart_add_validates_and_prices_from_mongodb(self):
        self._seed_defaults()
        self.mock_db["materials"].update_one({"slug": "suede"}, {"$set": {"extra_cost": 500.0}})
        self.mock_db["soles"].update_one({"slug": "chunky"}, {"$set": {"extra_cost": 600.0}})

        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            res = self.client.post(
                "/cart/add",
                json={
                    "shoe_id": self.shoe_id,
                    "shoe_name": "Urban Runner",
                    "material": "suede",
                    "sole": "chunky",
                    "shoe_size_eu": 42,
                    "quantity": 1,
                    "decos": [],
                },
            )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["success"])
        # 2500 + 500 + 600 = 3600
        self.assertEqual(body["cart_item"]["total"], 3600.0)

    def test_07_design_save_preserves_material_and_sole(self):
        with self.client.session_transaction() as sess:
            sess["user_id"] = self.user_id
            sess["user_name"] = "Athoy Tester"
            sess["user_email"] = "athoy@example.com"
            sess["role"] = "customer"

        with patch("app.db.check_db_connection", return_value=(True, "ok")):
            res = self.client.post(
                "/api/designs/save",
                json={
                    "design_name": "Athoy Mongo Design",
                    "shoe_id": self.shoe_id,
                    "shoe_name": "Urban Runner",
                    "design_state": {"material": "suede", "sole": "platform", "colors": {"upper": "#111111"}},
                    "estimated_price": 3000,
                },
            )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        saved = self.mock_db["saved_designs"].find_one({"_id": ObjectId(data["design_id"])})
        self.assertEqual(saved["design_state"]["material"], "suede")
        self.assertEqual(saved["design_state"]["sole"], "platform")


if __name__ == "__main__":
    unittest.main()

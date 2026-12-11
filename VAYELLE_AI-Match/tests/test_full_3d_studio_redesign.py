"""Tests for VAYELLE Premium Full 3D Studio Redesign & Interactive Customization."""

import json
import unittest
from pathlib import Path

import mongomock
from bson import ObjectId

from app import create_app
from app import db as app_db
from scripts.seed_materials_soles import BASELINE_MATERIALS, BASELINE_SOLES, seed_collection

REPO_ROOT = Path(__file__).resolve().parents[1]
SOLES_DIR = REPO_ROOT / "app" / "static" / "models" / "soles"
EXPECTED_SOLE_SLUGS = ("flat", "platform", "chunky", "runner", "wedge")


class TestFull3DStudioRedesign(unittest.TestCase):
    def setUp(self):
        self.orig_get_db = app_db.get_db
        self.orig_check = app_db.check_db_connection
        self.client_db = mongomock.MongoClient()
        self.mock_db = self.client_db["vayelle_test_full_3d"]
        seed_collection(self.mock_db["materials"], BASELINE_MATERIALS, "materials", dry_run=False)
        seed_collection(self.mock_db["soles"], BASELINE_SOLES, "soles", dry_run=False)
        app_db.get_db = lambda: self.mock_db
        app_db.check_db_connection = lambda force=False: (True, None)

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        app_db.get_db = self.orig_get_db
        app_db.check_db_connection = self.orig_check

    def test_01_five_sole_glbs_previews_and_manifest_match_slugs(self):
        manifest_path = SOLES_DIR / "manifest.json"
        self.assertTrue(manifest_path.exists(), "soles/manifest.json missing")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest.get("soles", [])
        self.assertEqual(len(entries), 5)

        slugs = [e["slug"] for e in entries]
        for slug in EXPECTED_SOLE_SLUGS:
            self.assertIn(slug, slugs)
            self.assertTrue((SOLES_DIR / f"{slug}.glb").exists(), f"Missing sole GLB: {slug}.glb")
            self.assertGreater((SOLES_DIR / f"{slug}.glb").stat().st_size, 20000)
            self.assertTrue((SOLES_DIR / "sources" / f"{slug}.blend").exists(), f"Missing .blend: {slug}.blend")
            self.assertTrue((SOLES_DIR / "previews" / f"{slug}.png").exists(), f"Missing preview PNG: {slug}.png")

    def test_02_viewer_route_loads_modular_assets_and_preserves_legacy_hooks(self):
        res = self.client.get("/viewer?shoe_id=vayelle-runner")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)

        for token in (
            "full_3d_studio.css",
            "vayelle_3d_environments.js",
            "vayelle_3d_materials.js",
            "vayelle_3d_soles.js",
            "vayelle_3d_history.js",
            "vayelle_assembly.js",
            "vayelle_3d_decos.js",
            "vayelle_deco_sync.js",
            "vayelle_customizer_state.js",
            "3D Shoe Viewer",
            "Explode Shoe",
            "3D Decos",
            "3D Soles Collection",
        ):
            self.assertIn(token, html, f"Expected token missing from /viewer: {token}")

        self.assertNotIn("ðŸ", html)
        self.assertNotIn("â€”", html)

    def test_03_viewer_injects_mongodb_material_and_sole_options(self):
        res = self.client.get("/viewer?shoe_id=cloud-street")
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn("SERVER_MATERIALS", html)
        self.assertIn("SERVER_SOLES", html)
        self.assertIn("Chunky (Lugged)", html)
        self.assertIn("vayelle-heel", html)

    def test_04_save_and_reload_full_3d_customization_state(self):
        uid = str(ObjectId())
        self.mock_db["users"].insert_one({
            "_id": ObjectId(uid),
            "name": "Studio Tester",
            "email": "studio3d@example.com",
            "role": "customer",
        })
        with self.client.session_transaction() as sess:
            sess["user_id"] = uid

        payload = {
            "design_name": "Full 3D Runner Custom",
            "shoe_id": "vayelle-runner",
            "shoe_name": "VAYELLE Runner",
            "component_colors": {"Main_Body": "#112233", "Sole": "#D4AF37"},
            "design_state": {
                "component_colors": {"Main_Body": "#112233", "Sole": "#D4AF37"},
                "material": "leather",
                "sole": "chunky",
                "attached_sole": "chunky",
                "part_materials": {
                    "Main_Body": {"material": "leather", "texture": "pebbled_grain"}
                },
                "environment": "dark_luxury",
                "decos": [
                    {
                        "id": "deco_1",
                        "asset_id": "logo_nike_3d",
                        "layer_type": "physical_3d",
                        "product_id": "vayelle-runner",
                        "scale": 1.0,
                        "rotation": 0,
                        "finish": "gold",
                        "visible": True,
                    }
                ],
            },
        }
        save_res = self.client.post("/api/designs/save", json=payload)
        self.assertEqual(save_res.status_code, 200)
        save_data = save_res.get_json()
        self.assertTrue(save_data["success"])
        design_id = save_data["design_id"]

        get_res = self.client.get(f"/api/designs/{design_id}")
        self.assertEqual(get_res.status_code, 200)
        ds = get_res.get_json()["design"]["design_state"]
        self.assertEqual(ds["attached_sole"], "chunky")
        self.assertEqual(ds["environment"], "dark_luxury")
        self.assertEqual(ds["part_materials"]["Main_Body"]["texture"], "pebbled_grain")
        self.assertEqual(ds["decos"][0]["asset_id"], "logo_nike_3d")


if __name__ == "__main__":
    unittest.main()

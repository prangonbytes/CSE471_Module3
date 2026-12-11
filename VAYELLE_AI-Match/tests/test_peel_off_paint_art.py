"""Tests for VAYELLE Peel-off Material & Paint Art Customization System."""

import json
import subprocess
import unittest
from pathlib import Path

import mongomock
from bson import ObjectId

from app import create_app
from app import db as app_db
from scripts.seed_materials_soles import BASELINE_MATERIALS, BASELINE_SOLES, seed_collection

REPO_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = REPO_ROOT / "app" / "static" / "models"
BACKUP_DIR = MODELS_DIR / "backups" / "pre_peel_off"
BLEND_DIR = MODELS_DIR / "blender_sources"
ASSETS_DIR = REPO_ROOT / "app" / "static" / "peel_off_paint"

PEEL_SLUGS = (
    "comet-terracotta-cutout",
    "indigo-botanical-weave",
    "bauhaus-geo-patch",
    "ink-contour-topo",
    "sunset-terrazzo-skin",
    "emerald-velvet-damask",
    "kinetic-grid-mesh",
    "floral-washed-denim",
)

PAINT_SLUGS = (
    "pop-cartoon-splash",
    "neon-botanical-bloom",
    "street-graffiti-burst",
    "pastel-doodle-party",
    "watercolor-prism-wash",
    "tropical-hibiscus-mural",
    "retro-comic-halftone",
    "cosmic-swirl-ink",
)


class TestPeelOffAndPaintArt(unittest.TestCase):
    def setUp(self):
        self.orig_get_db = app_db.get_db
        self.orig_check = app_db.check_db_connection
        self.client_db = mongomock.MongoClient()
        self.mock_db = self.client_db["vayelle_test_peel_paint"]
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

    def test_01_four_selected_models_backups_and_blend_sources_exist(self):
        expected_glbs = (
            MODELS_DIR / "sneaker" / "ctar0403_shoe.glb",
            MODELS_DIR / "sneaker" / "natali_pp_model.glb",
            MODELS_DIR / "imported" / "air_jordan_1.glb",
            MODELS_DIR / "customizer_shoe.glb",
        )
        expected_backups = (
            BACKUP_DIR / "ctar0403_shoe.glb",
            BACKUP_DIR / "natali_pp_model.glb",
            BACKUP_DIR / "air_jordan_1.glb",
            BACKUP_DIR / "customizer_shoe.glb",
        )
        expected_blends = (
            BLEND_DIR / "vayelle_runner_peel_off.blend",
            BLEND_DIR / "cloud_street_peel_off.blend",
            BLEND_DIR / "air_jordan_1_peel_off.blend",
            BLEND_DIR / "vayelle_atelier_editable.blend",
        )
        for path in expected_glbs + expected_backups + expected_blends:
            self.assertTrue(path.exists(), f"Missing model asset: {path}")
            self.assertGreater(path.stat().st_size, 50000, f"Asset too small: {path}")

        # Verify customizer_shoe.glb GLTF JSON header lists all 5 PEEL_OFF_* meshes
        raw = (MODELS_DIR / "customizer_shoe.glb").read_bytes()
        self.assertEqual(raw[:4], b"glTF")
        for mesh_name in (
            b"PEEL_OFF_Sides",
            b"PEEL_OFF_Front",
            b"PEEL_OFF_Back",
            b"PEEL_OFF_Middle_back",
            b"PEEL_OFF_Cube004_1",
        ):
            self.assertIn(mesh_name, raw, f"Missing {mesh_name!r} in customizer_shoe.glb")

    def test_02_peel_off_and_paint_art_png_libraries_valid(self):
        for slug in PEEL_SLUGS:
            for suffix in ("", "_thumb"):
                p = ASSETS_DIR / "peel_off" / f"{slug}{suffix}.png"
                self.assertTrue(p.exists(), f"Missing peel-off asset: {p}")
                self.assertEqual(p.read_bytes()[:4], b"\x89PNG", f"Invalid PNG header: {p}")
        for slug in PAINT_SLUGS:
            for suffix in ("", "_thumb"):
                p = ASSETS_DIR / "paint_art" / f"{slug}{suffix}.png"
                self.assertTrue(p.exists(), f"Missing paint art asset: {p}")
                self.assertEqual(p.read_bytes()[:4], b"\x89PNG", f"Invalid PNG header: {p}")

    def test_03_dedicated_peel_off_navigation_and_studio_separation(self):
        # 1. Dedicated /peel-off gallery renders only the 4 compatible sneakers + main navbar order
        gal_res = self.client.get("/peel-off")
        self.assertEqual(gal_res.status_code, 200)
        gal_html = gal_res.get_data(as_text=True)
        idx_studio = gal_html.find("Design Studio")
        idx_peel = gal_html.find(">Peel-off<")
        idx_color = gal_html.find("Color Studio")
        self.assertGreater(idx_studio, 0)
        self.assertGreater(idx_peel, idx_studio)
        self.assertGreater(idx_color, idx_peel)
        gallery_section = gal_html.split('id="peelOffGalleryGrid"', 1)[1].split("</main>", 1)[0]
        self.assertEqual(gallery_section.count("data-peel-shoe-id="), 4)
        for name in ("VAYELLE Runner", "Cloud Street", "Air Jordan 1", "VAYELLE Atelier"):
            self.assertIn(name, gallery_section)
        self.assertNotIn("VAYELLE Heel", gallery_section)
        self.assertNotIn("VAYELLE Court", gallery_section)

        # 2. Dedicated /peel-off/<shoe_id> workspace for all 4 compatible sneakers
        for shoe_id in ("vayelle-runner", "cloud-street", "imported-air_jordan_1", "vayelle-atelier"):
            res = self.client.get(f"/peel-off/{shoe_id}")
            self.assertEqual(res.status_code, 200)
            html = res.get_data(as_text=True)
            self.assertIn("vayelle_peel_paint.js", html)
            self.assertIn("PEEL-OFF &amp; PAINT ART STUDIO", html)
            self.assertIn("A. Peel-off Material", html)
            self.assertIn("B. Paint Art", html)
            self.assertIn("const PEEL_OFF_WORKSPACE = true;", html)

            # Viewer in dedicated Peel-off workspace shows Peel-off rail & Before/After button
            vres = self.client.get(f"/viewer?shoe_id={shoe_id}&workspace=peel_off&tab=peel_paint")
            self.assertEqual(vres.status_code, 200)
            vhtml = vres.get_data(as_text=True)
            self.assertIn("vayelle_peel_paint.js", vhtml)
            self.assertIn("A. Peel-off Material", vhtml)
            self.assertIn("B. Paint Art", vhtml)
            self.assertIn("Before / After", vhtml)
            self.assertNotIn('id="viewerPeelPaintRailBtn" data-tab="peel_paint" onclick="switchStudioTab(\'peel_paint\')" style="display:none;"', vhtml)

        # 3. Unsupported model on /peel-off/<shoe_id> redirects cleanly to /peel-off gallery
        unsup_peel = self.client.get("/peel-off/vayelle-heel", follow_redirects=False)
        self.assertEqual(unsup_peel.status_code, 302)
        self.assertIn("/peel-off", unsup_peel.headers.get("Location", ""))

        # 4. Regular /studio keeps existing customization intact and hides Peel-off/Paint Art controls
        for shoe_id in ("vayelle-runner", "vayelle-heel"):
            sres = self.client.get(f"/studio?shoe_id={shoe_id}")
            self.assertEqual(sres.status_code, 200)
            shtml = sres.get_data(as_text=True)
            self.assertNotIn("studioPeelPaintSection", shtml)
            self.assertNotIn("PEEL-OFF &amp; PAINT ART STUDIO", shtml)
            self.assertIn("materialSection", shtml)
            self.assertIn("soleSection", shtml)
            self.assertIn("legacyColorControls", shtml)

        # 5. Plain /viewer (entered from ordinary Design Studio) hides Peel-off rail & Before/After controls
        plain_vres = self.client.get("/viewer?shoe_id=vayelle-runner")
        self.assertEqual(plain_vres.status_code, 200)
        plain_vhtml = plain_vres.get_data(as_text=True)
        self.assertIn('id="viewerPeelPaintRailBtn"', plain_vhtml)
        self.assertIn('id="viewerPeelPaintRailBtn" data-tab="peel_paint" onclick="switchStudioTab(\'peel_paint\')" style="display:none;"', plain_vhtml)
        self.assertIn('id="btn-compare-before-after" onclick="openViewerPeelPaintCompare()" title="Side-by-side Original vs Customized comparison" style="display:none;"', plain_vhtml)

    def test_04_save_and_reload_peel_off_and_paint_art_additively(self):
        uid = str(ObjectId())
        self.mock_db["users"].insert_one({
            "_id": ObjectId(uid),
            "name": "Peel Paint Tester",
            "email": "peelpaint@example.com",
            "role": "customer",
        })
        with self.client.session_transaction() as sess:
            sess["user_id"] = uid

        payload = {
            "design_name": "Comet & Pop Art Runner",
            "shoe_id": "vayelle-runner",
            "shoe_name": "VAYELLE Runner",
            "component_colors": {"Main_Body": "#FFFFFF", "Sole": "#1A1A1A"},
            "design_state": {
                "component_colors": {"Main_Body": "#FFFFFF", "Sole": "#1A1A1A"},
                "material": "mesh",
                "sole": "flat",
                "peel_off": {
                    "Side_Panel_Outer": "comet-terracotta-cutout",
                    "Heel_Counter": "bauhaus-geo-patch",
                },
                "paint_art": {
                    "Toe_Cap": "pop-cartoon-splash",
                    "Upper_Body": "neon-botanical-bloom",
                },
                "decos": [],
            },
        }
        save_res = self.client.post("/api/designs/save", json=payload)
        self.assertEqual(save_res.status_code, 200)
        design_id = save_res.get_json()["design_id"]

        get_res = self.client.get(f"/api/designs/{design_id}")
        self.assertEqual(get_res.status_code, 200)
        ds = get_res.get_json()["design"]["design_state"]
        self.assertEqual(ds["peel_off"]["Side_Panel_Outer"], "comet-terracotta-cutout")
        self.assertEqual(ds["peel_off"]["Heel_Counter"], "bauhaus-geo-patch")
        self.assertEqual(ds["paint_art"]["Toe_Cap"], "pop-cartoon-splash")
        self.assertEqual(ds["paint_art"]["Upper_Body"], "neon-botanical-bloom")

        studio_res = self.client.get(f"/studio?design_id={design_id}")
        self.assertEqual(studio_res.status_code, 200)
        studio_html = studio_res.get_data(as_text=True)
        self.assertIn("comet-terracotta-cutout", studio_html)
        self.assertIn("pop-cartoon-splash", studio_html)

    def test_05_legacy_saved_design_backward_compatibility(self):
        uid = str(ObjectId())
        self.mock_db["users"].insert_one({
            "_id": ObjectId(uid),
            "name": "Legacy Tester",
            "email": "legacy@example.com",
            "role": "customer",
        })
        legacy_id = self.mock_db["saved_designs"].insert_one({
            "user_id": uid,
            "design_name": "Legacy Runner",
            "shoe_id": "vayelle-runner",
            "shoe_name": "VAYELLE Runner",
            "design_state": {
                "colors": {"upper": "#E55B3C", "sole": "#111111"},
                "material": "leather",
                "sole": "flat",
            },
        }).inserted_id

        res = self.client.get(f"/studio?design_id={legacy_id}")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Legacy Runner", res.get_data(as_text=True))

    def test_06_node_js_module_logic_and_compatibility(self):
        script = (
            "const fs=require('fs'), vm=require('vm');"
            "const ctx={window:null, globalThis:null, console}; ctx.window=ctx; ctx.globalThis=ctx;"
            "vm.runInNewContext(fs.readFileSync('app/static/js/vayelle_customizer_state.js','utf8'), ctx);"
            "vm.runInNewContext(fs.readFileSync('app/static/js/vayelle_peel_paint.js','utf8'), ctx);"
            "const pp=ctx.VayellePeelPaint, st=ctx.VayelleState;"
            "if(!pp.isSupported('vayelle-runner')) throw new Error('vayelle-runner unsupported');"
            "if(!pp.isSupported('urban-runner')) throw new Error('urban-runner alias unsupported');"
            "if(!pp.isSupported('cloud-street')) throw new Error('cloud-street unsupported');"
            "if(!pp.isSupported('imported-air_jordan_1')) throw new Error('air_jordan_1 unsupported');"
            "if(!pp.isSupported('vayelle-atelier')) throw new Error('vayelle-atelier unsupported');"
            "if(pp.isSupported('vayelle-heel')) throw new Error('heel should not be supported');"
            "if(pp.isSupported('vayelle-court')) throw new Error('court should not be supported');"
            "st.setPanelPeelOff('Side_Panel_Outer','comet-terracotta-cutout');"
            "st.setPanelPaintArt('Toe_Cap','pop-cartoon-splash');"
            "const ser=JSON.parse(st.serialize());"
            "if(ser.peelOff.Side_Panel_Outer!=='comet-terracotta-cutout') throw new Error('serialize peelOff failed');"
            "if(ser.paintArt.Toe_Cap!=='pop-cartoon-splash') throw new Error('serialize paintArt failed');"
            "console.log('NODE_MODULE_OK');"
        )
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("NODE_MODULE_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()

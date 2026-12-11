"""
VAYELLE — Unified 2D/3D Decoration System, Brand Logos & Smart Compatibility Tests.
"""

import json
import os
import unittest
import mongomock
from bson import ObjectId

from app import create_app
import app.db as app_db

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
STATIC_DIR = os.path.join(BASE_DIR, 'app', 'static')


class TestUnifiedDecoSystem(unittest.TestCase):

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
        app_db.check_db_connection = lambda: (True, 'Mock DB connected')

    def tearDown(self):
        app_db._client = self.orig_client
        app_db._db = self.orig_db
        app_db.check_db_connection = self.orig_check

    def test_01_shoes_zip_staged_manifest_and_original_intact(self):
        staged_dir = os.path.join(BASE_DIR, 'scratch', 'shoes_zip_staged')
        manifest_path = os.path.join(staged_dir, 'zip_inspection_manifest.json')
        self.assertTrue(os.path.isfile(manifest_path))
        with open(manifest_path, encoding='utf-8') as fh:
            data = json.load(fh)
        entries = data.get('files', data if isinstance(data, list) else [])
        self.assertEqual(len(entries), 26)

    def test_02_manifest_v2_18_decos_previews_and_brand_logos(self):
        manifest_path = os.path.join(STATIC_DIR, 'models', 'decorations', 'manifest.json')
        with open(manifest_path, encoding='utf-8') as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest.get('version'), 2)
        items = manifest.get('decorations', [])
        self.assertEqual(len(items), 18)

        for item in items:
            self.assertTrue(item.get('compatibility'), f"Missing compatibility on {item['id']}")
            glb_rel = item['glb_url'].lstrip('/').replace('static/', '', 1)
            prev_rel = item['preview_2d_url'].lstrip('/').replace('static/', '', 1)
            self.assertTrue(os.path.isfile(os.path.join(STATIC_DIR, glb_rel)), f"Missing GLB {glb_rel}")
            self.assertTrue(os.path.isfile(os.path.join(STATIC_DIR, prev_rel)), f"Missing 2D preview {prev_rel}")

        for slug in ('nike', 'adidas', 'puma'):
            svg_path = os.path.join(STATIC_DIR, 'designs', 'logos', f'{slug}.svg')
            self.assertTrue(os.path.isfile(svg_path))
            with open(svg_path, encoding='utf-8') as fh:
                self.assertIn('<svg', fh.read().lower())

    def test_03_smart_compatibility_rules_in_manifest(self):
        manifest_path = os.path.join(STATIC_DIR, 'models', 'decorations', 'manifest.json')
        with open(manifest_path, encoding='utf-8') as fh:
            by_id = {d['id']: d for d in json.load(fh)['decorations']}

        # Men's sneaker: Nike/Adidas/Puma allowed; bridal zardozi/bows/pearls excluded
        for logo_id in ('logo_nike_3d', 'logo_adidas_3d', 'logo_puma_3d', 'triple_stripe_3d'):
            self.assertIn('men_sneakers', by_id[logo_id]['compatibility'])
        for bridal_id in ('zardozi_medallion', 'pearl_rosette', 'satin_ribbon_bow_3d', 'crystal_heel_wing_3d'):
            self.assertNotIn('men_sneakers', by_id[bridal_id]['compatibility'])
            self.assertNotIn('men_loafers_formal', by_id[bridal_id]['compatibility'])
            self.assertIn('women_heels', by_id[bridal_id]['compatibility'])

        # Men's loafer: horsebit & formal keeper allowed; athletic brand logos excluded
        self.assertIn('men_loafers_formal', by_id['loafer_horsebit_buckle_3d']['compatibility'])
        self.assertIn('men_loafers_formal', by_id['formal_tassel_crest_3d']['compatibility'])
        for logo_id in ('logo_nike_3d', 'logo_adidas_3d', 'logo_puma_3d'):
            self.assertNotIn('men_loafers_formal', by_id[logo_id]['compatibility'])
            self.assertNotIn('women_heels', by_id[logo_id]['compatibility'])

    def test_04_studio_viewer_and_design_save_preserve_physical_3d_decos(self):
        studio_res = self.client.get('/studio?shoe_id=vayelle-runner')
        viewer_res = self.client.get('/viewer?shoe_id=vayelle-runner')
        self.assertEqual(studio_res.status_code, 200)
        self.assertEqual(viewer_res.status_code, 200)
        studio_html = studio_res.get_data(as_text=True)
        viewer_html = viewer_res.get_data(as_text=True)
        for js in ('vayelle_deco_sync.js', 'vayelle_3d_decos.js', 'vayelle_customizer_state.js'):
            self.assertIn(js, studio_html)
            self.assertIn(js, viewer_html)

        uid = str(ObjectId())
        self.mock_db['users'].insert_one({'_id': ObjectId(uid), 'name': 'Tester', 'email': 't@example.com', 'role': 'customer'})
        with self.client.session_transaction() as sess:
            sess['user_id'] = uid
            sess['user_name'] = 'Tester'
            sess['user_email'] = 't@example.com'
            sess['role'] = 'customer'

        deco_record = {
            'id': 'p3d_test_nike',
            'layer_type': 'physical_3d',
            'item_id': 'logo_nike_3d',
            'asset_id': 'logo_nike_3d',
            'name': 'Nike Swoosh 3D Emblem',
            'category': 'logos',
            'product_id': 'vayelle-runner',
            'target_mesh': 'Side_Panel_Outer',
            'zone': 'outer_side',
            'local_anchor': [0.1, 0.2, 0.3],
            'local_normal': [0, 0, 1],
            'scale': 1.25,
            'rotation': 15,
            'finish': 'gold',
            'visible': True,
        }
        save_res = self.client.post('/api/designs/save', json={
            'design_name': 'Unified 3D Test',
            'shoe_id': 'vayelle-runner',
            'shoe_name': 'VAYELLE Runner',
            'design_state': {'colors': {'upper': '#FFFFFF'}, 'decos': [deco_record]},
            'estimated_price': 2650,
        })
        self.assertEqual(save_res.status_code, 200)
        did = save_res.get_json()['design_id']

        get_res = self.client.get(f'/api/designs/{did}')
        self.assertEqual(get_res.status_code, 200)
        loaded_decos = get_res.get_json()['design']['design_state']['decos']
        self.assertEqual(len(loaded_decos), 1)
        self.assertEqual(loaded_decos[0]['id'], 'p3d_test_nike')
        self.assertEqual(loaded_decos[0]['layer_type'], 'physical_3d')
        self.assertEqual(loaded_decos[0]['scale'], 1.25)


if __name__ == '__main__':
    unittest.main()

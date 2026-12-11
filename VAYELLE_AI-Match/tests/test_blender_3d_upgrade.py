"""
VAYELLE — Verification Tests for Blender 5.3.1 3D Shoe Upgrade, Physical 3D Decorations,
Assembly Mode, and Upgraded Live 3D Viewer.
"""

import json
import os
import unittest
from app import create_app

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
STATIC_DIR = os.path.join(BASE_DIR, 'app', 'static')


class TestBlender3DUpgrade(unittest.TestCase):

    def test_01_upgraded_shoe_glbs_and_blender_sources_exist(self):
        glbs = [
            'models/sneaker/ctar0403_shoe.glb',
            'models/sneaker/natali_pp_model.glb',
            'models/heel/clover_heel.glb',
            'models/imported/air_jordan_1.glb',
        ]
        blends = [
            'models/blender_sources/vayelle_runner_editable.blend',
            'models/blender_sources/cloud_street_editable.blend',
            'models/blender_sources/vayelle_heel_editable.blend',
            'models/blender_sources/air_jordan_1_editable.blend',
        ]
        for rel in glbs + blends:
            full = os.path.join(STATIC_DIR, rel)
            self.assertTrue(os.path.isfile(full), f'Missing {rel}')
            self.assertGreater(os.path.getsize(full), 100_000, f'Too small: {rel}')
        for rel in glbs:
            with open(os.path.join(STATIC_DIR, rel), 'rb') as fh:
                self.assertEqual(fh.read(4), b'glTF', f'Invalid GLB magic in {rel}')

    def test_02_original_backups_preserved(self):
        backup_dir = os.path.join(BASE_DIR, 'scratch', 'model_backups_blender')
        for name in ('ctar0403_shoe.glb', 'natali_pp_model.glb', 'clover_heel.glb', 'air_jordan_1.glb'):
            full = os.path.join(backup_dir, name)
            self.assertTrue(os.path.isfile(full), f'Missing backup {name}')

    def test_03_physical_3d_decorations_manifest_and_glbs(self):
        deco_dir = os.path.join(STATIC_DIR, 'models', 'decorations')
        manifest_path = os.path.join(deco_dir, 'manifest.json')
        self.assertTrue(os.path.isfile(manifest_path))
        with open(manifest_path, encoding='utf-8') as fh:
            manifest = json.load(fh)
        items = manifest if isinstance(manifest, list) else manifest.get('decorations', [])
        self.assertGreaterEqual(len(items), 10)
        ids = {item['id'] for item in items}
        for required_id in (
            'zardozi_medallion',
            'zardozi_paisley',
            'zardozi_border',
            'floral_embroidery',
            'rhinestone_cluster',
            'pearl_rosette',
            'pearl_band',
            'vayelle_crest_3d',
            'triple_stripe_3d',
            'woven_emboss_patch',
        ):
            self.assertIn(required_id, ids)
            glb_path = os.path.join(deco_dir, f'{required_id}.glb')
            blend_path = os.path.join(deco_dir, 'sources', f'{required_id}.blend')
            self.assertTrue(os.path.isfile(glb_path), f'Missing {glb_path}')
            self.assertTrue(os.path.isfile(blend_path), f'Missing {blend_path}')
            with open(glb_path, 'rb') as fh:
                self.assertEqual(fh.read(4), b'glTF')

    def test_04_viewer_js_modules_and_template_routes(self):
        self.assertTrue(os.path.isfile(os.path.join(STATIC_DIR, 'js', 'vayelle_assembly.js')))
        self.assertTrue(os.path.isfile(os.path.join(STATIC_DIR, 'js', 'vayelle_3d_decos.js')))
        app = create_app()
        app.config['TESTING'] = True
        client = app.test_client()
        res = client.get('/viewer?shoe_id=vayelle-runner')
        self.assertEqual(res.status_code, 200)
        html = res.get_data(as_text=True)
        self.assertIn('vayelle_assembly.js', html)
        self.assertIn('vayelle_3d_decos.js', html)
        self.assertIn('Explode Shoe', html)
        self.assertIn('3D Decos', html)
        self.assertNotIn('ðŸ', html)
        self.assertNotIn('â€”', html)


if __name__ == '__main__':
    unittest.main()

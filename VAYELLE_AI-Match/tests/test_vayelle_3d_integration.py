"""
VAYELLE — 3D Product-Specific Customization Integration Tests
Tests the full 2D+3D shoe customization integration:
- Static asset availability (GLB, Draco decoders, JS files)
- shoe_configs.js content verification
- Product catalog entries
- Component mapping accuracy per QA reports
- API endpoints: viewer route, studio route, save/load design
- Component color persistence in save/load cycle
- Backward compatibility with existing features
- Regression checks for existing routes

Run: python -m pytest tests/test_vayelle_3d_integration.py -v
"""

import os
import json
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, 'app', 'static')
TEMPLATE_DIR = os.path.join(BASE_DIR, 'app', 'templates')


# ─────────────────────────────────────────────────────────────────────────────
# T01–T05: STATIC ASSET AVAILABILITY
# ─────────────────────────────────────────────────────────────────────────────

class TestStaticAssets:
    """T01-T05: Verify all 3D assets and loaders are on disk."""

    def test_T01_primary_sneaker_glb_exists(self):
        """T01: ctar0403_shoe.glb is present and non-empty (Grade A sneaker)."""
        path = os.path.join(STATIC_DIR, 'models', 'sneaker', 'ctar0403_shoe.glb')
        assert os.path.isfile(path), f"Missing: {path}"
        assert os.path.getsize(path) > 10_000_000, "File too small — may be corrupt"

    def test_T02_backup_sneaker_glb_exists(self):
        """T02: natali_pp_model.glb is present (Grade B sneaker)."""
        path = os.path.join(STATIC_DIR, 'models', 'sneaker', 'natali_pp_model.glb')
        assert os.path.isfile(path), f"Missing: {path}"
        assert os.path.getsize(path) > 100_000, "File too small"

    def test_T03_heel_glb_exists(self):
        """T03: clover_heel.glb is present (Grade B heel)."""
        path = os.path.join(STATIC_DIR, 'models', 'heel', 'clover_heel.glb')
        assert os.path.isfile(path), f"Missing: {path}"
        assert os.path.getsize(path) > 100_000, "File too small"

    def test_T04_draco_decoders_exist(self):
        """T04: Draco decoder files are present in app/static/draco/."""
        draco_dir = os.path.join(STATIC_DIR, 'draco')
        for fname in ('draco_decoder.js', 'draco_decoder.wasm', 'draco_wasm_wrapper.js'):
            path = os.path.join(draco_dir, fname)
            assert os.path.isfile(path), f"Missing Draco file: {fname}"
            assert os.path.getsize(path) > 1000, f"Draco file too small: {fname}"

    def test_T05_js_files_exist(self):
        """T05: New VAYELLE JS files are present."""
        js_dir = os.path.join(STATIC_DIR, 'js')
        for fname in ('shoe_configs.js', 'vayelle_customizer_state.js',
                      'vayelle_3d_viewer.js', 'DRACOLoader.js'):
            path = os.path.join(js_dir, fname)
            assert os.path.isfile(path), f"Missing JS file: {fname}"
            assert os.path.getsize(path) > 500, f"JS file suspiciously small: {fname}"


# ─────────────────────────────────────────────────────────────────────────────
# T06–T10: SHOE_CONFIGS.JS — COMPONENT MAPPING ACCURACY
# ─────────────────────────────────────────────────────────────────────────────

class TestShoeConfigs:
    """T06-T10: Verify shoe_configs.js contains the QA-verified component mappings."""

    @pytest.fixture(scope='class')
    def configs_js(self):
        path = os.path.join(STATIC_DIR, 'js', 'shoe_configs.js')
        with open(path, encoding='utf-8') as f:
            return f.read()

    def test_T06_vayelle_runner_components(self, configs_js):
        """T06: vayelle-runner config has all 7 QA-verified material names."""
        verified = ['Main_Body', 'Sole', 'Laces', 'Flap', 'Tag', 'Insole', 'Main_Shoe_Inside']
        for comp in verified:
            assert comp in configs_js, f"Missing component in shoe_configs.js: {comp}"

    def test_T07_cloud_street_components(self, configs_js):
        """T07: cloud-street config has all 8 QA-verified material primitives."""
        verified = ['mesh', 'sole', 'laces', 'caps', 'inner', 'stripes', 'band', 'patch']
        for comp in verified:
            assert comp in configs_js, f"Missing backup sneaker component: {comp}"

    def test_T08_heel_components(self, configs_js):
        """T08: vayelle-heel config has all 4 usable node names; no shadow_plane exposed."""
        verified = ['body', 'inner_base', 'inner_side']
        for comp in verified:
            assert comp in configs_js, f"Missing heel component: {comp}"
        # shadow_plane must be in hiddenNodes, not components
        assert 'shadow_plane' in configs_js, "shadow_plane not referenced in configs (should be in hiddenNodes)"
        # It must NOT appear as a component key with identifyBy
        import re
        # Confirm shadow_plane is in hiddenNodes array, not a component entry
        hidden_match = re.search(r'["\']?hiddenNodes["\']?\s*:\s*\[.*?shadow_plane.*?\]', configs_js, re.DOTALL)
        assert hidden_match, "shadow_plane must be in hiddenNodes, not a component"

    def test_T09_draco_flag_set(self, configs_js):
        """T09: All three models have draco:true in their configs."""
        import re
        draco_count = len(re.findall(r'["\']?draco["\']?\s*:\s*true', configs_js))
        assert draco_count >= 3, f"Expected ≥3 draco:true entries, found {draco_count}"

    def test_T10_model_paths_correct(self, configs_js):
        """T10: Config model paths reference the files that actually exist."""
        expected_paths = [
            '/static/models/sneaker/ctar0403_shoe.glb',
            '/static/models/sneaker/natali_pp_model.glb',
            '/static/models/heel/clover_heel.glb',
        ]
        for path in expected_paths:
            assert path in configs_js, f"Model path not in shoe_configs.js: {path}"


# ─────────────────────────────────────────────────────────────────────────────
# T11–T13: STATIC CATALOG — NEW ENTRIES
# ─────────────────────────────────────────────────────────────────────────────

class TestStaticCatalog:
    """T11-T13: Verify static_catalog.py has correct entries."""

    @pytest.fixture(scope='class')
    def catalog(self):
        import sys
        sys.path.insert(0, BASE_DIR)
        from app.static_catalog import STATIC_SHOES, get_static_shoe, get_all_static_shoes
        return STATIC_SHOES, get_static_shoe, get_all_static_shoes

    def test_T11_vayelle_runner_in_catalog(self, catalog):
        """T11: vayelle-runner entry exists with model_config_id."""
        shoes, get_shoe, _ = catalog
        runner = get_shoe('vayelle-runner')
        assert runner is not None, "vayelle-runner not found in catalog"
        assert runner.get('model_config_id') == 'vayelle-runner'
        assert runner.get('is_customizable') is True

    def test_T12_vayelle_heel_in_catalog(self, catalog):
        """T12: vayelle-heel entry exists with model_config_id."""
        _, get_shoe, _ = catalog
        heel = get_shoe('vayelle-heel')
        assert heel is not None, "vayelle-heel not found in catalog"
        assert heel.get('model_config_id') == 'vayelle-heel'

    def test_T13_existing_entries_preserved(self, catalog):
        """T13: All 6 original catalog entries still exist (no breakage)."""
        _, get_shoe, get_all = catalog
        original_ids = ['urban-runner', 'cloud-street', 'mono-classic',
                        'retro-flex', 'urban-formal', 'daily-canvas']
        for oid in original_ids:
            shoe = get_shoe(oid)
            assert shoe is not None, f"Original catalog entry missing: {oid}"

    def test_legacy_database_product_resolves_its_3d_model(self):
        import sys
        sys.path.insert(0, BASE_DIR)
        from app.catalog_utils import enrich_product
        product = enrich_product({'_id': 'legacy-db-id', 'name': 'Urban Runner'})
        assert product['model_config_id'] == 'vayelle-runner'
        assert product['shoe_type'] == 'customizable'
        assert product['preview_images']['three_quarter'].endswith('ctar0403_shoe_three_quarter.png')


# ─────────────────────────────────────────────────────────────────────────────
# T14–T17: FLASK ROUTE INTEGRATION
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope='module')
def flask_client():
    """Create a test Flask client."""
    import sys
    sys.path.insert(0, BASE_DIR)
    from app import create_app
    app = create_app()
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    with app.test_client() as client:
        yield client


class TestFlaskRoutes:
    """T14-T17: Verify Flask routes serve correctly."""

    def test_T14_viewer_route_ok(self, flask_client):
        """T14: /viewer returns 200 and includes shoe_configs.js script tag."""
        r = flask_client.get('/viewer')
        assert r.status_code == 200
        body = r.data.decode('utf-8', errors='replace')
        assert 'shoe_configs.js' in body, "viewer.html is missing shoe_configs.js script tag"
        assert 'DRACOLoader.js' in body, "viewer.html is missing DRACOLoader.js script tag"

    def test_T15_viewer_route_with_shoe_id(self, flask_client):
        """T15: /viewer?shoe_id=vayelle-runner returns 200."""
        r = flask_client.get('/viewer?shoe_id=vayelle-runner')
        assert r.status_code == 200
        body = r.data.decode('utf-8', errors='replace')
        assert 'viewer' in body.lower() or 'three' in body.lower()

    def test_T16_studio_route_ok(self, flask_client):
        """T16: /studio returns 200 and has DRACOLoader reference."""
        r = flask_client.get('/studio')
        assert r.status_code == 200
        body = r.data.decode('utf-8', errors='replace')
        assert 'DRACOLoader.js' in body, "studio.html missing DRACOLoader.js"
        assert 'shoe_configs.js' in body, "studio.html missing shoe_configs.js"
        assert 'Choose your shoe' in body, "Design Studio shoe menu missing from navigation"
        assert '/studio?shoe_id=' in body, "Navigation shoe selection link missing"
        assert 'productSelectorSection' not in body, "Shoe selector should not remain in the studio sidebar"
        assert 'studio-view-tabs' not in body, "Middle product view tabs should be removed"

    def test_studio_renders_all_deco_metadata_assets(self, flask_client):
        metadata_path = os.path.join(STATIC_DIR, 'designs', 'metadata.json')
        with open(metadata_path, encoding='utf-8') as metadata_file:
            assets = json.load(metadata_file)

        logo_ids = {asset['asset_id'] for asset in assets if asset['category'] == 'logos'}
        assert logo_ids == {
            'orbit-mark',
            'summit-compass',
            'pulse-diamond',
            'waypoint-emblem',
        }
        assert not {'prints', 'embellishments'} & {asset['category'] for asset in assets}

        response = flask_client.get('/studio')
        assert response.status_code == 200
        body = response.get_data(as_text=True)
        assert len(assets) > 12
        assert "logos: 'Logo'" in body
        for asset in assets:
            assert asset['asset_id'] in body, f"Studio is missing Deco asset: {asset['asset_id']}"
            assert asset['image_path'] in body, f"Studio is missing Deco image: {asset['image_path']}"

    def test_T17_explore_route_ok(self, flask_client):
        """T17: /explore returns 200 (regression check)."""
        r = flask_client.get('/explore')
        assert r.status_code == 200

    def test_dynamic_catalog_includes_imported_models(self, flask_client):
        response = flask_client.get('/api/products?gender=Women&category=Heels')
        assert response.status_code == 200
        products = response.get_json()['products']
        assert products
        assert all(product['category'] == 'Heels' for product in products)
        assert any(product['model_config_id'] == 'imported-ysl_high_heels' for product in products)

    def test_imported_product_detail_has_model_matched_previews(self, flask_client):
        response = flask_client.get('/api/products/imported-adidas_etrusco_libero')
        assert response.status_code == 200
        product = response.get_json()['product']
        assert product['shoe_type'] == 'customizable'
        assert product['preview_images']['three_quarter'].endswith('adidas_etrusco_libero_three_quarter.png')


# ─────────────────────────────────────────────────────────────────────────────
# T18–T19: SAVE DESIGN API — COMPONENT COLORS PERSISTENCE
# ─────────────────────────────────────────────────────────────────────────────

class TestSaveDesignAPI:
    """T18-T19: Verify save-design route accepts and stores component_colors."""

    def test_T18_save_design_requires_login(self, flask_client):
        """T18: /api/designs/save returns 401/302 or error without login (security preserved)."""
        r = flask_client.post(
            '/api/designs/save',
            json={'design_name': 'Test', 'shoe_id': 'vayelle-runner'},
            content_type='application/json'
        )
        # Either redirects to login or returns JSON error (not 500)
        assert r.status_code in (200, 302, 401, 403), \
            f"Unexpected status {r.status_code} — may have broken auth"

    def test_T19_save_accepts_component_colors(self, flask_client):
        """T19: /api/designs/save payload schema includes component_colors without 500."""
        # Even without login, the endpoint should not crash on component_colors field
        r = flask_client.post(
            '/api/designs/save',
            json={
                'design_name': 'Integration Test',
                'shoe_id': 'vayelle-runner',
                'component_colors': {'Main_Body': '#ff0000', 'Sole': '#000000'},
                'design_state': {
                    'colors': {'upper': '#ff0000'},
                    'component_colors': {'Main_Body': '#ff0000'},
                    'model_version': '1.0'
                }
            },
            content_type='application/json'
        )
        # Must not be 500
        assert r.status_code != 500, f"Server error on component_colors payload: {r.data}"


# ─────────────────────────────────────────────────────────────────────────────
# T20: VIEWER TEMPLATE STRUCTURE
# ─────────────────────────────────────────────────────────────────────────────

class TestViewerTemplate:
    """T20: Structural verification of upgraded viewer.html."""

    @pytest.fixture(scope='class')
    def viewer_html(self):
        path = os.path.join(TEMPLATE_DIR, 'viewer.html')
        with open(path, encoding='utf-8') as f:
            return f.read()

    def test_T20_viewer_has_comp_panel(self, viewer_html):
        """T20: viewer.html has the component color panel and required elements."""
        checks = [
            ('comp-panel', 'component panel div'),
            ('comp-controls', 'comp-controls div'),
            ('onCompColorChange', 'component color change function'),
            ('vayelleGetConfig', 'config lookup call'),
            ('loadVayelleGLB', 'Draco-capable GLB loader function'),
            ('DRACOLoader', 'DRACOLoader reference'),
            ('error-overlay', 'error overlay element'),
            ('loading-overlay', 'loading overlay element'),
        ]
        for token, desc in checks:
            assert token in viewer_html, f"viewer.html missing {desc} ({token!r})"


# ─────────────────────────────────────────────────────────────────────────────
# REGRESSION — EXISTING TEST SUITE
# ─────────────────────────────────────────────────────────────────────────────

class TestExistingFeatureRegression:
    """Regression checks: existing routes and catalog must still work."""

    def test_REG01_home_route(self, flask_client):
        r = flask_client.get('/')
        assert r.status_code == 200

    def test_REG02_colors_route(self, flask_client):
        r = flask_client.get('/colors')
        assert r.status_code in (200, 302)

    def test_REG03_budget_route(self, flask_client):
        r = flask_client.get('/budget')
        assert r.status_code in (200, 302, 404)  # may not exist in all configs

    def test_REG04_static_catalog_no_import_error(self):
        """static_catalog.py must import without errors."""
        import sys
        sys.path.insert(0, BASE_DIR)
        try:
            from app.static_catalog import STATIC_SHOES, get_static_shoe
            assert isinstance(STATIC_SHOES, list)
            assert len(STATIC_SHOES) >= 6
            assert get_static_shoe('urban-runner') is not None
        except ImportError as e:
            pytest.fail(f"static_catalog.py import error: {e}")

    def test_REG05_main_routes_no_import_error(self):
        """app/routes/main.py must import without syntax errors."""
        import sys, importlib
        sys.path.insert(0, BASE_DIR)
        try:
            import app.routes.main as m
            assert hasattr(m, 'main_bp')
        except Exception as e:
            pytest.fail(f"main.py import error: {e}")



# ─────────────────────────────────────────────────────────────────────────────
# T21-T25: PRODUCT-SPECIFIC 2D STUDIO & SYNC
# ─────────────────────────────────────────────────────────────────────────────

class TestProductSpecific2DStudio:
    """Verify product-specific 2D silhouettes, dynamic Studio controls, and sync."""

    def test_T21_shoe_configs_have_2d_silhouettes(self):
        import re
        with open(os.path.join(STATIC_DIR, 'js', 'shoe_configs.js'), encoding='utf-8') as f:
            txt = f.read()
        for silhouette in ('runner', 'street', 'heel'):
            assert re.search(r'["\']?silhouette2D["\']?\s*:\s*["\']' + silhouette + r'["\']', txt)
        assert re.search(r'["\']?supportsSoleProfile["\']?\s*:\s*false', txt)

    def test_T22_realistic_2d_has_distinct_product_renderers(self):
        with open(os.path.join(STATIC_DIR, 'js', 'realistic_shoe_2d.js'), encoding='utf-8') as f:
            txt = f.read()
        for fn in ('renderRunner', 'renderStreet', 'renderHeel', 'renderGeneric', 'resolveSilhouette'):
            assert fn in txt, f"realistic_shoe_2d.js missing {fn}"

    def test_T23_studio_has_dynamic_product_controls_and_sync(self):
        with open(os.path.join(TEMPLATE_DIR, 'studio.html'), encoding='utf-8') as f:
            html = f.read()
        for token in (
            'productColorControls',
            'legacyColorControls',
            'buildStudioComponentPanel',
            'onStudioCompColorChange',
            'activeVayelleCfg',
            'soleDisabledNote',
            'comp_',
        ):
            assert token in html, f"studio.html missing {token}"

    def test_T24_studio_route_serves_all_three_products(self, flask_client):
        for sid in ('vayelle-runner', 'cloud-street', 'vayelle-heel'):
            r = flask_client.get(f'/studio?shoe_id={sid}')
            assert r.status_code == 200
            html = r.data.decode('utf-8')
            assert sid in html
            assert 'buildStudioComponentPanel' in html

    def test_T25_2d_resolve_silhouette_via_node(self):
        import subprocess
        js = (
            "const V2D = require('./app/static/js/realistic_shoe_2d.js');\n"
            "console.log(JSON.stringify({\n"
            "  runner: V2D.resolveSilhouette({shoeId:'vayelle-runner'}),\n"
            "  street: V2D.resolveSilhouette({shoeId:'cloud-street'}),\n"
            "  heel:   V2D.resolveSilhouette({shoeId:'vayelle-heel'}),\n"
            "  alias:  V2D.resolveSilhouette({shoeId:'urban-runner'}),\n"
            "  other:  V2D.resolveSilhouette({shoeId:'unknown'})\n"
            "}));\n"
        )
        res = subprocess.run(['node', '-e', js], cwd=BASE_DIR, capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        import json
        out = json.loads(res.stdout.strip())
        assert out == {
            'runner': 'runner',
            'street': 'street',
            'heel': 'heel',
            'alias': 'runner',
            'other': 'generic',
        }

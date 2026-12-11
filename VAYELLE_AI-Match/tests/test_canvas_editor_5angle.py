import pathlib
import re
import subprocess
import sys
import unittest

BASE = pathlib.Path(__file__).resolve().parents[1]


class TestCanvasEditor5Angle(unittest.TestCase):
    def test_entry_point_and_hidden_initial_canvas_editor(self):
        studio = (BASE / 'app' / 'templates' / 'studio.html').read_text(encoding='utf-8')
        self.assertIn('id="modeBtnCanvasEditor"', studio)
        self.assertIn('>View and Edit Your Canvas</button>', studio)
        self.assertIn('id="canvasEditorView"', studio)
        self.assertIn('id="angleEditorCanvas"', studio)
        self.assertIn('canvas_editor.js', studio)

        # Hidden by default before clicking "View and Edit Your Canvas"
        self.assertRegex(
            studio,
            r'<section id="canvasEditorView"[^>]*style="display:none;"',
        )

        # Clean 2D Product View-matching layout: no duplicate colour bar or library inside canvasEditorView
        self.assertNotIn('id="canvasEditorColorBar"', studio)
        self.assertNotIn('id="canvasEditorAssetGrid"', studio)

        # All 5 angle thumbnails exist in the canvas editor selector
        thumbs_block = re.search(
            r'id="canvasEditorThumbs".*?</div>',
            studio,
            re.DOTALL,
        )
        self.assertIsNotNone(thumbs_block)
        for angle in ('side', 'toe', 'heel', 'top', 'outsole'):
            self.assertIn(f'data-angle="{angle}"', thumbs_block.group(0))

    def test_canvas_editor_independent_and_uses_existing_angle_images(self):
        ce = (BASE / 'app' / 'static' / 'js' / 'canvas_editor.js').read_text(encoding='utf-8')
        for token in (
            'new fabric.Canvas(',
            'fabric.Image.fromURL(',
            'fabric.util.enlivenObjects(',
            'setBackgroundImage(',
            'studioAngleImages',
            'VAYELLE_DESIGN_ASSETS',
            'selectedDesignAsset',
            'addSelectedFromSidebar',
            'duplicateSelected',
            'deleteSelected',
            'bringForward',
            'sendBackward',
            'resetCurrentAngle',
            'saveDesign',
            'exportCurrentAnglePng',
        ):
            self.assertIn(token, ce)

        for angle in ('side:', 'toe:', 'heel:', 'top:', 'outsole:'):
            self.assertIn(angle, ce)

        # Must NOT touch 3D decoration / raycasting / UV decal systems
        for forbidden in (
            'studioSyncFabricAssetTo3D',
            'studioPlaceAssetAtHit',
            'studioRaycastAt',
            'studioRefreshAllUVOverlays',
            'shoe3DGroup',
            'designState.decos',
        ):
            self.assertNotIn(forbidden, ce)

    def test_colour_synchronization_and_text_hooks_preserved(self):
        studio = (BASE / 'app' / 'templates' / 'studio.html').read_text(encoding='utf-8')
        self.assertIn('studioRefreshCanvasEditorImages', studio)
        self.assertIn('VayelleCanvasEditor.addDecorationAsset(selectedDesignAsset)', studio)

    def test_existing_regression_suites_still_pass(self):
        for test_file in (
            'tests/test_studio_deco_interactions.py',
            'tests/test_color_sync_regression.py',
            'tests/test_imported_deco_library.py',
            'tests/test_stone_zardozi_realism.py',
        ):
            res = subprocess.run(
                [sys.executable, str(BASE / test_file)],
                cwd=str(BASE),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f'{test_file} failed:\n{res.stdout}\n{res.stderr}')


if __name__ == '__main__':
    unittest.main()

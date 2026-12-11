"""Focused checks for dense pavé stones and physically embroidered Zardozi."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DESIGNS = BASE / 'app/static/designs'
STUDIO = (BASE / 'app/templates/studio.html').read_text(encoding='utf-8')
METADATA = json.loads((DESIGNS / 'metadata.json').read_text(encoding='utf-8'))


def test_stone_assets_use_physical_detail_and_distinct_styles():
    assets = {item['asset_id']: item for item in METADATA}
    expected = {
        'crystal': 'crystal-cluster',
        'stone-rhinestone': 'pave',
        'stone-border': 'pave-border',
        'stone-teardrop': 'teardrop-halo',
        'crystal-flower': 'crystal-flower',
        'diamond-star': 'diamond-star',
    }
    for asset_id, style in expected.items():
        asset = assets[asset_id]
        assert asset['render_type'] == 'physical_detail'
        assert asset['physical_style'] == style
        assert asset['default_radius'] > 0
        assert asset['image_path'].startswith('/static/designs/')


def test_zardozi_assets_use_raised_embroidery_rendering():
    assets = {item['asset_id']: item for item in METADATA}
    expected = {
        'goldflower': 'zardozi-flower',
        'zardozi-paisley': 'zardozi-paisley',
        'zardozi-bloom': 'zardozi-bloom',
        'zardozi-border': 'zardozi-border',
        'zardozi-leaf': 'zardozi-leaf',
        'crest': 'zardozi-crest',
    }
    for asset_id, style in expected.items():
        asset = assets[asset_id]
        assert asset['category'] == 'zardouzi'
        assert asset['render_type'] == 'physical_detail'
        assert asset['physical_style'] == style
        assert asset['finish'] == 'raised_metallic_zardozi'


def test_stone_and_zardozi_svg_assets_are_valid_and_nonempty():
    ids = ['crystal', 'stone-rhinestone', 'stone-border', 'stone-teardrop',
           'crystal-flower', 'diamond-star', 'goldflower', 'zardozi-paisley',
           'zardozi-bloom', 'zardozi-border', 'zardozi-leaf', 'crest']
    assets = {item['asset_id']: item for item in METADATA}
    for asset_id in ids:
        path = BASE / 'app' / assets[asset_id]['image_path'].lstrip('/').replace('static/', 'static/', 1)
        root = ET.parse(path).getroot()
        assert root.tag.endswith('svg')
        assert len(list(root.iter())) > 20


def test_three_dimensional_renderer_uses_dense_stones_and_raised_thread():
    assert 'function studioBuildStonePaveDetail(group,record,radius)' in STUDIO
    assert 'function studioBuildZardoziDetail(group,record,radius)' in STUDIO
    assert 'function studioStonePointLayout(style,radius,random)' in STUDIO
    assert 'function studioIsPhysicalDetailAsset(asset)' in STUDIO
    assert "['pearls','stones','metalwork','zardouzi','zardozi'].includes(asset.category)" in STUDIO
    assert "'VAYELLE_PAVE_CRYSTALS'" in STUDIO
    assert 'TubeGeometry(curve,segments,radius*.067,7,closed)' in STUDIO
    assert 'VAYELLE_DECORATION_' in STUDIO


def test_physical_style_survives_placement_and_saved_design_restore():
    assert 'physical_style:asset.physical_style||studioPhysicalStyleFor(asset)||null' in STUDIO
    assert 'studioBuildPhysicalDetailGroup(record)' in STUDIO
    assert 'studioRestorePhysicalDetails()' in STUDIO


def test_legacy_saved_stone_and_zardozi_uv_decals_are_migrated_when_uv_can_be_resolved():
    assert 'function studioFindSurfaceHitFromUV(mesh,u,v)' in STUDIO
    assert 'function studioMigrateLegacyStoneAndZardoziDecals()' in STUDIO
    assert 'studioMigrateLegacyStoneAndZardoziDecals();' in STUDIO
    assert 'created_from_legacy_uv_decal=true' in STUDIO

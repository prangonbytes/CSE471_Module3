"""Focused regression checks for the VAYELLE Deco/3D/Text studio upgrade.

These checks are intentionally static because browser/WebGL interaction tests
require a running browser and the project's deployed 3D model assets.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STUDIO = (BASE / 'app/templates/studio.html').read_text(encoding='utf-8')
METADATA = json.loads((BASE / 'app/static/designs/metadata.json').read_text(encoding='utf-8'))


def test_reference_inspired_deco_assets_are_registered_and_present():
    assets = {item['asset_id']: item for item in METADATA}
    expected = {
        'black-faux-fur-trim', 'red-glitter-inlay', 'silver-glitter-inlay',
        'gold-strap-ornament', 'blue-satin-panel',
    }
    assert expected <= assets.keys()
    for asset_id in expected:
        asset = assets[asset_id]
        path = BASE / 'app' / asset['image_path'].lstrip('/').replace('static/', 'static/', 1)
        assert path.is_file(), f'Missing design asset: {asset_id}'
        expected_type = 'physical_detail' if asset_id == 'gold-strap-ornament' else 'uv_decal'
        assert asset.get('render_type') == expected_type
        assert asset.get('default_width_u') and asset.get('default_height_v')


def test_applied_deco_can_be_hit_tested_and_moved_from_3d():
    assert 'function studioFindAppliedDecorationAt(' in STUDIO
    assert 'function studioMovePlacementToHit(' in STUDIO
    assert "el.addEventListener('pointerdown'" in STUDIO
    assert "el.addEventListener('pointermove'" in STUDIO
    assert "el.addEventListener('pointerup'" in STUDIO
    assert 'studioSelectPlacementIn2D(found.record.id,found.hit)' in STUDIO


def test_successful_placement_clears_pending_library_selection():
    assert 'function studioClearPendingDesignAsset(' in STUDIO
    assert 'selectedDesignAsset=null;' in STUDIO
    assert "card.classList.remove('selected')" in STUDIO
    assert 'studioCompleteAssetPlacement(asset,placementId)' in STUDIO


def test_text_finish_and_metadata_are_preserved():
    for finish in ('print', 'embroidery', 'heat-transfer'):
        assert f'<option value="{finish}"' in STUDIO
    assert 'textFinish:textFinish' in STUDIO
    assert 'text_meta:' in STUDIO
    assert "'textContent','textFinish','textFont','textSize','textColor'" in STUDIO


def test_shared_2d_3d_placement_identity_is_kept():
    assert 'assetPlacementId:placementId' in STUDIO
    assert 'record.source_2d_id=placementId' in STUDIO
    assert 'record.mesh_path=studioMeshPath(mesh)' in STUDIO
    assert 'studioUpdateCanvasCounterpart(record,hit)' in STUDIO


def test_uv_overlay_uses_lit_material_and_physical_details_have_contact_shadow():
    assert 'new THREE.MeshStandardMaterial({map:texture' in STUDIO
    assert 'createRadialGradient(64,64,5,64,64,62)' in STUDIO
    assert 'new THREE.SphereGeometry(radius*(index===0?1.08:.88),24,16)' in STUDIO
    assert 'studioBuildStonePaveDetail(group,record,radius)' in STUDIO
    assert 'studioBuildZardoziDetail(group,record,radius)' in STUDIO
    assert 'new THREE.InstancedMesh(new THREE.OctahedronGeometry(1,0),gemMat,points.length)' in STUDIO
    assert "record.category==='metalwork'" in STUDIO

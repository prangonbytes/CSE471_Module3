"""Regression checks for footwear-family-specific reference-derived Deco assets."""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
DESIGNS = BASE / 'app/static/designs'
STUDIO = (BASE / 'app/templates/studio.html').read_text(encoding='utf-8')
METADATA = json.loads((DESIGNS / 'metadata.json').read_text(encoding='utf-8'))


def test_imported_reference_library_has_real_files_and_scalable_defaults():
    imported = [a for a in METADATA if a.get('image_path', '').startswith('/static/designs/imported/')]
    assert len(imported) >= 24
    for asset in imported:
        path = BASE / 'app' / asset['image_path'].lstrip('/')
        assert path.is_file(), asset['asset_id']
        assert asset['render_type'] == 'uv_decal'
        assert asset['default_width_u'] > 0
        assert asset['default_height_v'] > 0
        assert asset['default_canvas_width'] > 0
        assert asset['compatible_families']


def test_imported_items_are_split_between_sneakers_and_womens_footwear():
    imported = [a for a in METADATA if a.get('image_path', '').startswith('/static/designs/imported/')]
    families = {family for a in imported for family in a['compatible_families']}
    assert 'sneaker' in families
    assert {'heel', 'sandal', 'flat'} & families
    assert any('sneaker' in a['compatible_families'] and a['category'] == 'embroidery' for a in imported)
    assert any('heel' in a['compatible_families'] and a['category'] == 'zardouzi' for a in imported)


def test_explicit_uv_decal_metadata_overrides_physical_category_fallback():
    fn = STUDIO[STUDIO.index('function studioIsPhysicalDetailAsset'):]
    fn = fn[:fn.index('\n}') + 2]
    assert "if(asset.render_type==='uv_decal')return false;" in fn
    assert "if(asset.render_type==='physical_detail'||asset.layer_type==='physical_detail')return true;" in fn
    assert "['pearls','stones','metalwork','zardouzi','zardozi'].includes(asset.category)" in fn


def test_current_product_filters_compatible_deco_assets():
    assert 'function studioCurrentFootwearFamily()' in STUDIO
    assert 'function studioAssetSupportsCurrentProduct(asset)' in STUDIO
    assert 'VAYELLE_DESIGN_ASSETS.filter(studioAssetSupportsCurrentProduct)' in STUDIO
    assert 'a.category === activeDesignCategory && studioAssetSupportsCurrentProduct(a)' in STUDIO
    assert "'textile-patterns'" in STUDIO and "'embroidery'" in STUDIO


def test_imported_decorations_keep_2d_size_and_delete_controls():
    assert 'const targetCanvasWidth=Number(asset.default_canvas_width)||0;' in STUDIO
    assert 'Math.min(1.35,targetCanvasWidth/Math.max(1,img.width||1))' in STUDIO
    assert "remove.title='Delete layer'" in STUDIO
    assert 'function deleteSelectedDesignLayer()' in STUDIO
    assert 'function studioRemoveUVDecal(recordId)' in STUDIO


def test_2d_to_3d_sync_uses_actual_fabric_object_center():
    assert "const objectCenter=(typeof obj.getCenterPoint==='function')?obj.getCenterPoint():{x:Number(obj.left)||0,y:Number(obj.top)||0};" in STUDIO
    assert 'const x=objectCenter.x;' in STUDIO
    assert 'const y=objectCenter.y;' in STUDIO


def test_2d_object_height_is_preserved_in_3d_uv_decal_sync():
    fn = STUDIO[STUDIO.index('async function studioSyncFabricAssetTo3D'):]
    fn = fn[:fn.index('\n}') + 2]
    assert "((obj.height||64)*(obj.scaleY||1)/canvas.getHeight())*.95" in fn
    assert 'height_v:heightV' in fn

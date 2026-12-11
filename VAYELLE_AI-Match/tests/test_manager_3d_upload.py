"""
Tests for Manager 3D GLB upload to Cloudinary, 6-preview Cloudinary upload,
dynamic component mapping persistence, rollback on failure, and Explore/Studio/Viewer integration.
"""

import io
import json
import struct
import sys
from pathlib import Path
from unittest.mock import patch

import mongomock
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app


def _make_valid_glb_bytes():
    doc = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "UpperMesh"}],
        "meshes": [{"name": "UpperMesh", "primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 36}],
        "buffers": [{"byteLength": 36}],
    }
    json_bytes = json.dumps(doc).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "
    bin_bytes = b"\x00" * 36
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    return (
        b"glTF"
        + struct.pack("<II", 2, total_len)
        + struct.pack("<II", len(json_bytes), 0x4E4F534A)
        + json_bytes
        + struct.pack("<II", len(bin_bytes), 0x004E4942)
        + bin_bytes
    )


def _make_png_bytes():
    return b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _make_jpeg_bytes():
    return b"\xff\xd8\xff\xe0" + b"\x00" * 32


def _make_app_and_client():
    app = create_app()
    app.config["TESTING"] = True
    app.config["STRICT_CLOUDINARY_TEST"] = True
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["user_id"] = "mgr-1"
        sess["user_email"] = "manager@vayelle.com"
        sess["role"] = "manager"
    return app, client


def _build_form_data(shoe_name="Manager Custom Sneaker", mapping_json=None):
    data = {
        "shoe_name": shoe_name,
        "category": "Sneakers",
        "gender": "Unisex",
        "description": "Test manager 3D upload",
        "base_price": "4100",
        "availability": "In Stock",
        "shoe_type": "customizable",
        "shoe_image": (io.BytesIO(_make_jpeg_bytes()), "cover.jpg"),
        "shoe_model": (io.BytesIO(_make_valid_glb_bytes()), "custom_model.glb"),
    }
    for key in ("three_quarter", "side", "front", "rear", "top", "bottom"):
        data[f"preview_{key}"] = (io.BytesIO(_make_png_bytes()), f"{key}.png")
    if mapping_json is not None:
        data["component_mapping_json"] = mapping_json
    return data


class TestManagerCloudinaryGLBUpload:
    def test_uploads_glb_and_previews_to_cloudinary_and_saves_mapping(self, tmp_path):
        app, client = _make_app_and_client()
        db_client = mongomock.MongoClient()
        col = db_client.vayelle_db.shoes

        mapping = json.dumps({
            "categories": {
                "upper": {"key": "upper", "label": "Upper", "meshes": ["UpperMesh"], "materials": ["UpperMat"]},
                "sole": {"key": "sole", "label": "Sole / Outsole", "meshes": ["SoleMesh"], "materials": []},
            }
        })

        def fake_model_upload(file_path, model_config_id, folder="vayelle/models/shoes"):
            return {
                "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/{folder}/{model_config_id}_abc123.glb",
                "public_id": f"{folder}/{model_config_id}_abc123",
                "asset_id": "glb_asset_1",
                "version": 1,
                "format": "glb",
                "bytes": 128,
                "resource_type": "image",
                "etag": "etag_glb",
                "sha256": "deadbeef" * 8,
                "original_filename": "custom_model.glb",
                "model_config_id": model_config_id,
                "reused": False,
            }, None

        def fake_preview_upload(image_bytes, prefix, view_key, folder="vayelle/models/previews"):
            return {
                "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/{folder}/{prefix}_{view_key}.png",
                "public_id": f"{folder}/{prefix}_{view_key}",
                "asset_id": f"prev_{view_key}",
                "version": 1,
                "bytes": len(image_bytes),
                "format": "png",
                "reused": False,
            }, None

        with (
            patch("app.routes.manager.is_cloudinary_configured", return_value=True),
            patch("app.routes.manager.upload_shoe_image", return_value=("https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/cover.jpg", None)),
            patch("app.routes.manager.upload_shoe_model", side_effect=fake_model_upload),
            patch("app.routes.manager.upload_shoe_model_preview", side_effect=fake_preview_upload),
            patch("app.routes.manager.get_shoes_collection", return_value=col),
            patch("app.db.check_db_connection", return_value=(True, "ok")),
            patch("app.db.get_shoes_collection", return_value=col),
            patch("app.db.get_materials_collection", return_value=None),
            patch("app.db.get_soles_collection", return_value=None),
        ):
            resp = client.post("/manager/shoes/add", data=_build_form_data(mapping_json=mapping), content_type="multipart/form-data")
            assert resp.status_code == 302

            doc = col.find_one({"shoe_name": "Manager Custom Sneaker"})
            assert doc is not None
            assert doc["model_url"].startswith("https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/")
            assert doc["cloudinary_model"]["resource_type"] == "image"
            assert doc["model"] is None
            assert doc["model_path"] is None
            assert len(doc["preview_images"]) == 6
            assert all(url.startswith("https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/previews/") for url in doc["preview_images"].values())
            assert doc["component_mapping"]["categories"]["upper"]["meshes"] == ["UpperMesh"]
            assert doc["editable_components"] == ["Upper", "Sole / Outsole"]

            # Verify Explore, Studio, and Viewer render the new product cleanly
            explore_resp = client.get("/explore")
            assert explore_resp.status_code == 200
            assert "Manager Custom Sneaker" in explore_resp.get_data(as_text=True)

            sid = str(doc["_id"])
            studio_resp = client.get(f"/studio?shoe_id={sid}")
            assert studio_resp.status_code == 200
            studio_html = studio_resp.get_data(as_text=True)
            assert doc["model_url"] in studio_html
            assert "buildDynamicConfigFromMapping" in studio_html

            viewer_resp = client.get(f"/viewer?shoe_id={sid}")
            assert viewer_resp.status_code == 200
            viewer_html = viewer_resp.get_data(as_text=True)
            assert doc["model_url"] in viewer_html
            assert "buildViewerDynamicConfig" in viewer_html

    def test_rollback_cloudinary_on_partial_preview_failure(self):
        _, client = _make_app_and_client()
        db_client = mongomock.MongoClient()
        col = db_client.vayelle_db.shoes
        deleted_ids = []

        def fake_model_upload(file_path, model_config_id, folder="vayelle/models/shoes"):
            return {
                "secure_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/m.glb",
                "public_id": "vayelle/models/shoes/m_abc",
                "asset_id": "a1",
                "version": 1,
                "format": "glb",
                "bytes": 128,
                "resource_type": "image",
                "sha256": "abcd" * 16,
                "reused": False,
            }, None

        def fake_preview_upload(image_bytes, prefix, view_key, folder="vayelle/models/previews"):
            if view_key == "front":
                return None, "Simulated Cloudinary preview failure"
            return {
                "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/{folder}/{view_key}.png",
                "public_id": f"{folder}/{prefix}_{view_key}",
                "reused": False,
            }, None

        with (
            patch("app.routes.manager.is_cloudinary_configured", return_value=True),
            patch("app.routes.manager.upload_shoe_image", return_value=("https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/cover.jpg", None)),
            patch("app.routes.manager.upload_shoe_model", side_effect=fake_model_upload),
            patch("app.routes.manager.upload_shoe_model_preview", side_effect=fake_preview_upload),
            patch("app.routes.manager.delete_cloudinary_asset", side_effect=lambda pid, resource_type="image": deleted_ids.append(pid) or True),
            patch("app.routes.manager.get_shoes_collection", return_value=col),
        ):
            resp = client.post("/manager/shoes/add", data=_build_form_data("Rollback Shoe"), content_type="multipart/form-data")
            assert resp.status_code == 302

        assert col.count_documents({}) == 0
        assert "vayelle/models/shoes/m_abc" in deleted_ids
        assert len(deleted_ids) == 3  # GLB + three_quarter + side rolled back

    def test_blocks_duplicate_product_name(self):
        _, client = _make_app_and_client()
        db_client = mongomock.MongoClient()
        col = db_client.vayelle_db.shoes
        col.insert_one({"shoe_name": "Manager Custom Sneaker"})

        with (
            patch("app.routes.manager.is_cloudinary_configured", return_value=True),
            patch("app.routes.manager.upload_shoe_model") as mock_glb,
            patch("app.routes.manager.get_shoes_collection", return_value=col),
        ):
            resp = client.post("/manager/shoes/add", data=_build_form_data("Manager Custom Sneaker"), content_type="multipart/form-data")
            assert resp.status_code == 302
            mock_glb.assert_not_called()
            assert col.count_documents({}) == 1

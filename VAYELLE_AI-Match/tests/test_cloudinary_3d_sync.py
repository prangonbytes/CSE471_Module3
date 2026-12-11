"""
Tests for VAYELLE 3D GLB Cloudinary upload helper, Atlas migration script,
and Studio/Viewer Cloudinary URL integration.
"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import cloudinary.api
import mongomock
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app
from app.cloudinary_service import (
    DEFAULT_MODEL_FOLDER,
    build_model_public_id,
    upload_shoe_model,
    validate_glb_file,
)
from scripts.sync_3d_models_to_atlas import run_sync


def _make_dummy_glb(path: Path, payload: bytes = b"\x00" * 64):
    # Minimal valid GLB header: 'glTF' + version 2 + total length
    total_len = 12 + len(payload)
    header = b"glTF" + (2).to_bytes(4, "little") + total_len.to_bytes(4, "little")
    path.write_bytes(header + payload)
    return path


class TestCloudinaryGLBUpload:
    def test_validate_glb_rejects_non_glb_and_bad_header(self, tmp_path):
        txt = tmp_path / "model.txt"
        txt.write_bytes(b"glTF" + b"\x00" * 16)
        ok, err, _ = validate_glb_file(str(txt))
        assert not ok
        assert ".glb" in err

        bad_glb = tmp_path / "bad.glb"
        bad_glb.write_bytes(b"NOTGLTF" + b"\x00" * 16)
        ok, err, _ = validate_glb_file(str(bad_glb))
        assert not ok
        assert "GLB binary header" in err

        empty_glb = tmp_path / "empty.glb"
        empty_glb.write_bytes(b"")
        ok, err, _ = validate_glb_file(str(empty_glb))
        assert not ok
        assert "empty" in err

    def test_upload_shoe_model_uses_image_resource_without_transformations(self, tmp_path):
        glb = _make_dummy_glb(tmp_path / "runner.glb")
        fake_response = {
            "secure_url": "https://res.cloudinary.com/demo/image/upload/v123/vayelle/models/shoes/vayelle-runner_abc.glb",
            "public_id": "vayelle/models/shoes/vayelle-runner_abc",
            "asset_id": "asset123",
            "version": 123,
            "format": "glb",
            "bytes": glb.stat().st_size,
            "resource_type": "image",
            "etag": "etag123",
        }
        with (
            patch("app.cloudinary_service.is_cloudinary_configured", return_value=True),
            patch("app.cloudinary_service.configure_cloudinary", return_value=True),
            patch("app.cloudinary_service.cloudinary.api.resource", side_effect=cloudinary.api.NotFound("not found")),
            patch("app.cloudinary_service.cloudinary.uploader.upload", return_value=fake_response) as mock_upload,
        ):
            res, err = upload_shoe_model(str(glb), "vayelle-runner")

        assert err is None
        assert res["secure_url"] == fake_response["secure_url"]
        assert res["resource_type"] == "image"
        assert res["format"] == "glb"
        assert res["reused"] is False
        _, kwargs = mock_upload.call_args
        assert kwargs["resource_type"] == "image"
        assert kwargs["public_id"].startswith(f"{DEFAULT_MODEL_FOLDER}/vayelle-runner_")
        assert "transformation" not in kwargs
        assert "fetch_format" not in kwargs
        assert "quality" not in kwargs

    def test_upload_shoe_model_reuses_existing_asset(self, tmp_path):
        glb = _make_dummy_glb(tmp_path / "heel.glb")
        ok, _, meta = validate_glb_file(str(glb))
        assert ok
        expected_pid = build_model_public_id("vayelle-heel", meta["sha256"])
        existing_asset = {
            "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/{expected_pid}.glb",
            "public_id": expected_pid,
            "asset_id": "existing_asset",
            "version": 1,
            "format": "glb",
            "bytes": meta["bytes"],
            "resource_type": "image",
            "etag": "etag_existing",
        }
        with (
            patch("app.cloudinary_service.is_cloudinary_configured", return_value=True),
            patch("app.cloudinary_service.configure_cloudinary", return_value=True),
            patch("app.cloudinary_service.cloudinary.api.resource", return_value=existing_asset),
            patch("app.cloudinary_service.cloudinary.uploader.upload") as mock_upload,
        ):
            res, err = upload_shoe_model(str(glb), "vayelle-heel")

        assert err is None
        assert res["reused"] is True
        assert res["secure_url"] == existing_asset["secure_url"]
        mock_upload.assert_not_called()

    def test_upload_shoe_model_handles_upload_failure(self, tmp_path):
        glb = _make_dummy_glb(tmp_path / "fail.glb")
        with (
            patch("app.cloudinary_service.is_cloudinary_configured", return_value=True),
            patch("app.cloudinary_service.configure_cloudinary", return_value=True),
            patch("app.cloudinary_service.cloudinary.api.resource", side_effect=cloudinary.api.NotFound("missing")),
            patch("app.cloudinary_service.cloudinary.uploader.upload", side_effect=RuntimeError("File size too large")),
        ):
            res, err = upload_shoe_model(str(glb), "vayelle-runner")

        assert res is None
        assert "File size too large" in err


class TestAtlasMigrationScript:
    def _fake_uploader(self, fail_ids=None):
        fail_ids = set(fail_ids or [])
        calls = []

        def _uploader(file_path, model_config_id):
            if model_config_id in fail_ids:
                return None, f"Simulated failure for {model_config_id}"
            calls.append(model_config_id)
            return {
                "secure_url": f"https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/{model_config_id}_abc.glb",
                "public_id": f"vayelle/models/shoes/{model_config_id}_abc",
                "asset_id": f"asset_{model_config_id}",
                "version": 1,
                "format": "glb",
                "bytes": os.path.getsize(file_path),
                "resource_type": "image",
                "etag": f"etag_{model_config_id}",
                "sha256": "abc123" * 10 + "abcd",
                "original_filename": os.path.basename(file_path),
                "model_config_id": model_config_id,
                "reused": False,
            }, None

        return _uploader, calls

    def test_preserves_existing_fields_reuses_shared_urls_and_is_idempotent(self, tmp_path):
        client = mongomock.MongoClient()
        col = client.vayelle_db.shoes
        created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        col.insert_many([
            {
                "_id": "existing-cloud-street-oid",
                "shoe_name": "Cloud Street",
                "category": "Sneakers",
                "gender": "Unisex",
                "base_price": 3200.0,
                "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/cloud.jpg",
                "availability": "In Stock",
                "created_at": created_at,
            },
            {
                "_id": "existing-mono-classic-oid",
                "shoe_name": "Mono Classic",
                "category": "Casual",
                "gender": "Men",
                "base_price": 2800.0,
                "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/mono.jpg",
                "availability": "In Stock",
                "created_at": created_at,
            },
            {
                "_id": "manager-custom-oid",
                "shoe_name": "VAYELLE Heel",
                "category": "Heels",
                "gender": "Women",
                "base_price": 3800.0,
                "image_url": "/static/images/custom.jpg",
                "model": {"path": "/static/models/custom/manager_heel.glb"},
                "shoe_type": "customizable",
            },
        ])

        uploader, calls = self._fake_uploader(fail_ids={"vayelle-runner"})
        with patch("scripts.sync_3d_models_to_atlas.backup_shoes_collection", return_value=(tmp_path / "b.json", 3)):
            stats1 = run_sync(execute=True, shoes_col=col, uploader_fn=uploader, skip_env_check=True)

        assert stats1["ok"] is True
        assert len(stats1["upload_failed"]) == 1
        assert len(stats1["db_conflicts"]) == 1  # Manager-uploaded VAYELLE Heel preserved

        # Cloud Street & Mono Classic share cloud-street URL and keep original _id/image_url/price
        cloud_doc = col.find_one({"_id": "existing-cloud-street-oid"})
        mono_doc = col.find_one({"_id": "existing-mono-classic-oid"})
        assert cloud_doc["image_url"] == "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/cloud.jpg"
        assert cloud_doc["base_price"] == 3200.0
        assert cloud_doc["model_url"] == mono_doc["model_url"]
        assert "model" not in cloud_doc  # Did not set model.path

        # Manager-uploaded model was NOT overwritten
        mgr_doc = col.find_one({"_id": "manager-custom-oid"})
        assert mgr_doc["model"]["path"] == "/static/models/custom/manager_heel.glb"
        assert "model_url" not in mgr_doc

        # Failed upload did not insert VAYELLE Runner
        assert col.find_one({"_id": "vayelle-runner"}) is None

        # Inserted imported models exist
        aj1 = col.find_one({"_id": "imported-air_jordan_1"})
        assert aj1 is not None
        assert aj1["model_url"].endswith("imported-air_jordan_1_abc.glb")

        count_after_first = col.count_documents({})
        # Re-run is idempotent (no new docs created)
        with patch("scripts.sync_3d_models_to_atlas.backup_shoes_collection", return_value=(tmp_path / "b2.json", count_after_first)):
            stats2 = run_sync(execute=True, shoes_col=col, uploader_fn=uploader, skip_env_check=True)
        assert col.count_documents({}) == count_after_first
        assert len(stats2["db_inserted"]) == 0


class TestFrontendCloudinaryIntegration:
    def test_studio_and_viewer_receive_cloudinary_model_url(self):
        app = create_app()
        app.config["TESTING"] = True
        client = mongomock.MongoClient()
        col = client.vayelle_db.shoes
        cloud_url = "https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/vayelle-heel_2fdae02086f7.glb"
        col.insert_one({
            "_id": "vayelle-heel",
            "shoe_id": "vayelle-heel",
            "shoe_name": "VAYELLE Heel",
            "category": "Heels",
            "gender": "Women",
            "base_price": 3800.0,
            "image_url": "/static/images/shoe-canvas.jpg",
            "model_config_id": "vayelle-heel",
            "model_url": cloud_url,
            "has_3d_model": True,
            "is_customizable": True,
            "shoe_type": "customizable",
        })

        with (
            patch("app.db.check_db_connection", return_value=(True, "ok")),
            patch("app.db.get_shoes_collection", return_value=col),
            patch("app.db.get_materials_collection", return_value=None),
            patch("app.db.get_soles_collection", return_value=None),
        ):
            studio_resp = client_get = app.test_client().get("/studio?shoe_id=vayelle-heel")
            viewer_resp = app.test_client().get("/viewer?shoe_id=vayelle-heel")

        assert studio_resp.status_code == 200
        studio_html = studio_resp.get_data(as_text=True)
        assert cloud_url in studio_html
        assert "resolveProductModelConfig" in studio_html

        assert viewer_resp.status_code == 200
        viewer_html = viewer_resp.get_data(as_text=True)
        assert cloud_url in viewer_html
        assert "serverModelUrl" in viewer_html

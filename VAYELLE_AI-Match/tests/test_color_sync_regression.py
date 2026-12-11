"""
Regression tests for VAYELLE color & material synchronization across
curated shoes, manually uploaded shoes, Normal 3D, 2D Studio, and Full 3D Viewer.
"""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import mongomock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app


def _make_mock_db():
    client = mongomock.MongoClient()
    col = client.vayelle_db.shoes
    col.insert_many([
        {
            "_id": "6af34e8d8b606f2441dea532",
            "shoe_name": "Urban Runner",
            "category": "Sneakers",
            "gender": "Unisex",
            "base_price": 2500.0,
            "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/runner.jpg",
            "model_config_id": "vayelle-runner",
            "model_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/vayelle-runner_abc.glb",
            "has_3d_model": True,
            "is_customizable": True,
            "shoe_type": "customizable",
        },
        {
            "_id": "6b11aef747b311d9cfaf862c",
            "shoe_name": "Nike SB Custom Sneaker",
            "category": "Sneakers",
            "gender": "Men",
            "base_price": 3450.0,
            "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/nikesb.jpg",
            "model_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/nike-sb.glb",
            "model": None,
            "model_path": None,
            "component_mapping": {
                "categories": {
                    "other": {
                        "key": "other",
                        "label": "Other Customizable Part",
                        "meshes": ["prop_nike_a_01__0"],
                        "materials": ["Scene_-_Root"],
                    }
                }
            },
            "has_3d_model": True,
            "is_customizable": True,
            "shoe_type": "customizable",
        },
        {
            "_id": "6b11bc5e6b487c039680f102",
            "shoe_name": "Men's Largo Slip-On – Taupe",
            "category": "Loafers",
            "gender": "Men",
            "base_price": 1450.0,
            "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/largo.jpg",
            "model_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/models/shoes/largo.glb",
            "model": None,
            "model_path": None,
            "component_mapping": {
                "categories": {
                    "other": {
                        "key": "other",
                        "label": "Other Customizable Part",
                        "meshes": ["Mens_Largo_Slip_On_in_Taupe_gooyS417q4R_1"],
                        "materials": ["scan"],
                    }
                }
            },
            "has_3d_model": True,
            "is_customizable": True,
            "shoe_type": "customizable",
        },
        {
            "_id": "legacy-local-glb-id",
            "shoe_name": "Legacy Local Uploaded Shoe",
            "category": "Sneakers",
            "gender": "Unisex",
            "base_price": 3000.0,
            "image_url": "https://res.cloudinary.com/demo/image/upload/v1/vayelle/shoes/legacy.jpg",
            "model": {"format": "glb", "path": "/static/uploads/models/legacy.glb"},
            "model_path": "/static/uploads/models/legacy.glb",
            "has_3d_model": True,
            "is_customizable": True,
            "shoe_type": "customizable",
        },
    ])
    return col


class TestColorSyncRegression:
    def test_studio_and_viewer_curated_and_uploaded_routes(self):
        app = create_app()
        app.config["TESTING"] = True
        col = _make_mock_db()

        with (
            patch("app.db.check_db_connection", return_value=(True, "ok")),
            patch("app.db.get_shoes_collection", return_value=col),
            patch("app.db.get_materials_collection", return_value=None),
            patch("app.db.get_soles_collection", return_value=None),
        ):
            tc = app.test_client()

            # Test A: Curated shoe + return from Viewer URL params
            studio_curated = tc.get(
                "/studio?shoe_id=6af34e8d8b606f2441dea532&model_config_id=vayelle-runner"
                "&upper=%232563EB&comp_Main_Body=%232563EB&material=leather&sole_style=platform"
            )
            assert studio_curated.status_code == 200
            html_a = studio_curated.get_data(as_text=True)
            assert "vayelle-runner_abc.glb" in html_a
            assert "if (product.shoe_type === 'regular' || (modelConfig && modelConfig.components)) return '';" in html_a
            assert "if (typeof _studioCompColors !== 'undefined') _studioCompColors[compKey] = val;" in html_a

            viewer_curated = tc.get("/viewer?shoe_id=6af34e8d8b606f2441dea532&model_config_id=vayelle-runner")
            assert viewer_curated.status_code == 200
            assert "vayelle-runner_abc.glb" in viewer_curated.get_data(as_text=True)

            # Test B: Manually uploaded Nike SB & Men's Largo
            for sid, mesh_name in [
                ("6b11aef747b311d9cfaf862c", "prop_nike_a_01__0"),
                ("6b11bc5e6b487c039680f102", "Mens_Largo_Slip_On_in_Taupe_gooyS417q4R_1"),
            ]:
                s_resp = tc.get(f"/studio?shoe_id={sid}")
                v_resp = tc.get(f"/viewer?shoe_id={sid}")
                assert s_resp.status_code == 200
                assert v_resp.status_code == 200
                assert mesh_name in s_resp.get_data(as_text=True)
                assert mesh_name in v_resp.get_data(as_text=True)

            # Legacy Manager-uploaded shoe with local model.path
            legacy_resp = tc.get("/studio?shoe_id=legacy-local-glb-id")
            assert legacy_resp.status_code == 200
            assert "/static/uploads/models/legacy.glb" in legacy_resp.get_data(as_text=True)

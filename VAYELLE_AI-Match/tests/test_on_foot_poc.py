"""Tests for Phase 1 Photographic 2D On-Foot Preview PoC (VAYELLE Runner only)."""
from pathlib import Path
import struct
import pytest

from app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]
POC_ROOT = PROJECT_ROOT / "app" / "static" / "images" / "on_foot_poc"
REQUIRED_MASKS = [
    "upper.png",
    "sole.png",
    "laces.png",
    "side_panel_outer.png",
    "toe_cap.png",
    "heel_counter.png",
]


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_poc_sources_documented():
    sources = POC_ROOT / "SOURCES.md"
    assert sources.is_file()
    text = sources.read_text(encoding="utf-8")
    assert "unsplash.com" in text.lower()
    assert "pexels.com" in text.lower()
    assert "license" in text.lower()


@pytest.mark.parametrize("folder", ["mens_urban_street", "womens_editorial_studio"])
def test_poc_base_and_masks_exist_with_exact_dimensions(folder):
    folder_path = POC_ROOT / folder
    base = folder_path / "base.jpg"
    assert base.is_file()
    base_bytes = base.read_bytes()
    assert base_bytes[:3] == b"\xff\xd8\xff"
    assert len(base_bytes) > 50_000

    for mask_name in REQUIRED_MASKS:
        mask_path = folder_path / mask_name
        assert mask_path.is_file(), f"Missing mask {mask_path}"
        data = mask_path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        # PNG IHDR chunk width/height at bytes 16..24
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (1600, 1000)


def test_poc_route_and_existing_routes_work(client):
    res = client.get("/on-foot-poc")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "VAYELLE Runner" in html
    assert "pocCanvas" in html
    assert "vayelle_on_foot_poc.js" in html

    # Existing 3D On-Foot Preview remains intact until PoC is approved
    res_old = client.get("/on-foot?shoe_id=vayelle-runner")
    assert res_old.status_code == 200
    assert "vayelle_on_foot.js" in res_old.get_data(as_text=True)

"""Tests for VAYELLE On-Foot Preview templates, category detection, and routes."""
from pathlib import Path
import pytest

from app import create_app
from app.on_foot_templates import (
    ON_FOOT_TEMPLATES,
    get_on_foot_templates,
    resolve_on_foot_context,
)
from app.static_catalog import get_static_shoe


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ON_FOOT_DIR = PROJECT_ROOT / "app" / "static" / "images" / "on_foot"


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_template_image_files_exist_and_are_valid_jpegs():
    assert len(ON_FOOT_TEMPLATES) == 6
    men_count = sum(1 for t in ON_FOOT_TEMPLATES if t["gender"] == "men")
    women_count = sum(1 for t in ON_FOOT_TEMPLATES if t["gender"] == "women")
    assert men_count == 3
    assert women_count == 3

    for tpl in ON_FOOT_TEMPLATES:
        rel = tpl["local_url"].lstrip("/")
        path = PROJECT_ROOT / "app" / rel[len("app/"):] if rel.startswith("app/") else PROJECT_ROOT / "app" / rel
        assert path.is_file(), f"Missing template image: {path}"
        header = path.read_bytes()[:3]
        assert header == b"\xff\xd8\xff", f"Invalid JPEG magic bytes in {path}"
        assert path.stat().st_size > 10_000


def test_category_and_gender_context_detection():
    # Men's shoe
    mono = get_static_shoe("mono-classic")
    ctx_men = resolve_on_foot_context(mono)
    assert ctx_men["product_gender"] == "men"
    assert ctx_men["default_context"] == "men"
    assert ctx_men["allow_gender_switch"] is False

    # Women's sneaker
    retro = get_static_shoe("retro-flex")
    ctx_women = resolve_on_foot_context(retro)
    assert ctx_women["product_gender"] == "women"
    assert ctx_women["default_context"] == "women"
    assert ctx_women["allow_gender_switch"] is False

    # Women's heel
    heel = get_static_shoe("vayelle-heel")
    ctx_heel = resolve_on_foot_context(heel)
    assert ctx_heel["product_gender"] == "women"
    assert ctx_heel["default_context"] == "women"
    assert ctx_heel["is_heel"] is True
    assert ctx_heel["allow_gender_switch"] is False

    # Unisex sneaker
    runner = get_static_shoe("vayelle-runner")
    ctx_unisex = resolve_on_foot_context(runner)
    assert ctx_unisex["product_gender"] == "unisex"
    assert ctx_unisex["allow_gender_switch"] is True

    # Missing metadata safe fallback
    ctx_empty = resolve_on_foot_context({})
    assert ctx_empty["default_context"] in ("men", "women")
    assert ctx_empty["allow_gender_switch"] is True


def test_template_cloudinary_vs_local_resolution(monkeypatch):
    monkeypatch.delenv("ON_FOOT_CLOUDINARY_BASE_URL", raising=False)
    monkeypatch.delenv("CLOUDINARY_ON_FOOT_BASE_URL", raising=False)
    local_templates = get_on_foot_templates()
    assert len(local_templates) == 6
    assert all(t["delivery_source"] == "local" for t in local_templates)
    assert all(t["image_url"].startswith("/static/images/on_foot/") for t in local_templates)

    monkeypatch.setenv("ON_FOOT_CLOUDINARY_BASE_URL", "https://res.cloudinary.com/demo/image/upload")
    cdn_templates = get_on_foot_templates("women")
    assert len(cdn_templates) == 3
    assert all(t["gender"] == "women" for t in cdn_templates)
    assert all(t["delivery_source"] == "cloudinary" for t in cdn_templates)
    assert all("https://res.cloudinary.com/demo/image/upload/f_auto,q_auto/vayelle/on_foot/" in t["image_url"] for t in cdn_templates)


def test_on_foot_api_and_pages_integration(client):
    res_api = client.get("/api/on-foot/templates")
    assert res_api.status_code == 200
    data = res_api.get_json()
    assert len(data["templates"]) == 6

    res_men = client.get("/api/on-foot/templates?gender=men")
    assert res_men.status_code == 200
    assert all(t["gender"] == "men" for t in res_men.get_json()["templates"])

    for url in [
        "/studio?shoe_id=vayelle-runner",
        "/peel-off/vayelle-runner",
        "/viewer?shoe_id=vayelle-runner",
    ]:
        resp = client.get(url)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "Preview on Foot" in html
        assert "vayelle_on_foot.js" in html
        assert "on_foot_preview.css" in html
        assert "vyOnFootModal" in html

    # Peel-off workspace button specifically present
    peel_html = client.get("/peel-off/vayelle-runner").get_data(as_text=True)
    assert "peelOffOnFootBtn" in peel_html

    # Standalone /on-foot route for Men's, Women's, and Unisex
    for url, expected_label in [
        ("/on-foot?shoe_id=mono-classic", "Men&#39;s On-Foot Preview"),
        ("/on-foot?shoe_id=vayelle-heel", "Women&#39;s On-Foot Preview"),
        ("/on-foot?shoe_id=vayelle-runner", "Unisex On-Foot Preview"),
    ]:
        resp = client.get(url)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "onFootCanvas" in html
        assert "vayelle_on_foot.js" in html
        assert expected_label in html

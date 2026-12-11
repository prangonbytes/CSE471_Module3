"""
VAYELLE — Decoration Assets Migration to Cloudinary & MongoDB Atlas
Uploads local studio decoration assets listed in `app/static/designs/metadata.json`
to Cloudinary (`vayelle/decorations/<asset_id>`) and upserts their metadata and
Cloudinary references into MongoDB `design_assets`.

Idempotent: checks Cloudinary first before uploading, upserts by unique `asset_id`
in MongoDB, and leaves all original local files untouched.

Usage:
  py -3.13 scripts/sync_decorations_to_atlas.py
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")

import app.db as app_db
from app.cloudinary_service import (
    configure_cloudinary,
    is_cloudinary_configured,
    upload_decoration_asset,
)


def run_decoration_sync(metadata_path=None, col=None, uploader_fn=None):
    """Migrate decoration metadata & image files to Cloudinary and MongoDB."""
    meta_file = Path(metadata_path) if metadata_path else (PROJECT_ROOT / "app" / "static" / "designs" / "metadata.json")
    if not meta_file.is_file():
        raise FileNotFoundError(f"Decoration metadata file not found: {meta_file}")

    if uploader_fn is None:
        if not is_cloudinary_configured() or not configure_cloudinary():
            raise RuntimeError("Cloudinary credentials are not configured; cannot migrate decoration assets.")
        uploader_fn = upload_decoration_asset

    if col is None:
        db_ok, db_msg = app_db.check_db_connection()
        if not db_ok:
            raise RuntimeError(f"MongoDB connection failed: {db_msg}")
        col = app_db.get_design_assets_collection()
        if col is None:
            raise RuntimeError("MongoDB design_assets collection is unavailable.")

    try:
        col.create_index("asset_id", unique=True)
    except Exception:
        pass

    assets = json.loads(meta_file.read_text(encoding="utf-8"))
    stats = {
        "total": len(assets),
        "reused_in_cloudinary": 0,
        "uploaded_to_cloudinary": 0,
        "upserted_mongodb": 0,
        "failed": [],
    }

    now = datetime.now(timezone.utc)
    for idx, item in enumerate(assets):
        asset_id = str(item.get("asset_id") or "").strip()
        rel_web_path = str(item.get("image_path") or "").strip()
        if not asset_id or not rel_web_path:
            stats["failed"].append({"asset_id": asset_id or f"index_{idx}", "error": "Missing asset_id or image_path"})
            continue

        local_file = PROJECT_ROOT / "app" / rel_web_path.lstrip("/")
        upload_res, err = uploader_fn(str(local_file), asset_id)
        if err or not upload_res:
            stats["failed"].append({"asset_id": asset_id, "error": err or "Upload failed"})
            continue

        if upload_res.get("reused"):
            stats["reused_in_cloudinary"] += 1
        else:
            stats["uploaded_to_cloudinary"] += 1

        doc = dict(item)
        doc.update({
            "asset_id": asset_id,
            "image_path": upload_res["secure_url"],
            "cloudinary_url": upload_res["secure_url"],
            "cloudinary_public_id": upload_res["public_id"],
            "format": upload_res.get("format"),
            "source_local_path": rel_web_path,
            "is_active": True,
            "sort_order": idx,
            "updated_at": now,
        })

        col.update_one(
            {"asset_id": asset_id},
            {"$set": doc, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        stats["upserted_mongodb"] += 1

    stats["mongodb_total"] = col.count_documents({})
    return stats


def main():
    try:
        stats = run_decoration_sync()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Decoration sync complete: total={stats['total']}, "
        f"already_in_cloudinary={stats['reused_in_cloudinary']}, "
        f"uploaded={stats['uploaded_to_cloudinary']}, "
        f"upserted_mongodb={stats['upserted_mongodb']}, "
        f"mongodb_total={stats['mongodb_total']}, "
        f"failed={len(stats['failed'])}"
    )
    for fail in stats["failed"]:
        print(f"  FAILED: {fail['asset_id']} -> {fail['error']}", file=sys.stderr)
    return 1 if stats["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

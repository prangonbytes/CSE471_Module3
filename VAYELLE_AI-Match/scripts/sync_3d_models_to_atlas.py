"""
VAYELLE — 3D GLB Model Migration to Cloudinary & MongoDB Atlas
Safely uploads active configured 3D GLB models to Cloudinary (resource_type="image",
untransformed, under 'vayelle/models/shoes') and attaches their secure URLs and
metadata to matching product documents in `vayelle_db.shoes`.

Safety guarantees:
- Dry-run by default (--dry-run); requires explicit --execute for writes.
- Verifies MongoDB Atlas connection and exact DB_NAME ('vayelle_db'); refuses localhost fallback.
- Never drops, deletes, or replaces the existing `shoes` collection.
- Uses $set for model-related fields only, preserving images, prices, categories, and _id.
- Preserves genuine Manager-uploaded `model.path` / `model_path` records.
- Deduplicates identical GLB binaries by SHA-256 checksum.

Usage:
  python scripts/sync_3d_models_to_atlas.py --dry-run
  python scripts/sync_3d_models_to_atlas.py --execute
"""

import argparse
import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from bson import json_util
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Load .env explicitly from project root (never overwrite or print secrets)
load_dotenv(PROJECT_ROOT / ".env")

from config import Config
import app.db as app_db
from app.cloudinary_service import (
    DEFAULT_MODEL_FOLDER,
    build_model_public_id,
    configure_cloudinary,
    is_cloudinary_configured,
    upload_shoe_model,
    validate_glb_file,
)
from app.static_catalog import STATIC_SHOES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("sync_3d_models_to_atlas")

EXPECTED_DB_NAME = "vayelle_db"


def _slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", str(value or "").strip().lower()).strip("-")


def parse_shoe_configs_js(configs_path=None):
    """Parse VAYELLE_SHOE_CONFIGS from app/static/js/shoe_configs.js."""
    path = Path(configs_path) if configs_path else (PROJECT_ROOT / "app" / "static" / "js" / "shoe_configs.js")
    text = path.read_text(encoding="utf-8")
    start_marker = "var VAYELLE_SHOE_CONFIGS = "
    start_idx = text.find(start_marker)
    if start_idx == -1:
        raise ValueError(f"Could not find VAYELLE_SHOE_CONFIGS in {path}")
    json_start = text.index("{", start_idx)
    end_idx = text.find(";\n\n/**", json_start)
    if end_idx == -1:
        end_idx = text.index("};", json_start) + 1
    else:
        end_idx += 1
    raw_json = text[json_start:end_idx]
    if raw_json.endswith(";"):
        raw_json = raw_json[:-1]
    return json.loads(raw_json)


def discover_configured_models(configs_path=None):
    """
    Discover all active 3D GLB models referenced by VAYELLE_SHOE_CONFIGS.
    Returns (models_list, duplicate_groups, unconfigured_glbs).
    """
    configs = parse_shoe_configs_js(configs_path)
    models = []
    sha_groups = {}

    for config_id, cfg in configs.items():
        if not isinstance(cfg, dict):
            continue  # Skip alias strings like "urban-runner": "vayelle-runner"
        model_path = cfg.get("modelPath")
        if not model_path:
            continue

        rel_from_app = model_path.lstrip("/")
        abs_path = PROJECT_ROOT / "app" / rel_from_app
        rel_source = f"app/{rel_from_app}"

        valid, err, meta = validate_glb_file(str(abs_path))
        entry = {
            "model_config_id": config_id,
            "display_name": cfg.get("displayName", config_id),
            "web_model_path": model_path,
            "source_path": rel_source,
            "abs_path": str(abs_path),
            "valid": valid,
            "error": err,
            "bytes": meta["bytes"] if meta else 0,
            "sha256": meta["sha256"] if meta else None,
            "original_filename": meta["original_filename"] if meta else os.path.basename(abs_path),
            "intended_public_id": (
                build_model_public_id(config_id, meta["sha256"], folder=DEFAULT_MODEL_FOLDER)
                if meta else None
            ),
        }
        models.append(entry)
        if meta:
            sha_groups.setdefault(meta["sha256"], []).append(rel_source)

    # Check other GLBs under app/static for duplicates or unconfigured preview-only assets
    configured_abs = {os.path.normpath(m["abs_path"]) for m in models}
    duplicate_files = []
    unconfigured_glbs = []
    static_root = PROJECT_ROOT / "app" / "static"
    for glb_path in sorted(static_root.rglob("*.glb")):
        norm = os.path.normpath(str(glb_path))
        if norm in configured_abs:
            continue
        sha = hashlib.sha256(glb_path.read_bytes()).hexdigest()
        rel = glb_path.relative_to(PROJECT_ROOT).as_posix()
        if sha in sha_groups:
            duplicate_files.append({"path": rel, "sha256": sha, "duplicate_of": sha_groups[sha][0]})
        else:
            unconfigured_glbs.append({"path": rel, "sha256": sha, "bytes": glb_path.stat().st_size})

    return models, duplicate_files, unconfigured_glbs


def verify_environment_and_connections(require_atlas=True):
    """
    Verify MongoDB Atlas and Cloudinary configuration without exposing secrets.
    Returns (ok, details_dict_or_error).
    """
    uri = Config.MONGO_URI or ""
    db_name = Config.DB_NAME or ""

    if db_name != EXPECTED_DB_NAME:
        return False, f"DB_NAME must be '{EXPECTED_DB_NAME}', got '{db_name}'."

    is_local = "localhost" in uri.lower() or "127.0.0.1" in uri
    is_atlas = "mongodb+srv://" in uri.lower() or "mongodb.net" in uri.lower()
    if require_atlas and (is_local or not is_atlas):
        return False, "MONGO_URI does not point to a MongoDB Atlas deployment (refusing local fallback)."

    if not is_cloudinary_configured():
        return False, "Cloudinary credentials are missing from environment variables."

    db_ok, db_msg = app_db.check_db_connection()
    if not db_ok:
        return False, f"MongoDB connection failed: {db_msg}"

    masked_host = uri.split("@")[-1].split("/")[0].split("?")[0] if "@" in uri else "configured-host"
    return True, {
        "mongo_host": masked_host,
        "db_name": db_name,
        "cloudinary_cloud": Config.CLOUDINARY_CLOUD_NAME,
    }


def match_existing_product(product, existing_docs):
    """
    Safely match a catalog product against existing MongoDB documents using
    stable identifiers (shoe_id, _id, shoe_name, name) — never solely model_config_id.

    Returns:
        ("matched", doc)
        ("none", None)
        ("conflict", [matching_docs])
    """
    p_id = str(product.get("_id") or "").strip()
    p_shoe_id = str(product.get("shoe_id") or "").strip()
    p_name_slug = _slugify(product.get("shoe_name") or product.get("name") or "")

    matches = []
    seen_doc_ids = set()

    for doc in existing_docs:
        doc_oid = str(doc.get("_id"))
        doc_shoe_id = str(doc.get("shoe_id") or "").strip()
        doc_name_slug = _slugify(doc.get("shoe_name") or doc.get("name") or "")

        is_match = False
        if p_id and doc_oid == p_id:
            is_match = True
        elif p_shoe_id and (doc_oid == p_shoe_id or doc_shoe_id == p_shoe_id):
            is_match = True
        elif p_name_slug and doc_name_slug and doc_name_slug == p_name_slug:
            is_match = True

        if is_match and doc_oid not in seen_doc_ids:
            seen_doc_ids.add(doc_oid)
            matches.append(doc)

    if len(matches) == 1:
        return "matched", matches[0]
    if len(matches) > 1:
        return "conflict", matches
    return "none", None


def has_manager_custom_model(doc):
    """Return True if an existing DB document has a separate Manager-uploaded GLB."""
    if not doc:
        return False
    model_obj = doc.get("model") if isinstance(doc.get("model"), dict) else {}
    return bool(model_obj.get("path") or doc.get("model_path"))


def build_model_update_fields(model_meta, source_path):
    """Build the $set payload for attaching a Cloudinary 3D model to a shoe document."""
    return {
        "model_url": model_meta["secure_url"],
        "cloudinary_model": {
            "provider": "cloudinary",
            "resource_type": model_meta["resource_type"],
            "format": model_meta["format"],
            "public_id": model_meta["public_id"],
            "asset_id": model_meta["asset_id"],
            "secure_url": model_meta["secure_url"],
            "version": model_meta["version"],
            "bytes": model_meta["bytes"],
            "sha256": model_meta["sha256"],
            "original_filename": model_meta["original_filename"],
            "source_path": source_path,
        },
        "model_config_id": model_meta["model_config_id"],
        "has_3d_model": True,
        "is_customizable": True,
        "shoe_type": "customizable",
    }


def backup_shoes_collection(shoes_col, backup_dir=None):
    """Write a timestamped JSON backup of `shoes` before any mutation."""
    target_dir = Path(backup_dir) if backup_dir else (PROJECT_ROOT / "scratch" / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_path = target_dir / f"shoes_backup_{ts}.json"
    docs = list(shoes_col.find())
    backup_path.write_text(json_util.dumps(docs, indent=2), encoding="utf-8")
    return backup_path, len(docs)


def run_sync(execute=False, shoes_col=None, uploader_fn=upload_shoe_model, skip_env_check=False):
    """
    Execute dry-run or live 3D model migration to Cloudinary and MongoDB Atlas.
    Accepts optional `shoes_col` and `uploader_fn` for unit testing.
    """
    if not skip_env_check:
        ok, info = verify_environment_and_connections(require_atlas=True)
        if not ok:
            logger.error("Environment/connection check failed: %s", info)
            return {"ok": False, "error": info}
        logger.info(
            "Verified Atlas host=%s db=%s cloudinary_cloud=%s",
            info["mongo_host"], info["db_name"], info["cloudinary_cloud"],
        )

    if shoes_col is None:
        shoes_col = app_db.get_shoes_collection()
        if shoes_col is None:
            return {"ok": False, "error": "Could not obtain shoes collection."}

    models, duplicate_files, unconfigured_glbs = discover_configured_models()
    model_by_config = {m["model_config_id"]: m for m in models}

    total_bytes = sum(m["bytes"] for m in models if m["valid"])
    logger.info(
        "Discovered %d configured GLB models (%.2f MiB total), %d duplicate files skipped, %d unconfigured GLBs.",
        len(models), total_bytes / (1024 * 1024), len(duplicate_files), len(unconfigured_glbs),
    )

    invalid_models = [m for m in models if not m["valid"]]
    for m in invalid_models:
        logger.error("Invalid model %s: %s", m["model_config_id"], m["error"])

    # Determine catalog products backed by 3D models
    catalog_3d_products = [
        p for p in STATIC_SHOES
        if p.get("model_config_id") and p.get("shoe_type") == "customizable"
    ]

    existing_docs = list(shoes_col.find())
    logger.info("Existing documents in vayelle_db.shoes: %d", len(existing_docs))

    stats = {
        "ok": True,
        "mode": "execute" if execute else "dry-run",
        "configured_models": len(models),
        "invalid_models": len(invalid_models),
        "duplicate_files_skipped": duplicate_files,
        "unconfigured_glbs": unconfigured_glbs,
        "uploaded": [],
        "reused": [],
        "upload_failed": [],
        "db_updated": [],
        "db_inserted": [],
        "db_conflicts": [],
        "backup_path": None,
    }

    if not execute:
        for p in catalog_3d_products:
            status, match = match_existing_product(p, existing_docs)
            if status == "conflict":
                stats["db_conflicts"].append({"product": p.get("shoe_name"), "reason": "Multiple matching docs"})
            elif status == "matched":
                if has_manager_custom_model(match):
                    stats["db_conflicts"].append({
                        "product": p.get("shoe_name"),
                        "_id": str(match.get("_id")),
                        "reason": "Has Manager-uploaded model.path/model_path",
                    })
                else:
                    stats["db_updated"].append({
                        "shoe_name": p.get("shoe_name"),
                        "_id": str(match.get("_id")),
                        "model_config_id": p.get("model_config_id"),
                    })
            else:
                stats["db_inserted"].append({
                    "shoe_name": p.get("shoe_name"),
                    "_id": str(p.get("_id")),
                    "model_config_id": p.get("model_config_id"),
                })
        return stats

    # --execute mode: back up collection first
    backup_path, backup_count = backup_shoes_collection(shoes_col)
    stats["backup_path"] = str(backup_path)
    logger.info("Backed up %d shoe documents to %s", backup_count, backup_path)

    # Upload or reuse each unique configured GLB once (keyed by SHA-256 and model_config_id)
    uploaded_by_config = {}
    uploaded_by_sha = {}
    for m in models:
        cid = m["model_config_id"]
        if not m["valid"]:
            stats["upload_failed"].append({"model_config_id": cid, "error": m["error"]})
            continue
        if m["sha256"] in uploaded_by_sha:
            uploaded_by_config[cid] = uploaded_by_sha[m["sha256"]]
            continue

        meta, err = uploader_fn(m["abs_path"], cid)
        if err or not meta:
            logger.error("Upload failed for %s: %s", cid, err)
            stats["upload_failed"].append({"model_config_id": cid, "error": err or "Unknown upload error"})
            continue

        uploaded_by_config[cid] = meta
        uploaded_by_sha[m["sha256"]] = meta
        if meta.get("reused"):
            stats["reused"].append({"model_config_id": cid, "public_id": meta["public_id"], "secure_url": meta["secure_url"]})
            logger.info("Reused Cloudinary asset for %s -> %s", cid, meta["public_id"])
        else:
            stats["uploaded"].append({"model_config_id": cid, "public_id": meta["public_id"], "secure_url": meta["secure_url"]})
            logger.info("Uploaded GLB for %s -> %s", cid, meta["public_id"])

    # Update or insert matching MongoDB product records
    for p in catalog_3d_products:
        cid = p.get("model_config_id")
        if cid not in uploaded_by_config:
            logger.warning("Skipping DB update for '%s' because upload for '%s' did not succeed.", p.get("shoe_name"), cid)
            continue

        model_meta = uploaded_by_config[cid]
        source_path = model_by_config[cid]["source_path"]
        model_fields = build_model_update_fields(model_meta, source_path)

        status, match = match_existing_product(p, existing_docs)
        if status == "conflict":
            logger.warning("Conflict: multiple DB docs matched '%s'; skipping.", p.get("shoe_name"))
            stats["db_conflicts"].append({"product": p.get("shoe_name"), "reason": "Multiple matching docs"})
            continue

        if status == "matched":
            if has_manager_custom_model(match):
                logger.warning("Conflict: '%s' (%s) has Manager-uploaded model.path; preserving.", p.get("shoe_name"), match.get("_id"))
                stats["db_conflicts"].append({
                    "product": p.get("shoe_name"),
                    "_id": str(match.get("_id")),
                    "reason": "Has Manager-uploaded model.path/model_path",
                })
                continue

            shoes_col.update_one({"_id": match["_id"]}, {"$set": model_fields})
            stats["db_updated"].append({
                "shoe_name": match.get("shoe_name") or p.get("shoe_name"),
                "_id": str(match["_id"]),
                "model_config_id": cid,
                "model_url": model_meta["secure_url"],
            })
        else:
            new_doc = dict(p)
            new_doc.update(model_fields)
            new_doc.setdefault("availability", "In Stock")
            new_doc.setdefault("created_at", datetime.now(timezone.utc))
            new_doc.setdefault("created_by", "system")
            shoes_col.insert_one(new_doc)
            existing_docs.append(new_doc)
            stats["db_inserted"].append({
                "shoe_name": new_doc.get("shoe_name"),
                "_id": str(new_doc.get("_id")),
                "model_config_id": cid,
                "model_url": model_meta["secure_url"],
            })

    return stats


def main():
    parser = argparse.ArgumentParser(description="Sync VAYELLE 3D GLB models to Cloudinary and MongoDB Atlas.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Inspect inventory and planned DB changes without uploading or writing (default).")
    group.add_argument("--execute", action="store_true", help="Upload GLB models to Cloudinary and update MongoDB Atlas.")
    args = parser.parse_args()

    execute = bool(args.execute)
    logger.info("Starting 3D GLB migration in %s mode...", "EXECUTE" if execute else "DRY-RUN")
    stats = run_sync(execute=execute)
    if not stats.get("ok"):
        logger.error("Migration aborted: %s", stats.get("error"))
        sys.exit(1)

    print("\n=== VAYELLE 3D GLB Migration Summary ===")
    print(f"Mode:                     {stats['mode']}")
    print(f"Configured GLB models:    {stats['configured_models']}")
    print(f"Invalid models:           {stats['invalid_models']}")
    print(f"Duplicate files skipped:  {len(stats['duplicate_files_skipped'])}")
    print(f"Unconfigured GLBs:        {len(stats['unconfigured_glbs'])}")
    if execute:
        print(f"Cloudinary uploaded:      {len(stats['uploaded'])}")
        print(f"Cloudinary reused:        {len(stats['reused'])}")
        print(f"Upload failures:          {len(stats['upload_failed'])}")
        print(f"Backup file:              {stats['backup_path']}")
    print(f"MongoDB docs to update:   {len(stats['db_updated'])}")
    print(f"MongoDB docs to insert:   {len(stats['db_inserted'])}")
    print(f"Conflicts / preserved:    {len(stats['db_conflicts'])}")

    if stats["unconfigured_glbs"]:
        print("\nUnconfigured preview-only GLBs (not added to catalog):")
        for u in stats["unconfigured_glbs"]:
            print(f"  - {u['path']} ({u['bytes']} bytes)")
    if stats["db_conflicts"]:
        print("\nConflicts:")
        for c in stats["db_conflicts"]:
            print(f"  - {c}")
    if stats.get("upload_failed"):
        print("\nUpload failures:")
        for f in stats["upload_failed"]:
            print(f"  - {f}")
        sys.exit(2)


if __name__ == "__main__":
    main()

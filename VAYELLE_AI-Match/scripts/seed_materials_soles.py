"""
VAYELLE — Idempotent Material & Sole Seeding Tool (Module 2: Athoy)
Seeds the `materials` and `soles` collections in MongoDB with the baseline
Studio options without creating duplicates or overwriting admin-managed records.

Safety rules:
- Dry-run by default unless `--execute` is explicitly passed.
- Uses `update_one({'slug': ...}, {'$setOnInsert': ...}, upsert=True)` so:
  1. Re-running never creates duplicate records.
  2. Existing administrator-managed records (prices, availability, active flags)
     are never overwritten.
  3. Existing records are never deleted.

Usage (development database configured in `.env`):
  py -3.13 scripts/seed_materials_soles.py --dry-run
  py -3.13 scripts/seed_materials_soles.py --execute
"""

import os
import sys
import argparse
import logging
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

from config import Config
from app import db as app_db

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("seed_materials_soles")

BASELINE_MATERIALS = [
    {
        "slug": "leather",
        "name": "Leather",
        "subtitle": "smooth PBR",
        "group": "natural",
        "group_label": "Natural finishes",
        "extra_cost": 0.0,
        "available": True,
        "is_active": True,
        "durability": 5,
        "description": "Premium genuine leather — smooth, breathable, ages beautifully.",
        "sort_order": 1,
    },
    {
        "slug": "suede",
        "name": "Suede",
        "subtitle": "soft nap",
        "group": "natural",
        "group_label": "Natural finishes",
        "extra_cost": 200.0,
        "available": True,
        "is_active": True,
        "durability": 4,
        "description": "Rich brushed suede with soft napped texture.",
        "sort_order": 2,
    },
    {
        "slug": "mesh",
        "name": "Mesh",
        "subtitle": "breathable",
        "group": "textile",
        "group_label": "Textile finishes",
        "extra_cost": 100.0,
        "available": True,
        "is_active": True,
        "durability": 3,
        "description": "Lightweight breathable athletic mesh weave.",
        "sort_order": 3,
    },
    {
        "slug": "canvas",
        "name": "Canvas",
        "subtitle": "woven",
        "group": "textile",
        "group_label": "Textile finishes",
        "extra_cost": 0.0,
        "available": True,
        "is_active": True,
        "durability": 3,
        "description": "Classic woven cotton canvas — lightweight and flexible.",
        "sort_order": 4,
    },
    {
        "slug": "synthetic",
        "name": "Synthetic",
        "subtitle": "technical",
        "group": "performance",
        "group_label": "Performance finish",
        "extra_cost": 150.0,
        "available": True,
        "is_active": True,
        "durability": 4,
        "description": "Engineered all-weather technical upper.",
        "sort_order": 5,
    },
]

BASELINE_SOLES = [
    {
        "slug": "flat",
        "name": "Flat Classic",
        "subtitle": "low-profile",
        "extra_cost": 0.0,
        "available": True,
        "is_active": True,
        "description": "Ultra-thin low-profile sole for a grounded feel.",
        "sort_order": 1,
    },
    {
        "slug": "platform",
        "name": "Platform",
        "subtitle": "elevated",
        "extra_cost": 300.0,
        "available": True,
        "is_active": True,
        "description": "Elevated platform sole for bold street presence.",
        "sort_order": 2,
    },
    {
        "slug": "chunky",
        "name": "Chunky (Lugged)",
        "subtitle": "lugged tread",
        "extra_cost": 400.0,
        "available": True,
        "is_active": True,
        "description": "Sculpted lugged outsole with rugged grip.",
        "sort_order": 3,
    },
    {
        "slug": "runner",
        "name": "Runner Spring",
        "subtitle": "cushioned",
        "extra_cost": 250.0,
        "available": True,
        "is_active": True,
        "description": "Responsive cushioned midsole built for daily miles.",
        "sort_order": 4,
    },
    {
        "slug": "wedge",
        "name": "Wedge Heel",
        "subtitle": "angled lift",
        "extra_cost": 350.0,
        "available": True,
        "is_active": True,
        "description": "Contoured wedge sole with gradual heel lift.",
        "sort_order": 5,
    },
]


def seed_collection(col, items, label, dry_run=True):
    """Idempotently seeds `items` into `col` keyed by `slug` using `$setOnInsert`."""
    inserted = 0
    existing = 0
    now = datetime.now(timezone.utc)

    if not dry_run:
        try:
            col.create_index("slug", unique=True)
        except Exception as exc:
            logger.warning("Could not ensure unique slug index on %s: %s", label, exc)

    for item in items:
        slug = item["slug"]
        found = col.find_one({"slug": slug}) if col is not None else None
        if found is not None:
            existing += 1
            logger.info("[%s] Exists (preserved): slug=%s name=%s extra_cost=%s available=%s",
                        label, slug, found.get("name"), found.get("extra_cost"), found.get("available"))
            continue

        if dry_run:
            inserted += 1
            logger.info("[%s] [DRY-RUN] Would insert: slug=%s name=%s extra_cost=%s available=%s",
                        label, slug, item["name"], item["extra_cost"], item["available"])
        else:
            doc = dict(item)
            doc["created_at"] = now
            doc["updated_at"] = now
            res = col.update_one({"slug": slug}, {"$setOnInsert": doc}, upsert=True)
            if res.upserted_id is not None:
                inserted += 1
                logger.info("[%s] Inserted: slug=%s _id=%s", label, slug, res.upserted_id)
            else:
                existing += 1

    return {"inserted": inserted, "existing": existing}


def run_seed(dry_run=True):
    ok, msg = app_db.check_db_connection()
    if not ok:
        logger.error("MongoDB connection failed: %s", msg)
        return {"success": False, "error": msg}

    mat_col = app_db.get_materials_collection()
    sol_col = app_db.get_soles_collection()
    if mat_col is None or sol_col is None:
        logger.error("Could not obtain materials or soles collection.")
        return {"success": False, "error": "Collections unavailable"}

    logger.info("Target DB: %s | Mode: %s", Config.DB_NAME, "DRY-RUN" if dry_run else "EXECUTE")
    mat_summary = seed_collection(mat_col, BASELINE_MATERIALS, "materials", dry_run=dry_run)
    sol_summary = seed_collection(sol_col, BASELINE_SOLES, "soles", dry_run=dry_run)
    logger.info("Summary -> materials: %s | soles: %s", mat_summary, sol_summary)
    return {"success": True, "materials": mat_summary, "soles": sol_summary}


def main():
    parser = argparse.ArgumentParser(description="Idempotently seed VAYELLE materials and soles in MongoDB.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Preview changes without writing to MongoDB (default).")
    group.add_argument("--execute", action="store_true", help="Execute upserts against MongoDB.")
    args = parser.parse_args()

    dry_run = not args.execute
    result = run_seed(dry_run=dry_run)
    if not result.get("success"):
        sys.exit(1)


if __name__ == "__main__":
    main()

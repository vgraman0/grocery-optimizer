"""Scraper orchestrator.

Reads items.json, fetches all (item × store) pairs concurrently, reranks,
tags each result with unit info, and writes an atomic prices.json to the
path configured in config.json.

Run:    python -m backend.run_scraper
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from backend import fetch_hmart, fetch_instacart, rerank, units
from backend.stores import STORES, STORES_BY_ID

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(message)s",
    level=logging.INFO,
    stream=sys.stderr,
)
log = logging.getLogger("scraper")

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
ITEMS_PATH = ROOT / "items.json"

Fetcher = Callable[[str, str], Awaitable[list[dict]]]
FETCHERS: dict[str, Fetcher] = {
    "westside": fetch_instacart.fetch,
    "morton":   fetch_instacart.fetch,
    "hmart":       fetch_hmart.fetch,
    "duane_reade": fetch_instacart.fetch,
}

# Minimum fraction of (item × store) pairs that must return non-empty results
# before we overwrite prices.json. Anything lower means something's seriously
# wrong — we'd rather serve stale-but-good data than wipe the catalog.
MIN_SUCCESS_FRACTION = 0.5

RERANK_LIMIT = 8


def _tag_units(it: dict) -> None:
    name = it.get("name") or ""
    parsed = units.parse_size(it.get("size") or "", context=name)
    if parsed.kind == "unknown":
        parsed = units.parse_size(name, context=name)
    it["kind"] = parsed.kind
    it["amount_base"] = parsed.amount_base


async def _fetch_one(item_key: str, query: str, store_id: str) -> tuple[str, str, list[dict]]:
    try:
        raw = await FETCHERS[store_id](store_id, query)
    except Exception as e:
        log.warning("%s × %s fetch failed: %s", item_key, store_id, e)
        return item_key, store_id, []
    ranked = rerank.rerank(query, raw, limit=RERANK_LIMIT)
    for it in ranked:
        _tag_units(it)
    log.info("  %s × %s: %d items", item_key, store_id, len(ranked))
    return item_key, store_id, ranked


def _import_requests(cfg: dict, items_cfg: list[dict]) -> list[dict]:
    """Fetch the Google Sheet CSV of requested items, merge new ones into items_cfg."""
    csv_url = cfg.get("requests_csv_url")
    if not csv_url:
        return items_cfg
    try:
        r = httpx.get(csv_url, follow_redirects=True, timeout=15.0)
        r.raise_for_status()
    except Exception as e:
        log.warning("failed to fetch requests CSV: %s", e)
        return items_cfg
    existing_keys = {entry["key"] for entry in items_cfg}
    reader = csv.reader(io.StringIO(r.text))
    next(reader, None)  # skip header (Timestamp, Item name)
    added = []
    for row in reader:
        if len(row) < 2:
            continue
        raw = row[1].strip().lower()
        if not raw or raw in existing_keys:
            continue
        items_cfg.append({"key": raw, "queries": [raw]})
        existing_keys.add(raw)
        added.append(raw)
    if added:
        ITEMS_PATH.write_text(json.dumps(items_cfg, indent=2) + "\n")
        log.info("imported %d new items from requests: %s", len(added), ", ".join(added))
    else:
        log.info("no new item requests to import")
    return items_cfg


async def run() -> int:
    if not CONFIG_PATH.exists():
        log.error("config.json not found at %s", CONFIG_PATH)
        return 2
    if not ITEMS_PATH.exists():
        log.error("items.json not found at %s", ITEMS_PATH)
        return 2

    cfg = json.loads(CONFIG_PATH.read_text())
    site_root = Path(cfg["site_repo"]).expanduser()
    if not site_root.exists():
        log.error("site_repo path does not exist: %s", site_root)
        return 2

    items_cfg = json.loads(ITEMS_PATH.read_text())
    items_cfg = _import_requests(cfg, items_cfg)
    store_ids = [s.id for s in STORES]
    expected_total = len(items_cfg) * len(store_ids)

    log.info(
        "scraping %d items × %d stores = %d fetches → %s",
        len(items_cfg), len(store_ids), expected_total, site_root,
    )

    tasks = [
        _fetch_one(entry["key"], entry["queries"][0], sid)
        for entry in items_cfg
        for sid in store_ids
    ]
    gathered = await asyncio.gather(*tasks)

    results: dict[str, dict[str, list[dict]]] = {}
    non_empty = 0
    for key, sid, ranked in gathered:
        results.setdefault(key, {})[sid] = ranked
        if ranked:
            non_empty += 1

    success_fraction = non_empty / expected_total if expected_total else 0
    log.info("non-empty %d/%d = %.1f%%",
             non_empty, expected_total, success_fraction * 100)
    if success_fraction < MIN_SUCCESS_FRACTION:
        log.error(
            "aborting write: only %.0f%% of fetches returned data (<%.0f%%). "
            "Keeping existing prices.json.",
            success_fraction * 100, MIN_SUCCESS_FRACTION * 100,
        )
        return 1

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stores": [
            {"id": s.id, "name": s.name, "lat": s.lat, "lon": s.lon}
            for s in STORES
        ],
        "items": results,
    }

    out_dir = site_root / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "prices.json"
    tmp_path = out_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2))
    tmp_path.replace(out_path)
    log.info("wrote %s (%d bytes)", out_path, out_path.stat().st_size)
    return 0


def main() -> int:
    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())

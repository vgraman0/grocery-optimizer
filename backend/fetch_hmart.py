"""H Mart search via their VTEX public catalog API (no browser needed).

H Mart runs on VTEX, which exposes a standard public products search endpoint:
    GET /api/catalog_system/pub/products/search?ft={query}

Returns up to 10 results by default (use Range header for more).
"""

from __future__ import annotations

import re

import httpx

# Matches the first size/quantity token inside a product name.
# Order matters: multi-char units before their prefixes.
_SIZE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*"
    r"(fl\s*oz|oz|lbs|lb|kg|mg|ml|ct|pack|pk|each|g\b|l\b)",
    re.IGNORECASE,
)


def _extract_size(name: str) -> str:
    m = _SIZE_RE.search(name)
    if not m:
        return ""
    num = m.group(1)
    unit = re.sub(r"\s+", " ", m.group(2).strip()).lower()
    return f"{num} {unit}"

BASE = "https://www.hmart.com/api/catalog_system/pub/products/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
    "Range": "resources=0-39",
}


def _normalize(product: dict) -> dict | None:
    name = product.get("productName")
    if not name:
        return None
    items = product.get("items") or []
    if not items:
        return None
    sku = items[0]
    sellers = sku.get("sellers") or []
    if not sellers:
        return None
    offer = sellers[0].get("commertialOffer") or {}
    price = offer.get("Price")
    if price in (None, 0):
        return None
    available = offer.get("AvailableQuantity", 1)
    if available is not None and available <= 0:
        return None
    # VTEX provides size/unit inconsistently (usually "un"); H Mart puts the
    # real size in the product name, so we extract it from there.
    size = ""
    for key in ("Package", "measurementUnit"):
        v = sku.get(key)
        if v and isinstance(v, str) and v != "un":
            size = v
            break
    if not size:
        size = _extract_size(name)
    return {
        "id": f"hmart-{product.get('productId') or sku.get('itemId') or name}",
        "name": name,
        "size": size,
        "price_cents": int(round(float(price) * 100)),
    }


async def fetch(store_id: str, query: str) -> list[dict]:
    async with httpx.AsyncClient(headers=HEADERS, timeout=20.0) as client:
        r = await client.get(BASE, params={"ft": query})
    if r.status_code not in (200, 206):
        return []
    try:
        data = r.json()
    except Exception:
        return []
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for p in data:
        norm = _normalize(p)
        if norm is not None:
            out.append(norm)
    return out

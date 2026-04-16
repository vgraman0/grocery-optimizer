"""Probe Instacart to find a working search endpoint for each target store.

Run:   python scripts/probe_instacart.py [query]
       python scripts/probe_instacart.py milk

Strategy: Instacart's private API changes often, but their public web pages
embed a Next.js `__NEXT_DATA__` JSON blob that contains product listings.
We fetch search pages by retailer slug, extract that blob, and dump the top
of the tree plus any product-looking nodes. Output goes to ./probe_output/
so you can inspect the shape and wire backend/instacart.py to it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import httpx

OUT_DIR = Path(__file__).resolve().parent.parent / "probe_output"
OUT_DIR.mkdir(exist_ok=True)

# Candidate retailer slugs on instacart.com. We'll confirm by fetching.
CANDIDATE_SLUGS = {
    "westside": ["westside-market", "westside-marketplace"],
    "morton":   ["morton-williams"],
    "hmart":    ["h-mart", "hmart"],
}

# URL patterns to try for each slug. First hit that returns HTML with
# __NEXT_DATA__ wins.
URL_PATTERNS = [
    "https://www.instacart.com/store/{slug}/search?k={q}",
    "https://www.instacart.com/store/{slug}/s?k={q}",
    "https://www.instacart.com/store/s?k={q}&retailer_slug={slug}",
]

# Columbia-area zip for store availability.
ZIP = "10027"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def extract_next_data(html: str) -> dict | None:
    m = NEXT_DATA_RE.search(html)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def walk_for_products(node, path="", found=None, limit=5):
    """Best-effort: find dicts that look like products (have price + name)."""
    if found is None:
        found = []
    if len(found) >= limit:
        return found
    if isinstance(node, dict):
        keys = set(node.keys())
        price_key = next((k for k in keys if "price" in k.lower()), None)
        name_key = next(
            (k for k in ("name", "display_name", "title", "product_name") if k in keys),
            None,
        )
        if price_key and name_key:
            found.append({"path": path, "sample": {k: node.get(k) for k in list(keys)[:12]}})
        for k, v in node.items():
            walk_for_products(v, f"{path}.{k}", found, limit)
    elif isinstance(node, list):
        for i, v in enumerate(node[:20]):
            walk_for_products(v, f"{path}[{i}]", found, limit)
    return found


def try_slug(client: httpx.Client, slug: str, query: str) -> dict | None:
    for pattern in URL_PATTERNS:
        url = pattern.format(slug=slug, q=query)
        try:
            r = client.get(url, follow_redirects=True, timeout=20.0)
        except httpx.HTTPError as e:
            print(f"    [{pattern}] HTTP error: {e}")
            continue
        print(f"    [{r.status_code}] {url}")
        if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
            continue
        data = extract_next_data(r.text)
        if data is None:
            continue
        return {"url": url, "status": r.status_code, "data": data, "html_len": len(r.text)}
    return None


def main() -> int:
    query = sys.argv[1] if len(sys.argv) > 1 else "milk"
    print(f"Probing Instacart for query={query!r} (zip {ZIP})\n")

    # Set the delivery zip via a cookie Instacart reads on the landing page.
    cookies = {"zip_code": ZIP}

    with httpx.Client(headers=HEADERS, cookies=cookies) as client:
        # Warm up by hitting the home page so any redirects/cookies settle.
        try:
            client.get("https://www.instacart.com/", follow_redirects=True, timeout=20.0)
        except httpx.HTTPError:
            pass

        for store_key, slugs in CANDIDATE_SLUGS.items():
            print(f"=== {store_key} ===")
            hit = None
            for slug in slugs:
                print(f"  trying slug: {slug}")
                hit = try_slug(client, slug, query)
                if hit:
                    print(f"  OK via slug={slug}")
                    break
            if not hit:
                print(f"  FAILED: no working URL found for {store_key}")
                continue

            out_file = OUT_DIR / f"{store_key}_{query}.json"
            out_file.write_text(json.dumps(hit["data"], indent=2)[:2_000_000])
            print(f"  wrote {out_file} ({out_file.stat().st_size} bytes)")

            products = walk_for_products(hit["data"])
            print(f"  product-like nodes found: {len(products)}")
            for p in products[:3]:
                print(f"    at {p['path']}")
                print(f"      {json.dumps(p['sample'], indent=6)[:400]}")
            print()

    print("Done. Inspect probe_output/*.json to design backend/instacart.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Playwright probe: load an Instacart-powered search page, capture all
GraphQL responses, and dump ones that look like item/search results.

Run:  .venv/bin/python scripts/probe_playwright.py milk
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

OUT_DIR = Path(__file__).resolve().parent.parent / "probe_output"
OUT_DIR.mkdir(exist_ok=True)

TARGETS = [
    ("westside",  "https://www.instacart.com/store/westside-market/search?k={q}"),
    ("hmart",     "https://www.instacart.com/store/h-mart/search?k={q}"),
    ("morton",    "https://shop.mortonwilliams.com/store/morton-williams-supermarket/search?k={q}"),
]


def looks_like_items(obj) -> bool:
    """True if a JSON response appears to contain search/item results."""
    if not isinstance(obj, (dict, list)):
        return False
    text = json.dumps(obj)[:200_000].lower()
    return (
        ("pricing" in text or '"price"' in text or "priceperunit" in text)
        and ("item" in text or "product" in text)
    )


async def probe_one(p, store_key: str, url_tpl: str, query: str) -> None:
    url = url_tpl.format(q=query)
    print(f"\n=== {store_key}: {url} ===")
    browser = await p.chromium.launch(headless=True)
    ctx = await browser.new_context(
        viewport={"width": 1280, "height": 900},
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    )
    # Seed zip cookie for Columbia-area delivery.
    await ctx.add_cookies([
        {"name": "zip_code", "value": "10027",
         "domain": ".instacart.com", "path": "/"},
        {"name": "zip_code", "value": "10027",
         "domain": ".mortonwilliams.com", "path": "/"},
    ])
    page = await ctx.new_page()

    captured: list[dict] = []

    async def on_response(resp):
        try:
            ct = (resp.headers.get("content-type") or "").lower()
            if "json" not in ct:
                return
            u = resp.url
            if "graphql" not in u and "/api/" not in u and "/v3/" not in u:
                return
            body = await resp.json()
        except Exception:
            return
        if looks_like_items(body):
            captured.append({"url": u, "status": resp.status, "body": body})

    page.on("response", lambda r: asyncio.create_task(on_response(r)))

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
        print(f"  goto error: {e}")

    # Let client-side queries fire.
    try:
        await page.wait_for_timeout(6000)
    except Exception:
        pass

    print(f"  captured {len(captured)} item-ish JSON responses")
    for i, c in enumerate(captured[:5]):
        print(f"    [{i}] {c['url'][:130]}")

    if captured:
        out = OUT_DIR / f"{store_key}_{query}_graphql.json"
        out.write_text(json.dumps(captured, indent=2)[:5_000_000])
        print(f"  wrote {out}")

    await browser.close()


async def main() -> int:
    query = sys.argv[1] if len(sys.argv) > 1 else "milk"
    async with async_playwright() as p:
        for key, tpl in TARGETS:
            try:
                await probe_one(p, key, tpl, query)
            except Exception as e:
                print(f"  {key} FAILED: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

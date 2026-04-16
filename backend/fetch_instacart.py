"""Playwright-backed Instacart search.

Used for retailers hosted on Instacart / Instacart whitelabel storefronts:
- Westside Market (instacart.com/store/westside-market)
- Morton Williams (shop.mortonwilliams.com — whitelabel Instacart)

Strategy: load the retailer's search URL, listen for GraphQL `Items` operation
responses, parse captured responses into a flat product list.
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from playwright.async_api import async_playwright

from backend.stores import STORES_BY_ID

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)
PAGE_SETTLE_MS = 9000
PRICE_RE = re.compile(r"\$(\d+\.\d{2})")


class StoreNotFound(Exception):
    pass


def _extract_items_from_body(body: Any) -> list[dict]:
    if isinstance(body, list) and body and isinstance(body[0], dict) and "price" in body[0]:
        return body
    if isinstance(body, dict):
        for v in body.values():
            found = _extract_items_from_body(v)
            if found:
                return found
    return []


def _parse_price_cents(price_obj: Any) -> int | None:
    if not isinstance(price_obj, dict):
        return None
    view = price_obj.get("viewSection") or {}
    card = view.get("itemCard") or {}
    for key in ("priceAriaLabelString", "fullPriceString", "displayString"):
        s = card.get(key)
        if isinstance(s, str):
            m = PRICE_RE.search(s)
            if m:
                return int(round(float(m.group(1)) * 100))
    return None


def _normalize_item(raw: dict) -> dict | None:
    name = raw.get("name")
    if not name:
        return None
    price_cents = _parse_price_cents(raw.get("price"))
    if price_cents is None:
        return None
    return {
        "id": raw.get("id") or raw.get("legacyId") or name,
        "name": name,
        "size": raw.get("size") or "",
        "price_cents": price_cents,
    }


async def fetch(store_id: str, query: str) -> list[dict]:
    store = STORES_BY_ID.get(store_id)
    if store is None:
        raise StoreNotFound(store_id)
    url = store.search_url_template.format(q=query)

    captured_items: list[dict] = []
    pending: set[asyncio.Task] = set()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=USER_AGENT,
        )
        await ctx.add_cookies([
            {"name": "zip_code", "value": "10027",
             "domain": ".instacart.com", "path": "/"},
            {"name": "zip_code", "value": "10027",
             "domain": ".mortonwilliams.com", "path": "/"},
        ])
        page = await ctx.new_page()

        async def on_response(resp):
            try:
                u = resp.url
                if "graphql" not in u or "operationName=Items" not in u:
                    return
                ct = (resp.headers.get("content-type") or "").lower()
                if "json" not in ct:
                    return
                body = await resp.json()
            except Exception:
                return
            items = _extract_items_from_body(body)
            if items:
                captured_items.extend(items)

        def schedule(r):
            t = asyncio.create_task(on_response(r))
            pending.add(t)
            t.add_done_callback(pending.discard)

        page.on("response", schedule)

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception:
            pass
        await page.wait_for_timeout(PAGE_SETTLE_MS)

        # Await in-flight body reads before closing the browser, otherwise
        # close() cancels them and we lose the items.
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

        await browser.close()

    seen: set[str] = set()
    out: list[dict] = []
    for raw in captured_items:
        norm = _normalize_item(raw)
        if norm is None:
            continue
        if norm["id"] in seen:
            continue
        seen.add(norm["id"])
        out.append(norm)
    return out

"""Pure-function price optimization.

Inputs are decided items: the user has picked a specific product per store
per shopping-list entry, so we know price_cents per (list_item, store).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LineItem:
    """A user's shopping-list entry after product selection."""

    key: str                       # stable user-facing key, e.g. "milk"
    qty: int
    prices: dict[str, int | None]  # store_id -> cents (None if unavailable)


@dataclass
class PerItemPlan:
    total_cents: int
    picks: list[dict]              # [{key, qty, store_id, unit_cents, line_cents}]


@dataclass
class SingleStorePlan:
    store_id: str | None           # None if no store can fulfill the whole list
    total_cents: int | None
    picks: list[dict]              # [{key, qty, store_id, unit_cents, line_cents}]
    per_store_totals: dict[str, int | None]


def per_item_cheapest(items: list[LineItem]) -> PerItemPlan:
    picks: list[dict] = []
    total = 0
    for it in items:
        available = [(sid, p) for sid, p in it.prices.items() if p is not None]
        if not available:
            picks.append({
                "key": it.key, "qty": it.qty, "store_id": None,
                "unit_cents": None, "line_cents": None,
            })
            continue
        sid, p = min(available, key=lambda x: x[1])
        line = p * it.qty
        total += line
        picks.append({
            "key": it.key, "qty": it.qty, "store_id": sid,
            "unit_cents": p, "line_cents": line,
        })
    return PerItemPlan(total_cents=total, picks=picks)


def single_store_total(items: list[LineItem], store_ids: list[str]) -> SingleStorePlan:
    per_store: dict[str, int | None] = {}
    for sid in store_ids:
        total = 0
        ok = True
        for it in items:
            p = it.prices.get(sid)
            if p is None:
                ok = False
                break
            total += p * it.qty
        per_store[sid] = total if ok else None

    valid = [(sid, t) for sid, t in per_store.items() if t is not None]
    if not valid:
        return SingleStorePlan(
            store_id=None, total_cents=None, picks=[], per_store_totals=per_store
        )
    best_sid, best_total = min(valid, key=lambda x: x[1])
    picks = [
        {
            "key": it.key,
            "qty": it.qty,
            "store_id": best_sid,
            "unit_cents": it.prices[best_sid],
            "line_cents": it.prices[best_sid] * it.qty,
        }
        for it in items
    ]
    return SingleStorePlan(
        store_id=best_sid,
        total_cents=best_total,
        picks=picks,
        per_store_totals=per_store,
    )

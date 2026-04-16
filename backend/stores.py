"""Hardcoded store metadata for Columbia-area stores."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Store:
    id: str
    name: str
    lat: float
    lon: float
    search_url_template: str  # must contain {q}


STORES: list[Store] = [
    Store(
        id="westside",
        name="Westside Market",
        lat=40.8027,
        lon=-73.9665,
        search_url_template="https://www.instacart.com/store/westside-market/search?k={q}",
    ),
    Store(
        id="morton",
        name="Morton Williams",
        lat=40.8055,
        lon=-73.9660,
        search_url_template=(
            "https://shop.mortonwilliams.com/store/morton-williams-supermarket/search?k={q}"
        ),
    ),
    Store(
        id="hmart",
        name="H Mart",
        # 110 W 32nd St is the closest full H Mart; the one closer to Columbia
        # is the 110th St location (approx).
        lat=40.8050,
        lon=-73.9668,
        search_url_template="https://www.instacart.com/store/h-mart/search?k={q}",
    ),
    Store(
        id="duane_reade",
        name="Duane Reade",
        lat=40.8030,
        lon=-73.9654,
        search_url_template="https://www.instacart.com/store/duane-reade/search?k={q}",
    ),
]

STORES_BY_ID: dict[str, Store] = {s.id: s for s in STORES}

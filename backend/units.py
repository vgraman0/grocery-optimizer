"""Size parsing and unit conversion for grocery items.

Canonical storage:
- mass   → grams
- volume → milliliters
- count  → integer count, unit = "each"

`parse_size()` handles the messy inputs we've seen from Instacart and
hmart.com VTEX (e.g. "64 fl oz", "0.5 gal", "9 Oz (255g)", "1pack",
"per lb", "26.46 oz"). Ambiguous "oz" is treated as mass by default
since that's what US food labels mean for solids; liquids almost always
use "fl oz" which we detect separately.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal, Optional

Kind = Literal["mass", "volume", "count", "unknown"]


@dataclass
class ParsedSize:
    kind: Kind
    amount_base: float  # grams / ml / count
    raw: str            # original input, for display fallback


# Conversion factors to base units.
_MASS_TO_G = {
    "g": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "kg": 1000.0,
    "mg": 0.001,
    "oz": 28.3495,       # mass ounce
    "lb": 453.592,
    "lbs": 453.592,
    "pound": 453.592,
    "pounds": 453.592,
}

_VOLUME_TO_ML = {
    "ml": 1.0,
    "l": 1000.0,
    "liter": 1000.0,
    "liters": 1000.0,
    "litre": 1000.0,
    "litres": 1000.0,
    "fl oz": 29.5735,
    "floz": 29.5735,
    "gal": 3785.41,
    "gallon": 3785.41,
    "gallons": 3785.41,
    "qt": 946.353,
    "quart": 946.353,
    "quarts": 946.353,
    "pt": 473.176,
    "pint": 473.176,
    "pints": 473.176,
}

_COUNT_UNITS = {"ct", "pack", "pk", "each", "count", "packs"}

# If one of these words appears in the product name, interpret a bare "oz"
# as fluid ounce (volume) rather than the default mass-ounce. Covers the
# ambiguous US-labeling habit of writing "64oz" on liquid cartons.
_LIQUID_HINTS = re.compile(
    r"\b(milk|juice|water|soda|oil|cream|drink|beverage|tea|coffee|"
    r"lemonade|wine|beer|ale|cider|kombucha|broth|stock|vinegar|syrup)\b",
    re.IGNORECASE,
)

# Regex: optional number + unit. Order matters for multi-word units.
# Note: "fl oz" handled by pre-normalization (strip "fl " → "fl").
_SIZE_RE = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>fl\s*oz|floz|lbs|lb|kg|mg|ml|oz|gal|qt|pt|l\b|g\b|"
    r"gallons?|quarts?|pints?|liters?|litres?|pounds?|grams?|"
    r"each|count|packs?|pk|ct)",
    re.IGNORECASE,
)


def parse_size(s: str, context: str = "") -> ParsedSize:
    """Parse a human size string into a canonical ParsedSize.

    `context` is an optional product name or description used to
    disambiguate bare "oz" — for a liquid product we treat "oz" as fl oz.
    """
    if not s:
        return ParsedSize(kind="unknown", amount_base=0.0, raw="")
    text = s.strip()

    # "per lb" / "per oz" means sold by weight — price already is unit price.
    low = text.lower()
    if low.startswith("per "):
        return ParsedSize(kind="unknown", amount_base=0.0, raw=text)

    m = _SIZE_RE.search(text)
    if not m:
        return ParsedSize(kind="unknown", amount_base=0.0, raw=text)

    num = float(m.group("num"))
    unit = re.sub(r"\s+", " ", m.group("unit").lower()).strip()
    # Normalize fl oz variants.
    if unit in ("fl oz", "floz"):
        return ParsedSize(kind="volume", amount_base=num * 29.5735, raw=text)
    # Ambiguous "oz": promote to fl oz if the product is clearly a liquid.
    if unit == "oz" and context and _LIQUID_HINTS.search(context):
        return ParsedSize(kind="volume", amount_base=num * 29.5735, raw=text)
    if unit in _MASS_TO_G:
        return ParsedSize(kind="mass", amount_base=num * _MASS_TO_G[unit], raw=text)
    if unit in _VOLUME_TO_ML:
        return ParsedSize(kind="volume", amount_base=num * _VOLUME_TO_ML[unit], raw=text)
    if unit in _COUNT_UNITS:
        return ParsedSize(kind="count", amount_base=num, raw=text)
    return ParsedSize(kind="unknown", amount_base=0.0, raw=text)


# ---------- display / conversion ----------

System = Literal["metric", "imperial"]


def format_size(kind: Kind, amount_base: float, system: System) -> Optional[str]:
    """Format a canonical amount in the requested system."""
    if kind == "unknown" or amount_base <= 0:
        return None
    if kind == "mass":
        if system == "imperial":
            oz = amount_base / 28.3495
            if oz >= 16:
                return f"{oz/16:.2f} lb"
            return f"{oz:.2f} oz"
        # metric
        if amount_base >= 1000:
            return f"{amount_base/1000:.2f} kg"
        return f"{amount_base:.0f} g"
    if kind == "volume":
        if system == "imperial":
            floz = amount_base / 29.5735
            if floz >= 128:
                return f"{floz/128:.2f} gal"
            return f"{floz:.1f} fl oz"
        # metric
        if amount_base >= 1000:
            return f"{amount_base/1000:.2f} L"
        return f"{amount_base:.0f} ml"
    if kind == "count":
        n = int(amount_base) if amount_base == int(amount_base) else amount_base
        return f"{n} ct"
    return None


def unit_price(
    price_cents: int, kind: Kind, amount_base: float, system: System
) -> Optional[str]:
    """Return a string like '$0.56 / oz' or '—' if we can't compute it."""
    if kind == "unknown" or amount_base <= 0 or price_cents is None:
        return None
    if kind == "mass":
        if system == "imperial":
            cents_per_oz = price_cents / (amount_base / 28.3495)
            return f"${cents_per_oz/100:.2f}/oz"
        cents_per_100g = price_cents / (amount_base / 100.0)
        return f"${cents_per_100g/100:.2f}/100g"
    if kind == "volume":
        if system == "imperial":
            cents_per_floz = price_cents / (amount_base / 29.5735)
            return f"${cents_per_floz/100:.2f}/fl oz"
        cents_per_100ml = price_cents / (amount_base / 100.0)
        return f"${cents_per_100ml/100:.2f}/100ml"
    if kind == "count":
        cents_each = price_cents / amount_base
        return f"${cents_each/100:.2f}/each"
    return None

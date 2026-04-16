"""Local re-ranking of search results.

The raw order returned by Instacart/VTEX is a mix of true relevance, sponsored
placements, and broad keyword matches. For a grocery use-case we want "the
plain version of the thing" at the top. This module scores each candidate
against the user's query using simple heuristics.
"""

from __future__ import annotations

import re

# Words that usually mean "this is a derived/processed product, not the
# plain item". Penalized only when the user's query doesn't itself contain
# the word (so searching "tomato sauce" still finds sauces).
DERIVED_WORDS = {
    "sauce", "soup", "ketchup", "paste", "chip", "chips", "flavored",
    "flavor", "seasoning", "base", "mix", "spread", "dressing", "juice",
    "powder", "broth", "bouillon", "dip", "puree", "snack", "crackers",
    "cracker", "cookie", "cookies", "candy", "bar", "bars", "drink",
    "beverage", "syrup", "kit", "meal",
}

_WORD_RE = re.compile(r"[\w']+")


def _words(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def score(query: str, name: str) -> float:
    q = query.strip().lower()
    if not q or not name:
        return 0.0
    n = name.lower()
    query_words = _words(q)
    name_words = _words(n)

    s = 0.0

    # Standalone word match is a big signal.
    if re.search(rf"(?<!\w){re.escape(q)}(?!\w)", n):
        s += 10.0
    elif q in n:
        s += 3.0

    # Starts with the query — generic SKUs usually do.
    if n.startswith(q):
        s += 3.0

    # All query words present as distinct name words.
    if query_words and query_words.issubset(name_words):
        s += 2.0

    # Prefer shorter names (generic beats compound).
    excess = max(0, len(name) - 35)
    s -= excess * 0.05

    # Derived-product penalty, but only when the query isn't itself asking
    # for that derived thing.
    for w in DERIVED_WORDS:
        if w in name_words and w not in query_words:
            s -= 5.0

    return s


def rerank(query: str, items: list[dict], limit: int) -> list[dict]:
    scored = [(score(query, it.get("name", "")), idx, it) for idx, it in enumerate(items)]
    # Stable sort: higher score first, then original index as a tiebreaker.
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [it for _, _, it in scored[:limit]]

from backend.rerank import rerank, score


def _mk(name: str) -> dict:
    return {"id": name, "name": name, "size": "", "price_cents": 100}


def test_plain_noun_beats_derived_products():
    items = [_mk(x) for x in [
        "Tomato Ketchup 1.1lb",
        "Tomato Soup Base 7oz",
        "Tomato Stem 9 Oz",
        "Grape Tomato 1pack",
        "Chopped Fresh Tomato",
    ]]
    out = rerank("tomato", items, limit=3)
    names = [it["name"] for it in out]
    # Chopped Fresh Tomato and Grape Tomato are the real tomatoes; both
    # should beat Ketchup/Soup/Stem.
    assert "Chopped Fresh Tomato" in names
    assert "Grape Tomato 1pack" in names
    assert "Tomato Ketchup 1.1lb" not in names
    assert "Tomato Soup Base 7oz" not in names


def test_query_with_derived_word_keeps_those_products():
    items = [_mk(x) for x in [
        "Ragu Tomato Sauce",
        "Chopped Fresh Tomato",
        "Tomato Ketchup",
    ]]
    out = rerank("tomato sauce", items, limit=3)
    names = [it["name"] for it in out]
    # "sauce" is in the query, so Ragu must not be penalized out.
    assert "Ragu Tomato Sauce" in names
    # Ragu Tomato Sauce should be the top result (contains exact phrase).
    assert names[0] == "Ragu Tomato Sauce"


def test_unrelated_item_scores_poorly():
    s_good = score("tomato", "Chopped Fresh Tomato")
    s_bad = score("tomato", "Panera Bread Chicken Noodle Soup")
    assert s_good > s_bad


def test_starts_with_query_bonus():
    a = score("milk", "Milk Chocolate Bar")
    b = score("milk", "Organic Valley Whole Milk")
    # Both contain "milk" as a word, but "Milk Chocolate Bar" has the
    # derived-word "bar" penalty, so the real milk should still win.
    assert b > a

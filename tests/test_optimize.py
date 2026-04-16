from backend.optimize import (
    LineItem,
    per_item_cheapest,
    single_store_total,
)


def _items():
    return [
        LineItem("milk",  qty=1, prices={"westside": 599, "morton": 629, "hmart": 649}),
        LineItem("eggs",  qty=2, prices={"westside": 499, "morton": 449, "hmart": 529}),
        LineItem("rice",  qty=1, prices={"westside": 899, "morton": 999, "hmart": 699}),
    ]


def test_per_item_cheapest_picks_min_per_item():
    plan = per_item_cheapest(_items())
    # milk -> westside 599 * 1
    # eggs -> morton 449 * 2 = 898
    # rice -> hmart 699 * 1
    assert plan.total_cents == 599 + 898 + 699
    stores = [p["store_id"] for p in plan.picks]
    assert stores == ["westside", "morton", "hmart"]


def test_single_store_total_picks_cheapest_fulfilling_store():
    stores = ["westside", "morton", "hmart"]
    plan = single_store_total(_items(), stores)
    # westside: 599 + 499*2 + 899 = 2496
    # morton:   629 + 449*2 + 999 = 2526
    # hmart:    649 + 529*2 + 699 = 2406
    assert plan.per_store_totals == {
        "westside": 2496, "morton": 2526, "hmart": 2406,
    }
    assert plan.store_id == "hmart"
    assert plan.total_cents == 2406


def test_per_item_handles_missing_prices():
    items = [
        LineItem("kimchi", qty=1, prices={"westside": None, "morton": None, "hmart": 899}),
    ]
    plan = per_item_cheapest(items)
    assert plan.total_cents == 899
    assert plan.picks[0]["store_id"] == "hmart"


def test_single_store_returns_none_if_no_store_has_everything():
    items = [
        LineItem("a", qty=1, prices={"westside": 100, "morton": None, "hmart": 200}),
        LineItem("b", qty=1, prices={"westside": None, "morton": 300, "hmart": 400}),
    ]
    plan = single_store_total(items, ["westside", "morton", "hmart"])
    # westside missing b, morton missing a -> only hmart can fulfill
    assert plan.store_id == "hmart"
    assert plan.total_cents == 600
    assert plan.per_store_totals["westside"] is None
    assert plan.per_store_totals["morton"] is None


def test_single_store_all_none_when_nothing_fulfills():
    items = [
        LineItem("a", qty=1, prices={"westside": 100, "morton": None}),
        LineItem("b", qty=1, prices={"westside": None, "morton": 200}),
    ]
    plan = single_store_total(items, ["westside", "morton"])
    assert plan.store_id is None
    assert plan.total_cents is None

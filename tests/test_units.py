import pytest

from backend.units import format_size, parse_size, unit_price


def test_parse_mass_oz():
    p = parse_size("9 Oz (255g)")
    assert p.kind == "mass"
    assert abs(p.amount_base - 9 * 28.3495) < 0.1


def test_parse_mass_lb_no_space():
    p = parse_size("1.1lb(500g)")
    assert p.kind == "mass"
    assert abs(p.amount_base - 1.1 * 453.592) < 0.5


def test_parse_volume_fl_oz():
    p = parse_size("64 fl oz")
    assert p.kind == "volume"
    assert abs(p.amount_base - 64 * 29.5735) < 0.1


def test_parse_volume_gal():
    p = parse_size("0.5 gal")
    assert p.kind == "volume"
    assert abs(p.amount_base - 0.5 * 3785.41) < 1.0


def test_parse_count_pack_no_space():
    p = parse_size("1pack")
    assert p.kind == "count"
    assert p.amount_base == 1.0


def test_parse_count_ct_with_space():
    p = parse_size("30 ct")
    assert p.kind == "count"
    assert p.amount_base == 30.0


def test_parse_per_lb_is_unknown():
    p = parse_size("per lb")
    assert p.kind == "unknown"


def test_parse_garbage_is_unknown():
    assert parse_size("").kind == "unknown"
    assert parse_size("blueberry").kind == "unknown"


@pytest.mark.parametrize("raw,system,expected", [
    ("64 fl oz", "imperial", "64.0 fl oz"),
    ("64 fl oz", "metric",   "1.89 L"),
    ("9 oz",     "imperial", "9.00 oz"),
    ("9 oz",     "metric",   "255 g"),
    ("1.1 lb",   "imperial", "1.10 lb"),
    ("1.1 lb",   "metric",   "499 g"),
    ("1 pack",   "imperial", "1 ct"),
    ("30 ct",    "metric",   "30 ct"),
])
def test_format_size(raw, system, expected):
    p = parse_size(raw)
    assert format_size(p.kind, p.amount_base, system) == expected


def test_unit_price_mass_imperial():
    p = parse_size("8 oz")
    # $4.00 / 8 oz = $0.50 / oz
    assert unit_price(400, p.kind, p.amount_base, "imperial") == "$0.50/oz"


def test_unit_price_volume_imperial():
    p = parse_size("64 fl oz")
    # $3.20 / 64 fl oz = $0.05 / fl oz
    assert unit_price(320, p.kind, p.amount_base, "imperial") == "$0.05/fl oz"


def test_unit_price_count():
    p = parse_size("6 ct")
    # $3.00 / 6 ct = $0.50 each
    assert unit_price(300, p.kind, p.amount_base, "metric") == "$0.50/each"


def test_unit_price_unknown_returns_none():
    assert unit_price(500, "unknown", 0.0, "imperial") is None


def test_bare_oz_treated_as_volume_for_liquids():
    # H Mart names its milk "1% Milk 64oz" — should be volume, not mass.
    p = parse_size("64 oz", context="1% Milk 64oz")
    assert p.kind == "volume"
    assert abs(p.amount_base - 64 * 29.5735) < 0.1


def test_bare_oz_stays_mass_without_liquid_context():
    p = parse_size("9 oz", context="Tomato Stem 9 Oz")
    assert p.kind == "mass"

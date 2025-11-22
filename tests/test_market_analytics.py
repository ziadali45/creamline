"""Market period analytics: fee cover, mix, off-day lines, idle pitches."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses
from test_market import seed_sale, seed_stall

from creamline.domain_market_analytics import market_analytics_report

# code, name, location, market_day, pitch_fee_cents
_STALLS = [
    ("stall-1", "Saturday Market", "north square", "saturday", 2500),
    ("stall-2", "Friday Farm", "east gate", "friday", 1800),
    ("stall-3", "Wednesday Town", "high street", "wednesday", 0),
    ("stall-4", "Monday Village", "village green", "monday", 1200),
]  # fmt: skip
# code, stall, sold_on, product, units, unit_price_cents, payment, status
_SALES = [
    ("mkt-0a", "stall-1", "2026-08-29", "Cheddar 500g", 10, 900, "card", "recorded"),
    ("mkt-0b", "stall-2", "2026-08-28", "Yoghurt Pot", 10, 300, "cash", "recorded"),
    ("mkt-1", "stall-1", "2026-09-05", "Cheddar 500g", 12, 900, "card", "recorded"),
    ("mkt-2", "stall-1", "2026-09-05", "Brie 250g", 8, 750, "cash", "recorded"),
    ("mkt-3", "stall-1", "2026-09-12", "Cheddar 500g", 10, 900, "card", "recorded"),
    ("mkt-4", "stall-1", "2026-09-13", "Cheddar 500g", 4, 950, "cash", "recorded"),
    ("mkt-5", "stall-2", "2026-09-04", "Yoghurt Pot", 20, 300, "cash", "recorded"),
    ("mkt-6", "stall-2", "2026-09-11", "Yoghurt Pot", 15, 300, "card", "recorded"),
    ("mkt-7", "stall-2", "2026-09-18", "Cheddar 500g", 6, 900, "cash", "recorded"),
    ("mkt-8", "stall-3", "2026-09-02", "Brie 250g", 5, 750, "card", "recorded"),
    ("mkt-9", "stall-3", "2026-09-09", "Brie 250g", 3, 0, "cash", "recorded"),
    ("mkt-10", "stall-3", "2026-09-16", "Yoghurt Pot", 10, 320, "card", "recorded"),
    ("mkt-11", "stall-1", "2026-09-26", "Brie 250g", 7, 750, "cash", "void"),
]  # fmt: skip


def seed_market(seeded: SeedStore) -> None:
    for code, name, location, market_day, fee in _STALLS:
        seed_stall(
            seeded, code, name=name, location=location,
            market_day=market_day, pitch_fee_cents=fee,
        )  # fmt: skip
    for code, stall, sold_on, product, units, price, payment, status in _SALES:
        seed_sale(
            seeded, code, stall=stall, sold_on=sold_on, product_name=product,
            units=units, unit_price_cents=price, payment_method=payment,
        )  # fmt: skip
        if status != "recorded":
            seeded.move("market_sale", code, status)


def _sales(report: dict[str, object]) -> dict[str, object]:
    found = report["sales"]
    assert isinstance(found, dict)
    return found


def _dist(count: int, total: int, mean: int, median: int, low: int, high: int) -> dict:
    return {"count": count, "total": total, "mean": mean, "median": median,
            "min": low, "max": high}  # fmt: skip


def test_period_revenue_mix_and_distributions(seeded: SeedStore) -> None:
    seed_market(seeded)
    sales = _sales(market_analytics_report(seeded, "2026-09"))
    assert (sales["lines"], sales["void_lines"]) == (10, 1)
    assert (sales["units"], sales["revenue_cents"]) == (93, 52450)
    assert sales["average_unit_price_cents"] == 563
    assert sales["line_value_cents"] == _dist(10, 52450, 5245, 4950, 0, 10800)
    assert sales["units_per_line"] == _dist(10, 93, 9, 9, 3, 20)
    assert sales["unit_price_cents"] == _dist(10, 6070, 607, 750, 0, 950)
    assert sales["zero_price_lines"] == ["mkt-9"]
    assert sales["by_payment_method"] == {"card": 5, "cash": 5}
    assert sales["payment_cells"] == {
        "card": {"lines": 5, "units": 52, "revenue_cents": 31250, "share_bp": 5958},
        "cash": {"lines": 5, "units": 41, "revenue_cents": 21200, "share_bp": 4042},
    }  # fmt: skip
    assert sales["cash_share_bp"] == 4042
    assert sales["products"] == 3
    assert sales["product_cells"] == {
        "Brie 250g": {"lines": 3, "units": 16, "revenue_cents": 9750, "share_bp": 1859,
                      "min_unit_price_cents": 0, "max_unit_price_cents": 750},
        "Cheddar 500g": {"lines": 4, "units": 32, "revenue_cents": 29000, "share_bp": 5529,
                         "min_unit_price_cents": 900, "max_unit_price_cents": 950},
        "Yoghurt Pot": {"lines": 3, "units": 45, "revenue_cents": 13700, "share_bp": 2612,
                        "min_unit_price_cents": 300, "max_unit_price_cents": 320},
    }  # fmt: skip
    assert sales["top_product"] == {
        "name": "Cheddar 500g", "revenue_cents": 29000, "share_bp": 5529,
    }  # fmt: skip
    assert sales["repeat_products"] == ["Brie 250g", "Cheddar 500g", "Yoghurt Pot"]
    assert sales["lines_per_sale_day"] == _dist(9, 10, 1, 1, 1, 2)
    assert sales["revenue_per_sale_day_cents"] == _dist(9, 52450, 5827, 4500, 0, 16800)
    assert sales["best_sale_day"] == {"date": "2026-09-05", "revenue_cents": 16800, "lines": 2}
    assert sales["largest_line"] == {"code": "mkt-1", "revenue_cents": 10800, "share_bp": 2059}
    assert sales["single_line_products"] == []
    assert sales["active_sale_days"] == 9
    assert sales["sale_day_gaps"] == _dist(8, 16, 2, 2, 1, 4)
    assert sales["weekday_revenue_cents"] == {
        "monday": 0, "tuesday": 0, "wednesday": 6950, "thursday": 0,
        "friday": 15900, "saturday": 25800, "sunday": 3800,
    }  # fmt: skip
    assert sales["weekend_revenue_share_bp"] == 5643
    assert sales["previous_lines"] == 2
    assert sales["previous_revenue_cents"] == 12000
    assert sales["revenue_delta_bp"] == 33708
    assert sales["revenue_change_cents"] == 40450
    assert sales["units_change"] == 73


def test_stall_fee_cover_off_day_and_idle_pitch(seeded: SeedStore) -> None:
    seed_market(seeded)
    sales = _sales(market_analytics_report(seeded, "2026-09"))
    assert sales["stalls"] == 4
    assert sales["stall_cells"] == {
        "stall-1": {"lines": 4, "units": 34, "revenue_cents": 29600, "share_bp": 5643,
                    "market_day": "saturday", "market_days": 4, "active_days": 3,
                    "on_day_active_days": 2, "traded_bp": 5000,
                    "pitch_fees_cents": 10000, "fee_cover_bp": 29600,
                    "revenue_per_market_day_cents": 7400, "units_per_market_day": 8,
                    "off_day_lines": ["mkt-4"]},
        "stall-2": {"lines": 3, "units": 41, "revenue_cents": 15900, "share_bp": 3031,
                    "market_day": "friday", "market_days": 4, "active_days": 3,
                    "on_day_active_days": 3, "traded_bp": 7500,
                    "pitch_fees_cents": 7200, "fee_cover_bp": 22083,
                    "revenue_per_market_day_cents": 3975, "units_per_market_day": 10,
                    "off_day_lines": []},
        "stall-3": {"lines": 3, "units": 18, "revenue_cents": 6950, "share_bp": 1325,
                    "market_day": "wednesday", "market_days": 5, "active_days": 3,
                    "on_day_active_days": 3, "traded_bp": 6000,
                    "pitch_fees_cents": 0, "fee_cover_bp": None,
                    "revenue_per_market_day_cents": 1390, "units_per_market_day": 3,
                    "off_day_lines": []},
    }  # fmt: skip
    assert sales["top_stall"] == {
        "name": "stall-1", "revenue_cents": 29600, "share_bp": 5643,
    }  # fmt: skip
    assert sales["stalls_without_sales"] == ["stall-4"]
    assert sales["idle_stall_fees_cents"] == 4800
    assert sales["pitch_fees_cents"] == 22000
    assert sales["fee_cover_bp"] == 23841


def test_august_period_and_previous_deltas(seeded: SeedStore) -> None:
    seed_market(seeded)
    sales = _sales(market_analytics_report(seeded, "2026-08"))
    assert (sales["lines"], sales["units"], sales["revenue_cents"]) == (2, 20, 12000)
    assert sales["previous_lines"] == 0
    assert sales["revenue_delta_bp"] is None
    assert sales["revenue_change_cents"] == 12000
    # August 2026 Saturdays 1/8/15/22/29, Fridays 7/14/21/28,
    # Wednesdays 5/12/19/26, Mondays 3/10/17/24/31.
    assert sales["pitch_fees_cents"] == 5 * 2500 + 4 * 1800 + 5 * 1200
    assert sales["stalls_without_sales"] == ["stall-3", "stall-4"]
    assert sales["single_line_products"] == ["Cheddar 500g", "Yoghurt Pot"]
    assert sales["best_sale_day"] == {"date": "2026-08-29", "revenue_cents": 9000, "lines": 1}


def test_empty_period_gaps_and_invalid_period(seeded: SeedStore) -> None:
    seed_market(seeded)
    report = market_analytics_report(seeded, "2026-11")
    sales = _sales(report)
    assert sales["lines"] == 0
    assert sales["revenue_cents"] == 0
    assert sales["average_unit_price_cents"] is None
    assert sales["cash_share_bp"] is None
    assert sales["top_product"] is None
    assert sales["stall_cells"] == {}
    assert sales["stalls_without_sales"] == ["stall-1", "stall-2", "stall-3", "stall-4"]
    # November 2026: Saturdays 7/14/21/28, Fridays 6/13/20/27,
    # Wednesdays 4/11/18/25, Mondays 2/9/16/23/30.
    assert sales["pitch_fees_cents"] == 4 * 2500 + 4 * 1800 + 5 * 1200
    assert sales["fee_cover_bp"] == 0
    assert report["gaps"] == {
        "product_cost_cents": None, "margin_cents": None, "footfall": None,
        "weather": None, "unsold_units_returned": None,
    }  # fmt: skip
    basis = report["basis"]
    assert isinstance(basis, dict)
    assert "traded or not" in str(basis["pitch_fees"])
    with refuses("invalid_period"):
        market_analytics_report(seeded, "2026-9")


def test_market_analytics_cli(cli_admin: Cli) -> None:
    market = cli_admin.group("market")
    out = market.json("market-analytics", "2026-09")
    assert out["period"] == "2026-09"
    assert out["sales"]["lines"] == 0
    assert out["sales"]["stalls"] == 0
    market.add(
        "market-stall", "stall-cli", name="Saturday Market", location="north square",
        market_day="saturday", pitch_fee_cents=2500,
    )  # fmt: skip
    market.add(
        "market-sale", "mkt-cli", stall="stall-cli", sold_on="2026-09-05",
        product_name="Cheddar 500g", units=12, unit_price_cents=900,
        payment_method="card",
    )  # fmt: skip
    out = market.json("market-analytics", "2026-09")
    assert out["sales"]["lines"] == 1
    assert out["sales"]["revenue_cents"] == 10800
    assert out["sales"]["stalls"] == 1
    assert out["sales"]["fee_cover_bp"] == 10800


def test_september_envelope_and_basis(seeded: SeedStore) -> None:
    seed_market(seeded)
    report = market_analytics_report(seeded, "2026-09")
    assert report["period"] == "2026-09"
    basis = report["basis"]
    assert isinstance(basis, dict)
    assert set(basis) == {"sales", "pitch_fees", "fee_cover_bp", "off_day", "gaps"}
    assert "void counted beside" in str(basis["sales"])
    assert "no fee is None" in str(basis["fee_cover_bp"])

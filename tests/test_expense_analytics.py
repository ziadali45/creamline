"""Expense analytics: category/supplier spend, duplicates, pending age."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore, refuses

from creamline.domain_expense_analytics import expense_analytics_report


def _expense(
    store: SeedStore,
    code: str,
    category: str,
    on: str,
    cents: int,
    supplier: str = "",
    notes: str = "",
    status: str = "approved",
    actor: str = MAKER,
) -> None:
    store.make(
        "expense",
        code,
        actor=actor,
        category=category,
        incurred_on=on,
        amount_cents=cents,
        supplier_name=supplier,
        notes=notes,
    )
    if status == "approved":
        store.move("expense", code, "approved", ADMIN)
    elif status == "void":
        store.move("expense", code, "void", actor)


def _expense_scenario(store: SeedStore) -> dict[str, object]:
    _expense(store, "e1", "cultures", "2026-06-02", 12_500, "CultureCo", notes="starter")
    _expense(store, "e2", "cultures", "2026-06-09", 7_500, "CultureCo")
    _expense(store, "e3", "packaging", "2026-06-03", 20_000, "BoxWorks", notes="cartons")
    _expense(store, "e4", "packaging", "2026-06-16", 20_000, "BoxWorks", notes="trays")
    _expense(store, "e5", "utilities", "2026-06-05", 31_000)
    _expense(store, "e6", "maintenance", "2026-06-11", 9_800, "FixIt", status="recorded")
    _expense(store, "e7", "transport", "2026-06-18", 6_400, "HaulCo")
    _expense(store, "e8", "transport", "2026-06-18", 6_400, "HaulCo", status="recorded")
    _expense(store, "e9", "labour", "2026-06-25", 45_000, status="recorded", actor=ADMIN)
    _expense(store, "e10", "other", "2026-06-27", 3_000, "Misc", status="void")
    _expense(store, "e11", "cultures", "2026-06-23", 5_000, "CultureCo")
    _expense(store, "o2", "transport", "2026-06-29", 2_100, "HaulCo", status="recorded")
    _expense(store, "m1", "cultures", "2026-05-06", 10_000, "CultureCo")
    _expense(store, "m2", "packaging", "2026-05-13", 16_000, "BoxWorks")
    _expense(store, "m3", "utilities", "2026-05-20", 29_000, status="recorded")
    _expense(store, "o1", "maintenance", "2026-03-15", 4_200, "FixIt", status="recorded")
    return expense_analytics_report(store, "2026-06")


def test_headline_spend_and_approval(seeded: SeedStore) -> None:
    report = _expense_scenario(seeded)
    headline = report["headline"]
    assert headline["expenses"] == 12
    assert headline["approved"] == 7
    assert headline["approved_cents"] == 102_400
    assert headline["recorded"] == 4
    assert headline["recorded_cents"] == 63_300
    assert headline["void"] == 1
    assert headline["void_cents"] == 3_000
    assert headline["approval_share_bp"] == 6364
    assert headline["amount_distribution"] == {
        "count": 7,
        "total": 102_400,
        "mean": 14_628,
        "median": 12_500,
        "min": 5_000,
        "max": 31_000,
    }
    assert [row["code"] for row in headline["largest_expenses"]] == ["e5", "e3", "e4", "e1", "e2"]
    assert headline["largest_expenses"][0]["share_bp"] == 3027
    assert headline["largest_expenses"][0]["supplier_name"] is None
    assert headline["top_category"] == {
        "name": "packaging",
        "approved_cents": 40_000,
        "share_bp": 3906,
    }
    assert headline["top_supplier"]["name"] == "BoxWorks"
    assert headline["supplier_stated_share_bp"] == 8182
    assert headline["unstated_supplier_approved_cents"] == 31_000
    assert headline["notes_coverage_bp"] == 2727
    assert headline["round_amount_approved"] == 4
    assert headline["round_amount_share_bp"] == 5714
    assert headline["recorded_by"] == {"ada": 1, "mia": 10}
    assert headline["categories_used"] == 7
    assert headline["suppliers_used"] == 4
    assert headline["single_expense_suppliers"] == ["FixIt"]
    assert headline["repeat_suppliers"] == ["BoxWorks", "CultureCo", "HaulCo"]
    assert report["gaps"]["approver"] is None
    assert report["gaps"]["tax_cents"] is None


def test_category_and_supplier_cells(seeded: SeedStore) -> None:
    report = _expense_scenario(seeded)
    cultures = report["by_category"]["cultures"]
    assert cultures == {"expenses": 3, "approved": 3, "approved_cents": 25_000,
                        "share_bp": 2441, "mean_cents": 8_333, "median_cents": 7_500,
                        "largest_cents": 12_500, "recorded_cents": 0, "void": 0,
                        "suppliers": 1, "previous_approved_cents": 10_000,
                        "approved_delta_bp": 15_000}  # fmt: skip
    utilities = report["by_category"]["utilities"]
    assert utilities["approved_cents"] == 31_000
    assert utilities["suppliers"] == 0
    assert utilities["approved_delta_bp"] is None
    assert report["by_category"]["maintenance"]["mean_cents"] is None
    assert report["by_category"]["transport"]["recorded_cents"] == 8_500
    assert report["by_category"]["other"]["void"] == 1
    culture_co = report["by_supplier"]["CultureCo"]
    assert culture_co["approved_cents"] == 25_000
    assert culture_co["first_incurred_on"] == "2026-06-02"
    assert culture_co["last_incurred_on"] == "2026-06-23"
    assert report["by_supplier"]["HaulCo"]["expenses"] == 3
    assert report["by_supplier"]["FixIt"]["largest_cents"] is None
    assert "" not in report["by_supplier"]


def test_duplicates_pending_and_cadence(seeded: SeedStore) -> None:
    report = _expense_scenario(seeded)
    duplicates = report["duplicates"]
    assert duplicates["exact_duplicate_groups"] == {"HaulCo|6400|2026-06-18": ["e7", "e8"]}
    assert duplicates["exact_duplicate_expenses"] == 2
    assert duplicates["exact_duplicate_cents"] == 12_800
    assert duplicates["repeat_supplier_amounts"] == ["BoxWorks|20000", "HaulCo|6400"]
    pending = report["pending"]
    assert pending["pending_at_period_end"] == 6
    assert pending["pending_cents"] == 96_500
    assert pending["age_buckets"] == {
        "0_7_days": 2,
        "8_30_days": 2,
        "31_90_days": 1,
        "over_90_days": 1,
    }
    assert pending["age_bucket_cents"]["0_7_days"] == 47_100
    assert pending["age_bucket_cents"]["over_90_days"] == 4_200
    assert [row["code"] for row in pending["oldest_pending"]] == ["o1", "m3", "e6", "e8", "e9"]
    assert pending["oldest_pending"][0]["age_days"] == 107
    assert pending["pending_by_category"] == {
        "labour": 1,
        "maintenance": 2,
        "transport": 2,
        "utilities": 1,
    }
    assert pending["pending_recorded_by"] == {"ada": 1, "mia": 5}
    cadence = report["cadence"]
    assert cadence["active_days"] == 7
    assert cadence["expenses_per_active_day_x100"] == 100
    assert cadence["longest_gap_days"] == 7
    assert cadence["mean_gap_days"] == 3
    assert cadence["approved_cents_by_weekday"]["tuesday"] == 45_000
    assert cadence["approved_cents_by_weekday"]["friday"] == 31_000
    assert cadence["weekend_approved_cents"] == 0


def test_previous_period_and_empty(seeded: SeedStore) -> None:
    report = _expense_scenario(seeded)
    previous = report["previous_period"]
    assert previous["period"] == "2026-05"
    assert previous["approved"] == 2
    assert previous["approved_cents"] == 26_000
    assert previous["approved_delta_bp"] == 29_384
    assert previous["recorded_cents"] == 29_000
    assert previous["void"] == 0
    empty = expense_analytics_report(seeded, "2026-01")
    assert empty["headline"]["approved_cents"] == 0
    assert empty["headline"]["approval_share_bp"] is None
    assert empty["headline"]["top_category"] is None
    with refuses("invalid_period"):
        expense_analytics_report(seeded, "June 2026")


def test_expense_analytics_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("sales").json("expense-analytics", "2026-06")
    assert result["period"] == "2026-06"
    assert result["headline"]["approved_cents"] == 0
    assert result["pending"]["pending_at_period_end"] == 0

"""Spare-parts economics analytics: exact June 2026 figures."""

from __future__ import annotations

from conftest import MAKER, Cli, SeedStore, add_equipment, refuses, seed_equipment
from test_workshop import seed_issue, seed_order, seed_part
from test_workshop_depth import seed_receipt

from creamline.domain_parts_analytics import spare_parts_economics_report

# code, equipment, opening stock, reorder level, unit cost cents
PARTS = [
    ("gasket-1", "past-1", 6, 4, 1250),
    ("seal-1", "press-1", 20, 5, 800),
    ("filter-1", "past-1", 3, 3, 2000),
    ("valve-1", "press-1", 10, 2, 5000),
    ("belt-1", "past-1", 7, 1, 1000),
]
# code, work order, part, units, issued, returned afterwards
ISSUES = [
    ("issue-1", "wo-1", "gasket-1", 4, "2026-06-09", False),
    ("issue-2", "wo-1", "seal-1", 5, "2026-06-10", True),
    ("issue-3", "wo-2", "gasket-1", 1, "2026-06-15", False),
    ("issue-4", "wo-3", "filter-1", 2, "2026-06-20", False),
    ("issue-5", "wo-3", "seal-1", 3, "2026-05-20", False),
]
# code, part, units, received, delivery price cents, supplier
RECEIPTS = [
    ("receipt-1", "gasket-1", 4, "2026-06-05", 1300, "SealCo"),
    ("receipt-2", "seal-1", 2, "2026-06-12", 700, "SealCo"),
]


def _parts_scenario(seeded: SeedStore) -> None:
    seed_equipment(seeded, "press-1", name="Press 9", kind="press")
    for code, equipment in (("wo-1", "past-1"), ("wo-2", "press-1"), ("wo-3", "past-1")):
        seed_order(seeded, code, equipment=equipment, title=f"Job {code}")
    fields = ("equipment", "stock_count", "reorder_level", "unit_cost_cents")
    for code, *rest in PARTS:
        seed_part(seeded, code, name=f"Part {code}", **dict(zip(fields, rest, strict=True)))
    fields = ("part", "units", "received_on", "unit_cost_cents", "supplier_name")
    for code, *rest in RECEIPTS:
        seed_receipt(seeded, code, **dict(zip(fields, rest, strict=True)))
    fields = ("work_order", "part", "units", "issued_on")
    for code, *rest, returned in ISSUES:
        seed_issue(seeded, code, **dict(zip(fields, rest, strict=True)))
        if returned:
            seeded.move("part_issue", code, "returned")
    seeded.move("work_order", "wo-1", "done")
    seeded.move("work_order", "wo-3", "done")
    seeded.move("spare_part", "valve-1", "obsolete")


def test_parts_economics_exact_figures(seeded: SeedStore) -> None:
    _parts_scenario(seeded)
    report = spare_parts_economics_report(seeded, "2026-06")
    rows = {row["part"]: row for row in report["parts"]}  # type: ignore[attr-defined]
    # Final stock: gasket 6+4-5, seal 20+2-5+5-3, filter 3-2.
    assert [rows[code]["stock_count"] for code in ("gasket-1", "seal-1", "filter-1")] == [5, 19, 1]
    assert rows["gasket-1"]["net_units"] == 5
    assert rows["gasket-1"]["consumption_cents"] == 6250
    assert rows["gasket-1"]["cover_days"] == 30  # 5 x 30 days // 5 net
    assert rows["gasket-1"]["receipt_weighted_price_cents"] == 1300
    assert rows["seal-1"]["net_units"] == 0  # issued 5, returned 5; May issue excluded
    assert rows["seal-1"]["cover_days"] is None
    assert rows["filter-1"]["cover_days"] == 15
    assert rows["filter-1"]["below_reorder"] is True
    assert rows["belt-1"]["dead_stock"] is True
    assert rows["valve-1"]["dead_stock"] is False  # obsolete, not active dead stock
    assert report["issue_lines"] == 4
    assert (report["issued_units"], report["returned_units"], report["net_units"]) == (12, 5, 7)
    assert report["returns_bp"] == 4167  # 5/12, ratio_bp rounds half up
    assert report["consumption_cents"] == 10250
    assert report["consumption_by_equipment"] == {"past-1": 9000, "press-1": 1250}
    assert report["done_work_orders_with_parts"] == 2
    assert report["units_per_done_work_order_x100"] == 550  # 11 units on wo-1/wo-3
    assert (report["receipt_lines"], report["received_units"]) == (2, 6)
    assert report["receipt_spend_cents"] == 6600
    assert report["receipt_spend_by_supplier"] == {"SealCo": 6600}
    assert report["receipts_above_current_cost"] == ["receipt-1"]  # 1300 > 1250
    assert report["active_stock_value_cents"] == 30450
    assert report["obsolete_stock_value_cents"] == 50000
    assert report["top_part_share_bp"] == 4992  # seal 15200 of 30450, rounded
    assert report["dead_stock"] == ["belt-1"]
    assert report["dead_stock_value_cents"] == 7000
    assert report["cover_days"]["total"] == 45  # type: ignore[index]
    assert report["cover_under_30d"] == ["filter-1"]
    assert report["no_consumption"] == ["belt-1", "seal-1"]
    assert report["reorder_parts"] == ["filter-1"]
    assert report["reorder_cost_cents"] == 4000  # shortfall 2 x 2000
    assert report["opening_stock_reconciliation"] is None
    assert report["holding_cost_cents"] is None


def test_parts_economics_empty_and_bad_period(seeded: SeedStore) -> None:
    report = spare_parts_economics_report(seeded, "2026-06")
    assert report["parts"] == [] and report["returns_bp"] is None
    assert report["units_per_done_work_order_x100"] is None
    assert report["top_part_share_bp"] is None
    with refuses("invalid_period"):
        spare_parts_economics_report(seeded, "June 2026")


def test_workshop_analytics_cli(cli_admin: Cli) -> None:
    add_equipment(cli_admin)
    workshop = cli_admin.group("workshop")
    workshop.add(
        "spare-part",
        "gasket-9",
        name="Plate gasket",
        equipment="past-1",
        stock_count=3,
        reorder_level=5,
        unit_cost_cents=1100,
        actor=MAKER,
    )
    economics = workshop.json("parts-economics", "2026-06")
    assert economics["reorder_parts"] == ["gasket-9"]
    assert economics["dead_stock"] == ["gasket-9"]
    reliability = workshop.json("reliability", "2026-06")
    assert reliability["work_orders"]["count"] == 0
    assert reliability["service"]["never_serviced"] == ["past-1"]

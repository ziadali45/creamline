"""Supplier scorecard: OTIF, lead, price variance, concentration."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore
from test_agreements import seed_agreement, seed_bid, seed_tender
from test_procurement import seed_line, seed_order, seed_receipt
from test_procurement_depth import seed_claim, seed_price

from creamline.domain_procurement_analytics import supplier_scorecard_report


def _order(seeded: SeedStore, code: str, vendor: str, ordered: str, expected: str | None) -> None:
    seed_order(seeded, code, vendor=vendor, ordered_on=ordered, expected_on=expected)


def _approve(seeded: SeedStore, code: str) -> None:
    seeded.move("purchase_order", code, "approved", actor=ADMIN)


def _scenario(seeded: SeedStore) -> dict[str, object]:
    # Culture: one late-complete line, one short line, one OTIF line.
    _order(seeded, "po-1", "culture-co", "2026-06-01", "2026-06-08")
    seed_line(seeded)  # line-1: 100 mesophilic doses at 250c
    seed_line(
        seeded,
        "line-2",
        description="Rennet extract",
        units=50,
        unit_price_cents=400,
    )
    _approve(seeded, "po-1")
    seed_receipt(seeded, "gr-1", received_on="2026-06-05", units=60)
    seed_receipt(seeded, "gr-2", received_on="2026-06-10", units=40)
    seed_receipt(seeded, "gr-3", purchase_line="line-2", received_on="2026-06-07", units=30)
    _order(seeded, "po-3", "culture-co", "2026-06-15", "2026-06-20")
    seed_line(seeded, "line-4", purchase_order="po-3", units=40, unit_price_cents=260)
    _approve(seeded, "po-3")
    seed_receipt(seeded, "gr-4", purchase_line="line-4", received_on="2026-06-19", units=40)
    # Pack: one OTIF carton line, one complete line with no promise date.
    seeded.make("vendor", "pack-co", name="Pack Co", supplies="packaging")
    _order(seeded, "po-2", "pack-co", "2026-06-03", "2026-06-10")
    seed_line(
        seeded,
        "line-3",
        purchase_order="po-2",
        description="Cheddar cartons",
        units=200,
        unit_price_cents=120,
    )
    _approve(seeded, "po-2")
    seed_receipt(seeded, "gr-5", purchase_line="line-3", received_on="2026-06-09", units=200)
    _order(seeded, "po-4", "pack-co", "2026-06-22", None)
    seed_line(
        seeded,
        "line-5",
        purchase_order="po-4",
        description="Cheddar cartons",
        units=10,
        unit_price_cents=130,
    )
    _approve(seeded, "po-4")
    seed_receipt(seeded, "gr-6", purchase_line="line-5", received_on="2026-06-25", units=10)
    _order(seeded, "po-draft", "culture-co", "2026-06-20", "2026-06-27")
    seed_price(seeded)  # culture mesophilic contract at 240c
    seed_price(
        seeded,
        "price-2",
        vendor="pack-co",
        item="Cheddar cartons",
        unit_price_cents=125,
        minimum_units=100,
    )
    seed_claim(seeded)  # short delivery 5000c, fully recovered
    seed_claim(
        seeded,
        "claim-2",
        kind="quality",
        claim_amount_cents=3_000,
        recovered_cents=1_500,
        claimed_on="2026-06-18",
    )
    seed_agreement(seeded)  # culture minimum spend 50000c
    seeded.move("supply_agreement", "agree-2026", "active", actor=ADMIN)
    seed_tender(seeded)
    seed_bid(seeded)  # culture at 120c, lead 14
    seed_bid(seeded, "bid-2", vendor="pack-co", unit_price_cents=100, lead_days=21)
    seeded.move("tender_bid", "bid-1", "shortlisted")
    seeded.move("tender_bid", "bid-1", "awarded")
    seeded.move("tender", "tender-1", "awarded")
    return supplier_scorecard_report(seeded, "2026-06")


def _vendor(report: dict[str, object], code: str) -> dict[str, object]:
    return next(row for row in report["vendors"] if row["vendor"] == code)  # type: ignore[union-attr]


def test_otif_fill_and_lead_by_vendor(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    culture = _vendor(report, "culture-co")
    assert (culture["orders"], culture["lines"], culture["spend_cents"]) == (2, 3, 55_400)
    assert (culture["ordered_units"], culture["received_units"]) == (190, 170)
    assert (culture["short_units"], culture["fill_bp"]) == (20, 8947)
    # Line-1 late, line-2 short, line-4 OTIF: one of three judged lines.
    assert (culture["otif_lines"], culture["otif_denominator"], culture["otif_bp"]) == (
        1,
        3,
        3333,
    )
    assert (culture["complete_lines"], culture["incomplete_lines"]) == (2, 1)
    assert culture["late_complete_lines"] == 1
    lead = culture["lead_days"]  # type: ignore[assignment]
    assert (lead["count"], lead["mean"], lead["median"], lead["max"]) == (2, 6, 6, 9)  # type: ignore[index]
    variance = culture["lead_variance_days"]  # type: ignore[assignment]
    assert (variance["min"], variance["mean"], variance["max"]) == (-1, 0, 2)  # type: ignore[index]
    pack = _vendor(report, "pack-co")
    # The no-promise line completes but leaves the OTIF denominator.
    assert (pack["otif_lines"], pack["otif_denominator"], pack["otif_bp"]) == (1, 1, 10000)
    assert pack["fill_bp"] == 10000
    pack_lead = pack["lead_days"]  # type: ignore[assignment]
    assert (pack_lead["mean"], pack_lead["median"], pack_lead["max"]) == (4, 4, 6)  # type: ignore[index]
    assert report["otif_bp"] == 5000
    assert report["no_expected_date_lines"] == ["line-5"]


def test_price_claims_tender_agreement_and_concentration(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    culture = _vendor(report, "culture-co")
    # Mesophilic lines pay 1000c + 800c over the 240c contract value 33600c.
    assert culture["matched_lines"] == 2
    assert culture["unmatched_lines"] == ["line-2"]
    assert culture["contract_value_cents"] == 33_600
    assert culture["price_variance_cents"] == 1_800
    assert culture["price_variance_bp"] == 536
    assert culture["above_contract_lines"] == 2
    assert (culture["claims"], culture["claimed_cents"], culture["recovered_cents"]) == (
        2,
        8_000,
        6_500,
    )
    assert culture["recovery_bp"] == 8125
    assert culture["quality_claims"] == 1
    assert culture["claim_bp_of_spend"] == 1444
    assert culture["quality_bp_of_spend"] == 542
    assert (culture["tender_bids"], culture["tender_wins"], culture["tender_win_bp"]) == (
        1,
        1,
        10000,
    )
    assert culture["mean_bid_cents"] == 120
    assert culture["mean_promised_lead_days"] == 14
    assert culture["agreement_committed_cents"] == 50_000
    assert culture["agreement_called_off_cents"] == 55_400
    assert culture["agreement_utilisation_bp"] == 11080
    pack = _vendor(report, "pack-co")
    # Cartons: 1000c under contract on line-3, 50c over on line-5.
    assert pack["price_variance_cents"] == -950
    assert pack["price_variance_bp"] == -362
    assert pack["tender_win_bp"] == 0
    assert pack["agreement_utilisation_bp"] is None
    assert report["total_spend_cents"] == 80_700
    assert culture["spend_share_bp"] == 6865
    assert pack["spend_share_bp"] == 3135
    assert report["top1_share_bp"] == 6865
    assert report["top3_share_bp"] == 10000
    assert report["concentration_hhi_bp"] == 5695
    assert [row["vendor"] for row in report["vendors"]] == ["culture-co", "pack-co"]  # type: ignore[union-attr]


def test_late_overdue_excluded_and_empty_period(seeded: SeedStore) -> None:
    report = _scenario(seeded)
    assert (report["orders"], report["lines"], report["excluded_orders"]) == (4, 5, 1)
    assert report["excluded_by_status"] == {"draft": 1}
    late = report["worst_late_lines"]  # type: ignore[assignment]
    assert len(late) == 1  # type: ignore[arg-type]
    assert late[0]["line"] == "line-1"  # type: ignore[index]
    assert late[0]["days_late"] == 2  # type: ignore[index]
    assert late[0]["expected_on"] == "2026-06-08"  # type: ignore[index]
    overdue = report["overdue_incomplete_lines"]  # type: ignore[assignment]
    assert [row["line"] for row in overdue] == ["line-2"]  # type: ignore[union-attr]
    assert overdue[0]["days_overdue_at_period_end"] == 22  # type: ignore[index]
    assert overdue[0]["short_units"] == 20  # type: ignore[index]
    empty = supplier_scorecard_report(seeded, "2026-07")
    assert empty["vendors"] != []
    # Agreement still overlaps July; no cohort spend means no shares.
    assert empty["total_spend_cents"] == 0
    assert empty["top1_share_bp"] is None
    assert empty["otif_bp"] is None


def test_supplier_scorecard_cli_empty_store(cli_admin: Cli) -> None:
    report = cli_admin.group("procurement").json("supplier-scorecard", "2026-06")
    assert report["vendors"] == []
    assert report["total_spend_cents"] == 0
    assert report["concentration_hhi_bp"] is None
    assert "otif" in report["basis"]

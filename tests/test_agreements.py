"""Procurement depth: supply agreements, tenders, vendor audits."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, Cli, SeedStore, refuses, seeder
from test_procurement import approved_order, seed_order

from creamline.domain_agreement_reports import (
    agreement_register,
    tender_report,
    vendor_audit_report,
)

seed_agreement = seeder(
    "supply_agreement",
    {
        "vendor": "culture-co",
        "title": "Culture supply 2026",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
        "notice_days": 30,
        "rebate_bp": 200,
        "minimum_spend_cents": 50_000,
    },
    code="agree-2026",
)
seed_milestone = seeder(
    "agreement_milestone",
    {"agreement": "agree-2026", "due_on": "2026-06-30", "description": "Mid-year review"},
    code="mile-1",
)
seed_audit = seeder(
    "vendor_audit",
    {
        "vendor": "culture-co",
        "audited_on": "2026-01-15",
        "auditor": "quinn",
        "score_bp": 6500,
        "findings_count": 4,
    },
    code="audit-1",
)
seed_tender = seeder(
    "tender",
    {
        "item": "Cheddar cartons",
        "issued_on": "2026-06-01",
        "closes_on": "2026-06-20",
        "estimated_units": 10_000,
    },
    code="tender-1",
)
seed_bid = seeder(
    "tender_bid",
    {
        "tender": "tender-1",
        "vendor": "culture-co",
        "unit_price_cents": 120,
        "lead_days": 14,
        "submitted_on": "2026-06-10",
    },
    code="bid-1",
)


def seed_packaging_vendor(seeded: SeedStore) -> None:
    seeded.make("vendor", "pack-co", name="Pack Co", supplies="packaging")


def test_agreement_one_active_and_milestone_window(seeded: SeedStore) -> None:
    seed_order(seeded)  # ensures culture-co
    seed_agreement(seeded)
    seeded.move("supply_agreement", "agree-2026", "active", actor=ADMIN)
    seed_agreement(seeded, "agree-2027", starts_on="2027-01-01", ends_on="2027-12-31")
    with refuses("supply_agreement_already_active"):
        seeded.move("supply_agreement", "agree-2027", "active", actor=ADMIN)
    with refuses("agreement_milestone_outside_window"):
        seed_milestone(seeded, due_on="2027-02-01")
    seed_milestone(seeded)
    seed_milestone(seeded, "mile-2", due_on="2026-09-30", description="Q3 rebate true-up")
    seeded.move("agreement_milestone", "mile-2", "met")
    report = agreement_register(seeded, date(2026, 7, 15))
    row = report["register"][0]
    assert row["pending_milestones"] == 1
    assert row["overdue_milestones"] == ["mile-1"]
    assert row["expiry_inside_notice"] is False
    december = agreement_register(seeded, date(2026, 12, 15))
    assert december["expiring_inside_notice"] == 1


def test_agreement_spend_and_rebate_from_orders(seeded: SeedStore) -> None:
    approved_order(seeded)  # po-1, 100 units at 250c = 25000c, ordered 2026-06-01
    seed_agreement(seeded)
    seeded.move("supply_agreement", "agree-2026", "active", actor=ADMIN)
    report = agreement_register(seeded, date(2026, 7, 1))
    row = report["register"][0]
    assert row["spend_cents"] == 25_000
    assert row["minimum_met_bp"] == 5000
    assert row["rebate_accrued_cents"] == 500
    assert report["total_rebate_cents"] == 500


def test_tender_award_needs_two_bids_and_winner(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_packaging_vendor(seeded)
    seed_tender(seeded)
    with refuses("tender_bid_late"):
        seed_bid(seeded, submitted_on="2026-06-21")
    seed_bid(seeded)
    with refuses("tender_bid_duplicate"):
        seed_bid(seeded, "bid-dupe", unit_price_cents=110)
    seeded.move("tender_bid", "bid-1", "shortlisted")
    seeded.move("tender_bid", "bid-1", "awarded")
    with refuses("tender_single_bid"):
        seeded.move("tender", "tender-1", "awarded")
    seed_bid(seeded, "bid-2", vendor="pack-co", unit_price_cents=100, lead_days=21)
    seeded.move("tender", "tender-1", "awarded")
    report = tender_report(seeded, "2026-06")
    row = report["register"][0]
    assert row["bids"] == 2
    assert row["lowest_cents"] == 100
    assert row["spread_bp"] == 2000
    assert row["winner"] == "culture-co"
    assert row["estimated_value_cents"] == 1_200_000
    assert report["awarded"] == 1


def test_vendor_audit_weak_score_halves_interval(seeded: SeedStore) -> None:
    seed_order(seeded)
    seed_packaging_vendor(seeded)
    seed_audit(seeded)
    report = vendor_audit_report(seeded, date(2026, 8, 1))
    assert report["vendors"] == 2
    assert report["never_audited"] == 1
    assert report["weak"] == 1
    assert report["overdue"] == 2
    culture = next(row for row in report["register"] if row["vendor"] == "culture-co")
    assert culture["next_due_on"] == "2026-07-16"
    seed_audit(seeded, "audit-2", audited_on="2026-07-20", score_bp=9200, findings_count=0)
    refreshed = vendor_audit_report(seeded, date(2026, 8, 1))
    assert refreshed["weak"] == 0
    culture = next(row for row in refreshed["register"] if row["vendor"] == "culture-co")
    assert culture["next_due_on"] == "2027-07-20"
    assert culture["overdue"] is False


def test_agreements_cli(cli_admin: Cli) -> None:
    procurement = cli_admin.group("procurement")
    procurement.add("vendor", "culture-co", name="Culture Co", supplies="cultures")
    procurement.add(
        "supply-agreement",
        "agree-2026",
        vendor="culture-co",
        title="Culture supply 2026",
        starts_on="2026-01-01",
        ends_on="2026-12-31",
    )
    procurement.ok("supply-agreement", "transition", "agree-2026", "active")
    register = procurement.json("agreements", on="2026-07-01")
    assert register["active_agreements"] == 1
    tenders = procurement.json("tenders", "2026-06")
    assert tenders["tenders"] == 0
    audits = procurement.json("vendor-audits", on="2026-07-01")
    assert audits["never_audited"] == 1

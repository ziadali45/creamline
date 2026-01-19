"""Whey contract fulfilment: covered days and pro-rated minima.

Scenario period 2026-06 (30 days), previous 2026-05. Contract wc-a
(FarmFeed, 1200 cents per 1000l, minimum 3,000,000 ml) runs
16 May to 15 June, covering 15 June days; wc-b (PigCo, 900,
minimum 1,500,000 ml) runs 10 to 25 June, covering 16 days. A
draft and a terminated contract cover nothing. June feed batches:
whey-1 900,000 ml on 2 June under wc-a alone, whey-2 600,000 on
12 June under both, whey-3 700,000 on 20 June under wc-b alone,
and whey-7 500,000 on 28 June under neither. Beside them a
collected 400,000, a used ricotta 300,000, and a disposed disposal
200,000. May feed was 800,000 covered and 100,000 uncovered.
Figures hand-computed from the seeds (calc_slice33.py).
"""

from __future__ import annotations

from conftest import SeedStore, refuses_period, seeder
from test_dairy import seed_whey, seed_whey_contract
from test_vats import seed_vat_batch

from creamline.domain_whey_fulfilment import whey_fulfilment_report

seed_sample = seeder(
    "whey_quality_sample",
    {"batch": "batch-1", "sampled_on": "2026-06-03", "disposition": "reuse"},
)

# code, vat batch, collected_on, volume ml, disposition, protein bp
WHEY_ROWS = (
    ("whey-0", "batch-1", "2026-05-20", 800_000, "animal_feed", 82),
    ("whey-8", "batch-2", "2026-05-05", 100_000, "animal_feed", 78),
    ("whey-1", "batch-1", "2026-06-02", 900_000, "animal_feed", 80),
    ("whey-4", "batch-1", "2026-06-05", 400_000, "animal_feed", 85),
    ("whey-5", "batch-1", "2026-06-08", 300_000, "ricotta", 120),
    ("whey-2", "batch-2", "2026-06-12", 600_000, "animal_feed", 90),
    ("whey-3", "batch-2", "2026-06-20", 700_000, "animal_feed", 70),
    ("whey-6", "batch-3", "2026-06-25", 200_000, "disposal", 60),
    ("whey-7", "batch-3", "2026-06-28", 500_000, "animal_feed", None),
)

# code, buyer, price, minimum ml, starts_on, ends_on, final status
CONTRACT_ROWS = (
    ("wc-a", "FarmFeed", 1200, 3_000_000, "2026-05-16", "2026-06-15", "active"),
    ("wc-b", "PigCo", 900, 1_500_000, "2026-06-10", "2026-06-25", "active"),
    ("wc-draft", "DraftCo", 2000, 500_000, "2026-06-01", "2026-06-30", "draft"),
    ("wc-old", "OldCo", 700, 900_000, "2026-04-01", "2026-05-31", "terminated"),
)

# code, vat batch, sampled_on, disposition, fat bp, protein bp, ph milli
SAMPLE_ROWS = (
    ("sample-1", "batch-1", "2026-06-03", "reuse", 40, 85, 6300),
    ("sample-2", "batch-2", "2026-06-13", "animal_feed", 90, 75, 5900),
    ("sample-3", "batch-1", "2026-06-21", "dispose", 150, 50, 5200),
)


def seed_fulfilment(store: SeedStore) -> None:
    """Seed the June scenario: nine whey batches, four contracts."""
    for vat_code in ("batch-1", "batch-2", "batch-3"):
        seed_vat_batch(store, vat_code)
    for code, vat, collected, volume, disposition, protein in WHEY_ROWS:
        fields: dict[str, object] = {
            "batch": vat,
            "collected_on": collected,
            "volume_ml": volume,
            "disposition": disposition,
        }
        fields["protein_bp"] = protein
        seed_whey(store, code, **fields)
    for code in ("whey-0", "whey-8", "whey-1", "whey-2", "whey-3", "whey-5", "whey-7"):
        store.move("whey_batch", code, "used")
    store.move("whey_batch", "whey-6", "disposed")
    for code, buyer, price, minimum, starts, ends, status in CONTRACT_ROWS:
        seed_whey_contract(
            store,
            code,
            buyer=buyer,
            price_cents_per_1000l=price,
            min_monthly_ml=minimum,
            starts_on=starts,
            ends_on=ends,
        )
        if status != "draft":
            store.move("whey_contract", code, "active")
        if status == "terminated":
            store.move("whey_contract", code, "terminated")
    for code, vat, sampled, disposition, fat, protein, ph in SAMPLE_ROWS:
        seed_sample(
            store,
            code,
            batch=vat,
            sampled_on=sampled,
            disposition=disposition,
            fat_bp=fat,
            protein_bp=protein,
            ph_milli=ph,
        )
    store.move("whey_quality_sample", "sample-1", "cleared")
    store.move("whey_quality_sample", "sample-2", "held")
    store.move("whey_quality_sample", "sample-3", "held")
    store.move("whey_quality_sample", "sample-3", "disposed")


def test_cohort_counts_feed_apart_from_collected(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    cohort = whey_fulfilment_report(seeded, "2026-06")["cohort"]
    assert cohort["batches"] == 7
    assert cohort["collected_ml"] == 3_600_000
    assert cohort["by_status"] == {"used": 5, "collected": 1, "disposed": 1}
    assert cohort["vat_batches"] == 3
    assert cohort["feed_batches"] == 4
    assert cohort["feed_ml"] == 2_700_000
    assert cohort["feed_share_bp"] == 7500
    assert cohort["batch_volume_ml"] == {
        "count": 7,
        "total": 3_600_000,
        "mean": 514_285,
        "median": 500_000,
        "min": 200_000,
        "max": 900_000,
    }


def test_contract_a_pro_rates_half_month_and_meets_it(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    contract = whey_fulfilment_report(seeded, "2026-06")["contracts"]["wc-a"]
    assert contract["buyer"] == "FarmFeed"
    assert contract["covered_days"] == 15
    assert contract["month_days"] == 30
    assert contract["cover_share_bp"] == 5000
    assert contract["min_monthly_ml"] == 3_000_000
    assert contract["pro_rated_minimum_ml"] == 1_500_000
    assert contract["covered_batches"] == 2
    assert contract["covered_volume_ml"] == 1_500_000
    assert contract["fulfilment_bp"] == 10_000
    assert contract["shortfall_ml"] == 0
    assert contract["surplus_ml"] == 0
    assert contract["covered_value_cents"] == 1800
    assert contract["mean_batch_ml"] == 750_000


def test_contract_b_surplus_over_sixteen_covered_days(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    contract = whey_fulfilment_report(seeded, "2026-06")["contracts"]["wc-b"]
    assert contract["covered_days"] == 16
    assert contract["cover_share_bp"] == 5333
    assert contract["pro_rated_minimum_ml"] == 800_000
    assert contract["covered_batches"] == 2
    assert contract["covered_volume_ml"] == 1_300_000
    assert contract["fulfilment_bp"] == 16_250
    assert contract["shortfall_ml"] == 0
    assert contract["surplus_ml"] == 500_000
    assert contract["covered_value_cents"] == 1170


def test_coverage_splits_single_double_and_uncovered(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    coverage = whey_fulfilment_report(seeded, "2026-06")["coverage"]
    assert coverage["active_overlapping"] == 2
    assert coverage["draft_beside"] == 1
    assert coverage["terminated_beside"] == 1
    assert coverage["single_covered_ml"] == 1_600_000
    assert coverage["double_covered_ml"] == 600_000
    assert coverage["double_covered_codes"] == ["whey-2"]
    assert coverage["uncovered_ml"] == 500_000
    assert coverage["uncovered_codes"] == ["whey-7"]
    assert coverage["uncovered_share_bp"] == 1852


def test_previous_period_deltas(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    previous = whey_fulfilment_report(seeded, "2026-06")["previous"]
    assert previous["period"] == "2026-05"
    assert previous["collected_ml"] == 900_000
    assert previous["feed_ml"] == 900_000
    assert previous["covered_ml"] == 800_000
    assert previous["uncovered_ml"] == 100_000
    assert previous["double_covered_ml"] == 0
    assert previous["active_contracts"] == 1
    assert previous["collected_delta_ml"] == 2_700_000
    assert previous["covered_delta_ml"] == 1_400_000
    assert previous["uncovered_delta_ml"] == 400_000


def test_gaps_are_none_and_period_refuses(seeded: SeedStore) -> None:
    seed_fulfilment(seeded)
    report = whey_fulfilment_report(seeded, "2026-06")
    assert report["gaps"] == {
        "buyer_collection_on": None,
        "haulage_cost_cents": None,
        "protein_price_cents": None,
        "disposal_cost_cents": None,
        "batch_buyer": None,
    }
    refuses_period(lambda: whey_fulfilment_report(seeded, "2026-13"))


def test_empty_period_states_zeroes_not_errors(seeded: SeedStore) -> None:
    report = whey_fulfilment_report(seeded, "2026-06")
    assert report["cohort"]["batches"] == 0
    assert report["cohort"]["feed_share_bp"] is None
    assert report["contracts"] == {}
    assert report["coverage"]["uncovered_ml"] == 0
    assert report["coverage"]["uncovered_share_bp"] is None
    assert report["previous"]["collected_delta_ml"] == 0

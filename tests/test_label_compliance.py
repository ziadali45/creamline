"""Label compliance: proof governance over June packing.

Proofs: Cheddar 500g v2 approved proofed 20 May, v3 approved
10 June; Brie 250g v1 approved 15 June; Gouda v1 rejected 5 June
then v3 approved 20 June; Blue v1 draft only. June runs: Cheddar
5 June 100 units (governed v2, proof age 16), Cheddar 20 June
200 units (v3, age 10), Brie 12 June 50 units (packed before its
15 June approval), Gouda 25 June 80 units (v3, age 5), Blue
18 June 40 units (unproven), plus an abandoned Cheddar run
beside. May had one governed Cheddar run of 90 units.
Figures hand-computed from the seeds (calc_slice34.py).
"""

from __future__ import annotations

import pytest
from conftest import QA, SeedStore, dist, refuses_period
from test_packaging import seed_labels, seed_lot, seed_reprint, seed_run
from test_quality_lab import seed_proof

from creamline.domain_label_compliance import label_compliance_report

# code, product, version, proofed_on, final status
PROOF_ROWS = (
    ("proof-cheddar-v2", "Cheddar 500g", 2, "2026-05-20", "approved"),
    ("proof-cheddar-v3", "Cheddar 500g", 3, "2026-06-10", "approved"),
    ("proof-brie-v1", "Brie 250g", 1, "2026-06-15", "approved"),
    ("proof-gouda-v1", "Gouda", 1, "2026-06-05", "rejected"),
    ("proof-gouda-v3", "Gouda", 3, "2026-06-20", "approved"),
    ("proof-blue-v1", "Blue", 1, "2026-06-08", "draft"),
)

# code, product, packed_on, units, final status
RUN_ROWS = (
    ("run-may", "Cheddar 500g", "2026-05-25", 90, "completed"),
    ("run-cheddar-early", "Cheddar 500g", "2026-06-05", 100, "completed"),
    ("run-brie-early", "Brie 250g", "2026-06-12", 50, "completed"),
    ("run-blue", "Blue", "2026-06-18", 40, "completed"),
    ("run-cheddar-late", "Cheddar 500g", "2026-06-20", 200, "completed"),
    ("run-abandoned", "Cheddar 500g", "2026-06-22", 60, "abandoned"),
    ("run-gouda", "Gouda", "2026-06-25", 80, "completed"),
)

# code, run, printed_on, label count, template, final status
BATCH_ROWS = (
    ("labels-cheddar-early", "run-cheddar-early", "2026-06-04", 102, "cheddar-v2", "applied"),
    ("labels-cheddar-late", "run-cheddar-late", "2026-06-09", 205, None, "printed"),
    ("labels-brie", "run-brie-early", "2026-06-11", 52, "brie-v1", "applied"),
    ("labels-gouda-void", "run-gouda", "2026-06-24", 84, "gouda-v3", "void"),
    ("labels-gouda", "run-gouda", "2026-06-26", 82, "gouda-v3", "applied"),
)

# code, label batch, units, reason, reprinted_on, final status
REPRINT_ROWS = (
    ("reprint-1", "labels-cheddar-early", 5, "damaged", "2026-06-06", "recorded"),
    ("reprint-2", "labels-cheddar-early", 3, "misprinted", "2026-06-07", "recorded"),
    ("reprint-void", "labels-brie", 2, "lost", "2026-06-13", "void"),
    ("reprint-3", "labels-gouda", 10, "template_change", "2026-06-27", "recorded"),
)


# code, run, product, packed_on, units, unit price cents, expires_on
LOT_ROWS = (
    ("lot-cheddar", "run-cheddar-late", "Cheddar 500g", "2026-06-20", 190, 850, "2026-09-18"),
    ("lot-brie", "run-brie-early", "Brie 250g", "2026-06-12", 48, 700, "2026-09-10"),
    ("lot-blue", "run-blue", "Blue", "2026-06-18", 38, 600, "2026-09-16"),
)


def seed_label_scenario(store: SeedStore) -> None:
    """Seed proofs, runs, label batches, and reprints for June."""
    for code, product, version, proofed, status in PROOF_ROWS:
        proof_keys = ("product_name", "label_version", "proofed_on", "proofed_by")
        proof_fields = dict(zip(proof_keys, (product, version, proofed, "ana"), strict=True))
        proof_fields.update(allergens_declared=1, nutrition_declared=1)
        seed_proof(store, code, **proof_fields)
        if status != "draft":
            store.move("label_proof", code, status, actor=QA)
    for code, product, packed, units, status in RUN_ROWS:
        run_fields = {"product_name": product, "packed_on": packed, "units": units}
        seed_run(store, code, **run_fields)
        store.move("packaging_run", code, "packing")
        store.move("packaging_run", code, status)
    for code, run, printed, count, template, status in BATCH_ROWS:
        batch_keys = ("run", "printed_on", "label_count")
        batch_fields: dict[str, object] = dict(zip(batch_keys, (run, printed, count), strict=True))
        if template is not None:
            batch_fields["template"] = template
        seed_labels(store, code, **batch_fields)
        if status != "printed":
            store.move("label_batch", code, status)
    for code, batch, units, reason, reprinted, status in REPRINT_ROWS:
        reprint_keys = ("label_batch", "units", "reason", "reprinted_on")
        reprint_fields = dict(zip(reprint_keys, (batch, units, reason, reprinted), strict=True))
        seed_reprint(store, code, **reprint_fields)
        if status == "void":
            store.move("label_reprint", code, "void")
    for code, run, product, packed, units, price, expires in LOT_ROWS:
        lot_keys = ("run", "product_name", "packed_on", "units", "unit_price_cents")
        lot_values = (run, product, packed, units, price)
        lot_fields = dict(zip(lot_keys, lot_values, strict=True), expires_on=expires)
        seed_lot(store, code, **lot_fields)


@pytest.fixture()
def label_june(seeded: SeedStore) -> dict:
    """The June label compliance report over the seeded scenario."""
    seed_label_scenario(seeded)
    return label_compliance_report(seeded, "2026-06")


def test_cohort_excludes_abandoned_beside(label_june: dict) -> None:
    cohort = label_june["cohort"]
    assert cohort["runs"] == 5
    assert cohort["abandoned_beside"] == 1
    assert cohort["units"] == 470
    assert cohort["by_status"] == {"completed": 5}
    assert cohort["products"] == 4


def test_governance_split_governed_early_unproven(label_june: dict) -> None:
    governance = label_june["governance"]
    assert governance["governed_runs"] == 3
    assert governance["governed_units"] == 380
    assert governance["governed_share_bp"] == 6000
    assert governance["governed_units_share_bp"] == 8085
    assert governance["before_approval_codes"] == ["run-brie-early"]
    assert governance["before_approval_units"] == 50
    assert governance["unproven_codes"] == ["run-blue"]
    assert governance["unproven_units"] == 40
    assert governance["governing_versions"] == dist(3, 8, 2, 3, 2, 3)
    assert governance["proof_age_days"] == dist(3, 31, 10, 10, 5, 16)


def test_printing_before_proof_and_lag(label_june: dict) -> None:
    printing = label_june["printing"]
    assert printing["batches"] == 4
    assert printing["labels"] == 441
    assert printing["by_status"] == {"applied": 3, "printed": 1}
    assert printing["void_beside"] == 1
    assert printing["template_unstated"] == 1
    assert printing["printed_before_proof_codes"] == ["labels-brie", "labels-cheddar-late"]
    assert printing["orphan_run_codes"] == []
    assert printing["proof_to_print_lag_days"] == dist(2, 21, 10, 10, 6, 15)


def test_previous_period_governance_delta(label_june: dict) -> None:
    previous = label_june["previous"]
    assert previous["period"] == "2026-05"
    assert previous["runs"] == 1
    assert previous["governed_runs"] == 1
    assert previous["governed_units"] == 90
    assert previous["governed_share_bp"] == 10_000
    assert previous["governed_delta_runs"] == 2
    assert previous["governed_units_delta"] == 290


def test_gaps_none_and_period_refuses(label_june: dict, seeded: SeedStore) -> None:
    assert label_june["gaps"] == {
        "artwork_reference": None,
        "barcode": None,
        "print_cost_cents": None,
        "proof_approver": None,
        "label_stock_batch": None,
    }
    refuses_period(lambda: label_compliance_report(seeded, "June 2026"))


def test_empty_period_states_zeroes(seeded: SeedStore) -> None:
    report = label_compliance_report(seeded, "2026-06")
    assert report["cohort"]["runs"] == 0
    assert report["governance"]["governed_share_bp"] is None
    assert report["printing"]["labels"] == 0
    assert report["churn"]["proofs"] == 0
    assert report["previous"]["governed_delta_runs"] == 0

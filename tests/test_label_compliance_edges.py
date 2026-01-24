"""Label compliance edges: same-day proof, version tie, case join.

A proof proofed the same day a run packs governs it. Two approved
versions proofed the same day resolve to the higher version. The
product join is exact text: a run naming the product in different
case is unproven, stated rather than silently matched.
"""

from __future__ import annotations

import pytest
from conftest import QA, SeedStore
from test_packaging import seed_run
from test_quality_lab import seed_proof

from creamline.domain_label_compliance import label_compliance_report


def seed_label_edges(store: SeedStore) -> None:
    """Seed same-day, tie, and case-mismatch governance cases."""
    proofs = (
        ("proof-same-v1", "Same Day", 1, "2026-06-10"),
        ("proof-tie-v2", "Tie Product", 2, "2026-06-01"),
        ("proof-tie-v5", "Tie Product", 5, "2026-06-01"),
        ("proof-case-v1", "Case Product", 1, "2026-06-01"),
    )
    for code, product, version, proofed in proofs:
        edge_proof = dict(
            product_name=product,
            label_version=version,
            proofed_on=proofed,
            proofed_by="ana",
            allergens_declared=1,
            nutrition_declared=1,
        )
        seed_proof(store, code, **edge_proof)
        store.move("label_proof", code, "approved", actor=QA)
    runs = (
        ("run-same", "Same Day", "2026-06-10", 10),
        ("run-tie", "Tie Product", "2026-06-05", 20),
        ("run-case", "case product", "2026-06-05", 30),
    )
    for code, product, packed, units in runs:
        seed_run(store, code, product_name=product, packed_on=packed, units=units)
        store.move("packaging_run", code, "packing")
        store.move("packaging_run", code, "completed")


@pytest.fixture()
def label_edges_june(seeded: SeedStore) -> dict:
    """The June report over the edge scenario."""
    seed_label_edges(seeded)
    return label_compliance_report(seeded, "2026-06")


def test_same_day_proof_governs_with_zero_age(label_edges_june: dict) -> None:
    governance = label_edges_june["governance"]
    assert governance["governed_runs"] == 2
    assert governance["proof_age_days"]["min"] == 0
    assert governance["proof_age_days"]["max"] == 4


def test_same_day_versions_resolve_to_highest(label_edges_june: dict) -> None:
    versions = label_edges_june["governance"]["governing_versions"]
    assert versions["max"] == 5
    assert versions["min"] == 1
    assert versions["total"] == 6


def test_case_mismatch_is_unproven_not_matched(label_edges_june: dict) -> None:
    governance = label_edges_june["governance"]
    assert governance["unproven_codes"] == ["run-case"]
    assert governance["unproven_units"] == 30
    assert governance["before_approval_codes"] == []
    cells = label_edges_june["cells"]["product"]
    assert cells["case product"]["unproven_runs"] == 1
    assert "Case Product" not in cells

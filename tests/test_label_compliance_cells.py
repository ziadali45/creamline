"""Label compliance cells: product, reprint, churn, CLI.

Same June scenario as test_label_compliance. Gouda churned from a
rejected v1 to an approved v3 inside June, so v2 is a version gap
and Gouda is a recovered product; Cheddar proofed only v3 in June.
"""

from __future__ import annotations

import pytest
from conftest import Cli, SeedStore
from test_label_compliance import seed_label_scenario

from creamline.domain_label_compliance import label_compliance_report


@pytest.fixture()
def label_cells_june(seeded: SeedStore) -> dict:
    """The June report, seeded once per cells test."""
    seed_label_scenario(seeded)
    return label_compliance_report(seeded, "2026-06")


def test_product_cells_restate_split_per_product(label_cells_june: dict) -> None:
    cells = label_cells_june["cells"]["product"]
    assert cells["Cheddar 500g"] == {
        "runs": 2,
        "units": 300,
        "governed_runs": 2,
        "governed_share_bp": 10_000,
        "before_approval_runs": 0,
        "unproven_runs": 0,
    }
    assert cells["Brie 250g"]["before_approval_runs"] == 1
    assert cells["Brie 250g"]["governed_share_bp"] == 0
    assert cells["Blue"]["unproven_runs"] == 1
    assert cells["Gouda"]["governed_runs"] == 1
    assert cells["Gouda"]["units"] == 80


def test_reprint_cells_join_product_and_template(label_cells_june: dict) -> None:
    cells = label_cells_june["cells"]["reprint"]
    assert cells["reprints"] == 3
    assert cells["units"] == 18
    assert cells["void_beside"] == 1
    assert cells["by_reason_units"] == {"damaged": 5, "misprinted": 3, "template_change": 10}
    assert cells["by_product_units"] == {"Cheddar 500g": 8, "Gouda": 10}
    assert cells["by_template_units"] == {"cheddar-v2": 8, "gouda-v3": 10}
    assert cells["unjoined_codes"] == []
    assert cells["repeat_batches"] == ["labels-cheddar-early"]


def test_proof_churn_gaps_and_recovery(label_cells_june: dict) -> None:
    churn = label_cells_june["churn"]
    assert churn["proofs"] == 5
    assert churn["by_status"] == {"approved": 3, "rejected": 1, "draft": 1}
    assert churn["products"] == 4
    assert churn["recovered_products"] == ["Gouda"]
    gouda = churn["by_product"]["Gouda"]
    assert gouda["versions"] == [1, 3]
    assert gouda["highest_version"] == 3
    assert gouda["version_gaps"] == [2]
    assert gouda["by_status"] == {"rejected": 1, "approved": 1}
    assert gouda["proofers"] == ["ana"]
    cheddar = churn["by_product"]["Cheddar 500g"]
    assert cheddar["versions"] == [3]
    assert cheddar["version_gaps"] == []


def test_lot_exposure_prices_unproven_products(label_cells_june: dict) -> None:
    lots = label_cells_june["lots"]
    assert lots["lots"] == 3
    assert lots["units"] == 276
    assert lots["value_cents"] == 217_900
    assert lots["by_status"] == {"available": 3}
    assert lots["governed_lots"] == 1
    assert lots["governed_value_cents"] == 161_500
    assert lots["exposed_codes"] == ["lot-blue", "lot-brie"]
    assert lots["exposed_units"] == 86
    assert lots["exposed_value_cents"] == 56_400
    assert lots["exposed_share_bp"] == 2588


def test_cli_label_compliance_period(cli_admin: Cli) -> None:
    packaging = cli_admin.group("packaging")
    payload = packaging.json("label-compliance", "2026-06")
    assert payload["period"] == "2026-06"
    assert payload["cohort"]["runs"] == 0
    assert payload["gaps"]["barcode"] is None

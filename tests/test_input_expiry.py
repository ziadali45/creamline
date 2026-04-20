"""Input expiry flow: exact June culture and rennet figures."""

from __future__ import annotations

from conftest import SeedStore, dist, make, section
from test_storage import seed_culture
from test_vats import seed_vat_batch

from creamline.domain_input_expiry import input_expiry_report

_INPUT_CULTURE_FIELDS = ("received_on", "expires_on", "doses", "supplier_name", "strain")
_INPUT_CULTURES = (
    ("cult-a", None, "2026-06-02", "2026-09-30", 24, "Culture Co", "Lactococcus lactis"),
    ("cult-b", None, "2026-06-10", "2026-07-20", 10, "Alpine Labs", "Streptococcus thermophilus"),
    ("cult-c", "expired", "2026-05-01", "2026-06-15", 5, "Culture Co", "Lactococcus lactis"),
    ("cult-d", None, "2026-04-01", "2026-06-25", 3, "Alpine Labs", "Lactococcus lactis"),
    (
        "cult-e",
        "used_up",
        "2026-03-01",
        "2026-12-01",
        0,
        "Culture Co",
        "Streptococcus thermophilus",
    ),
    ("cult-f", None, "2026-05-20", "2026-08-10", 15, "Alpine Labs", "Streptococcus thermophilus"),
    ("cult-may", None, "2026-05-05", "2026-11-01", 11, "Culture Co", "Lactococcus lactis"),
)
_INPUT_INPUT_RENNET_FIELDS = (
    "received_on",
    "expires_on",
    "remaining_ml",
    "strength_imcu",
    "source",
)
_INPUT_RENNET = (
    ("ren-a", None, "2026-06-03", "2026-12-03", 4000, 2000, "Rennet Co"),
    ("ren-b", None, "2026-06-12", "2026-07-12", 1500, 1500, "Alpine Labs"),
    ("ren-c", "expired", "2026-05-01", "2026-06-18", 500, 1000, "Rennet Co"),
    ("ren-d", None, "2026-04-01", "2026-06-28", 800, 1200, "Alpine Labs"),
    ("ren-e", "used_up", "2026-03-01", "2026-11-01", 0, 1800, "Rennet Co"),
    ("ren-f", None, "2026-05-15", "2026-09-15", 2500, 1600, "Alpine Labs"),
    ("ren-may", None, "2026-05-08", "2026-10-08", 3000, 1400, "Rennet Co"),
)
_INPUT_DOSES = (
    ("dose-a", "cult-a", 4, "2026-06-12", False),
    ("dose-f", "cult-f", 3, "2026-06-18", False),
    ("dose-b", "cult-b", 2, "2026-06-22", True),
    ("dose-may", "cult-may", 5, "2026-05-15", False),
)


def _june_inputs(seeded: SeedStore) -> None:
    for code, status, *rest in _INPUT_CULTURES:
        seed_culture(seeded, code, **dict(zip(_INPUT_CULTURE_FIELDS, rest, strict=True)))
        if status:
            seeded.move("starter_culture", code, status)
    for code, status, *rest in _INPUT_RENNET:
        values = dict(zip(_INPUT_INPUT_RENNET_FIELDS, rest, strict=True))
        make(seeded, "rennet_lot", code, name=code, **values)
        if status:
            seeded.move("rennet_lot", code, status)
    seed_vat_batch(seeded)
    for code, culture, doses, dosed_on, void in _INPUT_DOSES:
        seeded.make(
            "culture_dose",
            code,
            batch="batch-1",
            culture=culture,
            doses=doses,
            dosed_on=dosed_on,
        )
        if void:
            seeded.move("culture_dose", code, "void")


def test_culture_flow_figures(seeded: SeedStore) -> None:
    _june_inputs(seeded)
    cultures = section(input_expiry_report(seeded, "2026-06"), "cultures")
    assert cultures["lots"] == 7
    assert cultures["by_status"] == {"active": 5, "expired": 1, "used_up": 1}
    assert cultures["received_in_period"] == 2
    assert cultures["received_doses_held"] == 28
    assert cultures["shelf_life_days"] == dist(2, 160, 80, 80, 40, 120)
    assert cultures["expiring_in_period"] == 2
    assert cultures["expiring_codes"] == ["cult-c", "cult-d"]
    assert cultures["expiring_doses_held"] == 8
    assert cultures["active_doses_held"] == 49
    assert cultures["active_remaining_days"] == dist(5, 272, 54, 41, -5, 124)
    assert cultures["expiry_buckets"] == {
        "overdue": 1,
        "within_30d": 1,
        "within_90d": 1,
        "beyond_90d": 2,
    }
    assert cultures["overdue_active_codes"] == ["cult-d"]
    assert cultures["by_strain"]["Lactococcus lactis"] == {
        "lots": 4,
        "active_lots": 3,
        "doses_held": 29,
    }
    assert cultures["received_by_supplier"]["Alpine Labs"] == {
        "lots_received": 1,
        "doses_held": 8,
    }
    assert cultures["doses_used_in_period"] == 7
    assert cultures["dose_records"] == 2
    assert cultures["cultures_dosed"] == 2


def test_rennet_flow_figures(seeded: SeedStore) -> None:
    _june_inputs(seeded)
    rennet = section(input_expiry_report(seeded, "2026-06"), "rennet")
    assert rennet["lots"] == 7
    assert rennet["by_status"] == {"active": 5, "expired": 1, "used_up": 1}
    assert rennet["received_in_period"] == 2
    assert rennet["received_remaining_ml"] == 5500
    assert rennet["shelf_life_days"] == dist(2, 213, 106, 106, 30, 183)
    assert rennet["expiring_codes"] == ["ren-c", "ren-d"]
    assert rennet["expiring_remaining_ml"] == 1300
    assert rennet["active_remaining_ml"] == 11_800
    assert rennet["strength_weighted_ml"] == 19_410
    assert rennet["mean_strength_imcu"] == 1540
    assert rennet["expiry_buckets"] == {
        "overdue": 1,
        "within_30d": 1,
        "within_90d": 1,
        "beyond_90d": 2,
    }
    assert rennet["by_source"]["Alpine Labs"] == {
        "lots": 3,
        "active_lots": 3,
        "remaining_ml": 4800,
    }


def test_wastage_previous_and_gaps(seeded: SeedStore) -> None:
    _june_inputs(seeded)
    input_expiry_result = input_expiry_report(seeded, "2026-06")
    wastage = section(input_expiry_result, "wastage")
    assert wastage["expired_culture_codes"] == ["cult-c"]
    assert wastage["expired_culture_doses_held"] == 5
    assert wastage["expired_rennet_codes"] == ["ren-c"]
    assert wastage["expired_rennet_remaining_ml"] == 500
    assert wastage["culture_doses_at_risk_30d"] == 11
    assert wastage["rennet_ml_at_risk_30d"] == 2300
    assert wastage["used_up_culture_lots"] == 1
    assert wastage["used_up_rennet_lots"] == 1
    assert wastage["expiry_share_of_active_culture_doses_bp"] == 1020
    assert section(input_expiry_result, "previous") == {
        "period": "2026-05",
        "cultures_received": 3,
        "cultures_expiring": 0,
        "rennet_received": 3,
        "rennet_expiring": 0,
        "doses_used": 5,
        "doses_used_delta": 2,
        "cultures_received_delta": -1,
    }
    assert input_expiry_result["gaps"] == {
        "lot_price_cents": None,
        "viability_assay": None,
        "rennet_dose_records": None,
        "period_end_dose_balance": None,
    }

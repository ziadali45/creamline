"""Culture propagation analytics: exact multiplication and dose figures."""

from __future__ import annotations

from conftest import Cli, SeedStore, refuses_period
from test_dairy import seed_yoghurt
from test_storage import seed_culture, seed_propagation
from test_vats import seed_vat_batch

from creamline.domain_culture_analytics import culture_propagation_report

_CULTURES = (  # code, received, expires, doses, supplier, strain
    ("culture-1", "2026-05-02", "2026-06-20", 6, "Culture Co", "Lactococcus lactis"),
    ("culture-2", "2026-05-12", "2026-08-15", 3, "Alpine Labs", "Streptococcus thermophilus"),
    ("culture-3", "2026-04-01", "2026-07-10", 3, "Culture Co", "Lactococcus lactis"),
)  # fmt: skip
_PROPS = (  # code, parent, child, on, produced, child expires
    ("prop-may", "culture-2", "culture-2may", "2026-05-20", 5, "2026-06-25"),
    ("prop-4", "culture-2", "culture-2a", "2026-06-08", 10, "2026-08-08"),
    ("prop-1", "culture-1", "culture-1a", "2026-06-10", 8, "2026-07-10"),
    ("prop-void", "culture-2", "culture-2v", "2026-06-12", 3, "2026-07-12"),
    ("prop-3", "culture-1", "culture-1c", "2026-06-15", 4, "2026-06-25"),
    ("prop-2", "culture-1a", "culture-1b", "2026-06-18", 6, "2026-07-20"),
)  # fmt: skip
_DOSES = (  # code, batch, culture, doses, on, void
    ("dose-1", "batch-1", "culture-2may", 4, "2026-06-11", False),
    ("dose-2", "batch-1", "culture-3", 2, "2026-06-12", False),
    ("dose-3", "batch-2", "culture-1b", 3, "2026-06-19", False),
    ("dose-4", "batch-2", "culture-3", 1, "2026-06-20", True),
)  # fmt: skip


def _culture_scenario(seeded: SeedStore) -> dict:
    for code, received, expires, doses, supplier, strain in _CULTURES:
        seed_culture(seeded, code, received_on=received, expires_on=expires, doses=doses,
                     supplier_name=supplier, strain=strain)  # fmt: skip
    for code, parent, child, on, produced, child_expires in _PROPS:
        seed_propagation(seeded, code, parent=parent, child_code=child, propagated_on=on,
                         doses_produced=produced, child_expires_on=child_expires)  # fmt: skip
    seeded.move("culture_propagation", "prop-void", "void")
    seed_vat_batch(seeded)
    seed_vat_batch(seeded, "batch-2", started_on="2026-06-12")
    for code, batch, culture, doses, on, void in _DOSES:
        seeded.make("culture_dose", code, batch=batch, culture=culture, doses=doses, dosed_on=on)
        if void:
            seeded.move("culture_dose", code, "void")
    seed_yoghurt(seeded, culture="culture-2a")
    seed_yoghurt(seeded, "yog-2", cultured_on="2026-06-20", milk_ml=300_000)
    return culture_propagation_report(seeded, "2026-06")


def test_propagation_cohort_and_generations(seeded: SeedStore) -> None:
    report = _culture_scenario(seeded)
    cohort = report["cohort"]
    assert (
        cohort["propagations"],
        cohort["void_in_period"],
        cohort["void_bp_of_dated"],
        cohort["parents"],
        cohort["repeat_parents"],
    ) == (4, 1, 2000, 3, {"culture-1": 2})
    assert (cohort["doses_produced"], cohort["multiplication_x100"],
            cohort["from_root_parents_bp"]) == (28, 700, 7500)  # fmt: skip
    per = cohort["doses_produced_per_propagation"]
    assert (per["mean"], per["median"], per["min"], per["max"]) == (7, 7, 4, 10)
    assert (cohort["deepest_child"], cohort["deepest_generation"]) == ("culture-1b", 2)
    gen1, gen2 = cohort["by_generation"]["1"], cohort["by_generation"]["2"]
    assert (
        gen1["propagations"],
        gen1["doses_produced"],
        gen1["mean_child_shelf_days"],
        gen1["child_doses_remaining"],
        gen1["child_consumption_bp"],
    ) == (3, 22, 33, 21, 455)
    assert (gen2["propagations"], gen2["mean_child_shelf_days"],
            gen2["child_consumption_bp"]) == (1, 32, 5000)  # fmt: skip
    lacto = cohort["by_strain"]["Lactococcus lactis"]
    assert (lacto["propagations"], lacto["parents"], lacto["multiplication_x100"],
            lacto["child_consumption_bp"]) == (3, 2, 600, 2222)  # fmt: skip
    alpine = cohort["by_supplier"]["Alpine Labs"]
    assert (alpine["doses_produced"], alpine["multiplication_x100"]) == (10, 1000)


def test_parent_timing_and_child_outcome(seeded: SeedStore) -> None:
    report = _culture_scenario(seeded)
    parents, children = report["parents"], report["children"]
    ages, shelf = parents["age_days_at_propagation"], parents["shelf_days_left_at_propagation"]
    assert (ages["mean"], ages["median"], ages["min"], ages["max"]) == (29, 33, 8, 44)
    assert (shelf["mean"], shelf["median"], shelf["min"], shelf["max"]) == (26, 16, 5, 68)
    assert parents["propagated_within_7d_of_parent_expiry"] == ["prop-3"]
    assert (parents["now_exhausted"], parents["now_not_active"]) == (["culture-2"], [])
    remaining = parents["doses_remaining_now"]
    assert (remaining["mean"], remaining["median"], remaining["max"]) == (3, 4, 7)
    assert (children["found"], children["missing"], children["by_status_now"]) == (
        4, [], {"active": 4})  # fmt: skip
    assert (children["doses_remaining_now"], children["consumption_bp"]) == (24, 1429)
    assert children["expiring_within_30d_after_period_end"] == ["culture-1a", "culture-1b"]
    assert children["active_but_expired_at_period_end"] == ["culture-1c"]


def test_dose_balance_inventory_and_previous(seeded: SeedStore) -> None:
    report = _culture_scenario(seeded)
    dose_use, inventory = report["dose_use"], report["inventory"]
    assert (dose_use["recorded_dose_rows"], dose_use["void_dose_rows"], dose_use["doses_dosed"],
            dose_use["batches_dosed"], dose_use["cultures_dosed"]) == (3, 1, 9, 2, 3)  # fmt: skip
    per_batch = dose_use["doses_per_batch"]
    assert (per_batch["mean"], per_batch["median"], per_batch["min"], per_batch["max"]) == (
        4,
        4,
        3,
        6,
    )
    assert dose_use["doses_by_culture_generation"] == {"0": 2, "1": 4, "2": 3}
    assert (dose_use["net_produced_minus_dosed"], dose_use["production_coverage_bp"]) == (19, 31111)
    assert (dose_use["yoghurt_batches"], dose_use["yoghurt_with_culture_bp"],
            dose_use["yoghurt_milk_cultured_bp"], dose_use["yoghurt_without_culture"]) == (
        2, 5000, 6250, ["yog-2"])  # fmt: skip
    assert (inventory["active_lots"], inventory["active_doses"]) == (8, 29)
    assert inventory["active_by_generation"] == {
        "0": {"lots": 3, "doses": 4},
        "1": {"lots": 4, "doses": 22},
        "2": {"lots": 1, "doses": 3},
    }
    assert (inventory["top_lot_dose_share_bp"], inventory["root_active_dose_share_bp"]) == (
        3448,
        1379,
    )
    assert inventory["never_propagated_expiring_within_30d"] == [
        "culture-1b",
        "culture-1c",
        "culture-2may",
        "culture-3",
    ]
    previous = report["previous_period"]
    assert (previous["period"], previous["propagations"], previous["doses_produced"],
            previous["propagations_delta"], previous["doses_produced_delta_bp"]) == (
        "2026-05", 1, 5, 3, 46000)  # fmt: skip
    assert (report["dose_size_ml"], report["viability_bp"], report["cost_per_dose_cents"]) == (
        None,
        None,
        None,
    )


def test_culture_empty_period(seeded: SeedStore) -> None:
    empty = culture_propagation_report(seeded, "2026-06")
    assert (empty["cohort"]["propagations"], empty["cohort"]["multiplication_x100"],
            empty["dose_use"]["production_coverage_bp"]) == (0, None, None)  # fmt: skip
    refuses_period(lambda: culture_propagation_report(seeded, "2026-13"))


def test_culture_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("storage").json("culture-propagation", "2026-06")
    assert (result["cohort"]["propagations"], result["viability_bp"]) == (0, None)

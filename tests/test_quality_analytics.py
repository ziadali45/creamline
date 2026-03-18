"""Quality outcomes analytics: turnaround, custody, panels, medals."""

from __future__ import annotations

from conftest import ADMIN, MAKER, Cli, SeedStore, make
from test_aging import seed_wheel
from test_packaging import seed_lot
from test_quality import seed_entry, seed_panel, seed_score
from test_quality_depth import seed_complaint, seed_retained, seed_shelf
from test_quality_lab import seed_proof

from creamline.domain_quality_analytics import quality_outcomes_report

# code, path, complainant, received, product, lot, category, severity, resolved
_COMPLAINTS = (
    (
        "comp-2",
        ("investigating", "resolved"),
        "Cafe North",
        "2026-06-01",
        "Aged Cheddar 500g",
        "lot-1",
        "foreign_body",
        "critical",
        "2026-06-20",
    ),
    ("comp-3", (), "Deli Co", "2026-06-10", "Brie 250g", None, "packaging", "minor", None),
    (
        "comp-4",
        ("investigating",),
        "Hotel Group",
        "2026-05-20",
        "Brie 250g",
        "lot-9",
        "quality",
        "major",
        None,
    ),
    (
        "comp-5",
        ("rejected",),
        "Deli Co",
        "2026-06-15",
        "Aged Cheddar 500g",
        "lot-2",
        "labelling",
        "major",
        None,
    ),
    (
        "comp-6",
        ("investigating", "resolved"),
        "Cafe North",
        "2026-06-20",
        "Brie 250g",
        None,
        "service",
        "minor",
        "2026-06-22",
    ),
)
_COMPLAINT_FIELDS = (
    "complainant",
    "received_on",
    "product_name",
    "lot_reference",
    "category",
    "severity",
    "resolved_on",
)
# code, path, lot, sampled, grams, retain_until (ret-1 is the seeder default)
_RETAINED = (
    ("ret-2", (), "lot-2", "2026-06-05", 250, "2026-06-20"),
    ("ret-3", ("tested",), "lot-1", "2026-06-06", 300, "2026-07-15"),
    ("ret-4", ("disposed",), "lot-2", "2026-06-07", 100, "2027-06-07"),
)
_RETAINED_FIELDS = ("finished_lot", "sampled_on", "quantity_grams", "retain_until")
# code, path, product, started, target, storage_mdeg, packs (shelf-1 default-ish)
_SHELF = (
    ("shelf-2", ("failed",), "Brie 250g", "2026-06-02", 30, 4500, 8),
    ("shelf-3", (), "Brie 250g", "2026-06-03", 10, None, 6),
    ("shelf-4", (), "Aged Cheddar 500g", "2026-06-04", 60, 4000, 10),
)
_SHELF_FIELDS = ("product_name", "started_on", "target_days", "storage_mdeg", "packs_tested")
# code, path, product, version, proofed, by, allergens, nutrition
_PROOFS = (
    ("proof-cheddar-v4", (), "cheddar 250g", 4, "2026-06-20", "mia", 1, 0),
    ("proof-brie-v1", (), "brie 250g", 1, "2026-05-10", "tom", 1, 1),
    ("proof-brie-v2", ("rejected",), "brie 250g", 2, "2026-06-15", "tom", 0, 1),
    ("proof-cheddar-v5", ("approved",), "cheddar 250g", 5, "2026-06-25", "ana", 1, 1),
)
_PROOF_FIELDS = (
    "product_name",
    "label_version",
    "proofed_on",
    "proofed_by",
    "allergens_declared",
    "nutrition_declared",
)
_SCORES = (
    ("ana", "flavour", 80),
    ("ben", "flavour", 90),
    ("cid", "flavour", 70),
    ("ana", "texture", 60),
    ("ben", "texture", 40),
    ("cid", "overall", 30),
)
# code, wheel, competition, category, entered, medal, path (entry-1 default-ish)
_ENTRIES = (
    (
        "entry-2",
        "wheel-2",
        "National Cheese Awards",
        "mature cheddar",
        "2026-06-02",
        None,
        ("judged",),
    ),
    ("entry-3", "wheel-3", "Regional Show", "brie", "2026-06-03", "silver", ("judged",)),
    ("entry-4", "wheel-1", "Regional Show", "mature cheddar", "2026-06-04", None, ("withdrawn",)),
    ("entry-5", "wheel-2", "Regional Show", "brie", "2026-06-05", None, ()),
)
_ENTRY_FIELDS = ("wheel", "competition", "category", "entered_on")


def _walk(
    seeded: SeedStore, entity: str, code: str, path: tuple[str, ...], actor: str = MAKER
) -> None:
    for step in path:
        seeded.move(entity, code, step, actor=actor)


def _quality_scenario(seeded: SeedStore) -> dict[str, object]:
    seed_complaint(seeded, resolved_on="2026-06-12")
    for step in ("investigating", "resolved"):
        seeded.move("customer_complaint", "comp-1", step)
    for code, path, *rest in _COMPLAINTS:
        values = dict(zip(_COMPLAINT_FIELDS, rest, strict=True))
        seed_complaint(seeded, code, description=f"report {code}", **values)
        _walk(seeded, "customer_complaint", code, path)
    for code, packed, expires in (
        ("lot-1", "2026-06-02", "2026-08-31"),
        ("lot-2", "2026-06-03", "2026-09-01"),
        ("lot-3", "2026-06-04", "2026-09-02"),
    ):
        seed_lot(seeded, code, packed_on=packed, expires_on=expires)
    seed_retained(seeded)
    for code, path, *rest in _RETAINED:
        seed_retained(seeded, code, **dict(zip(_RETAINED_FIELDS, rest, strict=True)))
        _walk(seeded, "retained_sample", code, path)
    seed_shelf(seeded, started_on="2026-06-01", target_days=20)
    seeded.move("shelf_life_test", "shelf-1", "passed")
    for code, path, *rest in _SHELF:
        seed_shelf(seeded, code, **dict(zip(_SHELF_FIELDS, rest, strict=True)))
        _walk(seeded, "shelf_life_test", code, path)
    seed_proof(seeded)
    seeded.move("label_proof", "proof-cheddar-v3", "approved", actor=ADMIN)
    for code, path, *rest in _PROOFS:
        seed_proof(seeded, code, **dict(zip(_PROOF_FIELDS, rest, strict=True)))
        _walk(seeded, "label_proof", code, path, actor=ADMIN)
    seed_panel(seeded)
    seeded.move("sensory_panel", "panel-1", "held")
    seed_panel(seeded, "panel-2", held_on="2026-06-12", product_name="brie", panellists=2)
    seeded.move("sensory_panel", "panel-2", "held")
    seed_panel(seeded, "panel-3", held_on="2026-06-15", panellists=4)
    seeded.move("sensory_panel", "panel-3", "cancelled")
    for index, (panellist, attribute, score) in enumerate(_SCORES, start=1):
        seed_score(seeded, f"score-{index}", panellist=panellist, attribute=attribute, score=score)
    seed_wheel(seeded)
    seed_wheel(seeded, "wheel-2", style="brie", made_on="2026-06-04", weight_grams=8_000)
    make(
        seeded,
        "aging_room",
        "cave-2",
        name="Cave 2",
        capacity_wheels=5,
        temperature_mdeg=11000,
        humidity_bp=8800,
    )
    seed_wheel(
        seeded, "wheel-3", room="cave-2", style="brie", made_on="2026-06-05", weight_grams=7_500
    )
    seed_entry(seeded, "entry-1")
    seeded.update("competition_entry", "entry-1", medal="gold", actor="maker")
    seeded.move("competition_entry", "entry-1", "judged")
    for code, *rest, medal, path in _ENTRIES:
        seed_entry(seeded, code, **dict(zip(_ENTRY_FIELDS, rest, strict=True)))
        if medal:
            seeded.update("competition_entry", code, medal=medal, actor="maker")
        _walk(seeded, "competition_entry", code, path)
    return quality_outcomes_report(seeded, "2026-06")


def test_quality_outcomes_exact_figures(seeded: SeedStore) -> None:
    report = _quality_scenario(seeded)
    comp = report["complaints"]  # type: ignore[assignment]
    assert comp["complaints"] == 5
    assert comp["by_status"] == {"open": 1, "rejected": 1, "resolved": 3}
    assert comp["by_severity"]["critical"]["mean_resolution_days"] == 19
    assert comp["by_severity"]["major"] == {
        "complaints": 2,
        "resolved": 1,
        "mean_resolution_days": 7,
        "unresolved": 0,
    }
    assert comp["by_severity"]["minor"]["unresolved"] == 1
    assert (comp["critical_bp"], comp["lot_named_bp"]) == (2000, 6000)
    assert comp["resolution_days"]["mean"] == 9 and comp["resolution_days"]["median"] == 7
    assert comp["resolved_within_days"]["7"] == {"count": 2, "bp_of_resolved": 6667}
    assert comp["resolved_within_days"]["30"]["bp_of_resolved"] == 10000
    assert comp["unresolved_register_age_days"]["max"] == 41
    assert comp["unresolved_register_age_days"]["median"] == 30
    assert comp["unresolved_register_over_30d_codes"] == ["comp-4"]
    assert [r["product_name"] for r in comp["repeat_products"]] == [
        "Aged Cheddar 500g",
        "Brie 250g",
    ]
    assert comp["repeat_lots"] == [{"lot_reference": "lot-1", "results": 2, "nonconforming": 1}]
    assert comp["root_cause"] is None
    ret = report["retained"]  # type: ignore[assignment]
    assert (ret["samples"], ret["grams"]) == (4, 1150)
    assert ret["by_status"] == {"disposed": 1, "stored": 2, "tested": 1}
    assert ret["retention_days"]["mean"] == 150 and ret["retention_days"]["median"] == 111
    assert ret["overdue_at_period_end_codes"] == ["ret-2"] and ret["overdue_grams"] == 250
    assert ret["expiring_within_30d_after_end_codes"] == ["ret-3"]
    assert (ret["lots_packed_in_period"], ret["lots_with_retained_sample"]) == (3, 2)
    assert ret["lot_coverage_bp"] == 6667
    assert ret["lots_without_retained_sample_codes"] == ["lot-3"]
    assert ret["disposal_lag_days"] is None
    shelf = report["shelf_life"]  # type: ignore[assignment]
    assert shelf["by_status"] == {"failed": 1, "passed": 1, "running": 2}
    assert shelf["pass_bp_of_concluded"] == 5000
    assert shelf["target_days"]["mean"] == 30 and shelf["target_days"]["median"] == 25
    assert shelf["packs_tested"] == 36 and shelf["storage_unstated"] == 1
    assert shelf["storage_mdeg"]["mean"] == 4166
    assert shelf["running_overdue_to_conclude_codes"] == ["shelf-3"]
    assert shelf["max_overdue_days"] == 17
    assert shelf["longest_proven_days_by_product"] == {"Aged Cheddar 500g": 20}
    proofs = report["label_proofs"]  # type: ignore[assignment]
    assert proofs["proofs"] == 4 and proofs["approval_bp_of_decided"] == 6667
    assert proofs["draft_register_age_days"]["max"] == 51
    assert proofs["draft_register_over_30d_codes"] == ["proof-brie-v1"]
    assert (proofs["missing_allergen_panel"], proofs["missing_nutrition_panel"]) == (1, 1)
    assert proofs["by_proofer"]["tom"]["nonconforming_bp"] == 10000
    assert proofs["highest_version_by_product"] == {"brie 250g": 2, "cheddar 250g": 5}
    assert proofs["approver"] is None
    sensory = report["sensory"]  # type: ignore[assignment]
    assert sensory["by_status"] == {"cancelled": 1, "held": 2}
    assert sensory["cancelled_bp"] == 3333
    assert (sensory["scores_recorded"], sensory["scores_expected"]) == (6, 25)
    assert sensory["completeness_bp"] == 2400
    assert sensory["held_panels_without_scores_codes"] == ["panel-2"]
    assert sensory["scores_per_held_panel"]["mean"] == 3
    assert sensory["overall_mean_tenths"] == 616 and sensory["low_score_bp"] == 3333
    assert sensory["by_attribute"]["flavour"]["mean_tenths"] == 800
    assert sensory["by_attribute"]["texture"]["low_scores_at_most_40"] == 1
    assert sensory["by_attribute"]["appearance"]["mean_tenths"] is None
    assert sensory["by_panellist"]["ana"]["deviation_from_overall_tenths"] == 84
    assert sensory["by_panellist"]["cid"]["deviation_from_overall_tenths"] == -116
    comp_entries = report["competition"]  # type: ignore[assignment]
    assert comp_entries["entries"] == 5 and comp_entries["withdrawn_bp"] == 2000
    assert comp_entries["medals"] == {"gold": 1, "silver": 1, "bronze": 0, "none": 1}
    assert comp_entries["medal_bp_of_judged"] == 6667
    assert comp_entries["by_category"]["mature cheddar"] == {
        "entries": 3,
        "judged": 2,
        "medals": 1,
        "medal_bp_of_judged": 5000,
    }
    assert comp_entries["by_category"]["brie"]["medal_bp_of_judged"] == 10000
    assert [r["wheel"] for r in comp_entries["repeat_wheels"]] == ["wheel-1", "wheel-2"]
    assert comp_entries["repeat_wheels"][0]["nonconforming"] == 1
    assert comp_entries["judging_date"] is None


def test_quality_outcomes_empty_period(seeded: SeedStore) -> None:
    empty = quality_outcomes_report(seeded, "2026-06")
    assert empty["complaints"]["complaints"] == 0  # type: ignore[index]
    assert empty["complaints"]["critical_bp"] is None  # type: ignore[index]
    assert empty["sensory"]["completeness_bp"] is None  # type: ignore[index]
    assert empty["competition"]["medal_bp_of_judged"] is None  # type: ignore[index]


def test_quality_outcomes_cli(cli_admin: Cli) -> None:
    result = cli_admin.group("quality").json("outcomes", "2026-06")
    assert result["period"] == "2026-06" and result["complaints"]["complaints"] == 0

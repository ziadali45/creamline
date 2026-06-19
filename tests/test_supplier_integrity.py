"""Supplier integrity: contract, schedule, slot, renewal, payment."""

from __future__ import annotations

from conftest import ADMIN, QA, Cli, SeedStore, section

from creamline.domain_supplier_integrity import supplier_integrity_report


def _supplier_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    for code, name, terms in (("hill-farm", "Hill Farm", 14), ("vale-farm", "Vale Farm", 30),
                              ("moor-farm", "Moor Farm", 45)):  # fmt: skip
        make("supplier", code, name=name, payment_terms_days=terms)
        move("supplier", code, "active", actor=ADMIN)
    make("supplier", "fern-farm", name="Fern Farm")
    make("contract", "hill-2026", supplier="hill-farm", starts_on="2026-01-01",
         ends_on="2026-12-31", base_price_cents_per_litre=42, base_fat_bp=370,
         base_protein_bp=320, fat_premium_bp=10, protein_premium_bp=20,
         min_volume_ml=10_000_000, max_volume_ml=20_000_000)  # fmt: skip
    move("contract", "hill-2026", "approved", actor=ADMIN)
    move("contract", "hill-2026", "active", actor=ADMIN)
    make("contract", "vale-june", supplier="vale-farm", starts_on="2026-06-10",
         ends_on="2026-06-20", base_price_cents_per_litre=40, base_fat_bp=360,
         base_protein_bp=310, fat_premium_bp=5, protein_premium_bp=10,
         min_volume_ml=2_000_000, max_volume_ml=3_000_000)  # fmt: skip
    move("contract", "vale-june", "approved", actor=ADMIN)
    make("contract", "vale-next", supplier="vale-farm", starts_on="2026-06-21",
         ends_on="2026-12-31", base_price_cents_per_litre=39, base_fat_bp=360,
         base_protein_bp=310, fat_premium_bp=5, protein_premium_bp=10)  # fmt: skip
    make("price_schedule", "sched-hill", supplier="hill-farm", effective_from="2026-01-01",
         effective_to="2026-06-30", base_price_cents_per_litre=43,
         seasonal_adjustment_bp=150)  # fmt: skip
    move("price_schedule", "sched-hill", "approved", actor=ADMIN)
    make("price_schedule", "sched-vale", supplier="vale-farm", effective_from="2026-06-01",
         effective_to="2026-06-15", base_price_cents_per_litre=39,
         seasonal_adjustment_bp=-100)  # fmt: skip
    move("price_schedule", "sched-vale", "approved", actor=ADMIN)
    make("price_schedule", "sched-moor", supplier="moor-farm", effective_from="2026-06-01",
         effective_to="2026-06-30", base_price_cents_per_litre=38)  # fmt: skip
    make("delivery_slot", "slot-hill-mon", supplier="hill-farm", weekday="monday",
         window_start="05:00", window_end="07:00", capacity_ml=4_000_000)  # fmt: skip
    make("delivery_slot", "slot-hill-wed", supplier="hill-farm", weekday="wednesday",
         window_start="06:00", window_end="08:00", capacity_ml=2_000_000)  # fmt: skip
    move("delivery_slot", "slot-hill-wed", "paused", actor=ADMIN)
    make("delivery_slot", "slot-vale-mon", supplier="vale-farm", weekday="monday",
         window_start="06:00", window_end="08:00", capacity_ml=1_200_000)  # fmt: skip
    make("delivery_slot", "slot-vale-tue", supplier="vale-farm", weekday="tuesday",
         window_start="05:00", window_end="06:00", capacity_ml=800_000)  # fmt: skip
    loads = (
        ("load-may", "hill-farm", "2026-05-04", 2_000_000, 380, 320, "accepted"),
        ("load-hill-1", "hill-farm", "2026-06-01", 4_200_000, 390, 330, "accepted"),
        ("load-hill-2", "hill-farm", "2026-06-08", 3_800_000, 380, 325, "processed"),
        ("load-hill-3", "hill-farm", "2026-06-15", 2_000_000, 370, 320, "accepted"),
        ("load-vale-early", "vale-farm", "2026-06-09", 1_000_000, 380, 320, "accepted"),
        ("load-vale-1", "vale-farm", "2026-06-15", 1_500_000, 370, 320, "accepted"),
        ("load-vale-rejected", "vale-farm", "2026-06-16", 500_000, 350, 300, "rejected"),
        ("load-moor", "moor-farm", "2026-06-03", 600_000, 360, 310, "accepted"),
        ("load-hill-pending", "hill-farm", "2026-06-22", 700_000, 375, 322, "received"),
    )
    for code, supplier, received, volume, fat, protein, status in loads:
        make("milk_intake", code, supplier=supplier, received_on=received, volume_ml=volume,
             temperature_mdeg=4200, fat_bp=fat, protein_bp=protein,
             somatic_cell_count=180_000, bacterial_count=40_000,
             antibiotic="negative")  # fmt: skip
        if status in ("accepted", "processed"):
            move("milk_intake", code, "accepted", actor=QA)
        if status == "processed":
            move("milk_intake", code, "processed", actor=QA)
        if status == "rejected":
            make("rejection_notice", "rej-vale", intake=code, reason="temperature",
                 notified_on="2026-06-16", actor=QA)  # fmt: skip
            move("milk_intake", code, "rejected", actor=QA)
    make("contract_renewal", "renew-hill", contract="hill-2026", supplier="hill-farm",
         proposed_starts_on="2027-01-01", proposed_ends_on="2027-12-31",
         price_change_bp=250)  # fmt: skip
    make("contract_renewal", "renew-vale", contract="vale-june", supplier="vale-farm",
         proposed_starts_on="2026-06-21", proposed_ends_on="2026-12-31",
         price_change_bp=-100)  # fmt: skip
    move("contract_renewal", "renew-vale", "accepted", actor=ADMIN)
    make("quality_deduction", "ded-hill", supplier="hill-farm", period="2026-06",
         reason="somatic_cell", amount_cents=1500, loads_affected=1,
         evidence="lab record")  # fmt: skip
    move("quality_deduction", "ded-hill", "applied", actor=ADMIN)
    make("quality_deduction", "ded-hill-waived", supplier="hill-farm", period="2026-06",
         reason="bacterial", amount_cents=500, loads_affected=1,
         evidence="retest passed")  # fmt: skip
    move("quality_deduction", "ded-hill-waived", "waived", actor=ADMIN)
    make("quality_deduction", "ded-vale", supplier="vale-farm", period="2026-06",
         reason="temperature", amount_cents=700, loads_affected=1,
         evidence="dock log")  # fmt: skip
    make("volume_bonus", "bonus-hill", supplier="hill-farm", period="2026-06",
         threshold_ml=8_000_000, delivered_ml=10_000_000, rate_cents_per_litre=1,
         earned_cents=10_000)  # fmt: skip
    move("volume_bonus", "bonus-hill", "paid", actor=ADMIN)
    make("volume_bonus", "bonus-vale", supplier="vale-farm", period="2026-06",
         threshold_ml=3_000_000, delivered_ml=2_500_000, rate_cents_per_litre=2,
         earned_cents=0)  # fmt: skip
    move("volume_bonus", "bonus-vale", "forfeited", actor=ADMIN)
    make("transport_levy", "levy-hill", supplier="hill-farm", period="2026-06",
         distance_km=25, loads=3, rate_cents_per_load_km=4, amount_cents=300)  # fmt: skip
    move("transport_levy", "levy-hill", "applied", actor=ADMIN)
    make("transport_levy", "levy-vale", supplier="vale-farm", period="2026-06",
         distance_km=40, loads=2, rate_cents_per_load_km=3, amount_cents=240)  # fmt: skip
    make("transport_levy", "levy-moor", supplier="moor-farm", period="2026-06",
         distance_km=10, loads=1, rate_cents_per_load_km=5, amount_cents=50)  # fmt: skip
    move("transport_levy", "levy-moor", "waived", actor=ADMIN)
    make("milk_payment_run", "pay-2026-05", period="2026-05", run_on="2026-06-05",
         total_cents=84_000, supplier_count=1, load_count=1)  # fmt: skip
    make("supplier_payment_line", "line-hill-may", run="pay-2026-05", supplier="hill-farm",
         loads=1, volume_ml=2_000_000, weighted_fat_bp=380, weighted_protein_bp=320,
         gross_cents=84_000, deductions_cents=0, bonus_cents=0, net_cents=84_000)  # fmt: skip
    make("milk_payment_run", "pay-2026-06", period="2026-06", run_on="2026-07-05",
         total_cents=502_200, supplier_count=2, load_count=4)  # fmt: skip
    make("supplier_payment_line", "line-hill-june", run="pay-2026-06", supplier="hill-farm",
         loads=3, volume_ml=10_000_000, weighted_fat_bp=382, weighted_protein_bp=326,
         gross_cents=432_200, deductions_cents=1500, bonus_cents=10_000,
         net_cents=440_700)  # fmt: skip
    make("supplier_payment_line", "line-vale-june", run="pay-2026-06", supplier="vale-farm",
         loads=1, volume_ml=1_500_000, weighted_fat_bp=370, weighted_protein_bp=320,
         gross_cents=61_500, deductions_cents=0, bonus_cents=0, net_cents=61_500)  # fmt: skip
    move("milk_payment_run", "pay-2026-06", "approved", actor=ADMIN)
    make("payment_advice", "adv-hill", line="line-hill-june", issued_on="2026-07-06",
         method="bank_transfer", reference="FT-HILL")  # fmt: skip
    seeded.update("payment_advice", "adv-hill", acknowledged_on="2026-07-09")
    move("payment_advice", "adv-hill", "acknowledged", actor=QA)
    make("payment_advice", "adv-vale", line="line-vale-june", issued_on="2026-07-07",
         method="cheque", reference="CH-VALE", dispute_reason="fat result contested")  # fmt: skip
    move("payment_advice", "adv-vale", "disputed", actor=QA)
    move("milk_payment_run", "pay-2026-06", "paid", actor=ADMIN)


def test_supplier_integrity_june_contracts_and_schedules(seeded: SeedStore) -> None:
    _supplier_scenario(seeded)
    result = supplier_integrity_report(seeded, "2026-06")
    contracts = section(result, "contracts")
    assert contracts["suppliers"] == 4
    assert contracts["suppliers_by_status"] == {"active": 3, "prospect": 1}
    assert contracts["contracts_overlapping"] == 3
    assert contracts["contracts_by_status"] == {"active": 1, "approved": 1, "draft": 1}
    assert contracts["active_coverage_days"] == 41
    assert contracts["active_coverage_bp"] == 4556
    assert contracts["fully_covered_suppliers"] == ["hill-farm"]
    assert contracts["partly_covered_suppliers"] == ["vale-farm"]
    assert contracts["uncovered_suppliers"] == ["moor-farm"]
    assert contracts["covered_loads"] == 4
    assert contracts["covered_volume_ml"] == 11_500_000
    assert contracts["covered_volume_bp"] == 8779
    assert contracts["uncovered_load_codes"] == ["load-moor", "load-vale-early"]
    by_supplier = section(contracts, "by_supplier")
    assert section(by_supplier, "hill-farm")["coverage_days"] == 30
    assert section(by_supplier, "hill-farm")["minimum_attainment_bp"] == 10_000
    assert section(by_supplier, "hill-farm")["maximum_use_bp"] == 5000
    assert section(by_supplier, "vale-farm")["coverage_days"] == 11
    assert section(by_supplier, "vale-farm")["minimum_attainment_bp"] == 12_500
    assert section(by_supplier, "vale-farm")["maximum_use_bp"] == 8333
    assert section(by_supplier, "moor-farm")["minimum_attainment_bp"] is None
    by_contract = section(contracts, "by_contract")
    assert section(by_contract, "hill-2026")["days_left_at_period_end"] == 184
    assert section(by_contract, "vale-june")["days_in_period"] == 11
    assert section(by_contract, "vale-june")["days_left_at_period_end"] == -10
    schedules = section(result, "schedules")
    assert schedules["schedules_overlapping"] == 3
    assert schedules["active_coverage_days"] == 45
    assert schedules["active_coverage_bp"] == 5000
    assert schedules["covered_volume_ml"] == 12_500_000
    assert schedules["covered_volume_bp"] == 9542
    assert schedules["uncovered_load_codes"] == ["load-moor"]
    by_schedule = section(schedules, "by_schedule")
    assert section(by_schedule, "sched-hill")["adjusted_price_cents_per_litre"] == 44
    assert section(by_schedule, "sched-hill")["base_variance_cents"] == 1
    assert section(by_schedule, "sched-hill")["adjusted_variance_cents"] == 2
    assert section(by_schedule, "sched-vale")["contract_code"] == "vale-june"
    assert section(by_schedule, "sched-vale")["adjusted_price_cents_per_litre"] == 39
    assert section(by_schedule, "sched-vale")["base_variance_cents"] == -1


def test_supplier_integrity_june_slots_and_renewals(seeded: SeedStore) -> None:
    _supplier_scenario(seeded)
    june_result = supplier_integrity_report(seeded, "2026-06")
    slots = section(june_result, "slots")
    assert slots["slots"] == 4
    assert slots["slots_by_status"] == {"active": 3, "paused": 1}
    assert slots["weekly_capacity_ml"] == 6_000_000
    assert slots["expected_capacity_ml"] == 30_000_000
    assert slots["covered_volume_ml"] == 12_500_000
    assert slots["covered_capacity_use_bp"] == 4167
    assert slots["over_capacity_supplier_days"] == [
        "hill-farm@2026-06-01",
        "vale-farm@2026-06-09",
        "vale-farm@2026-06-15",
    ]
    assert slots["over_capacity_excess_ml"] == 700_000
    assert slots["uncovered_load_codes"] == ["load-moor"]
    occurrences = section(slots, "weekday_occurrences")
    assert occurrences["monday"] == 5
    slot_suppliers = section(slots, "by_supplier")
    assert section(slot_suppliers, "hill-farm")["expected_capacity_ml"] == 20_000_000
    assert section(slot_suppliers, "vale-farm")["weekly_window_minutes"] == 180
    assert section(slot_suppliers, "moor-farm")["uncovered_load_codes"] == ["load-moor"]
    renewals = section(june_result, "renewals")
    assert renewals["renewals"] == 2
    assert renewals["renewals_by_status"] == {"accepted": 1, "proposed": 1}
    assert renewals["accepted_with_successor"] == ["renew-vale"]
    assert renewals["proposed_without_successor"] == ["renew-hill"]
    by_renewal = section(renewals, "by_renewal")
    assert section(by_renewal, "renew-hill")["term_days"] == 365
    assert section(by_renewal, "renew-hill")["gap_days"] == 0
    assert section(by_renewal, "renew-hill")["implied_base_cents_per_litre"] == 43
    assert section(by_renewal, "renew-vale")["term_days"] == 194
    assert section(by_renewal, "renew-vale")["successor_contract"] == "vale-next"
    assert section(by_renewal, "renew-vale")["successor_base_variance_cents"] == -1
    price_change = section(renewals, "price_change_bp")
    assert price_change["total"] == 150


def test_supplier_integrity_june_payments_and_cycle(seeded: SeedStore) -> None:
    _supplier_scenario(seeded)
    payment_result = supplier_integrity_report(seeded, "2026-06")
    payments = section(payment_result, "payments")
    assert payments["run_total_variance_cents"] == 0
    assert payments["paid_loads"] == 4
    assert payments["paid_volume_ml"] == 11_500_000
    assert payments["accepted_loads"] == 6
    assert payments["accepted_volume_ml"] == 13_100_000
    assert payments["load_variance"] == -2
    assert payments["volume_variance_ml"] == -1_600_000
    assert payments["weighted_fat_bp"] == 380
    assert payments["weighted_protein_bp"] == 324
    assert payments["line_weighted_fat_bp"] == 380
    assert payments["line_weighted_protein_bp"] == 325
    assert payments["gross_cents"] == 493_700
    assert payments["deductions_cents"] == 1500
    assert payments["bonus_cents"] == 10_000
    assert payments["net_cents"] == 502_200
    assert payments["line_reconciliation_variance_cents"] == 0
    assert payments["gross_cents_per_paid_litre"] == 42
    assert payments["net_cents_per_paid_litre"] == 43
    assert payments["net_cents_per_accepted_litre"] == 38
    assert payments["deduction_share_bp"] == 30
    assert payments["bonus_share_bp"] == 203
    assert payments["deduction_totals_by_status"] == {
        "applied": 1500,
        "assessed": 700,
        "waived": 500,
    }
    assert payments["bonus_totals_by_status"] == {"forfeited": 0, "paid": 10_000}
    assert payments["levy_totals_by_status"] == {"applied": 300, "assessed": 240, "waived": 50}
    assert payments["levy_cents"] == 540
    assert payments["advices_by_status"] == {"acknowledged": 1, "disputed": 1}
    assert payments["disputed_advice_codes"] == ["adv-vale"]
    assert payments["lines_without_advice"] == []
    lag = section(payments, "acknowledgement_lag_days")
    assert lag["total"] == 3
    payment_suppliers = section(payments, "by_supplier")
    assert section(payment_suppliers, "hill-farm")["net_cents"] == 440_700
    assert section(payment_suppliers, "vale-farm")["volume_variance_ml"] == -1_000_000
    assert section(payment_suppliers, "moor-farm")["volume_variance_ml"] == -600_000
    by_bonus = section(payments, "by_bonus")
    assert section(by_bonus, "bonus-hill")["attainment_bp"] == 12_500
    assert section(by_bonus, "bonus-vale")["attainment_bp"] == 8333
    cycle = section(payment_result, "cycle")
    assert cycle["contract_covered_bp"] == 8779
    assert cycle["schedule_covered_bp"] == 9542
    assert cycle["slot_covered_bp"] == 9542
    assert cycle["rejected_loads"] == 1
    assert cycle["rejected_volume_ml"] == 500_000
    assert cycle["paid_volume_bp"] == 8779
    assert cycle["levy_share_bp"] == 11
    previous = section(payment_result, "previous")
    assert previous["period"] == "2026-05"
    assert previous["accepted_volume_ml"] == 2_000_000
    assert previous["contract_covered_volume_ml"] == 2_000_000
    assert previous["payment_net_cents"] == 84_000
    assert previous["accepted_volume_delta_ml"] == 11_100_000
    assert previous["payment_net_delta_cents"] == 418_200
    gaps = section(payment_result, "gaps")
    assert gaps["tanker_arrival_minute"] is None
    assert gaps["supplier_satisfaction_bp"] is None


def test_supplier_integrity_empty(seeded: SeedStore) -> None:
    empty = supplier_integrity_report(seeded, "2026-06")
    assert section(empty, "contracts")["active_coverage_bp"] is None
    assert section(empty, "contracts")["covered_volume_bp"] is None
    assert section(empty, "payments")["net_cents"] == 0
    assert section(empty, "payments")["weighted_fat_bp"] is None


def test_supplier_integrity_cli(cli_admin: Cli) -> None:
    suppliers = cli_admin.group("suppliers")
    report = suppliers.json("supplier-integrity", "2026-06")
    assert report["period"] == "2026-06"
    assert report["contracts"]["suppliers"] == 0
    assert report["gaps"]["farm_collection_cost_cents"] is None
    text = suppliers.ok("supplier-integrity", "2026-06").out
    assert "farm_collection_cost_cents" in text

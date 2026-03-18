"""Labour analytics: role cost, premium, absence, unit cost."""

from __future__ import annotations

from conftest import ADMIN, Cli, SeedStore
from test_operations import seed_shift
from test_vats import seed_batch, seed_vat_batch
from test_workforce import seed_absence, seed_staff
from test_workforce_depth import seed_overtime, seed_timesheet

from creamline.domain_labour_analytics import labour_cost_report

# code, name, role, day, starts, ends, final status (None stays scheduled)
SHIFTS = [
    ("s1", "Mia Maker", "maker", "2026-06-08", "06:00", "14:00", "worked"),
    ("s2", "Mia Maker", "maker", "2026-06-06", "22:00", "23:30", "worked"),
    ("s3", "Tom Packer", "packer", "2026-06-08", "06:00", "14:00", "worked"),
    ("s4", "Agency Temp", "packer", "2026-06-08", "06:00", "10:00", "worked"),
    ("s5", "Mia Maker", "maker", "2026-06-09", "06:00", "14:00", None),
    ("s6", "Tom Packer", "packer", "2026-06-09", "06:00", "14:00", "absent"),
    ("s7", "Mia Maker", "maker", "2026-06-10", "06:00", "14:00", "cancelled"),
]
BATCH_FLOW = ("filling", "ripening", "cutting", "cooking", "draining", "completed")


def _labour_scenario(seeded: SeedStore) -> dict[str, object]:
    seed_staff(seeded, hourly_rate_cents=1800)  # mia
    seed_staff(seeded, "tom", name="Tom Packer", role="packer", hourly_rate_cents=1600)
    for code, name, role, day, starts, ends, status in SHIFTS:
        seed_shift(
            seeded,
            code,
            staff_name=name,
            role=role,
            shift_on=day,
            starts_at=starts,
            ends_at=ends,
        )
        if status:
            seeded.move("shift", code, status)
    seed_overtime(seeded, worked_on="2026-06-12")  # mia 90 min, approved below
    seeded.move("overtime_claim", "ot-1", "approved", actor=ADMIN)
    seed_overtime(seeded, "ot-2", staff="tom", worked_on="2026-06-13", minutes=60)
    seed_timesheet(seeded)  # mia 2026-06-08, 480 paid minutes
    seed_absence(seeded, "abs-mia", starts_on="2026-05-30", ends_on="2026-06-02")
    seed_absence(
        seeded, "abs-tom", staff="tom", kind="sick", starts_on="2026-06-09", ends_on="2026-06-10"
    )
    for code in ("abs-mia", "abs-tom"):
        seeded.move("absence", code, "approved", actor=ADMIN)
    seed_vat_batch(seeded)  # batch-1, started 2026-06-02, 4,000,000 ml
    seed_batch(seeded, "batch-2", started_on="2026-06-20", milk_volume_ml=2_000_000)
    seeded.update("vat_batch", "batch-1", actual_cheese_grams=400_000)
    seeded.update("vat_batch", "batch-2", actual_cheese_grams=200_000)
    for code in ("batch-1", "batch-2"):
        for target in BATCH_FLOW:
            seeded.move("vat_batch", code, target)
    return labour_cost_report(seeded, "2026-06")


def test_role_cost_overtime_and_agency_proxy(seeded: SeedStore) -> None:
    report = _labour_scenario(seeded)
    assert report["worked_minutes"] == 1290
    assert report["priced_shift_cost_cents"] == 29900  # Mia 17100 + Tom 12800
    by_role = {r["role"]: r for r in report["by_role"]}  # type: ignore[union-attr]
    maker, packer = by_role["maker"], by_role["packer"]
    assert (maker["worked_minutes"], maker["share_bp"]) == (570, 4419)
    assert maker["total_cost_cents"] == 21150  # 17100 shift + 4050 overtime
    assert maker["scheduled_shifts"] == 1
    assert (packer["worked_minutes"], packer["share_bp"]) == (720, 5581)
    assert packer["unpriced_minutes"] == 240 and packer["absent_shifts"] == 1
    agency = report["agency_proxy"]  # type: ignore[assignment]
    assert agency["unpriced_names"] == ["Agency Temp"]
    assert agency["share_bp"] == 1860
    overtime = report["overtime"]  # type: ignore[assignment]
    assert overtime["pay_cents"] == 4050 and overtime["straight_time_cents"] == 2700
    assert overtime["premium_cents"] == 1350 and overtime["premium_bp_of_pay"] == 3333
    assert overtime["pending_claims"] == 1 and overtime["pending_minutes"] == 60
    assert report["total_labour_cost_cents"] == 33950
    assert report["weekend_minutes"] == 90 and report["weekend_share_bp"] == 698
    assert report["night_minutes"] == 90 and report["night_share_bp"] == 698


def test_absence_understaffed_timesheet_and_unit_cost(seeded: SeedStore) -> None:
    report = _labour_scenario(seeded)
    absence = report["absence"]  # type: ignore[assignment]
    assert absence["absence_days"] == 4  # Mia clipped to 2 + Tom 2
    assert absence["days_by_kind"] == {"holiday": 2, "sick": 2}
    assert absence["absence_bp_of_shift_days"] == 6667  # 4 of 6 shift-days
    understaffed = report["understaffed_dates"]  # type: ignore[assignment]
    assert len(understaffed) == 1
    day = understaffed[0]
    assert day["shift_on"] == "2026-06-09" and day["fill_bp"] == 0
    assert day["roles_absent_without_cover"] == ["packer"]
    sheets = report["timesheets"]  # type: ignore[assignment]
    assert sheets["paid_minutes"] == 480 and sheets["cost_cents"] == 14400
    assert sheets["variance_vs_shift_minutes"] == -810
    production = report["production"]  # type: ignore[assignment]
    assert production["completed_batches"] == 2 and production["milk_ml"] == 6_000_000
    assert production["cents_per_batch"] == 16975
    assert production["cents_per_1000l_milk"] == 5658
    assert production["cents_per_kg_cheese"] == 56


def test_labour_analytics_cli(cli_admin: Cli) -> None:
    workforce = cli_admin.group("workforce")
    report = workforce.json("labour-analytics", "2026-06")
    assert report["total_labour_cost_cents"] == 0
    assert report["production"]["cents_per_batch"] is None
    assert report["agency_proxy"]["share_bp"] is None

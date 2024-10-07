"""Operations domain rules: CIP compliance, maintenance, shifts.

A CIP cycle verifies only when caustic strength, temperature,
duration, and final rinse pH all sit inside their bands; every
failure is named. Completing maintenance stamps the equipment's
last-serviced date and reschedules interval tasks from the due
date. Shifts refuse overlapping windows for the same person.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.scheduling import schedule_next, stamp_completion
from creamline.summaries import merged_summary
from creamline.units import (
    date_of,
    minutes_of_day,
    period_bounds,
    ratio_bp,
    weighted_average_bp,
)

if TYPE_CHECKING:
    from creamline.store import Store

# CIP compliance bands: caustic 1.5-2.5% (150-250 bp), at least
# 70.000 C, at least 20 minutes, final rinse pH 6.50-7.50.
CAUSTIC_MIN_BP = 150
CAUSTIC_MAX_BP = 250
CIP_MIN_TEMPERATURE_MDEG = 70_000
CIP_MIN_DURATION_MINUTES = 20
RINSE_PH_MIN_CENTI = 650
RINSE_PH_MAX_CENTI = 750


def cip_failures(record: Record) -> list[str]:
    """Every compliance band a CIP cycle misses, named for the operator."""
    failures = []
    caustic = record.get("caustic_bp")
    if caustic is None or not CAUSTIC_MIN_BP <= int(caustic) <= CAUSTIC_MAX_BP:
        failures.append(f"caustic {caustic} bp outside {CAUSTIC_MIN_BP}-{CAUSTIC_MAX_BP} bp")
    temperature = record.get("temperature_mdeg")
    if temperature is None or int(temperature) < CIP_MIN_TEMPERATURE_MDEG:
        failures.append(f"temperature {temperature} mdeg below {CIP_MIN_TEMPERATURE_MDEG} mdeg")
    duration = record.get("duration_minutes")
    if duration is None or int(duration) < CIP_MIN_DURATION_MINUTES:
        failures.append(f"duration {duration} minutes below {CIP_MIN_DURATION_MINUTES} minutes")
    rinse = record.get("rinse_ph_centi")
    if rinse is None or not RINSE_PH_MIN_CENTI <= int(rinse) <= RINSE_PH_MAX_CENTI:
        failures.append(
            f"rinse pH {rinse} centi outside {RINSE_PH_MIN_CENTI}-{RINSE_PH_MAX_CENTI} centi"
        )
    return failures


def _cip_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "verified":
        return
    failures = cip_failures(record)
    if failures:
        raise conflict(
            "cip_noncompliant",
            f"cip cycle {record['code']!r} cannot verify: " + "; ".join(failures),
        )


def _maintenance_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "done":
        return
    stamp_completion(store, "maintenance_task", record, actor)
    equipment = store.find("equipment", str(record["equipment"]))
    if equipment is None or equipment["status"] == "retired":
        return
    store.adjust(
        "equipment",
        str(record["equipment"]),
        {"last_serviced_on": date.today().isoformat()},
        actor,
        action="serviced",
        detail=str(record["code"]),
    )
    siblings = store.all_records(
        "maintenance_task",
        filters={
            "equipment": str(record["equipment"]),
            "task_type": str(record["task_type"]),
        },
    )
    schedule_next(
        store,
        "maintenance_task",
        record,
        actor,
        code=f"{record['equipment']}-{record['task_type']}-{len(siblings) + 1}",
        values={"equipment": record["equipment"], "task_type": record["task_type"]},
    )


def _shift_validate(store: Store, values: Record, existing: Record | None) -> None:
    start = minutes_of_day(values.get("starts_at"), "starts_at")
    end = minutes_of_day(values.get("ends_at"), "ends_at")
    if end <= start:
        raise ValidationError(
            "shift_window",
            f"shift {values.get('starts_at')}-{values.get('ends_at')} ends "
            "before it starts; overnight shifts split at midnight",
        )
    rows = store.conn.execute(
        "SELECT code, starts_at, ends_at FROM shifts "
        "WHERE staff_name = ? AND shift_on = ? AND status = 'scheduled'",
        (values.get("staff_name"), values.get("shift_on")),
    ).fetchall()
    for code, other_start, other_end in rows:
        if existing is not None and code == existing["code"]:
            continue
        if (
            start < minutes_of_day(other_end, "ends_at")
            and minutes_of_day(other_start, "starts_at") < end
        ):
            raise conflict(
                "shift_overlap",
                f"{values.get('staff_name')!r} already holds shift {code!r} "
                f"{other_start}-{other_end} on {values.get('shift_on')}",
            )


def maintenance_due(store: Store, on: date) -> list[dict[str, object]]:
    """Pending maintenance due on or before a date, oldest first."""
    due: list[dict[str, object]] = [
        {
            "code": row["code"],
            "equipment": row["equipment"],
            "task_type": row["task_type"],
            "due_on": row["due_on"],
        }
        for row in store.all_records("maintenance_task", filters={"status": "pending"})
        if str(row["due_on"]) <= on.isoformat()
    ]
    return sorted(due, key=lambda row: (str(row["due_on"]), str(row["code"])))


def operations_summary(store: Store, today: date) -> dict[str, object]:
    cycles = [row for row in store.all_records("cip_cycle") if row["status"] != "void"]
    compliant = sum(1 for row in cycles if not cip_failures(row))
    utilities: dict[str, dict[str, int]] = {}
    for row in store.all_records("utility_reading", filters={"status": "recorded"}):
        bucket = utilities.setdefault(str(row["utility"]), {"quantity": 0, "cost_cents": 0})
        bucket["quantity"] += int(row["quantity"] or 0)
        bucket["cost_cents"] += int(row["cost_cents"] or 0)
    due = maintenance_due(store, today)
    return merged_summary(
        store,
        {
            "maintenance_due": due,
            "maintenance_due_count": len(due),
            "cip_cycles": len(cycles),
            "cip_verified": sum(1 for row in cycles if row["status"] == "verified"),
            "cip_compliant_bp": ratio_bp(compliant, len(cycles)) if cycles else 0,
            "utilities": utilities,
            "utility_cost_cents": sum(b["cost_cents"] for b in utilities.values()),
            "shifts_today": sum(
                1
                for row in store.all_records("shift")
                if row["shift_on"] == today.isoformat() and row["status"] in ("scheduled", "worked")
            ),
        },
        equipment="equipment",
    )


register("cip_cycle", Hooks(before_transition=_cip_before_transition))
register("maintenance_task", Hooks(after_transition=_maintenance_after_transition))


def labour_cost(store: Store, period: str) -> dict[str, object]:
    """Worked-shift labour cost for a YYYY-MM period.

    Shifts name people as text; the rate comes from the staff
    member with that exact name. A worked shift whose name matches
    no staff member is listed unpriced, never costed at a guessed
    rate. Cost per person is minutes x hourly rate / 60, floored
    once per person so rounding does not compound per shift.
    """
    period_bounds(period)
    rates = {
        str(row["name"]): int(row["hourly_rate_cents"] or 0)
        for row in store.all_records("staff_member")
        if row["status"] != "left"
    }
    minutes: dict[str, int] = {}
    shifts: dict[str, int] = {}
    unpriced: list[str] = []
    for row in store.all_records("shift", filters={"status": "worked"}):
        if not str(row["shift_on"]).startswith(period):
            continue
        name = str(row["staff_name"])
        span = minutes_of_day(row["ends_at"], "ends_at") - minutes_of_day(
            row["starts_at"], "starts_at"
        )
        minutes[name] = minutes.get(name, 0) + span
        shifts[name] = shifts.get(name, 0) + 1
        if name not in rates and name not in unpriced:
            unpriced.append(name)
    people: list[dict[str, object]] = []
    for name in sorted(minutes):
        rate = rates.get(name)
        people.append(
            {
                "staff_name": name,
                "shifts": shifts[name],
                "minutes": minutes[name],
                "hourly_rate_cents": rate,
                "cost_cents": minutes[name] * rate // 60 if rate is not None else None,
            }
        )
    return {
        "period": period,
        "people": people,
        "unpriced_names": unpriced,
        "total_minutes": sum(minutes.values()),
        "total_cost_cents": sum(
            int(str(person["cost_cents"])) for person in people if person["cost_cents"] is not None
        ),
    }


def _calibration_validate(store: Store, values: Record, existing: Record | None) -> None:
    calibrated = date_of(values.get("calibrated_on"))
    due = date_of(values.get("due_on"))
    if calibrated and due and due <= calibrated:
        raise ValidationError(
            "calibration_window",
            f"calibration due {due} on or before calibrated {calibrated}",
        )


def calibration_status(store: Store, today: date) -> dict[str, object]:
    """Latest calibration per equipment; overdue and failed named.

    Only the newest recorded calibration per machine counts: an
    old pass does not cover a newer failure, and equipment with
    no calibration at all is listed separately rather than
    silently treated as calibrated.
    """
    latest: dict[str, Record] = {}
    for row in store.all_records("calibration_record", filters={"status": "recorded"}):
        equipment = str(row["equipment"])
        current = latest.get(equipment)
        if current is None or str(row["calibrated_on"]) > str(current["calibrated_on"]):
            latest[equipment] = row
    overdue: list[dict[str, object]] = []
    failed: list[dict[str, object]] = []
    for equipment, row in sorted(latest.items()):
        entry: dict[str, object] = {
            "equipment": equipment,
            "calibrated_on": row["calibrated_on"],
            "due_on": row["due_on"],
            "result": row["result"],
        }
        if row["result"] == "fail":
            failed.append(entry)
        elif str(row["due_on"]) < today.isoformat():
            overdue.append(entry)
    uncalibrated = [
        str(row["code"])
        for row in store.all_records("equipment")
        if row["status"] != "retired" and str(row["code"]) not in latest
    ]
    return {
        "as_of": today.isoformat(),
        "overdue": overdue,
        "failed": failed,
        "uncalibrated_equipment": sorted(uncalibrated),
        "calibrated_count": len(latest) - len(overdue) - len(failed),
    }


register("shift", Hooks(validate=_shift_validate))

register("calibration_record", Hooks(validate=_calibration_validate))


def _contract_overlap(store: Store, candidate: Record) -> None:
    starts, ends = date_of(candidate["starts_on"]), date_of(candidate["ends_on"])
    for row in store.all_records("energy_contract", filters={"status": "active"}):
        if row["code"] == candidate["code"]:
            continue
        if row["utility"] != candidate["utility"]:
            continue
        if row["meter_reference"] != candidate["meter_reference"]:
            continue
        other_starts, other_ends = date_of(row["starts_on"]), date_of(row["ends_on"])
        if (
            starts
            and ends
            and other_starts
            and other_ends
            and starts <= other_ends
            and other_starts <= ends
        ):
            raise conflict(
                "energy_contract_overlap",
                f"active contract {row['code']!r} already covers meter "
                f"{candidate['meter_reference']!r} ({candidate['utility']}) "
                f"from {other_starts} to {other_ends}",
            )


def _energy_contract_validate(store: Store, values: Record, existing: Record | None) -> None:
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError("contract_window", f"contract ends {ends} before it starts {starts}")
    if existing is not None and existing["status"] == "active":
        _contract_overlap(store, {**existing, **values})


def _energy_contract_before_transition(
    store: Store, record: Record, target: str, actor: str
) -> None:
    if target == "active":
        _contract_overlap(store, record)


def energy_cost(store: Store, period: str) -> dict[str, object]:
    """Contract-priced utility cost for a YYYY-MM period.

    Each recorded reading is priced by the one live or expired
    contract covering its utility on its date; readings carry no
    meter, so two covering contracts make a reading ambiguous
    and it is listed unpriced rather than guessed. Draft and
    terminated contracts price nothing. Usage is quantity times
    milli-cents, summed per utility and rounded half up to
    cents once; standing charges accrue per contract day
    overlapping the period. Recorded reading costs are reported
    alongside so the variance against invoices is visible.
    """
    period_start, period_end = period_bounds(period)
    contracts = [
        row
        for row in store.all_records("energy_contract")
        if row["status"] in ("active", "expired")
    ]
    buckets: dict[str, dict[str, int]] = {}
    unpriced_readings: list[str] = []
    renewable_pairs: list[tuple[int, int]] = []
    priced_recorded = 0
    for row in store.all_records("utility_reading", filters={"status": "recorded"}):
        reading_on = date_of(row["reading_on"])
        if reading_on is None or not period_start <= reading_on <= period_end:
            continue
        bucket = buckets.setdefault(
            str(row["utility"]),
            {
                "quantity": 0,
                "priced_quantity": 0,
                "unpriced_quantity": 0,
                "ambiguous_quantity": 0,
                "recorded_cost_cents": 0,
                "usage_milli_cents": 0,
            },
        )
        quantity = int(row["quantity"] or 0)
        bucket["quantity"] += quantity
        bucket["recorded_cost_cents"] += int(row["cost_cents"] or 0)
        covering = [
            contract
            for contract in contracts
            if contract["utility"] == row["utility"]
            and str(contract["starts_on"]) <= reading_on.isoformat()
            and reading_on.isoformat() <= str(contract["ends_on"])
        ]
        if len(covering) == 1:
            contract = covering[0]
            bucket["priced_quantity"] += quantity
            bucket["usage_milli_cents"] += quantity * int(contract["unit_price_milli_cents"] or 0)
            priced_recorded += int(row["cost_cents"] or 0)
            if quantity:
                renewable_pairs.append((quantity, int(contract["renewable_bp"] or 0)))
        elif len(covering) > 1:
            bucket["ambiguous_quantity"] += quantity
            unpriced_readings.append(str(row["code"]))
        else:
            bucket["unpriced_quantity"] += quantity
            unpriced_readings.append(str(row["code"]))
    utilities: dict[str, dict[str, int]] = {}
    for utility in sorted(buckets):
        bucket = buckets[utility]
        utilities[utility] = {
            "quantity": bucket["quantity"],
            "priced_quantity": bucket["priced_quantity"],
            "unpriced_quantity": bucket["unpriced_quantity"],
            "ambiguous_quantity": bucket["ambiguous_quantity"],
            "recorded_cost_cents": bucket["recorded_cost_cents"],
            "usage_cost_cents": (bucket["usage_milli_cents"] + 500) // 1000,
        }
    contract_rows: list[dict[str, object]] = []
    standing_total = 0
    for contract in sorted(contracts, key=lambda row: str(row["code"])):
        starts = max(date_of(contract["starts_on"]) or period_start, period_start)
        ends = min(date_of(contract["ends_on"]) or period_end, period_end)
        if ends < starts:
            continue
        days = (ends - starts).days + 1
        standing = days * int(contract["standing_charge_cents_per_day"] or 0)
        standing_total += standing
        contract_rows.append(
            {
                "code": contract["code"],
                "supplier_name": contract["supplier_name"],
                "meter_reference": contract["meter_reference"],
                "utility": contract["utility"],
                "status": contract["status"],
                "ends_on": contract["ends_on"],
                "days_in_period": days,
                "standing_charge_cents": standing,
                "renewable_bp": contract["renewable_bp"],
            }
        )
    usage_total = sum(row["usage_cost_cents"] for row in utilities.values())
    horizon = date.fromordinal(period_end.toordinal() + 90).isoformat()
    return {
        "period": period,
        "from": period_start.isoformat(),
        "to": period_end.isoformat(),
        "utilities": utilities,
        "contracts": contract_rows,
        "unpriced_readings": sorted(unpriced_readings),
        "expiring_within_90_days": [
            str(row["code"])
            for row in contracts
            if row["status"] == "active"
            and period_end.isoformat() <= str(row["ends_on"]) <= horizon
        ],
        "usage_cost_cents": usage_total,
        "standing_charge_cents": standing_total,
        "estimated_total_cents": usage_total + standing_total,
        "recorded_cost_cents": sum(row["recorded_cost_cents"] for row in utilities.values()),
        "priced_recorded_cost_cents": priced_recorded,
        "variance_cents": usage_total - priced_recorded,
        "renewable_bp_priced": (weighted_average_bp(renewable_pairs) if renewable_pairs else None),
    }


register(
    "energy_contract",
    Hooks(
        validate=_energy_contract_validate,
        before_transition=_energy_contract_before_transition,
    ),
)

"""Fleet reliability analytics over existing distribution records.

Precheck failure is any of tyres/lights/refrigeration recorded not
ok, the same items the validator and failure register use. The
exception rate is exceptions reported in the period per run that
returned in the period, in basis points, so it can exceed 10000
when a run draws several exceptions. Fuel distance is last minus
first odometer among purchases in the period (a single purchase
covers no measured distance and its per-km figures are None, named
rather than zero); cost per completed run divides period fuel cost
by runs returned in the period for that vehicle, a period-matching
figure, not a claim that fuel bought was burned on those runs.
Vehicle checks are out of band when the recorded within_band flag
is false, the flag the validator ties to the two-degree setpoint
band. Handovers carry a date but no clock time and temperature is
required, so gaps between successive handovers of one shipment are
whole days (gap_minutes is days x1440 at day resolution, never a
clock measurement) and missing temperature is counted even though
the declaration should make it zero. Integer arithmetic only.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise

from creamline.declarations import Record
from creamline.domain_cold_chain_analytics import is_warm, warm_count
from creamline.store_api import Store
from creamline.summaries import distribution, grouped_by, period_report, period_rows
from creamline.units import date_of, ratio_bp

PRECHECK_ITEMS = ("tyres_ok", "lights_ok", "refrigeration_ok")
REPEAT_FAILURE_MINIMUM = 2


def _bp(part: int, whole: int) -> int | None:
    return ratio_bp(part, whole) if whole else None


def _counts(rows: list[Record], field: str) -> dict[str, int]:
    return {key: len(group) for key, group in grouped_by(rows, field).items()}


def failed_precheck_items(row: Mapping[str, object]) -> list[str]:
    """Precheck items recorded as failed; validator and reports agree."""
    return [name for name in PRECHECK_ITEMS if not int(str(row.get(name) or 0))]


def _failure_item_counts(rows: list[Record]) -> dict[str, int]:
    tally: dict[str, int] = {}
    for row in rows:
        for item in failed_precheck_items(row):
            tally[item] = tally.get(item, 0) + 1
    return tally


def _precheck_cell(group: list[Record]) -> dict[str, object]:
    failed = sum(1 for row in group if failed_precheck_items(row))
    return {
        "checks": len(group),
        "passed": len(group) - failed,
        "failed": failed,
        "pass_bp": _bp(len(group) - failed, len(group)),
        "failure_items": _failure_item_counts(group),
        "repeat_failure": failed >= REPEAT_FAILURE_MINIMUM,
    }


def fuel_cell(purchases: list[Record]) -> dict[str, object]:
    """Fuel totals for one vehicle; distance needs two odometer reads."""
    ordered = sorted(purchases, key=lambda r: (str(r["purchased_on"]), int(r["odometer_km"] or 0)))
    litres = sum(int(row["litres_ml"] or 0) for row in ordered)
    cost = sum(int(row["cost_cents"] or 0) for row in ordered)
    distance = int(ordered[-1]["odometer_km"] or 0) - int(ordered[0]["odometer_km"] or 0)
    return {
        "purchases": len(ordered),
        "litres_ml": litres,
        "cost_cents": cost,
        "distance_km": distance,
        "ml_per_km": litres // distance if distance > 0 else None,
        "cost_cents_per_litre": cost * 1000 // litres if litres else None,
        "cost_cents_per_km": cost // distance if distance > 0 else None,
    }


def vehicle_check_cells(checks: list[Record]) -> dict[str, dict[str, object]]:
    """Per-vehicle check tallies; deviation is |actual - setpoint|."""
    cells: dict[str, dict[str, object]] = {}
    for vehicle, group in grouped_by(checks, "vehicle").items():
        within = sum(1 for row in group if row["within_band"])
        deviation = sum(
            abs(int(row["actual_mdeg"] or 0) - int(row["setpoint_mdeg"] or 0)) for row in group
        )
        cells[vehicle] = {
            "checks": len(group),
            "within_band": within,
            "out_of_band": len(group) - within,
            "out_of_band_bp": _bp(len(group) - within, len(group)),
            "mean_abs_deviation_mdeg": deviation // len(group),
        }
    return cells


def handover_party_counts(handovers: list[Record]) -> dict[str, dict[str, int]]:
    """Handovers and warm handovers per party, either side of custody."""
    sides = [grouped_by(handovers, field) for field in ("from_party", "to_party")]
    return {
        party: {
            "handovers": sum(len(groups.get(party, [])) for groups in sides),
            "warm": sum(warm_count(groups.get(party, []), "temperature_mdeg") for groups in sides),
        }
        for party in sorted({party for groups in sides for party in groups})
    }


def _handover_timing(
    handovers: list[Record], shipments: dict[str, Record], runs: dict[str, Record]
) -> dict[str, object]:
    gaps: list[int] = []
    lags: list[int] = []
    unknown = 0
    for shipment, group in grouped_by(handovers, "shipment").items():
        ordered = sorted(group, key=lambda r: (str(r["handed_over_on"]), str(r["code"])))
        days = [date_of(row["handed_over_on"]) for row in ordered]
        gaps.extend(
            (later - earlier).days for earlier, later in pairwise(days) if earlier and later
        )
        run = runs.get(str(shipments[shipment]["delivery_run"])) if shipment in shipments else None
        if run is None or not days or days[0] is None:
            unknown += len(group)
        else:
            run_on = date_of(run["run_on"])
            if run_on is not None:
                lags.append((days[0] - run_on).days)
    return {
        "successive_gap_days": distribution(gaps),
        "successive_gap_minutes": distribution(day * 1440 for day in gaps),
        "shipments_with_multiple_handovers": sum(
            1 for group in grouped_by(handovers, "shipment").values() if len(group) > 1
        ),
        "first_handover_lag_days": distribution(lags),
        "negative_lag_handovers": sum(1 for lag in lags if lag < 0),
        "unknown_shipment_handovers": unknown,
    }


def _per_completed_run(amount: object, runs_done: int) -> int | None:
    return int(str(amount)) // runs_done if runs_done else None


def _fuel_run_row(vehicle: str, group: list[Record], runs_done: int) -> dict[str, object]:
    cell = fuel_cell(group)
    return {
        "vehicle": vehicle,
        **cell,
        "completed_runs": runs_done,
        "cost_cents_per_completed_run": _per_completed_run(cell["cost_cents"], runs_done),
        "litres_ml_per_completed_run": _per_completed_run(cell["litres_ml"], runs_done),
    }


def fleet_reliability_report(store: Store, period: str) -> dict[str, object]:
    """Prechecks, exceptions, fuel, vehicle checks, and handovers."""
    prechecks = period_rows(
        store, "vehicle_precheck", "checked_on", period, only_statuses=("recorded",)
    )
    exceptions = period_rows(
        store, "delivery_exception", "reported_on", period, exclude_statuses=("void",)
    )
    fuel = period_rows(store, "fuel_purchase", "purchased_on", period, only_statuses=("recorded",))
    checks = period_rows(
        store, "vehicle_temperature_check", "checked_on", period, exclude_statuses=("void",)
    )
    handovers = period_rows(store, "cold_chain_handover", "handed_over_on", period)
    all_runs = store.all_records("delivery_run")
    runs_by_code = {str(row["code"]): row for row in all_runs}
    shipments = {str(row["code"]): row for row in store.all_records("shipment")}
    period_runs = [row for row in all_runs if str(row["run_on"]).startswith(period)]
    completed = [row for row in period_runs if row["status"] == "returned"]
    completed_by_vehicle = _counts(completed, "vehicle")

    precheck_by_vehicle = {
        vehicle: _precheck_cell(group)
        for vehicle, group in sorted(grouped_by(prechecks, "vehicle").items())
    }

    def exception_vehicle(row: Record) -> str:
        run = runs_by_code.get(str(row["delivery_run"]))
        return str(run["vehicle"]) if run else "unknown"

    fuel_groups = sorted(grouped_by(fuel, "vehicle").items())
    fuel_rows = [
        _fuel_run_row(vehicle, group, completed_by_vehicle.get(vehicle, 0))
        for vehicle, group in fuel_groups
    ]
    check_cells = vehicle_check_cells(checks)
    out_of_band = sum(int(str(cell["out_of_band"])) for cell in check_cells.values())
    return period_report(
        period,
        basis="exceptions per returned run in bp; fuel per-km needs two odometer "
        "reads in period; handover gaps are whole days (no clock field)",
        prechecks={
            "checks": len(prechecks),
            "failed": sum(1 for row in prechecks if failed_precheck_items(row)),
            "pass_bp": _bp(
                sum(1 for row in prechecks if not failed_precheck_items(row)), len(prechecks)
            ),
            "failure_items": _failure_item_counts(prechecks),
            "by_vehicle": precheck_by_vehicle,
            "repeat_failure_vehicles": sorted(
                (v for v, cell in precheck_by_vehicle.items() if cell["repeat_failure"]),
                key=lambda v: (-int(str(precheck_by_vehicle[v]["failed"])), v),
            ),
        },
        exceptions={
            "exceptions": len(exceptions),
            "by_type": _counts(exceptions, "exception_type"),
            "by_vehicle": {k: len(g) for k, g in grouped_by(exceptions, exception_vehicle).items()},
            "by_run": _counts(exceptions, "delivery_run"),
            "unknown_run_exceptions": sum(
                1 for r in exceptions if str(r["delivery_run"]) not in runs_by_code
            ),
            "units_affected": sum(int(r["units_affected"] or 0) for r in exceptions),
            "credit_cents": sum(int(r["credit_cents"] or 0) for r in exceptions),
            "runs_in_period": len(period_runs),
            "runs_by_status": _counts(period_runs, "status"),
            "completed_runs": len(completed),
            "exception_rate_per_completed_run_bp": _bp(len(exceptions), len(completed)),
        },
        fuel={
            "by_vehicle": fuel_rows,
            "total_cost_cents": sum(int(str(row["cost_cents"])) for row in fuel_rows),
            "total_litres_ml": sum(int(str(row["litres_ml"])) for row in fuel_rows),
            "vehicles_without_completed_runs": [
                str(r["vehicle"]) for r in fuel_rows if not r["completed_runs"]
            ],
            "single_purchase_vehicles": [
                str(r["vehicle"]) for r in fuel_rows if r["purchases"] == 1
            ],
        },
        vehicle_temperature_checks={
            "checks": len(checks),
            "out_of_band": out_of_band,
            "out_of_band_bp": _bp(out_of_band, len(checks)),
            "by_vehicle": check_cells,
            "vehicles_latest_outside": sorted(
                vehicle
                for vehicle, group in grouped_by(checks, "vehicle").items()
                if not max(group, key=lambda r: (str(r["checked_on"]), str(r["checked_at"])))[
                    "within_band"
                ]
            ),
        },
        handovers={
            "handovers": len(handovers),
            "by_status": _counts(handovers, "status"),
            "warm_handovers": warm_count(handovers, "temperature_mdeg"),
            "missing_temperature_handovers": sum(
                1 for r in handovers if r["temperature_mdeg"] is None
            ),
            "temperature_mdeg": distribution(int(r["temperature_mdeg"] or 0) for r in handovers),
            "by_party": handover_party_counts(handovers),
            **_handover_timing(handovers, shipments, runs_by_code),
            "warm_shipments": sorted(
                str(r["shipment"]) for r in handovers if is_warm(r["temperature_mdeg"])
            ),
        },
    )

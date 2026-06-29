"""Cell builders for route reconciliation reporting."""

from __future__ import annotations

from datetime import date
from itertools import pairwise

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field, per_of


def _arrival_minutes(stop: Record) -> int | None:
    """Minutes past midnight of a stop arrival stamp, when stated."""
    stamp = str(stop.get("arrived_at") or "")
    parts = stamp.split(":")
    if len(parts) < 2 or not parts[0].isdigit() or not parts[1][:2].isdigit():
        return None
    return int(parts[0]) * 60 + int(parts[1][:2])


def stop_cells(stops: list[Record]) -> dict[str, object]:
    """Planned against delivered at the stops of the period's runs."""
    route_planned = total_of(stops, "planned_units")
    route_delivered = total_of(stops, "delivered_units")
    route_short = [
        s for s in stops if int_field(s, "delivered_units") < int_field(s, "planned_units")
    ]
    route_full = [
        s for s in stops if int_field(s, "delivered_units") == int_field(s, "planned_units")
    ]
    route_skipped = [s for s in stops if s["status"] == "skipped"]
    route_pending = [s for s in stops if s["status"] == "pending"]
    route_arrived = [s for s in stops if _arrival_minutes(s) is not None]
    route_unstamped = [s for s in stops if s["status"] == "delivered" and not s.get("arrived_at")]
    by_run = grouped_by(stops, "delivery_run")
    sequence_gaps = 0
    sequence_spans: list[int] = []
    arrival_inversions = 0
    arrival_gaps: list[int] = []
    for run_stops in by_run.values():
        sequences = sorted(int_field(s, "sequence") for s in run_stops)
        sequence_gaps += (sequences[-1] - sequences[0] + 1) - len(set(sequences))
        sequence_spans.append(sequences[-1])
        ordered = sorted(run_stops, key=lambda s: int_field(s, "sequence"))
        stamps = [_arrival_minutes(s) for s in ordered]
        known = [stamp for stamp in stamps if stamp is not None]
        arrival_inversions += sum(1 for a, b in pairwise(known) if b < a)
        arrival_gaps.extend(b - a for a, b in pairwise(known) if b >= a)
    return {
        "stops": len(stops),
        "stops_by_status": count_by(stops, "status"),
        "planned_units": route_planned,
        "delivered_units": route_delivered,
        "shortfall_units": route_planned - route_delivered,
        "fill_bp": ratio_bp_or_none(route_delivered, route_planned),
        "full_stops": len(route_full),
        "short_stops": len(route_short),
        "short_stop_codes": sorted(str(s["code"]) for s in route_short),
        "skipped_stops": len(route_skipped),
        "skipped_planned_units": total_of(route_skipped, "planned_units"),
        "pending_stops": len(route_pending),
        "pending_planned_units": total_of(route_pending, "planned_units"),
        "runs_with_stops": len(by_run),
        "stops_per_run": distribution(len(group) for group in by_run.values()),
        "planned_per_stop": distribution(int_field(s, "planned_units") for s in stops),
        "delivered_per_stop": distribution(int_field(s, "delivered_units") for s in stops),
        "shortfall_per_short_stop": distribution(
            int_field(s, "planned_units") - int_field(s, "delivered_units") for s in route_short
        ),
        "sequence_gaps": sequence_gaps,
        "last_sequence_per_run": distribution(sequence_spans),
        "arrivals_stamped": len(route_arrived),
        "delivered_without_arrival_codes": sorted(str(s["code"]) for s in route_unstamped),
        "arrival_inversions": arrival_inversions,
        "minutes_between_arrivals": distribution(arrival_gaps),
        "first_arrival_minute": distribution(
            stamp for s in stops if (stamp := _arrival_minutes(s)) is not None
        ),
        "customers_served": len({str(s["customer"]) for s in stops}),
        "repeat_customer_stops": len(stops) - len({str(s["customer"]) for s in stops}),
    }


def customer_stop_cells(stops: list[Record]) -> dict[str, object]:
    """Stop fill stated per customer across the period's runs."""
    route_cells: dict[str, object] = {}
    for customer, group in sorted(grouped_by(stops, "customer").items()):
        cust_planned = total_of(group, "planned_units")
        cust_delivered = total_of(group, "delivered_units")
        route_cells[customer] = {
            "stops": len(group),
            "runs": len({str(s["delivery_run"]) for s in group}),
            "planned_units": cust_planned,
            "delivered_units": cust_delivered,
            "shortfall_units": cust_planned - cust_delivered,
            "fill_bp": ratio_bp_or_none(cust_delivered, cust_planned),
            "skipped": sum(1 for s in group if s["status"] == "skipped"),
        }
    return route_cells


def shipment_cells(
    shipments: list[Record],
    lots: dict[str, Record],
    runs: dict[str, Record],
    vehicles: dict[str, Record],
) -> dict[str, object]:
    """Units, weight, and value carried, against vehicle capacity."""
    carried_units = total_of(shipments, "units")
    carried_grams = sum(
        int_field(s, "units") * int_field(lots.get(str(s["finished_lot"]), {}), "unit_weight_grams")
        for s in shipments
    )
    carried_value = sum(
        int_field(s, "units") * int_field(lots.get(str(s["finished_lot"]), {}), "unit_price_cents")
        for s in shipments
    )
    delivered_shipments = [s for s in shipments if s["status"] == "delivered"]
    returned_shipments = [s for s in shipments if s["status"] == "returned"]
    loaded_shipments = [s for s in shipments if s["status"] == "loaded"]
    expired_carried = [
        s
        for s in shipments
        if (expiry := date_of(lots.get(str(s["finished_lot"]), {}).get("expires_on"))) is not None
        and (landed := date_of(s.get("delivered_on"))) is not None
        and expiry < landed
    ]
    load_by_run: dict[str, int] = {}
    for shipment in shipments:
        run_code = str(shipment["delivery_run"])
        lot_weight = int_field(lots.get(str(shipment["finished_lot"]), {}), "unit_weight_grams")
        load_by_run[run_code] = (
            load_by_run.get(run_code, 0) + int_field(shipment, "units") * lot_weight
        )
    capacity_use: list[int] = []
    overloaded_runs: list[str] = []
    for run_code, load_grams in sorted(load_by_run.items()):
        vehicle = vehicles.get(str(runs.get(run_code, {}).get("vehicle")), {})
        capacity = int_field(vehicle, "capacity_grams")
        if capacity:
            capacity_use.append(load_grams * 10_000 // capacity)
            if load_grams > capacity:
                overloaded_runs.append(run_code)
    delivery_lags = [
        (landed - run_day).days
        for s in delivered_shipments
        if (landed := date_of(s.get("delivered_on"))) is not None
        and (run_day := date_of(runs.get(str(s["delivery_run"]), {}).get("run_on"))) is not None
    ]
    return {
        "shipments": len(shipments),
        "shipments_by_status": count_by(shipments, "status"),
        "carried_units": carried_units,
        "delivered_shipment_units": total_of(delivered_shipments, "units"),
        "returned_units": total_of(returned_shipments, "units"),
        "loaded_units": total_of(loaded_shipments, "units"),
        "carried_grams": carried_grams,
        "carried_value_cents": carried_value,
        "value_per_carried_unit_cents": per_of(carried_value, carried_units),
        "grams_per_carried_unit": per_of(carried_grams, carried_units),
        "lots_carried": len({str(s["finished_lot"]) for s in shipments}),
        "expired_lot_shipment_codes": sorted(str(s["code"]) for s in expired_carried),
        "expired_lot_units": total_of(expired_carried, "units"),
        "capacity_use_bp_per_run": distribution(capacity_use),
        "overloaded_run_codes": overloaded_runs,
        "delivery_lag_days": distribution(delivery_lags),
        "same_day_deliveries": sum(1 for lag in delivery_lags if lag == 0),
        "late_landing_codes": sorted(
            str(s["code"])
            for s in delivered_shipments
            if (landed := date_of(s.get("delivered_on"))) is not None
            and (run_day := date_of(runs.get(str(s["delivery_run"]), {}).get("run_on"))) is not None
            and landed > run_day
        ),
    }


def reconciliation_cells(stops: list[Record], shipments: list[Record]) -> dict[str, object]:
    """Stop promises against shipment units, per run and customer."""
    promised: dict[tuple[str, str], int] = {}
    handed: dict[tuple[str, str], int] = {}
    for stop in stops:
        key = (str(stop["delivery_run"]), str(stop["customer"]))
        promised[key] = promised.get(key, 0) + int_field(stop, "planned_units")
        handed[key] = handed.get(key, 0) + int_field(stop, "delivered_units")
    shipped: dict[tuple[str, str], int] = {}
    for shipment in shipments:
        key = (str(shipment["delivery_run"]), str(shipment["customer"]))
        shipped[key] = shipped.get(key, 0) + int_field(shipment, "units")
    pair_keys = sorted(set(promised) | set(shipped))
    matched_pairs = [k for k in pair_keys if promised.get(k, 0) == shipped.get(k, 0)]
    over_pairs = [k for k in pair_keys if shipped.get(k, 0) > promised.get(k, 0)]
    under_pairs = [k for k in pair_keys if 0 < shipped.get(k, 0) < promised.get(k, 0)]
    stop_only = [k for k in pair_keys if k in promised and k not in shipped]
    shipment_only = [k for k in pair_keys if k in shipped and k not in promised]
    handed_over_shipped = [k for k in pair_keys if handed.get(k, 0) > shipped.get(k, 0)]
    variances = [shipped.get(k, 0) - promised.get(k, 0) for k in pair_keys]
    return {
        "run_customer_pairs": len(pair_keys),
        "matched_pairs": len(matched_pairs),
        "over_shipped_pairs": len(over_pairs),
        "over_shipped_units": sum(shipped[k] - promised.get(k, 0) for k in over_pairs),
        "under_shipped_pairs": len(under_pairs),
        "under_shipped_units": sum(promised[k] - shipped[k] for k in under_pairs),
        "stop_without_shipment_pairs": len(stop_only),
        "stop_without_shipment_units": sum(promised[k] for k in stop_only),
        "shipment_without_stop_pairs": len(shipment_only),
        "shipment_without_stop_units": sum(shipped[k] for k in shipment_only),
        "handed_over_shipped_pairs": len(handed_over_shipped),
        "pair_variance_units": distribution(variances),
        "absolute_variance_units": sum(abs(variance) for variance in variances),
        "matched_bp": ratio_bp_or_none(len(matched_pairs), len(pair_keys)),
    }


def exception_cells(
    exceptions: list[Record], stops: list[Record], route_end: date
) -> dict[str, object]:
    """Delivery exceptions against the shortfalls they should explain."""
    open_exceptions = [e for e in exceptions if e["status"] == "open"]
    resolved_exceptions = [e for e in exceptions if e["status"] == "resolved"]
    credit_total = total_of(exceptions, "credit_cents")
    affected_total = total_of(exceptions, "units_affected")
    short_customers = {
        str(s["customer"])
        for s in stops
        if int_field(s, "delivered_units") < int_field(s, "planned_units")
    }
    exception_customers = {str(e["customer"]) for e in exceptions}
    open_ages = [
        (route_end - reported).days
        for e in open_exceptions
        if (reported := date_of(e.get("reported_on"))) is not None
    ]
    return {
        "exceptions": len(exceptions),
        "exceptions_by_type": count_by(exceptions, "exception_type"),
        "exceptions_by_status": count_by(exceptions, "status"),
        "units_affected": affected_total,
        "credit_cents": credit_total,
        "credit_per_affected_unit_cents": per_of(credit_total, affected_total),
        "open_exceptions": len(open_exceptions),
        "open_credit_cents": total_of(open_exceptions, "credit_cents"),
        "resolved_exceptions": len(resolved_exceptions),
        "resolved_without_resolution_codes": sorted(
            str(e["code"]) for e in resolved_exceptions if not e.get("resolution")
        ),
        "open_age_days_at_period_end": distribution(open_ages),
        "short_customers_with_exception": len(short_customers & exception_customers),
        "short_customers_without_exception": sorted(short_customers - exception_customers),
        "exception_customers_without_shortfall": sorted(exception_customers - short_customers),
        "credit_by_type_cents": {
            kind: total_of(group, "credit_cents")
            for kind, group in sorted(grouped_by(exceptions, "exception_type").items())
        },
    }

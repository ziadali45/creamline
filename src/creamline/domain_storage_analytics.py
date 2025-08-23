"""Storage utilisation: silo ledger, pasteurisation, input risk.

The silo snapshot is current state; transfers and pasteurisation
runs are period activity on their own dates, and the two bases are
labelled, never blended. The ledger check replays every completed
transfer ever recorded (intake fills in, inter-silo moves both ways)
against each silo's recorded level: a delta is unexplained against
the ledger, since a level seeded or adjusted outside transfers has
no transfer row to explain it. Pasteurisation margins are measured
against the same legal minima completion enforces. Culture and
rennet risk is read at period end: active lots expiring within
thirty days after it, overdue-but-still-active lots apart.

Gaps stated, not smoothed over: no level history exists, so
time-weighted utilisation is None rather than today's snapshot
dressed as a period average. No silo temperature log and no loss
reason field exist, so spoilage attribution is None; the ledger
delta is named unexplained, never called loss. A culture dose has
no stated size, so doses are counted, never converted to volume.
"""

from __future__ import annotations

from datetime import timedelta

from creamline.declarations import Record
from creamline.domain_storage import PASTEURISATION_MINIMA
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    period_rows,
    ratio_bp_or_none,
    sum_by,
)
from creamline.units import date_of, period_bounds

_BASIS = {
    "snapshot": "silo/culture/rennet current state, read at report time",
    "period_activity": "transfers and pasteurisation runs dated in period",
    "ledger_delta_ml": "recorded level minus completed-transfer replay, all time",
    "input_risk": "active lots expiring by period end + 30 days, overdue apart",
    "gaps_none": "time-weighted utilisation, spoilage attribution (no history/reason)",
}


def _ml(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _snapshot(silos: list[Record]) -> dict[str, object]:
    capacity = sum(_ml(row, "capacity_ml") for row in silos)
    current = sum(_ml(row, "current_ml") for row in silos)
    unavailable = sum(
        _ml(row, "capacity_ml") for row in silos if row["status"] in ("cleaning", "maintenance")
    )
    by_contents = {
        contents: {
            "silos": len(group),
            "capacity_ml": sum(_ml(row, "capacity_ml") for row in group),
            "current_ml": sum(_ml(row, "current_ml") for row in group),
            "utilisation_bp": ratio_bp_or_none(
                sum(_ml(row, "current_ml") for row in group),
                sum(_ml(row, "capacity_ml") for row in group),
            ),
        }
        for contents, group in sorted(grouped_by(silos, "contents").items())
    }
    return {
        "silos": len(silos),
        "by_status": dict(sorted(count_by(silos, "status").items())),
        "capacity_ml": capacity,
        "current_ml": current,
        "headroom_ml": capacity - current,
        "weighted_utilisation_bp": ratio_bp_or_none(current, capacity),
        "unavailable_capacity_ml": unavailable,
        "unavailable_capacity_bp": ratio_bp_or_none(unavailable, capacity),
        "per_silo_utilisation_bp": distribution(
            ratio_bp_or_none(_ml(r, "current_ml"), _ml(r, "capacity_ml")) or 0 for r in silos
        ),
        "near_full_codes": sorted(
            str(r["code"])
            for r in silos
            if (ratio_bp_or_none(_ml(r, "current_ml"), _ml(r, "capacity_ml")) or 0) >= 9500
        ),
        "empty_codes": sorted(str(r["code"]) for r in silos if _ml(r, "current_ml") == 0),
        "contents_empty_but_holding": sorted(
            str(r["code"]) for r in silos if r["contents"] == "empty" and _ml(r, "current_ml") > 0
        ),
        "contents_named_but_empty": sorted(
            str(r["code"]) for r in silos if r["contents"] != "empty" and _ml(r, "current_ml") == 0
        ),
        "by_contents": by_contents,
    }


def _transfers(store: Store, period: str, silos: list[Record]) -> dict[str, object]:
    dated = period_rows(store, "silo_transfer", "transferred_on", period)
    done = [row for row in dated if row["status"] == "completed"]
    fills = [row for row in done if row["intake"]]
    moves = [row for row in done if row["from_silo"]]
    inflow = sum_by(done, "to_silo", "volume_ml")
    outflow = sum_by(moves, "from_silo", "volume_ml")
    capacity = {str(row["code"]): _ml(row, "capacity_ml") for row in silos}
    per_silo = {
        code: {
            "in_ml": inflow.get(code, 0),
            "out_ml": outflow.get(code, 0),
            "net_ml": inflow.get(code, 0) - outflow.get(code, 0),
            "churn_bp_of_capacity": ratio_bp_or_none(
                inflow.get(code, 0) + outflow.get(code, 0), capacity.get(code, 0)
            ),
        }
        for code in sorted(set(inflow) | set(outflow))
    }
    routes = grouped_by(moves, lambda row: f"{row['from_silo']}->{row['to_silo']}")
    route_rows = sorted(
        (
            {
                "route": route,
                "transfers": len(group),
                "volume_ml": sum(_ml(r, "volume_ml") for r in group),
            }
            for route, group in routes.items()
        ),
        key=lambda item: (-int(str(item["volume_ml"])), str(item["route"])),
    )
    ever = [row for row in store.all_records("silo_transfer") if row["status"] == "completed"]
    ledger_in = sum_by(ever, "to_silo", "volume_ml")
    ledger_out = sum_by([r for r in ever if r["from_silo"]], "from_silo", "volume_ml")
    ledger = {}
    for row in sorted(silos, key=lambda r: str(r["code"])):
        code = str(row["code"])
        implied = ledger_in.get(code, 0) - ledger_out.get(code, 0)
        ledger[code] = {
            "recorded_ml": _ml(row, "current_ml"),
            "ledger_implied_ml": implied,
            "unexplained_delta_ml": _ml(row, "current_ml") - implied,
        }
    return {
        "completed": len(done),
        "planned_in_period": sum(1 for row in dated if row["status"] == "planned"),
        "cancelled_in_period": sum(1 for row in dated if row["status"] == "cancelled"),
        "intake_fills": len(fills),
        "intake_fill_ml": sum(_ml(row, "volume_ml") for row in fills),
        "distinct_intakes": len({str(row["intake"]) for row in fills}),
        "inter_silo_moves": len(moves),
        "inter_silo_ml": sum(_ml(row, "volume_ml") for row in moves),
        "transfer_size_ml": distribution(_ml(row, "volume_ml") for row in done),
        "per_silo": per_silo,
        "routes_by_volume": route_rows,
        "ledger": ledger,
        "silos_with_unexplained_delta": sorted(
            code for code, cell in ledger.items() if cell["unexplained_delta_ml"] != 0
        ),
        "total_unexplained_delta_ml": sum(
            int(str(cell["unexplained_delta_ml"])) for cell in ledger.values()
        ),
    }


def _pasteurisation(store: Store, period: str) -> dict[str, object]:
    rows = period_rows(store, "pasteurisation_run", "run_on", period)
    done = [row for row in rows if row["status"] == "completed"]
    lost = [row for row in rows if row["status"] in ("diverted", "failed")]
    done_ml = sum(_ml(row, "volume_ml") for row in done)
    lost_ml = sum(_ml(row, "volume_ml") for row in lost)
    temp_margins = [
        _ml(row, "temperature_mdeg") - PASTEURISATION_MINIMA[str(row["method"])][0] for row in done
    ]
    hold_margins = [
        _ml(row, "hold_seconds") - PASTEURISATION_MINIMA[str(row["method"])][1] for row in done
    ]
    by_method = {
        method: {
            "completed_runs": len(group),
            "completed_ml": sum(_ml(row, "volume_ml") for row in group),
            "volume_share_bp": ratio_bp_or_none(
                sum(_ml(row, "volume_ml") for row in group), done_ml
            ),
        }
        for method, group in sorted(grouped_by(done, "method").items())
    }
    return {
        "runs": len(rows),
        "by_status": dict(sorted(count_by(rows, "status").items())),
        "completed_ml": done_ml,
        "diverted_or_failed_ml": lost_ml,
        "loss_bp_of_terminal_ml": ratio_bp_or_none(lost_ml, done_ml + lost_ml),
        "mean_completed_run_ml": done_ml // len(done) if done else None,
        "by_method": by_method,
        "temperature_margin_mdeg": distribution(temp_margins),
        "hold_margin_seconds": distribution(hold_margins),
        "near_temperature_minimum_within_500mdeg": sorted(
            str(row["code"])
            for row, margin in zip(done, temp_margins, strict=True)
            if margin <= 500
        ),
        "silos_used": len({str(row["silo"]) for row in rows}),
        "completed_ml_by_silo": dict(sorted(sum_by(done, "silo", "volume_ml").items())),
    }


def _inputs(store: Store, period: str) -> dict[str, object]:
    _start, end = period_bounds(period)
    horizon = end + timedelta(days=30)
    cultures = store.all_records("starter_culture")
    active_cultures = [row for row in cultures if row["status"] == "active"]
    expiring = [
        row
        for row in active_cultures
        if (expiry := date_of(row["expires_on"])) is not None and expiry <= horizon
    ]
    overdue = [row for row in expiring if (date_of(row["expires_on"]) or end) < end]
    shelf = [
        ((date_of(row["expires_on"]) or end) - (date_of(row["received_on"]) or end)).days
        for row in cultures
        if row["expires_on"] and row["received_on"]
    ]
    rennet = store.all_records("rennet_lot")
    active_rennet = [row for row in rennet if row["status"] == "active"]
    propagations = period_rows(
        store, "culture_propagation", "propagated_on", period, only_statuses=("recorded",)
    )
    child_shelf = [
        ((date_of(row["child_expires_on"]) or end) - (date_of(row["propagated_on"]) or end)).days
        for row in propagations
        if row["child_expires_on"] and row["propagated_on"]
    ]
    return {
        "cultures_by_status": dict(sorted(count_by(cultures, "status").items())),
        "active_culture_doses": sum(_ml(row, "doses") for row in active_cultures),
        "cultures_expiring_within_30d_after_period_end": sorted(
            str(row["code"]) for row in expiring
        ),
        "doses_at_risk_within_30d": sum(_ml(row, "doses") for row in expiring),
        "active_but_overdue_at_period_end": sorted(str(row["code"]) for row in overdue),
        "culture_shelf_life_days": distribution(shelf),
        "active_culture_remaining_days": distribution(
            ((date_of(row["expires_on"]) or end) - end).days for row in active_cultures
        ),
        "rennet_by_status": dict(sorted(count_by(rennet, "status").items())),
        "active_rennet_remaining_ml": sum(_ml(row, "remaining_ml") for row in active_rennet),
        "active_rennet_strength_weighted_ml": sum(
            _ml(row, "remaining_ml") * _ml(row, "strength_imcu") for row in active_rennet
        )
        // 1000,
        "rennet_expiring_within_30d_after_period_end": sorted(
            str(row["code"])
            for row in active_rennet
            if (expiry := date_of(row["expires_on"])) is not None and expiry <= horizon
        ),
        "propagations_in_period": len(propagations),
        "propagation_parents": len({str(row["parent"]) for row in propagations}),
        "doses_produced_in_period": sum(_ml(row, "doses_produced") for row in propagations),
        "child_shelf_life_days": distribution(child_shelf),
    }


def storage_utilisation_report(store: Store, period: str) -> dict[str, object]:
    """Silo snapshot and ledger, pasteurisation margins, input risk."""
    period_bounds(period)
    silos = store.all_records("silo")
    return period_report(
        period,
        basis=_BASIS,
        snapshot=_snapshot(silos),
        transfers=_transfers(store, period, silos),
        pasteurisation=_pasteurisation(store, period),
        inputs=_inputs(store, period),
        time_weighted_utilisation_bp=None,
        spoilage_attribution=None,
    )

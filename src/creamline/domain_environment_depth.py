"""Refrigerant leakage, water usage, spills, discharge loads.

Net refrigerant added to a sealed system is gas that leaked out of
it, so service records convert straight to CO2e by gas. Water usage
is meter arithmetic. Discharge load is volume times concentration.
None of these reports accepts a stated total from anywhere.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.domain_environment import BOD_LIMIT, COD_LIMIT, PH_MAX_CENTI, PH_MIN_CENTI
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    distinct_of,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import period_bounds, ratio_bp

# Global-warming potential per gram of gas, CO2 = 1 by definition.
GWP = {"r404a": 3922, "r448a": 1387, "r449a": 1397, "co2": 1, "ammonia": 0}
SOLIDS_LIMIT = 400


def _refrigerant_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    added, recovered = int(values.get("added_grams") or 0), int(values.get("recovered_grams") or 0)
    if added and recovered:
        raise ValidationError(
            "refrigerant_both_ways",
            "one visit either charges gas or recovers it; record two visits",
        )
    if added and not values.get("leak_found") and added > 5000:
        raise ValidationError(
            "refrigerant_large_charge",
            f"charging {added}g with no leak found needs the leak recorded first",
        )


def _water_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    own = str(existing["code"]) if existing else ""
    readings = [
        row
        for row in store.all_records(
            "water_meter_reading", filters={"meter": values.get("meter"), "status": "recorded"}
        )
        if str(row["code"]) != own
    ]
    day, reading = str(values.get("read_on")), int(values.get("reading_ml") or 0)
    for other in readings:
        if str(other["read_on"]) == day:
            raise conflict(
                "water_reading_duplicate",
                f"meter {values.get('meter')!r} already has reading {other['code']!r} on {day}",
            )
        if str(other["read_on"]) < day and int(other["reading_ml"] or 0) > reading:
            raise conflict(
                "water_reading_backwards",
                f"reading {reading}ml is below {other['reading_ml']}ml on {other['read_on']}",
            )
        if str(other["read_on"]) > day and int(other["reading_ml"] or 0) < reading:
            raise conflict(
                "water_reading_backwards",
                f"reading {reading}ml exceeds later {other['reading_ml']}ml on {other['read_on']}",
            )


def _spill_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "closed":
        return
    if record["reached_drain"] and not record["authority_notified"]:
        raise conflict(
            "spill_authority_not_notified",
            f"spill {record['code']!r} reached a drain; notify the authority before closing",
        )


register("refrigerant_event", validate=_refrigerant_validate)
register("water_meter_reading", validate=_water_validate)
register("chemical_spill", before_transition=_spill_transition)


def _gas_row(gas: str, events: list[Record]) -> dict[str, object]:
    added = sum(int(event["added_grams"] or 0) for event in events)
    recovered = sum(int(event["recovered_grams"] or 0) for event in events)
    net = added - recovered
    return {
        "refrigerant": gas,
        "visits": len(events),
        "added_grams": added,
        "recovered_grams": recovered,
        "leaks_found": sum(1 for event in events if event["leak_found"]),
        "net_grams": net,
        "gwp": GWP.get(gas, 0),
        "co2e_kg": net * GWP.get(gas, 0) // 1000,
    }


def refrigerant_report(store: Store, period: str) -> dict[str, object]:
    """Net gas added per refrigerant, converted to CO2e kilograms."""
    events = period_rows(
        store, "refrigerant_event", "serviced_on", period, only_statuses=("recorded",)
    )
    rows = [
        _gas_row(gas, group) for gas, group in sorted(grouped_by(events, "refrigerant").items())
    ]
    refrigerant_report_figures: dict[str, object] = {
        "visits": len(events),
        "by_refrigerant": rows,
        "total_net_grams": sum(int(str(row["net_grams"])) for row in rows),
        "total_co2e_kg": sum(int(str(row["co2e_kg"])) for row in rows),
        "systems_serviced": distinct_of(events, "system_name"),
    }
    return period_report(period, **refrigerant_report_figures)


def _meter_row(
    meter: str, readings: list[Record], environment_depth_start: date, environment_depth_end: date
) -> dict[str, object] | None:
    ordered = sorted(readings, key=lambda row: str(row["read_on"]))
    in_period = [
        r
        for r in ordered
        if environment_depth_start.isoformat()
        <= str(r["read_on"])
        <= environment_depth_end.isoformat()
    ]
    if not in_period:
        return None
    before = [r for r in ordered if str(r["read_on"]) < environment_depth_start.isoformat()]
    opening, closing = (before[-1] if before else in_period[0]), in_period[-1]
    return {
        "meter": meter,
        "opening_ml": int(opening["reading_ml"] or 0),
        "opening_on": opening["read_on"],
        "closing_ml": int(closing["reading_ml"] or 0),
        "closing_on": closing["read_on"],
        "usage_ml": int(closing["reading_ml"] or 0) - int(opening["reading_ml"] or 0),
        "opening_is_first_reading": not before,
        "estimated_readings": sum(1 for r in in_period if r["estimated"]),
    }


def water_usage(store: Store, period: str) -> dict[str, object]:
    """Usage per meter: last reading in period minus the one before it.

    A meter with no earlier reading reports from its first reading
    in the period and says so, rather than pretending the opening
    cumulative figure was consumed inside the month.
    """
    environment_depth_start, environment_depth_end = period_bounds(period)
    readings = store.all_records("water_meter_reading", filters={"status": "recorded"})
    rows = [
        row
        for meter, group in sorted(grouped_by(readings, "meter").items())
        if (row := _meter_row(meter, group, environment_depth_start, environment_depth_end))
        is not None
    ]
    intake_ml = sum(
        int(row["volume_ml"] or 0)
        for row in store.all_records("milk_intake")
        if row["status"] in ("accepted", "processed")
        and environment_depth_start.isoformat()
        <= str(row["received_on"])
        <= environment_depth_end.isoformat()
    )
    total_usage = sum(int(str(row["usage_ml"])) for row in rows)
    water_usage_figures: dict[str, object] = {
        "meters": rows,
        "total_usage_ml": total_usage,
        "milk_intake_ml": intake_ml,
        "water_per_milk_bp": ratio_bp(total_usage, intake_ml) if intake_ml else 0,
    }
    return period_report(period, **water_usage_figures)


def discharge_breaches(record: Record) -> list[str]:
    breaches = []
    bod, cod = record.get("bod_mg_per_litre"), record.get("cod_mg_per_litre")
    solids, ph = record.get("suspended_solids_mg_per_litre"), record.get("ph_centi")
    if bod is not None and int(bod) > BOD_LIMIT:
        breaches.append(f"BOD {bod} mg/L above {BOD_LIMIT}")
    if cod is not None and int(cod) > COD_LIMIT:
        breaches.append(f"COD {cod} mg/L above {COD_LIMIT}")
    if solids is not None and int(solids) > SOLIDS_LIMIT:
        breaches.append(f"suspended solids {solids} mg/L above {SOLIDS_LIMIT}")
    if ph is not None and not PH_MIN_CENTI <= int(ph) <= PH_MAX_CENTI:
        breaches.append(f"pH {ph} centi outside {PH_MIN_CENTI}-{PH_MAX_CENTI}")
    return breaches


def _load_grams(volume_ml: int, mg_per_litre: int) -> int:
    """Exact pollutant load: ml x mg/L is micrograms, scaled to grams."""
    return volume_ml * mg_per_litre // 1_000_000


def discharge_compliance(store: Store, period: str) -> dict[str, object]:
    """Daily discharge loads and consent breaches for a period."""
    days = period_rows(
        store, "effluent_discharge", "discharged_on", period, only_statuses=("recorded",)
    )
    breach_days = [
        {
            **pick(row, "code", "discharged_on"),
            "breaches": discharge_breaches(row),
        }
        for row in days
        if discharge_breaches(row)
    ]
    volume = sum(int(row["volume_ml"] or 0) for row in days)
    discharge_compliance_figures: dict[str, object] = {
        "discharge_days": len(days),
        "total_volume_ml": volume,
        "average_daily_ml": volume // len(days) if days else 0,
        "bod_load_grams": sum(
            _load_grams(int(r["volume_ml"] or 0), int(r["bod_mg_per_litre"] or 0)) for r in days
        ),
        "cod_load_grams": sum(
            _load_grams(int(r["volume_ml"] or 0), int(r["cod_mg_per_litre"] or 0)) for r in days
        ),
        "solids_load_grams": sum(
            _load_grams(int(r["volume_ml"] or 0), int(r["suspended_solids_mg_per_litre"] or 0))
            for r in days
        ),
        "breach_days": breach_days,
        "compliant_share_bp": ratio_bp(len(days) - len(breach_days), len(days)) if days else 0,
        "peak_bod_mg_per_litre": max((int(r["bod_mg_per_litre"] or 0) for r in days), default=0),
    }
    return period_report(period, **discharge_compliance_figures)


def spill_register(store: Store, today: date) -> dict[str, object]:
    """Open spills needing action, with drain and notification state."""
    spills = store.all_records("chemical_spill")
    open_spills = [s for s in spills if s["status"] in ("reported", "contained")]
    by_substance = sum_by(spills, "substance", "volume_ml")
    spill_register_figures: dict[str, object] = {
        "open_spills": [
            pick(
                s,
                "code",
                "occurred_on",
                "substance",
                "volume_ml",
                "location",
                "status",
                "reached_drain",
                "authority_notified",
            )
            for s in sorted(open_spills, key=lambda s: str(s["occurred_on"]))
        ],
        "open_count": len(open_spills),
        "awaiting_authority_notification": sum(
            1 for s in open_spills if s["reached_drain"] and not s["authority_notified"]
        ),
        "closed_count": count_where(spills, "status", "closed"),
        "total_volume_ml": sum(int(s["volume_ml"] or 0) for s in spills),
        "volume_by_substance_ml": by_substance,
        "cleanup_cost_cents": sum(int(s["cleanup_cost_cents"] or 0) for s in spills),
    }
    return as_of_report(today, **spill_register_figures)

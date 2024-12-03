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
from creamline.summaries import pick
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


def refrigerant_report(store: Store, period: str) -> dict[str, object]:
    """Net gas added per refrigerant, converted to CO2e kilograms."""
    start, end = period_bounds(period)
    events = [
        event
        for event in store.all_records("refrigerant_event", filters={"status": "recorded"})
        if start.isoformat() <= str(event["serviced_on"]) <= end.isoformat()
    ]
    by_gas: dict[str, dict[str, int]] = {}
    for event in events:
        bucket = by_gas.setdefault(
            str(event["refrigerant"]),
            {"visits": 0, "added_grams": 0, "recovered_grams": 0, "leaks_found": 0},
        )
        bucket["visits"] += 1
        bucket["added_grams"] += int(event["added_grams"] or 0)
        bucket["recovered_grams"] += int(event["recovered_grams"] or 0)
        bucket["leaks_found"] += 1 if event["leak_found"] else 0
    rows: list[dict[str, object]] = []
    for gas, totals in sorted(by_gas.items()):
        net = totals["added_grams"] - totals["recovered_grams"]
        rows.append(
            {
                "refrigerant": gas,
                **totals,
                "net_grams": net,
                "gwp": GWP.get(gas, 0),
                "co2e_kg": net * GWP.get(gas, 0) // 1000,
            }
        )
    return {
        "period": period,
        "visits": len(events),
        "by_refrigerant": rows,
        "total_net_grams": sum(
            totals["added_grams"] - totals["recovered_grams"] for totals in by_gas.values()
        ),
        "total_co2e_kg": sum(
            (totals["added_grams"] - totals["recovered_grams"]) * GWP.get(gas, 0) // 1000
            for gas, totals in by_gas.items()
        ),
        "systems_serviced": len({str(event["system_name"]) for event in events}),
    }


def water_usage(store: Store, period: str) -> dict[str, object]:
    """Usage per meter: last reading in period minus the one before it.

    A meter with no earlier reading reports from its first reading
    in the period and says so, rather than pretending the opening
    cumulative figure was consumed inside the month.
    """
    start, end = period_bounds(period)
    meters = sorted(
        {
            str(r["meter"])
            for r in store.all_records("water_meter_reading", filters={"status": "recorded"})
        }
    )
    rows: list[dict[str, object]] = []
    for meter in meters:
        readings = sorted(
            store.all_records(
                "water_meter_reading", filters={"meter": meter, "status": "recorded"}
            ),
            key=lambda row: str(row["read_on"]),
        )
        in_period = [
            r for r in readings if start.isoformat() <= str(r["read_on"]) <= end.isoformat()
        ]
        if not in_period:
            continue
        before = [r for r in readings if str(r["read_on"]) < start.isoformat()]
        opening = before[-1] if before else in_period[0]
        closing = in_period[-1]
        usage = int(closing["reading_ml"] or 0) - int(opening["reading_ml"] or 0)
        rows.append(
            {
                "meter": meter,
                "opening_ml": int(opening["reading_ml"] or 0),
                "opening_on": opening["read_on"],
                "closing_ml": int(closing["reading_ml"] or 0),
                "closing_on": closing["read_on"],
                "usage_ml": usage,
                "opening_is_first_reading": not before,
                "estimated_readings": sum(1 for r in in_period if r["estimated"]),
            }
        )
    intake_ml = sum(
        int(row["volume_ml"] or 0)
        for row in store.all_records("milk_intake")
        if row["status"] in ("accepted", "processed")
        and start.isoformat() <= str(row["received_on"]) <= end.isoformat()
    )
    total_usage = sum(int(str(row["usage_ml"])) for row in rows)
    return {
        "period": period,
        "meters": rows,
        "total_usage_ml": total_usage,
        "milk_intake_ml": intake_ml,
        "water_per_milk_bp": ratio_bp(total_usage, intake_ml) if intake_ml else 0,
    }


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
    start, end = period_bounds(period)
    days = [
        row
        for row in store.all_records("effluent_discharge", filters={"status": "recorded"})
        if start.isoformat() <= str(row["discharged_on"]) <= end.isoformat()
    ]
    breach_days = [
        {
            "code": row["code"],
            "discharged_on": row["discharged_on"],
            "breaches": discharge_breaches(row),
        }
        for row in days
        if discharge_breaches(row)
    ]
    volume = sum(int(row["volume_ml"] or 0) for row in days)
    return {
        "period": period,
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


def spill_register(store: Store, today: date) -> dict[str, object]:
    """Open spills needing action, with drain and notification state."""
    spills = store.all_records("chemical_spill")
    open_spills = [s for s in spills if s["status"] in ("reported", "contained")]
    by_substance: dict[str, int] = {}
    for spill in spills:
        by_substance[str(spill["substance"])] = by_substance.get(str(spill["substance"]), 0) + int(
            spill["volume_ml"] or 0
        )
    return {
        "as_of": today.isoformat(),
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
        "closed_count": sum(1 for s in spills if s["status"] == "closed"),
        "total_volume_ml": sum(int(s["volume_ml"] or 0) for s in spills),
        "volume_by_substance_ml": by_substance,
        "cleanup_cost_cents": sum(int(s["cleanup_cost_cents"] or 0) for s in spills),
    }

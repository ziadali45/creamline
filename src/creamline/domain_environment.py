"""Environment domain rules: effluent consent bands and diversion.

Effluent consent bands: BOD at most 250 mg/L, COD at most
500 mg/L, pH between 6.00 and 9.00. A breaching sample must
carry a corrective action. Diversion is the share of collected
waste weight whose stream destination is not landfill, in exact
basis points.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import ValidationError
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import grouped_by, merged_summary, period_report, sum_by
from creamline.units import period_bounds, ratio_bp

BOD_LIMIT = 250
COD_LIMIT = 500
PH_MIN_CENTI = 600
PH_MAX_CENTI = 900


def effluent_breaches(record: Record) -> list[str]:
    """Every consent band an effluent sample breaches, named."""
    breaches = []
    bod = record.get("bod_mg_per_litre")
    if bod is not None and int(bod) > BOD_LIMIT:
        breaches.append(f"BOD {bod} mg/L above {BOD_LIMIT} mg/L consent")
    cod = record.get("cod_mg_per_litre")
    if cod is not None and int(cod) > COD_LIMIT:
        breaches.append(f"COD {cod} mg/L above {COD_LIMIT} mg/L consent")
    ph = record.get("ph_centi")
    if ph is not None and not PH_MIN_CENTI <= int(ph) <= PH_MAX_CENTI:
        breaches.append(f"pH {ph} centi outside {PH_MIN_CENTI}-{PH_MAX_CENTI} consent band")
    return breaches


def _effluent_validate(store: Store, values: Record, existing: Record | None) -> None:
    breaches = effluent_breaches(values)
    if breaches and not str(values.get("corrective_action") or "").strip():
        raise ValidationError(
            "effluent_action_required",
            "effluent breach needs a corrective action: " + "; ".join(breaches),
        )


def waste_grams_by_destination(
    collections: list[Record], streams: dict[str, Record]
) -> dict[str, int]:
    """Collected grams by stream destination; orphan streams unknown."""

    def destination(row: Record) -> str:
        stream = streams.get(str(row["stream"]))
        return str(stream["destination"]) if stream else "unknown"

    return {
        name: sum(int(row["weight_grams"] or 0) for row in group)
        for name, group in grouped_by(collections, destination).items()
    }


def diversion_bp(by_destination: dict[str, int]) -> int:
    """Share of collected grams not landfilled, bp; empty is zero."""
    total = sum(by_destination.values())
    if not total:
        return 0
    return ratio_bp(total - by_destination.get("landfill", 0), total)


def carbon_totals(records: list[Record]) -> tuple[dict[str, int], dict[str, int]]:
    """Recorded kg CO2e by scope and by source, one pass each."""
    return sum_by(records, "scope", "kg_co2e"), sum_by(records, "source", "kg_co2e")


def environment_summary(store: Store, today: date) -> dict[str, object]:
    streams = {str(row["code"]): row for row in store.all_records("waste_stream")}
    collections = store.all_records("waste_collection", filters={"status": "recorded"})

    by_destination = waste_grams_by_destination(collections, streams)
    disposal_cost = sum(int(row["cost_cents"] or 0) for row in collections)
    since = (today - timedelta(days=90)).isoformat()
    breaches = [
        {"code": row["code"], "sampled_on": row["sampled_on"], "breaches": effluent_breaches(row)}
        for row in store.all_records("effluent_sample", filters={"status": "recorded"})
        if str(row["sampled_on"]) >= since and effluent_breaches(row)
    ]
    return merged_summary(
        store,
        {
            "waste_grams_by_destination": by_destination,
            "diversion_bp": diversion_bp(by_destination),
            "disposal_cost_cents": disposal_cost,
            "effluent_breaches_90d": breaches,
            "effluent_breach_count": len(breaches),
        },
        streams="waste_stream",
        collections="waste_collection",
    )


def _carbon_validate(store: Store, values: Record, existing: Record | None) -> None:
    period = str(values.get("period") or "")
    period_bounds(period)


def carbon_intensity(store: Store, period: str) -> dict[str, object]:
    """Period emissions by scope/source and grams CO2e per kg cheese.

    Cheese mass comes from yield records recorded in the period;
    with none recorded the intensity is reported as null with the
    reason, never divided by a guessed denominator.
    """
    records = [
        row
        for row in store.all_records(
            "carbon_record", filters={"period": period, "status": "recorded"}
        )
    ]
    by_scope, by_source = carbon_totals(records)
    total_kg = sum(by_scope.values())
    cheese_grams = sum(
        int(row["cheese_grams"] or 0)
        for row in store.all_records("yield_record")
        if str(row["recorded_on"]).startswith(period) and row["status"] in ("recorded", "verified")
    )
    carbon_figures: dict[str, object] = {
        "total_kg_co2e": total_kg,
        "by_scope_kg": by_scope,
        "by_source_kg": by_source,
        "cheese_grams": cheese_grams,
    }
    result: dict[str, object] = period_report(period, **carbon_figures)
    if cheese_grams > 0:
        # grams CO2e per kg cheese = kg_co2e * 1_000_000 / cheese_grams
        result["grams_co2e_per_kg_cheese"] = total_kg * 1_000_000 // cheese_grams
    else:
        result["grams_co2e_per_kg_cheese"] = None
        result["intensity_note"] = "no yield records in period; denominator unknown"
    return result


register("effluent_sample", validate=_effluent_validate)

register("carbon_record", validate=_carbon_validate)

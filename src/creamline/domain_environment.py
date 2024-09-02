"""Environment domain rules: effluent consent bands and diversion.

Effluent consent bands: BOD at most 250 mg/L, COD at most
500 mg/L, pH between 6.00 and 9.00. A breaching sample must
carry a corrective action. Diversion is the share of collected
waste weight whose stream destination is not landfill, in exact
basis points.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store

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


def environment_summary(store: Store, today: date) -> dict[str, object]:
    streams = {row["code"]: row for row in store.all_records("waste_stream")}
    by_destination: dict[str, int] = {}
    total_grams = 0
    landfill_grams = 0
    disposal_cost = 0
    for row in store.all_records("waste_collection", filters={"status": "recorded"}):
        stream = streams.get(str(row["stream"]))
        destination = str(stream["destination"]) if stream else "unknown"
        weight = int(row["weight_grams"] or 0)
        by_destination[destination] = by_destination.get(destination, 0) + weight
        total_grams += weight
        if destination == "landfill":
            landfill_grams += weight
        disposal_cost += int(row["cost_cents"] or 0)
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
            "diversion_bp": (
                ratio_bp(total_grams - landfill_grams, total_grams) if total_grams else 0
            ),
            "disposal_cost_cents": disposal_cost,
            "effluent_breaches_90d": breaches,
            "effluent_breach_count": len(breaches),
        },
        streams="waste_stream",
        collections="waste_collection",
    )


register("effluent_sample", Hooks(validate=_effluent_validate))

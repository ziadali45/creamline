"""Export lane analytics: freight, documents, customs, pack quality.

A lane is a destination country. The cohort is consignments
shipped inside the period plus consignments still prepared (the
undated pipeline whose documents can still block a shipment);
cancelled consignments never enter. Every join is one batched
scan grouped in memory by consignment, pack, or lane.

Field gaps, named rather than papered over: ``export_document``
has ``issued_on`` but no expiry date, so expiry-before-ship
cannot be determined — documents issued after the ship date are
named instead. ``customs_declaration`` has no rejected state and
no held/cleared dates, so held share is exact but hold duration
is aged from ``declared_on`` to the period end. ``export_pack``
has no pack-type field, so first-pass inspection is by lane.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from datetime import date

from creamline.declarations import Record
from creamline.domain_visitors import REQUIRED_EXPORT_DOCUMENTS
from creamline.store_api import Store
from creamline.summaries import (
    count_by,
    distribution,
    grouped_by,
    period_report,
    ratio_bp_or_none,
    records_by_code,
)
from creamline.units import date_of, period_bounds


def _num(row: Record, field: str) -> int:
    return int(str(row.get(field) or 0))


def _gap_days(start: object, end: object) -> int | None:
    first, last = date_of(start), date_of(end)
    return (last - first).days if first and last else None


def _lead(rows: list[Record], start: str, end: str) -> dict[str, object]:
    """Booked/departed/arrived lead days; missing ends excluded."""
    gaps = [gap for row in rows if (gap := _gap_days(row.get(start), row.get(end))) is not None]
    return {**distribution(gaps), "missing_end": len(rows) - len(gaps)}


def manifest_weights_by_consignment(store: Store) -> dict[str, int]:
    """Packed consignment-line weight per consignment, two scans.

    Weight is units times the finished lot's unit weight — the
    manifest convention ``consignment_manifest`` states per
    consignment, here batched so freight reporting never queries
    per booking.
    """
    lots = records_by_code(store, "finished_lot")
    weights: dict[str, int] = defaultdict(int)
    for line in store.all_records("consignment_line"):
        if line["status"] == "packed":
            lot = lots[str(line["finished_lot"])]
            weights[str(line["consignment"])] += _num(line, "units") * _num(
                lot, "unit_weight_grams"
            )
    return dict(weights)


def _first_inspections(rows: list[Record]) -> list[Record]:
    """Earliest recorded inspection per pack, date then code order."""
    earliest: dict[str, Record] = {}
    for row in sorted(rows, key=lambda r: (str(r["inspected_on"]), str(r["code"]))):
        earliest.setdefault(str(row["pack"]), row)
    return list(earliest.values())


def _document_state(
    consignments: list[Record], documents: list[Record]
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Incomplete consignments and documents issued after shipping.

    Complete means every required kind verified, the same rule
    the ship gate enforces; a prepared or rejected document does
    not count, and the missing kinds are named in required order.
    """
    verified = grouped_by(documents, "consignment", where=lambda d: d["status"] == "verified")
    incomplete: list[dict[str, object]] = [
        {
            "consignment": row["code"],
            "missing_kinds": [
                kind
                for kind in REQUIRED_EXPORT_DOCUMENTS
                if kind not in {str(d["kind"]) for d in verified.get(str(row["code"]), [])}
            ],
        }
        for row in consignments
    ]
    shipped_on = {str(row["code"]): row.get("shipped_on") for row in consignments}
    late: list[dict[str, object]] = [
        {
            "consignment": doc["consignment"],
            "kind": doc["kind"],
            "issued_on": doc["issued_on"],
            "shipped_on": shipped_on[str(doc["consignment"])],
        }
        for doc in documents
        if (gap := _gap_days(shipped_on[str(doc["consignment"])], doc.get("issued_on"))) is not None
        and gap > 0
    ]
    return [row for row in incomplete if row["missing_kinds"]], late


def _lane_row(
    destination: str,
    consignments: list[Record],
    joins: dict[str, list[Record]],
    weights: dict[str, int],
    period_end: date,
) -> dict[str, object]:
    freight, documents = joins["freight"], joins["documents"]
    customs, packs, pallets = joins["customs"], joins["packs"], joins["pallets"]
    inspections, indicators = joins["inspections"], joins["indicators"]
    manifest = sum(weights.get(str(row["code"]), 0) for row in consignments)
    freight_cents = sum(_num(row, "freight_cost_cents") for row in freight)
    incomplete, issued_late = _document_state(consignments, documents)
    first = _first_inspections(inspections)
    held = [row for row in customs if row["status"] == "held"]
    load = sum(_num(pack, "gross_grams") for pack in packs if pack.get("pallet"))
    capacity = sum(_num(row, "max_load_grams") for row in pallets)
    read = [row for row in indicators if row["status"] == "read"]
    triggered = [row for row in read if _num(row, "triggered")]
    shipped = {str(row["code"]): row.get("shipped_on") for row in consignments}
    return {
        "destination_country": destination,
        "consignments": len(consignments),
        "by_status": count_by(consignments, "status"),
        "manifest_weight_grams": manifest,
        "pack_net_grams": sum(_num(pack, "net_grams") for pack in packs),
        "pack_gross_grams": sum(_num(pack, "gross_grams") for pack in packs),
        "pack_line_weight_grams": sum(
            _num(line, "units") * _num(line, "unit_weight_grams") for line in joins["pack_lines"]
        ),
        "consignment_units": sum(_num(line, "units") for line in joins["lines"]),
        "freight_bookings": len(freight),
        "freight_cents": freight_cents,
        "insurance_cents": sum(_num(row, "insurance_cents") for row in freight),
        "freight_cents_per_kg": freight_cents * 1000 // manifest if manifest else None,
        "freight_by_mode": count_by(freight, "mode"),
        "carriers": sorted({str(row["carrier"]) for row in freight}),
        "without_freight": sorted(
            str(row["code"])
            for row in consignments
            if str(row["code"]) not in {str(f["consignment"]) for f in freight}
        ),
        "booked_to_depart_days": _lead(freight, "booked_on", "departs_on"),
        "depart_to_arrive_days": _lead(freight, "departs_on", "arrives_on"),
        "booked_to_arrive_days": _lead(freight, "booked_on", "arrives_on"),
        "booked_to_shipped_days": distribution(
            gap
            for row in freight
            if (gap := _gap_days(row.get("booked_on"), shipped[str(row["consignment"])]))
            is not None
        ),
        "documents_complete": len(consignments) - len(incomplete),
        "documents_incomplete": incomplete,
        "documents_rejected": sum(1 for doc in documents if doc["status"] == "rejected"),
        "documents_issued_after_ship": issued_late,
        "customs_declarations": len(customs),
        "customs_by_status": count_by(customs, "status"),
        "customs_held_bp": ratio_bp_or_none(len(held), len(customs)),
        "customs_rejected_bp": None,
        "customs_held_value_cents": sum(_num(row, "customs_value_cents") for row in held),
        "customs_held_age_days": distribution(
            (period_end - declared).days
            for row in held
            if (declared := date_of(row.get("declared_on"))) is not None
        ),
        "packs": len(packs),
        "packs_first_inspected": len(first),
        "first_pass": sum(1 for row in first if row["result"] == "pass"),
        "first_pass_bp": ratio_bp_or_none(
            sum(1 for row in first if row["result"] == "pass"), len(first)
        ),
        "reinspections": len(inspections) - len(first),
        "defects_found": sum(_num(row, "defect_count") for row in inspections),
        "pallets": len(pallets),
        "pallet_load_grams": load,
        "pallet_capacity_grams": capacity,
        "pallet_utilisation_bp": ratio_bp_or_none(load, capacity),
        "empty_pallets": sorted(
            str(row["code"])
            for row in pallets
            if str(row["code"]) not in {str(p["pallet"]) for p in packs if p.get("pallet")}
        ),
        "indicators_read": len(read),
        "indicators_triggered": len(triggered),
        "indicators_triggered_bp": ratio_bp_or_none(len(triggered), len(read)),
        "triggered_packs": sorted({str(row["pack"]) for row in triggered}),
    }


def export_lane_report(store: Store, period: str) -> dict[str, object]:
    """Consignments by destination lane: cost, lead, documents, quality."""
    _, period_end = period_bounds(period)
    cohort = [
        row
        for row in store.all_records("export_consignment")
        if row["status"] == "prepared"
        or (row["status"] != "cancelled" and str(row.get("shipped_on") or "").startswith(period))
    ]
    lane_of = {str(row["code"]): str(row["destination_country"]) for row in cohort}
    pack_lane = {
        str(pack["code"]): lane_of[str(pack["consignment"])]
        for pack in store.all_records("export_pack")
        if str(pack["consignment"]) in lane_of
    }

    def by_lane(
        entity: str, key: str, keep: Callable[[Record], bool] | None = None
    ) -> dict[str, list[Record]]:
        rows = [
            row
            for row in store.all_records(entity)
            if str(row[key]) in lane_of and (keep is None or keep(row))
        ]
        return grouped_by(rows, lambda row: lane_of[str(row[key])])

    def by_pack_lane(
        entity: str, keep: Callable[[Record], bool] | None = None
    ) -> dict[str, list[Record]]:
        rows = [
            row
            for row in store.all_records(entity)
            if str(row["pack"]) in pack_lane and (keep is None or keep(row))
        ]
        return grouped_by(rows, lambda row: pack_lane[str(row["pack"])])

    joins = {
        "freight": by_lane("freight_booking", "consignment", lambda r: r["status"] != "cancelled"),
        "documents": by_lane("export_document", "consignment"),
        "customs": by_lane("customs_declaration", "consignment"),
        "packs": by_lane("export_pack", "consignment"),
        "pallets": by_lane("export_pallet", "consignment"),
        "lines": by_lane("consignment_line", "consignment", lambda r: r["status"] == "packed"),
        "pack_lines": by_pack_lane("pack_line", lambda r: r["status"] == "packed"),
        "inspections": by_pack_lane("pack_inspection", lambda r: r["status"] == "recorded"),
        "indicators": by_pack_lane("temperature_indicator"),
    }
    weights = manifest_weights_by_consignment(store)
    lanes = [
        _lane_row(
            destination,
            rows,
            {name: grouped.get(destination, []) for name, grouped in joins.items()},
            weights,
            period_end,
        )
        for destination, rows in sorted(grouped_by(cohort, "destination_country").items())
    ]
    return period_report(
        period,
        consignments=len(cohort),
        lanes=lanes,
        freight_cents=sum(int(str(lane["freight_cents"])) for lane in lanes),
        manifest_weight_grams=sum(int(str(lane["manifest_weight_grams"])) for lane in lanes),
        basis={
            "cohort": "shipped_on in period, plus still-prepared consignments; "
            "cancelled excluded; joined freight/documents/customs/packs are "
            "the cohort's records regardless of their own dates",
            "lane": "destination_country; no origin or route field exists",
            "weight": "manifest grams = packed consignment_line units x finished "
            "lot unit_weight_grams; pack_line and pack net/gross stated apart",
            "freight_per_kg": "non-cancelled freight_cost_cents x 1000 // manifest "
            "grams, insurance excluded, None without manifest weight",
            "lead_days": "freight booked_on/departs_on/arrives_on gaps and booked "
            "to consignment shipped_on; missing ends counted, never zeroed",
            "required_documents": list(REQUIRED_EXPORT_DOCUMENTS),
            "document_expiry_gap": "export_document has issued_on but no expires_on; "
            "expiry before ship cannot be determined, issued-after-ship named",
            "customs_gap": "no rejected state and no held/cleared dates; rejected "
            "bp is None, held age is period end minus declared_on",
            "pack_type_gap": "export_pack has no type field; first-pass inspection "
            "(earliest recorded per pack) is reported by lane",
            "pallet_utilisation": "gross grams of packs naming a pallet over "
            "summed max_load_grams of the lane's pallets",
            "temperature": "triggered share of read indicators joined pack to lane",
        },
    )

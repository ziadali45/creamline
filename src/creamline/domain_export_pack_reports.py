"""Export pack reports: manifest reconciliation and ship readiness.

The manifest proves pack lines against net weights and pallet
loads against ratings from one scan per entity, grouped in
memory. Readiness names every reason a prepared consignment
cannot ship yet — unsealed packs, failed or missing
inspections, triggered indicators, empty pallets — so the
blockers are a list to clear, not a surprise at the dock.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from creamline.declarations import Record
from creamline.domain_export_packs import LIVE_PACK_STATUSES
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    grouped_by,
    latest_by,
    period_report,
    period_rows,
    pick,
    sum_by,
)
from creamline.units import int_field as _grams
from creamline.units import ratio_bp


def _live_lines_by_pack(store: Store) -> dict[str, list[Record]]:
    grouped = grouped_by(
        store.all_records("pack_line"), "pack", where=lambda line: line["status"] == "packed"
    )
    return grouped


def _pack_row(pack: Record, lines: list[Record]) -> dict[str, object]:
    line_weight = sum(_grams(line, "units") * _grams(line, "unit_weight_grams") for line in lines)
    net = _grams(pack, "net_grams")
    return {
        **pick(pack, "code", "pack_number", "status", "seal_number", "pallet"),
        "gross_grams": _grams(pack, "gross_grams"),
        "net_grams": net,
        "line_units": sum(_grams(line, "units") for line in lines),
        "line_weight_grams": line_weight,
        "unaccounted_grams": net - line_weight,
        "fill_bp": ratio_bp(line_weight, net) if net else 0,
    }


def pack_manifest(store: Store, consignment_code: str) -> dict[str, object]:
    """Packs, line weight vs net, and pallet loads for a consignment."""
    consignment = store.get("export_consignment", consignment_code)
    packs = [
        row
        for row in store.all_records("export_pack", filters={"consignment": consignment_code})
        if row["status"] in LIVE_PACK_STATUSES or row["status"] == "shipped"
    ]
    lines_by_pack = _live_lines_by_pack(store)
    pallets = {
        str(row["code"]): row
        for row in store.all_records("export_pallet", filters={"consignment": consignment_code})
    }
    pack_rows = [
        _pack_row(pack, lines_by_pack.get(str(pack["code"]), []))
        for pack in sorted(packs, key=lambda row: str(row["pack_number"]))
    ]
    load_by_pallet = sum_by([pack for pack in packs if pack.get("pallet")], "pallet", "gross_grams")
    pallet_rows = [
        {
            **pick(pallet, "code", "position", "status"),
            "load_grams": load_by_pallet.get(code, 0),
            "max_load_grams": _grams(pallet, "max_load_grams"),
            "headroom_grams": _grams(pallet, "max_load_grams") - load_by_pallet.get(code, 0),
            "utilisation_bp": ratio_bp(
                load_by_pallet.get(code, 0), _grams(pallet, "max_load_grams")
            ),
        }
        for code, pallet in sorted(pallets.items(), key=lambda item: _grams(item[1], "position"))
    ]
    return {
        "consignment": consignment["code"],
        **pick(consignment, "destination_country", "status"),
        "packs": pack_rows,
        "pallets": pallet_rows,
        "pack_count": len(pack_rows),
        "total_gross_grams": sum(int(str(row["gross_grams"])) for row in pack_rows),
        "total_net_grams": sum(int(str(row["net_grams"])) for row in pack_rows),
        "unaccounted_grams": sum(int(str(row["unaccounted_grams"])) for row in pack_rows),
        "sealed_packs": count_where(pack_rows, "status", ("sealed", "shipped")),
    }


def _pack_blockers(
    pack: Record, inspections: dict[str, Record], triggered_by_pack: dict[str, int]
) -> list[str]:
    label = f"pack {pack['pack_number']}"
    blockers = []
    if pack["status"] != "sealed":
        blockers.append(f"{label} is {pack['status']}, not sealed")
    latest = inspections.get(str(pack["code"]))
    if latest is None:
        blockers.append(f"{label} has no inspection")
    elif latest["result"] != "pass":
        blockers.append(f"{label} latest inspection failed")
    if triggered_by_pack.get(str(pack["code"])):
        blockers.append(f"{label} has a triggered temperature indicator")
    return blockers


def _readiness_row(
    consignment: Record,
    packs_by_consignment: dict[str, list[Record]],
    inspections: dict[str, Record],
    triggered_by_pack: dict[str, int],
) -> dict[str, object]:
    packs = packs_by_consignment.get(str(consignment["code"]), [])
    blockers = ["no live packs"] if not packs else []
    for pack in packs:
        blockers.extend(_pack_blockers(pack, inspections, triggered_by_pack))
    return {
        **pick(consignment, "code", "destination_country"),
        "live_packs": len(packs),
        "blockers": blockers,
        "ready": not blockers,
    }


def export_readiness(store: Store, today: date) -> dict[str, object]:
    """Blockers per prepared consignment, from batched scans."""
    consignments = store.all_records("export_consignment", filters={"status": "prepared"})
    packs_by_consignment = grouped_by(
        store.all_records("export_pack"),
        "consignment",
        where=lambda pack: pack["status"] in LIVE_PACK_STATUSES,
    )
    inspections = latest_by(
        [row for row in store.all_records("pack_inspection") if row["status"] == "recorded"],
        "pack",
        "inspected_on",
        "code",
    )
    triggered_by_pack: dict[str, int] = defaultdict(int)
    for indicator in store.all_records("temperature_indicator"):
        if indicator["status"] == "read" and int(str(indicator["triggered"] or 0)):
            triggered_by_pack[str(indicator["pack"])] += 1
    rows = [
        _readiness_row(consignment, packs_by_consignment, inspections, triggered_by_pack)
        for consignment in sorted(consignments, key=lambda row: str(row["code"]))
    ]
    export_readiness_figures: dict[str, object] = {
        "prepared_consignments": len(rows),
        "ready_consignments": sum(1 for row in rows if row["ready"]),
        "blocked_consignments": sum(1 for row in rows if not row["ready"]),
        "consignments": rows,
    }
    return as_of_report(today, **export_readiness_figures)


def pack_register(store: Store, period: str) -> dict[str, object]:
    """Packs closed in a period: weights, seals, inspection outcomes."""
    packs = period_rows(store, "export_pack", "packed_on", period)
    inspections = period_rows(store, "pack_inspection", "inspected_on", period)
    indicators = period_rows(store, "temperature_indicator", "read_on", period)
    pack_register_figures: dict[str, object] = {
        "packs": len(packs),
        "packs_by_status": count_by(packs, "status"),
        "gross_grams": sum(_grams(pack, "gross_grams") for pack in packs),
        "net_grams": sum(_grams(pack, "net_grams") for pack in packs),
        "sealed_with_seal_number": sum(
            1 for pack in packs if pack["status"] == "sealed" and pack.get("seal_number")
        ),
        "inspections": len(inspections),
        "inspections_by_result": count_by(inspections, "result"),
        "defects_found": sum(_grams(row, "defect_count") for row in inspections),
        "indicators_read": len(indicators),
        "indicators_triggered": sum(1 for row in indicators if int(str(row["triggered"] or 0))),
    }
    return period_report(period, **pack_register_figures)

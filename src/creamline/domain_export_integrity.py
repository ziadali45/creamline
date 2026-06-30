"""Export integrity: consignments, packs, freight, and customs agreed.

Export lanes state freight and lead by destination, readiness
states ship blockers, and pack reports state pack cohorts. None
agrees the whole period: whether shipped and prepared consignments
carry complete documents, whether manifest weight matches pack net
and pallet load, whether freight cost divides by manifest weight,
and whether customs duty paid matches the declared rate.
Exchange rate, buyer payment, and arrival condition are unrecorded.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_export_pack_sections import pack_cells
from creamline.domain_export_sections import consignment_cells, freight_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import int_field, period_bounds, previous_period

_EXPORT_BASIS = {
    "cohort": "consignments shipped in period plus prepared consignments; "
    "freight booked, customs declared, packs packed, pallets stacked in period",
    "documents": "health certificate, certificate of origin, invoice, and "
    "packing list verified per consignment",
    "manifest": "packed consignment lines times finished-lot unit weight and price",
    "packs": "gross is tare plus net; line weight against pack net; "
    "latest recorded inspection decides pack state",
    "pallets": "live pack gross stacked against rated pallet load",
    "freight": "cost per kilogram divides by manifest weight; transit departs to arrives",
    "customs": "expected duty is declared value times duty rate, floored; "
    "variance is duty paid minus expected",
    "previous": "shipped consignments, freight, customs, packs, and "
    "inspections derived the same way over the previous period",
    "gaps": "exchange rate, buyer payment, arrival condition, and carbon None",
}

_EXPORT_GAPS = {
    "exchange_rate_milli": None,
    "buyer_payment_cents": None,
    "arrival_condition": None,
    "carbon_grams": None,
}


def _export_headline(
    consignments: list[Record],
    freight: list[Record],
    customs: list[Record],
    packs: list[Record],
    inspections: list[Record],
    period: str,
) -> dict[str, int]:
    return {
        "shipped": len(in_period(consignments, "shipped_on", period)),
        "freight_bookings": len(in_period(freight, "booked_on", period)),
        "freight_cost_cents": sum(int_field(row, "freight_cost_cents")
                                  for row in in_period(freight, "booked_on", period)
                                  if row["status"] != "cancelled"),
        "customs_declarations": len(in_period(customs, "declared_on", period)),
        "packs": len(in_period(packs, "packed_on", period)),
        "inspections": sum(1 for row in in_period(inspections, "inspected_on", period)
                           if row["status"] == "recorded"),
        "inspection_fails": sum(1 for row in in_period(inspections, "inspected_on", period)
                                if row["status"] == "recorded" and row["result"] == "fail"),
    }  # fmt: skip


def export_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Consignment, document, pack, freight, and customs agreement."""
    export_start, export_end = period_bounds(period)
    consignments = store.all_records("export_consignment")
    documents = store.all_records("export_document")
    lines = store.all_records("consignment_line")
    lots = {str(row["code"]): row for row in store.all_records("finished_lot")}
    freight = store.all_records("freight_booking")
    customs = store.all_records("customs_declaration")
    packs = store.all_records("export_pack")
    pack_lines = store.all_records("pack_line")
    pallets = store.all_records("export_pallet")
    inspections = store.all_records("pack_inspection")
    indicators = store.all_records("temperature_indicator")
    headline = _export_headline(consignments, freight, customs, packs, inspections, period)
    previous = _export_headline(
        consignments, freight, customs, packs, inspections, previous_period(period)
    )
    consignment_section = consignment_cells(
        consignments, documents, lines, lots, export_start, export_end
    )
    by_consignment = consignment_section["by_consignment"]
    manifest_weight = {}
    if isinstance(by_consignment, dict):
        manifest_weight = {
            str(code): int(str(row["weight_grams"]))
            for code, row in by_consignment.items()
            if isinstance(row, dict)
        }
    freight_section = freight_cells(freight, customs, manifest_weight, export_start, export_end)
    pack_section = pack_cells(
        packs,
        pack_lines,
        pallets,
        inspections,
        indicators,
        manifest_weight,
        export_start,
        export_end,
    )
    export_sections: dict[str, object] = {
        "consignments": consignment_section,
        "freight": freight_section,
        "packs": pack_section,
        "cycle": {
            "shipped_in_period": consignment_section["shipped_in_period"],
            "prepared": consignment_section["prepared"],
            "document_complete_bp": consignment_section["document_complete_bp"],
            "manifest_weight_grams": consignment_section["manifest_weight_grams"],
            "pack_net_vs_manifest_grams": pack_section["pack_net_vs_manifest_grams"],
            "freight_cost_cents": freight_section["freight_cost_cents"],
            "duty_variance_cents": freight_section["duty_variance_cents"],
            "triggered_packs": pack_section["triggered_packs"],
            "packs_latest_fail": pack_section["packs_latest_fail"],
        },
        "previous": previous_section(
            period,
            previous,
            shipped_delta=headline["shipped"] - previous["shipped"],
            freight_cost_delta=headline["freight_cost_cents"] - previous["freight_cost_cents"],
        ),
    }
    return analytics_report(period, _EXPORT_BASIS, export_sections, gaps=dict(_EXPORT_GAPS))

"""Consignment, document, manifest, freight, and customs cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_visitors import REQUIRED_EXPORT_DOCUMENTS
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field


def export_day(row: Record, field: str) -> date | None:
    return date_of(row.get(field))


def _in_period(row: Record, field: str, start: date, end: date) -> bool:
    day = export_day(row, field)
    return day is not None and start <= day <= end


def consignment_cells(
    consignments: list[Record],
    documents: list[Record],
    lines: list[Record],
    lots: dict[str, Record],
    start: date,
    end: date,
) -> dict[str, object]:
    shipped = [row for row in consignments if _in_period(row, "shipped_on", start, end)]
    prepared = [row for row in consignments if row["status"] == "prepared"]
    cohort = {str(row["code"]): row for row in shipped + prepared}
    documents_by = grouped_by(documents, "consignment")
    lines_by = grouped_by([row for row in lines if row["status"] == "packed"], "consignment")
    rows: dict[str, dict[str, object]] = {}
    for code, consignment in sorted(cohort.items()):
        own_documents = documents_by.get(code, [])
        verified = {str(row["kind"]) for row in own_documents if row["status"] == "verified"}
        missing = [kind for kind in REQUIRED_EXPORT_DOCUMENTS if kind not in verified]
        own_lines = lines_by.get(code, [])
        units = total_of(own_lines, "units")
        weight = sum(
            int_field(row, "units")
            * int_field(lots.get(str(row["finished_lot"]), {}), "unit_weight_grams")
            for row in own_lines
        )
        value = sum(
            int_field(row, "units")
            * int_field(lots.get(str(row["finished_lot"]), {}), "unit_price_cents")
            for row in own_lines
        )
        rows[code] = {
            "customer": str(consignment["customer"]),
            "destination_country": str(consignment["destination_country"]),
            "status": str(consignment["status"]), "shipped_on": consignment.get("shipped_on"),
            "carrier": consignment.get("carrier"),
            "customs_reference": consignment.get("customs_reference"),
            "documents": len(own_documents), "verified_kinds": sorted(verified),
            "missing_documents": missing, "document_complete": not missing,
            "lines": len(own_lines), "units": units, "weight_grams": weight,
            "value_cents": value,
            "lots": sorted({str(row["finished_lot"]) for row in own_lines}),
        }  # fmt: skip
    period_documents = [row for row in documents if _in_period(row, "issued_on", start, end)]
    packed_lines = [
        row for row in lines if row["status"] == "packed" and str(row["consignment"]) in cohort
    ]
    lot_rows: dict[str, dict[str, object]] = {}
    for lot_code, own_lines in sorted(grouped_by(packed_lines, "finished_lot").items()):
        lot = lots.get(lot_code, {})
        packed_units = total_of(own_lines, "units")
        lot_rows[lot_code] = {
            "product_name": lot.get("product_name"), "lot_units": int_field(lot, "units"),
            "packed_units": packed_units,
            "packed_bp": ratio_bp_or_none(packed_units, int_field(lot, "units")),
            "weight_grams": packed_units * int_field(lot, "unit_weight_grams"),
            "value_cents": packed_units * int_field(lot, "unit_price_cents"),
            "expires_on": lot.get("expires_on"), "status": lot.get("status"),
            "consignments": sorted({str(row["consignment"]) for row in own_lines}),
        }  # fmt: skip
    complete = [code for code, row in rows.items() if row["document_complete"]]
    destination_rows: dict[str, object] = {}
    for destination, own in sorted(
        grouped_by(list(cohort.values()), "destination_country").items()
    ):
        own_rows = [rows[str(row["code"])] for row in own]
        destination_rows[destination] = {
            "consignments": len(own), "by_status": count_by(own, "status"),
            "units": sum(int(str(row["units"])) for row in own_rows),
            "weight_grams": sum(int(str(row["weight_grams"])) for row in own_rows),
            "value_cents": sum(int(str(row["value_cents"])) for row in own_rows),
            "document_complete": sum(1 for row in own_rows if row["document_complete"]),
            "customers": sorted({str(row["customer"]) for row in own}),
            "carriers": sorted({str(row["carrier"]) for row in own if row.get("carrier")}),
        }  # fmt: skip
    customer_rows: dict[str, object] = {}
    for customer, own in sorted(grouped_by(list(cohort.values()), "customer").items()):
        own_rows = [rows[str(row["code"])] for row in own]
        customer_rows[customer] = {
            "consignments": len(own), "by_status": count_by(own, "status"),
            "destinations": sorted({str(row["destination_country"]) for row in own}),
            "units": sum(int(str(row["units"])) for row in own_rows),
            "weight_grams": sum(int(str(row["weight_grams"])) for row in own_rows),
            "value_cents": sum(int(str(row["value_cents"])) for row in own_rows),
            "document_complete": sum(1 for row in own_rows if row["document_complete"]),
            "missing_document_consignments": sorted(
                str(row["code"]) for row in own
                if rows[str(row["code"])]["missing_documents"]),
        }  # fmt: skip
    return {
        "consignments": len(consignments), "shipped_in_period": len(shipped),
        "prepared": len(prepared), "cohort": len(cohort),
        "by_status": count_by(consignments, "status"),
        "shipped_by_destination": count_by(shipped, "destination_country"),
        "prepared_by_destination": count_by(prepared, "destination_country"),
        "carriers": sorted({str(row["carrier"]) for row in shipped if row.get("carrier")}),
        "without_customs_reference": sorted(
            code for code, row in rows.items() if not row["customs_reference"]),
        "documents_issued_in_period": len(period_documents),
        "documents_by_kind": count_by(period_documents, "kind"),
        "documents_by_status": count_by(period_documents, "status"),
        "document_complete": sorted(complete),
        "document_complete_bp": ratio_bp_or_none(len(complete), len(cohort)),
        "missing_document_consignments": sorted(
            code for code, row in rows.items() if row["missing_documents"]),
        "manifest_lines": len(packed_lines), "manifest_units": total_of(packed_lines, "units"),
        "manifest_weight_grams": sum(int(str(row["weight_grams"])) for row in rows.values()),
        "manifest_value_cents": sum(int(str(row["value_cents"])) for row in rows.values()),
        "by_consignment": rows, "by_lot": lot_rows,
        "by_destination": destination_rows, "by_customer": customer_rows,
    }  # fmt: skip


def freight_cells(
    freight: list[Record],
    customs: list[Record],
    manifest_weight: dict[str, int],
    start: date,
    end: date,
) -> dict[str, object]:
    period_freight = [row for row in freight if _in_period(row, "booked_on", start, end)]
    live_freight = [row for row in period_freight if row["status"] != "cancelled"]
    period_customs = [row for row in customs if _in_period(row, "declared_on", start, end)]
    by_carrier: dict[str, object] = {}
    for carrier, rows in sorted(grouped_by(live_freight, "carrier").items()):
        by_carrier[carrier] = {
            "bookings": len(rows), "by_mode": count_by(rows, "mode"),
            "freight_cost_cents": total_of(rows, "freight_cost_cents"),
            "insurance_cents": total_of(rows, "insurance_cents"),
            "lead_days": distribution(((export_day(row, "arrives_on") or end)
                                       - (export_day(row, "departs_on") or start)).days
                                      for row in rows if row.get("arrives_on")),
        }  # fmt: skip
    freight_rows: dict[str, dict[str, object]] = {}
    for row in sorted(live_freight, key=lambda item: str(item["code"])):
        weight = manifest_weight.get(str(row["consignment"]), 0)
        departs, arrives = export_day(row, "departs_on"), export_day(row, "arrives_on")
        freight_rows[str(row["code"])] = {
            "consignment": str(row["consignment"]), "carrier": str(row["carrier"]),
            "mode": str(row["mode"]), "status": str(row["status"]),
            "booked_on": str(row["booked_on"]), "departs_on": str(row["departs_on"]),
            "arrives_on": row.get("arrives_on"),
            "booking_lead_days": ((departs - (export_day(row, "booked_on") or start)).days
                                  if departs else None),
            "transit_days": (arrives - departs).days if departs and arrives else None,
            "freight_cost_cents": int_field(row, "freight_cost_cents"),
            "insurance_cents": int_field(row, "insurance_cents"),
            "manifest_weight_grams": weight,
            "cost_per_kg_cents": (int_field(row, "freight_cost_cents") * 1000 // weight
                                  if weight else None),
        }  # fmt: skip
    customs_rows: dict[str, dict[str, object]] = {}
    for row in sorted(period_customs, key=lambda item: str(item["code"])):
        expected = int_field(row, "customs_value_cents") * int_field(row, "duty_bp") // 10_000
        customs_rows[str(row["code"])] = {
            "consignment": str(row["consignment"]), "status": str(row["status"]),
            "declared_on": str(row["declared_on"]),
            "customs_value_cents": int_field(row, "customs_value_cents"),
            "duty_bp": int_field(row, "duty_bp"), "expected_duty_cents": expected,
            "duty_paid_cents": int_field(row, "duty_paid_cents"),
            "duty_variance_cents": int_field(row, "duty_paid_cents") - expected,
        }  # fmt: skip
    expected_total = sum(int(str(row["expected_duty_cents"])) for row in customs_rows.values())
    return {
        "freight_bookings": len(period_freight), "live_freight": len(live_freight),
        "freight_by_status": count_by(period_freight, "status"),
        "freight_by_mode": count_by(live_freight, "mode"),
        "freight_cost_cents": total_of(live_freight, "freight_cost_cents"),
        "insurance_cents": total_of(live_freight, "insurance_cents"),
        "transit_days": distribution(
            int(str(row["transit_days"])) for row in freight_rows.values()
            if row["transit_days"] is not None),
        "cost_per_kg_cents": distribution(
            int(str(row["cost_per_kg_cents"])) for row in freight_rows.values()
            if row["cost_per_kg_cents"] is not None),
        "by_carrier": by_carrier, "by_booking": freight_rows,
        "customs_declarations": len(period_customs),
        "customs_by_status": count_by(period_customs, "status"),
        "customs_value_cents": total_of(period_customs, "customs_value_cents"),
        "expected_duty_cents": expected_total,
        "duty_paid_cents": total_of(period_customs, "duty_paid_cents"),
        "duty_variance_cents": total_of(period_customs, "duty_paid_cents") - expected_total,
        "held_declarations": sorted(str(row["code"]) for row in period_customs
                                    if row["status"] == "held"),
        "by_declaration": customs_rows,
    }  # fmt: skip

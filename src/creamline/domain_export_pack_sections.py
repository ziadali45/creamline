"""Pack, pallet, inspection, and indicator cells for export integrity."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_export_sections import export_day
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import int_field


def _in_period(row: Record, field: str, start: date, end: date) -> bool:
    day = export_day(row, field)
    return day is not None and start <= day <= end


def pack_cells(
    packs: list[Record],
    pack_lines: list[Record],
    pallets: list[Record],
    inspections: list[Record],
    indicators: list[Record],
    manifest_weight: dict[str, int],
    start: date,
    end: date,
) -> dict[str, object]:
    period_packs = [row for row in packs if _in_period(row, "packed_on", start, end)]
    live_packs = [row for row in period_packs if row["status"] != "opened"]
    lines_by_pack = grouped_by([row for row in pack_lines if row["status"] == "packed"], "pack")
    inspections_by_pack = grouped_by(
        [row for row in inspections if row["status"] == "recorded"], "pack"
    )
    indicators_by_pack = grouped_by(indicators, "pack")
    pack_rows: dict[str, dict[str, object]] = {}
    for row in sorted(period_packs, key=lambda item: str(item["code"])):
        code = str(row["code"])
        own_lines = lines_by_pack.get(code, [])
        line_weight = sum(
            int_field(line, "units") * int_field(line, "unit_weight_grams") for line in own_lines
        )
        own_inspections = sorted(
            inspections_by_pack.get(code, []),
            key=lambda item: (str(item["inspected_on"]), str(item["code"])),
        )
        latest = own_inspections[-1] if own_inspections else None
        own_indicators = indicators_by_pack.get(code, [])
        pack_rows[code] = {
            "consignment": str(row["consignment"]), "pack_number": str(row["pack_number"]),
            "status": str(row["status"]), "packed_on": str(row["packed_on"]),
            "gross_grams": int_field(row, "gross_grams"),
            "tare_grams": int_field(row, "tare_grams"),
            "net_grams": int_field(row, "net_grams"),
            "weight_identity_ok": (int_field(row, "gross_grams")
                                   == int_field(row, "tare_grams") + int_field(row, "net_grams")),
            "seal_number": row.get("seal_number"), "pallet": row.get("pallet"),
            "lines": len(own_lines), "line_units": total_of(own_lines, "units"),
            "line_weight_grams": line_weight,
            "net_fill_bp": ratio_bp_or_none(line_weight, int_field(row, "net_grams")),
            "inspections": len(own_inspections),
            "latest_inspection": str(latest["result"]) if latest is not None else None,
            "defect_count": total_of(own_inspections, "defect_count"),
            "indicators": len(own_indicators),
            "triggered_indicators": sum(1 for item in own_indicators
                                        if item["status"] == "read"
                                        and int_field(item, "triggered")),
        }  # fmt: skip
    period_pallets = [row for row in pallets if _in_period(row, "stacked_on", start, end)]
    packs_by_pallet = grouped_by(
        [row for row in packs if row["status"] in ("packed", "sealed", "opened", "shipped")],
        "pallet",
    )
    pallet_rows: dict[str, dict[str, object]] = {}
    for row in sorted(period_pallets, key=lambda item: str(item["code"])):
        stacked = packs_by_pallet.get(str(row["code"]), [])
        load = total_of(stacked, "gross_grams")
        pallet_rows[str(row["code"])] = {
            "consignment": str(row["consignment"]), "position": int_field(row, "position"),
            "status": str(row["status"]), "stacked_on": str(row["stacked_on"]),
            "packs": len(stacked), "load_grams": load,
            "max_load_grams": int_field(row, "max_load_grams"),
            "load_bp": ratio_bp_or_none(load, int_field(row, "max_load_grams")),
            "headroom_grams": int_field(row, "max_load_grams") - load,
        }  # fmt: skip
    period_inspections = [
        row
        for row in inspections
        if row["status"] == "recorded" and _in_period(row, "inspected_on", start, end)
    ]
    period_indicators = [row for row in indicators if _in_period(row, "read_on", start, end)]
    net_by_consignment: dict[str, int] = {}
    for row in live_packs:
        code = str(row["consignment"])
        net_by_consignment[code] = net_by_consignment.get(code, 0) + int_field(row, "net_grams")
    return {
        "packs": len(period_packs), "packs_by_status": count_by(period_packs, "status"),
        "gross_grams": total_of(period_packs, "gross_grams"),
        "net_grams": total_of(period_packs, "net_grams"),
        "tare_grams": total_of(period_packs, "tare_grams"),
        "unsealed_packs": sorted(str(row["code"]) for row in period_packs
                                 if row["status"] in ("packed", "opened")),
        "without_seal_number": sorted(str(row["code"]) for row in period_packs
                                      if not str(row.get("seal_number") or "").strip()),
        "pack_lines": sum(int(str(row["lines"])) for row in pack_rows.values()),
        "line_weight_grams": sum(int(str(row["line_weight_grams"]))
                                 for row in pack_rows.values()),
        "net_fill_bp": distribution(int(str(row["net_fill_bp"])) for row in pack_rows.values()
                                    if row["net_fill_bp"] is not None),
        "manifest_weight_grams": sum(manifest_weight.values()),
        "pack_net_vs_manifest_grams": sum(net_by_consignment.values())
        - sum(manifest_weight.get(code, 0) for code in net_by_consignment),
        "pallets": len(period_pallets), "pallets_by_status": count_by(period_pallets, "status"),
        "pallet_load_bp": distribution(int(str(row["load_bp"])) for row in pallet_rows.values()
                                       if row["load_bp"] is not None),
        "overloaded_pallets": sorted(code for code, row in pallet_rows.items()
                                     if int(str(row["load_grams"]))
                                     > int(str(row["max_load_grams"]))),
        "inspections": len(period_inspections),
        "inspections_by_result": count_by(period_inspections, "result"),
        "inspection_pass_bp": ratio_bp_or_none(
            sum(1 for row in period_inspections if row["result"] == "pass"),
            len(period_inspections)),
        "defect_count": total_of(period_inspections, "defect_count"),
        "packs_latest_fail": sorted(code for code, row in pack_rows.items()
                                    if row["latest_inspection"] == "fail"),
        "packs_without_inspection": sorted(code for code, row in pack_rows.items()
                                           if row["latest_inspection"] is None),
        "indicators_read": len(period_indicators),
        "indicators_triggered": sum(1 for row in period_indicators
                                    if int_field(row, "triggered")),
        "triggered_packs": sorted(code for code, row in pack_rows.items()
                                  if int(str(row["triggered_indicators"]))),
        "by_pack": pack_rows, "by_pallet": pallet_rows,
    }  # fmt: skip

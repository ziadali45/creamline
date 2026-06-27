"""Proficiency, instrument, calibration, and retained cells."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_lab_sections import lab_day
from creamline.domain_quality_lab import Z_ACTION_MILLI, Z_QUESTIONABLE_MILLI
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import int_field


def proficiency_cells(results: list[Record], start: date, end: date) -> dict[str, object]:
    period_results = [
        row
        for row in results
        if row["status"] == "recorded" and start <= lab_day(row, "round_on") <= end
    ]
    questionable = [
        row
        for row in period_results
        if Z_QUESTIONABLE_MILLI < abs(int_field(row, "z_score_milli")) <= Z_ACTION_MILLI
    ]
    action = [
        row for row in period_results if abs(int_field(row, "z_score_milli")) > Z_ACTION_MILLI
    ]
    by_analyte: dict[str, object] = {}
    for analyte, rows in sorted(grouped_by(period_results, "analyte").items()):
        by_analyte[analyte] = {
            "results": len(rows),
            "z_score_milli": distribution(int_field(row, "z_score_milli") for row in rows),
            "bias_milli": distribution(int_field(row, "measured_milli")
                                       - int_field(row, "assigned_milli") for row in rows),
            "questionable": sum(1 for row in rows
                                if Z_QUESTIONABLE_MILLI < abs(int_field(row, "z_score_milli"))
                                <= Z_ACTION_MILLI),
            "action": sum(1 for row in rows
                          if abs(int_field(row, "z_score_milli")) > Z_ACTION_MILLI),
        }  # fmt: skip
    return {
        "results": len(period_results), "schemes": sorted({str(row["scheme"])
                                                           for row in period_results}),
        "z_score_milli": distribution(int_field(row, "z_score_milli") for row in period_results),
        "absolute_z_milli": distribution(abs(int_field(row, "z_score_milli"))
                                         for row in period_results),
        "bias_milli": distribution(int_field(row, "measured_milli")
                                   - int_field(row, "assigned_milli") for row in period_results),
        "questionable_codes": sorted(str(row["code"]) for row in questionable),
        "action_codes": sorted(str(row["code"]) for row in action),
        "satisfactory_bp": ratio_bp_or_none(
            len(period_results) - len(questionable) - len(action), len(period_results)),
        "by_analyte": by_analyte,
    }  # fmt: skip


def instrument_cells(checks: list[Record], start: date, end: date) -> dict[str, object]:
    period_checks = [
        row
        for row in checks
        if row["status"] == "recorded" and start <= lab_day(row, "checked_on") <= end
    ]

    def deviation(row: Record) -> int:
        return int_field(row, "reading_milli") - int_field(row, "reference_milli")

    failed = [
        row for row in period_checks if abs(deviation(row)) > int_field(row, "tolerance_milli")
    ]
    by_instrument: dict[str, object] = {}
    for instrument, rows in sorted(grouped_by(period_checks, "instrument").items()):
        ordered = sorted(rows, key=lambda row: (str(row["checked_on"]), str(row["code"])))
        first, latest = ordered[0], ordered[-1]
        instrument_failed = [
            row for row in rows if abs(deviation(row)) > int_field(row, "tolerance_milli")
        ]
        by_instrument[instrument] = {
            "checks": len(rows), "failed": len(instrument_failed),
            "pass_bp": ratio_bp_or_none(len(rows) - len(instrument_failed), len(rows)),
            "deviation_milli": distribution(deviation(row) for row in rows),
            "tolerance_use_bp": distribution(
                abs(deviation(row)) * 10_000 // int_field(row, "tolerance_milli")
                for row in rows if int_field(row, "tolerance_milli")),
            "first_deviation_milli": deviation(first),
            "latest_deviation_milli": deviation(latest),
            "drift_change_milli": deviation(latest) - deviation(first),
            "latest_checked_on": str(latest["checked_on"]),
            "checkers": sorted({str(row["checked_by"]) for row in rows if row.get("checked_by")}),
        }  # fmt: skip
    return {
        "checks": len(period_checks), "failed": len(failed),
        "pass_bp": ratio_bp_or_none(len(period_checks) - len(failed), len(period_checks)),
        "failed_codes": sorted(str(row["code"]) for row in failed),
        "deviation_milli": distribution(deviation(row) for row in period_checks),
        "instruments": sorted(by_instrument),
        "repeat_failure_instruments": sorted(
            name for name, row in by_instrument.items()
            if int(str(row["failed"])) >= 2),  # type: ignore[index]
        "by_instrument": by_instrument,
    }  # fmt: skip


def calibration_cells(
    equipment: list[Record], records: list[Record], start: date, end: date
) -> dict[str, object]:
    period_records = [
        row
        for row in records
        if row["status"] == "recorded" and start <= lab_day(row, "calibrated_on") <= end
    ]
    history = grouped_by([row for row in records if row["status"] == "recorded"], "equipment")
    register = [row for row in equipment if row["status"] != "retired"]
    states: dict[str, str] = {}
    equipment_rows: dict[str, object] = {}
    for item in sorted(register, key=lambda row: str(row["code"])):
        code = str(item["code"])
        past = [row for row in history.get(code, []) if lab_day(row, "calibrated_on") <= end]
        latest = (
            sorted(past, key=lambda row: (str(row["calibrated_on"]), str(row["code"])))[-1]
            if past
            else None
        )
        if latest is None:
            state = "never"
        elif latest["result"] == "fail":
            state = "failed"
        elif lab_day(latest, "due_on") < end:
            state = "expired"
        else:
            state = "covered"
        states[code] = state
        equipment_rows[code] = {
            "name": str(item["name"]), "kind": str(item["kind"]), "status": str(item["status"]),
            "state": state,
            "latest_result": str(latest["result"]) if latest is not None else None,
            "latest_on": str(latest["calibrated_on"]) if latest is not None else None,
            "due_on": str(latest["due_on"]) if latest is not None else None,
            "days_left_at_period_end": ((lab_day(latest, "due_on") - end).days
                                        if latest is not None else None),
            "records_in_period": sum(1 for row in period_records
                                     if str(row["equipment"]) == code),
        }  # fmt: skip
    covered = sum(1 for state in states.values() if state == "covered")
    return {
        "equipment": len(equipment), "register_equipment": len(register),
        "records": len(period_records), "records_by_result": count_by(period_records, "result"),
        "pass_bp": ratio_bp_or_none(
            sum(1 for row in period_records if row["result"] == "pass"), len(period_records)),
        "interval_days": distribution((lab_day(row, "due_on")
                                       - lab_day(row, "calibrated_on")).days
                                      for row in period_records),
        "providers": sorted({str(row["provider"]) for row in period_records
                             if row.get("provider")}),
        "missing_certificates": sorted(
            str(row["code"]) for row in period_records
            if not str(row.get("certificate_reference") or "").strip()),
        "covered": covered, "cover_bp": ratio_bp_or_none(covered, len(register)),
        "expired_equipment": sorted(code for code, state in states.items() if state == "expired"),
        "failed_equipment": sorted(code for code, state in states.items() if state == "failed"),
        "never_calibrated": sorted(code for code, state in states.items() if state == "never"),
        "by_equipment": equipment_rows,
    }  # fmt: skip


def retained_cells(
    samples: list[Record], lots: dict[str, Record], start: date, end: date
) -> dict[str, object]:
    period_samples = [row for row in samples if start <= lab_day(row, "sampled_on") <= end]
    stored = [row for row in samples if row["status"] == "stored"]
    overdue = [row for row in stored if lab_day(row, "retain_until") < end]
    rows: dict[str, object] = {}
    for row in sorted(period_samples, key=lambda item: str(item["code"])):
        lot = lots.get(str(row["finished_lot"]), {})
        lot_grams = int_field(lot, "units") * int_field(lot, "unit_weight_grams")
        rows[str(row["code"])] = {
            "finished_lot": str(row["finished_lot"]), "sampled_on": str(row["sampled_on"]),
            "quantity_grams": int_field(row, "quantity_grams"),
            "lot_grams": lot_grams,
            "lot_share_bp": ratio_bp_or_none(int_field(row, "quantity_grams"), lot_grams),
            "storage_location": str(row["storage_location"]),
            "retain_until": str(row["retain_until"]), "status": str(row["status"]),
            "retention_days": (lab_day(row, "retain_until") - lab_day(row, "sampled_on")).days,
        }  # fmt: skip
    return {
        "samples": len(period_samples), "samples_by_status": count_by(period_samples, "status"),
        "quantity_grams": total_of(period_samples, "quantity_grams"),
        "stored_at_period_end": len(stored),
        "overdue_disposal": sorted(str(row["code"]) for row in overdue),
        "retention_days": distribution((lab_day(row, "retain_until")
                                        - lab_day(row, "sampled_on")).days
                                       for row in period_samples),
        "by_location": count_by(period_samples, "storage_location"),
        "lots": sorted({str(row["finished_lot"]) for row in period_samples}),
        "by_sample": rows,
    }  # fmt: skip

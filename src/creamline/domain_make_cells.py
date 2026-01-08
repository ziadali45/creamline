"""Make-process cells: step, maker, style, vat, and weekday figures.

The joined step rows come from ``domain_make_analytics``: each make
step carrying its sheet's maker and its batch's style, vat, and start
date, so every cell here is a pure grouping of held rows. Every cell
states the same core figures -- batches touched, steps by status
with shares, planned against actual minutes on done steps, and
temperature coverage -- then its own family figures. Skipped and
pending steps sit beside in their own counts, never inside the
timing totals. Temperature and pH means cover only steps that
recorded them, with coverage stated beside.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.summaries import (
    cells_of,
    count_where,
    distribution,
    grouped_by,
    ratio_bp_or_none,
    total_of,
)
from creamline.units import WEEKDAYS, date_of, mean_of
from creamline.units import int_field as _n

Joined = Record


def done_steps(rows: list[Joined]) -> list[Joined]:
    """Done steps only: the timing cohort, skipped/pending beside."""
    return [row for row in rows if row["status"] == "done"]


def timing_counts(rows: list[Joined]) -> dict[str, object]:
    """Planned/actual/overrun minutes over done steps in one group."""
    done = done_steps(rows)
    planned = total_of(done, "planned_minutes")
    actual = total_of(done, "actual_minutes")
    return {
        "planned_minutes": planned,
        "actual_minutes": actual,
        "overrun_minutes": actual - planned,
        "overrun_bp": ratio_bp_or_none(actual - planned, planned),
    }


def _reading(rows: list[Joined], field: str, label: str) -> dict[str, object]:
    """Coverage and mean for one optional step reading (temp or pH)."""
    stated = [_n(row, field) for row in rows if row.get(field) is not None]
    return {
        f"{label}_recorded": len(stated),
        f"{label}_coverage_bp": ratio_bp_or_none(len(stated), len(rows)),
        f"{label}_mean": mean_of(stated),
    }


def _counts(group: list[Joined]) -> dict[str, object]:
    """Core cell figures every grouping states, one home."""
    done = count_where(group, "status", "done")
    skipped = count_where(group, "status", "skipped")
    return {
        "batches": len({str(row["batch"]) for row in group}),
        "steps": len(group),
        "done": done,
        "skipped": skipped,
        "pending": count_where(group, "status", "pending"),
        "done_share_bp": ratio_bp_or_none(done, len(group)),
        "skipped_share_bp": ratio_bp_or_none(skipped, len(group)),
        **timing_counts(group),
        **_reading(group, "temperature_mdeg", "temperature_mdeg"),
    }


def step_cells(joined: list[Joined], sheet_count: int) -> dict[str, dict[str, object]]:
    """One cell per canonical step name recorded in the cohort."""

    def cell(group: list[Joined]) -> dict[str, object]:
        sheets_recording = len({str(row["sheet"]) for row in group})
        return {
            **_counts(group),
            "sheets_recording": sheets_recording,
            "sheets_missing": sheet_count - sheets_recording,
            **_reading(group, "ph_milli", "ph_milli"),
            "sequence_positions": distribution(_n(row, "sequence") for row in group),
        }

    return cells_of(grouped_by(joined, "step_name"), cell)


def maker_cells(joined: list[Joined], sheets: list[Joined]) -> dict[str, dict[str, object]]:
    """One cell per sheet maker: sheets, verification, step timing."""
    sheets_by_maker = grouped_by(sheets, "maker")

    def cell(group: list[Joined]) -> dict[str, object]:
        own_sheets = sheets_by_maker.get(str(group[0]["maker"]), [])
        verified = count_where(own_sheets, "status", "verified")
        actuals = [_n(row, "actual_minutes") for row in done_steps(group)]
        return {
            **_counts(group),
            "sheets": len(own_sheets),
            "sheets_verified": verified,
            "verified_share_bp": ratio_bp_or_none(verified, len(own_sheets)),
            "mean_actual_minutes": mean_of(actuals),
        }

    return cells_of(grouped_by(joined, "maker"), cell)


def style_cells(joined: list[Joined]) -> dict[str, dict[str, object]]:
    """One cell per cheese style on the cohort batches."""

    def cell(group: list[Joined]) -> dict[str, object]:
        sheets = len({str(row["sheet"]) for row in group})
        return {**_counts(group), "sheets": sheets}

    return cells_of(grouped_by(joined, "style"), cell)


def vat_cells(joined: list[Joined]) -> dict[str, dict[str, object]]:
    """One cell per cheese vat the cohort batches ran in."""
    return cells_of(grouped_by(joined, "vat"), _counts)


def weekday_cells(joined: list[Joined]) -> dict[str, dict[str, object]]:
    """Steps grouped by the weekday their batch started."""

    def weekday(row: Joined) -> str:
        day = date_of(row["started_on"])
        return WEEKDAYS[day.weekday()] if day else "undated"

    return cells_of(grouped_by(joined, weekday), _counts)

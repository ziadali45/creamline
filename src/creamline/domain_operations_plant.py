"""Plant rules: CIP chemical dosing, downtime, boiler house logs.

A chemical dose is judged on achieved concentration — lot strength
times dosed volume over solution volume — inside a ten percent
band around target, because a CIP cycle at half strength is a
cleaning failure recorded as success. Lots draw down cumulatively
and deplete at exactly zero. Downtime is one open stoppage per
item with exact minute durations. Boiler logs record facts;
reports flag the operating bands.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import as_of_report, period_report, period_rows, pick, sum_by
from creamline.units import date_of, minutes_of_day

BOILER_PRESSURE_MIN_KPA = 400
BOILER_PRESSURE_MAX_KPA = 1000
BOILER_LEVEL_MIN_BP = 3000
BOILER_LEVEL_MAX_BP = 8000
EXPIRY_WARNING_DAYS = 30


def _lot_drawn(store: Store, lot_code: str) -> int:
    return store.sum_column(
        "chemical_dose", "dosed_ml", filters={"chemical_lot": lot_code, "status": "recorded"}
    )


def achieved_concentration_bp(lot: Record, dosed_ml: int, solution_volume_ml: int) -> int:
    """Solution strength from lot strength and dilution, exact integer."""
    if solution_volume_ml <= 0:
        return 0
    return int(lot["concentration_bp"] or 0) * dosed_ml // solution_volume_ml


def _chemical_lot_validate(store: Store, values: Record, existing: Record | None) -> None:
    received = date_of(values.get("received_on"))
    expires = date_of(values.get("expires_on"))
    if received is not None and expires is not None and expires <= received:
        raise conflict(
            "chemical_expiry_not_after_receipt",
            f"chemical lot expires {expires}, received {received}",
        )


def _dose_validate(store: Store, values: Record) -> None:
    lot = store.find("cip_chemical_lot", str(values.get("chemical_lot")))
    if lot is None:
        return
    require_status(lot, "active", "chemical_lot_not_active")
    dosed = int(values.get("dosed_ml") or 0)
    solution = int(values.get("solution_volume_ml") or 0)
    target = int(values.get("target_concentration_bp") or 0)
    achieved = achieved_concentration_bp(lot, dosed, solution)
    if achieved * 10 < target * 9 or achieved * 10 > target * 11:
        raise conflict(
            "dose_concentration_out_of_band",
            f"achieved concentration {achieved}bp is outside ten percent "
            f"of target {target}bp; adjust the dose or the solution volume",
        )
    already = _lot_drawn(store, str(lot["code"]))
    quantity = int(lot["quantity_ml"] or 0)
    if already + dosed > quantity:
        raise conflict(
            "dose_exceeds_lot",
            f"chemical lot {lot['code']!r} holds {quantity}ml, {already}ml "
            f"already dosed, this dose adds {dosed}ml",
        )


def _dose_after_create(store: Store, record: Record, actor: str) -> None:
    lot = store.get("cip_chemical_lot", str(record["chemical_lot"]))
    if lot["status"] == "active" and _lot_drawn(store, str(lot["code"])) >= int(
        lot["quantity_ml"] or 0
    ):
        store.transition("cip_chemical_lot", str(lot["code"]), "depleted", actor)


def _dose_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "void":
        return
    lot = store.find("cip_chemical_lot", str(record["chemical_lot"]))
    if lot is not None and lot["status"] == "depleted":
        store.transition("cip_chemical_lot", str(lot["code"]), "active", actor)


def _lot_row(lot: Record, drawn_ml: int, today: date) -> dict[str, object]:
    expires = date_of(lot["expires_on"]) or today
    row: dict[str, object] = {**pick(lot, "code", "chemical", "status", "expires_on")}
    row.update(quantity_ml=lot["quantity_ml"], remaining_ml=int(lot["quantity_ml"] or 0) - drawn_ml)
    row.update(
        expired=expires < today,
        expiring_soon=today <= expires <= today + timedelta(days=EXPIRY_WARNING_DAYS),
    )
    return row


def chemical_stock_report(store: Store, today: date) -> dict[str, object]:
    """Remaining chemical per active lot, expiry warnings first.

    Doses are scanned once and totalled by lot in memory; the
    report never queries per lot.
    """
    drawn = sum_by(
        (dose for dose in store.all_records("chemical_dose") if dose["status"] == "recorded"),
        "chemical_lot",
        "dosed_ml",
    )
    lots = [
        lot
        for lot in store.all_records("cip_chemical_lot")
        if lot["status"] in ("active", "quarantined")
    ]
    rows = [_lot_row(lot, drawn.get(str(lot["code"]), 0), today) for lot in lots]
    rows.sort(key=lambda row: (str(row["expires_on"]), str(row["code"])))
    active = [row for row in rows if row["status"] == "active"]
    chemical_stock_report_figures: dict[str, object] = {
        "lots": rows,
        "lot_count": len(rows),
        "remaining_by_chemical_ml": sum_by(active, "chemical", "remaining_ml"),
        "expiring_soon": [row["code"] for row in rows if row["expiring_soon"]],
        "expired": [row["code"] for row in rows if row["expired"]],
    }
    return as_of_report(today, **chemical_stock_report_figures)


def _downtime_span(record: Record) -> tuple[date, int, date, int] | None:
    started_on = date_of(record.get("started_on"))
    ended_on = date_of(record.get("ended_on"))
    if started_on is None or ended_on is None or not record.get("ended_at"):
        return None
    return (
        started_on,
        minutes_of_day(record.get("started_at"), "started_at"),
        ended_on,
        minutes_of_day(record.get("ended_at"), "ended_at"),
    )


def downtime_minutes(record: Record) -> int | None:
    """Exact stoppage duration in minutes, None while still open."""
    span = _downtime_span(record)
    if span is None:
        return None
    started_on, started_at, ended_on, ended_at = span
    return (ended_on - started_on).days * 1440 + (ended_at - started_at)


def _downtime_validate(store: Store, values: Record, existing: Record | None) -> None:
    minutes_of_day(values.get("started_at"), "started_at")
    if values.get("ended_at"):
        minutes_of_day(values.get("ended_at"), "ended_at")
    span = _downtime_span(values)
    if span is not None:
        started_on, started_at, ended_on, ended_at = span
        if (ended_on, ended_at) <= (started_on, started_at):
            raise conflict(
                "downtime_end_not_after_start",
                f"downtime ends {ended_on} {values.get('ended_at')} at or "
                f"before it starts {started_on} {values.get('started_at')}",
            )
    if existing is not None:
        return
    open_rows = store.all_records(
        "equipment_downtime", filters={"equipment": str(values.get("equipment")), "status": "open"}
    )
    if open_rows:
        raise conflict(
            "downtime_already_open",
            f"equipment {values.get('equipment')!r} already has open "
            f"downtime {open_rows[0]['code']!r}; close it before opening another",
        )


def _downtime_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "closed" and downtime_minutes(record) is None:
        raise conflict(
            "downtime_no_end",
            f"downtime {record['code']!r} cannot close without ended_on "
            "and ended_at; update the record, then close it",
        )


def downtime_report(store: Store, period: str) -> dict[str, object]:
    """Closed stoppage minutes and lost production for one month."""
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "equipment", "cause", "started_on", "ended_on"),
            "minutes": downtime_minutes(row) or 0,
            "production_lost_ml": row["production_lost_ml"],
        }
        for row in period_rows(
            store, "equipment_downtime", "started_on", period, only_statuses=("closed",)
        )
    ]
    by_cause = sum_by(rows, "cause", "minutes")
    by_equipment = sum_by(rows, "equipment", "minutes")
    lost_ml = sum(int(str(row["production_lost_ml"] or 0)) for row in rows)
    rows.sort(key=lambda row: (-int(str(row["minutes"])), str(row["code"])))
    downtime_report_figures: dict[str, object] = {
        "stoppages": rows,
        "stoppage_count": len(rows),
        "total_minutes": sum(by_cause.values()),
        "minutes_by_cause": by_cause,
        "minutes_by_equipment": by_equipment,
        "production_lost_ml": lost_ml,
        "open_count": store.count_by_status("equipment_downtime").get("open", 0),
    }
    return period_report(period, **downtime_report_figures)


def _boiler_validate(store: Store, values: Record) -> None:
    equipment = store.find("equipment", str(values.get("equipment")))
    if equipment is not None and equipment["kind"] != "boiler":
        raise conflict(
            "boiler_log_wrong_equipment",
            f"equipment {equipment['code']!r} is a {equipment['kind']}, "
            "not a boiler; boiler logs attach to boiler plant only",
        )


def boiler_flags(row: Record) -> list[str]:
    pressure, level = int(row["pressure_kpa"] or 0), int(row["water_level_bp"] or 0)
    checks = (
        (pressure < BOILER_PRESSURE_MIN_KPA, "pressure_low"),
        (pressure > BOILER_PRESSURE_MAX_KPA, "pressure_high"),
        (level < BOILER_LEVEL_MIN_BP, "water_level_low"),
        (level > BOILER_LEVEL_MAX_BP, "water_level_high"),
    )
    return [flag for breached, flag in checks if breached]


def boiler_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Boiler logs in a recent window outside operating bands."""
    since = (today - timedelta(days=within_days)).isoformat()
    logs = store.all_records("boiler_log", filters={"status": "recorded"})
    rows: list[dict[str, object]] = [
        {
            **pick(row, "code", "equipment", "logged_on", "pressure_kpa", "water_level_bp"),
            "flags": flags,
        }
        for row in logs
        if str(row["logged_on"]) >= since and (flags := boiler_flags(row))
    ]
    rows.sort(key=lambda row: (str(row["logged_on"]), str(row["code"])))
    return rows


register("cip_chemical_lot", validate=_chemical_lot_validate)
register(
    "chemical_dose",
    validate_create=_dose_validate,
    after_create=_dose_after_create,
    before_transition=_dose_before_transition,
)
register(
    "equipment_downtime", validate=_downtime_validate, before_transition=_downtime_before_transition
)
register("boiler_log", validate_create=_boiler_validate)

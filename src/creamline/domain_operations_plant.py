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
from creamline.summaries import pick
from creamline.units import date_of, minutes_of_day, period_bounds

BOILER_PRESSURE_MIN_KPA = 400
BOILER_PRESSURE_MAX_KPA = 1000
BOILER_LEVEL_MIN_BP = 3000
BOILER_LEVEL_MAX_BP = 8000
EXPIRY_WARNING_DAYS = 30


def _lot_drawn(store: Store, lot_code: str) -> int:
    return store.sum_column(
        "chemical_dose",
        "dosed_ml",
        filters={"chemical_lot": lot_code, "status": "recorded"},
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


def chemical_stock_report(store: Store, today: date) -> dict[str, object]:
    """Remaining chemical per active lot, expiry warnings first."""
    rows: list[dict[str, object]] = []
    by_chemical: dict[str, int] = {}
    lots = [
        lot
        for lot in store.all_records("cip_chemical_lot")
        if lot["status"] in ("active", "quarantined")
    ]
    for lot in lots:
        remaining = int(lot["quantity_ml"] or 0) - _lot_drawn(store, str(lot["code"]))
        expires = date_of(lot["expires_on"]) or today
        rows.append(
            {
                **pick(lot, "code", "chemical", "status", "expires_on"),
                "quantity_ml": lot["quantity_ml"],
                "remaining_ml": remaining,
                "expired": expires < today,
                "expiring_soon": today <= expires <= today + timedelta(days=EXPIRY_WARNING_DAYS),
            }
        )
        if lot["status"] == "active":
            key = str(lot["chemical"])
            by_chemical[key] = by_chemical.get(key, 0) + remaining
    rows.sort(key=lambda row: (str(row["expires_on"]), str(row["code"])))
    return {
        "as_of": today.isoformat(),
        "lots": rows,
        "lot_count": len(rows),
        "remaining_by_chemical_ml": by_chemical,
        "expiring_soon": [row["code"] for row in rows if row["expiring_soon"]],
        "expired": [row["code"] for row in rows if row["expired"]],
    }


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
        "equipment_downtime",
        filters={"equipment": str(values.get("equipment")), "status": "open"},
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
    start, end = period_bounds(period)
    rows: list[dict[str, object]] = []
    by_cause: dict[str, int] = {}
    by_equipment: dict[str, int] = {}
    lost_ml = 0
    closed = store.all_records("equipment_downtime", filters={"status": "closed"})
    for row in [r for r in closed if start.isoformat() <= str(r["started_on"]) <= end.isoformat()]:
        minutes = downtime_minutes(row) or 0
        rows.append(
            {
                **pick(row, "code", "equipment", "cause", "started_on", "ended_on"),
                "minutes": minutes,
                "production_lost_ml": row["production_lost_ml"],
            }
        )
        by_cause[str(row["cause"])] = by_cause.get(str(row["cause"]), 0) + minutes
        by_equipment[str(row["equipment"])] = by_equipment.get(str(row["equipment"]), 0) + minutes
        lost_ml += int(row["production_lost_ml"] or 0)
    rows.sort(key=lambda row: (-int(str(row["minutes"])), str(row["code"])))
    return {
        "period": period,
        "stoppages": rows,
        "stoppage_count": len(rows),
        "total_minutes": sum(by_cause.values()),
        "minutes_by_cause": by_cause,
        "minutes_by_equipment": by_equipment,
        "production_lost_ml": lost_ml,
        "open_count": store.count_by_status("equipment_downtime").get("open", 0),
    }


def _boiler_validate(store: Store, values: Record) -> None:
    equipment = store.find("equipment", str(values.get("equipment")))
    if equipment is not None and equipment["kind"] != "boiler":
        raise conflict(
            "boiler_log_wrong_equipment",
            f"equipment {equipment['code']!r} is a {equipment['kind']}, "
            "not a boiler; boiler logs attach to boiler plant only",
        )


def boiler_report(store: Store, today: date, within_days: int) -> list[dict[str, object]]:
    """Boiler logs in a recent window outside operating bands."""
    since = (today - timedelta(days=within_days)).isoformat()
    rows: list[dict[str, object]] = []
    logs = store.all_records("boiler_log", filters={"status": "recorded"})
    for row in [r for r in logs if str(r["logged_on"]) >= since]:
        pressure = int(row["pressure_kpa"] or 0)
        level = int(row["water_level_bp"] or 0)
        flags: list[str] = []
        if pressure < BOILER_PRESSURE_MIN_KPA:
            flags.append("pressure_low")
        if pressure > BOILER_PRESSURE_MAX_KPA:
            flags.append("pressure_high")
        if level < BOILER_LEVEL_MIN_BP:
            flags.append("water_level_low")
        if level > BOILER_LEVEL_MAX_BP:
            flags.append("water_level_high")
        if flags:
            rows.append(
                {
                    **pick(row, "code", "equipment", "logged_on", "pressure_kpa"),
                    "water_level_bp": level,
                    "flags": flags,
                }
            )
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
    "equipment_downtime",
    validate=_downtime_validate,
    before_transition=_downtime_before_transition,
)
register("boiler_log", validate_create=_boiler_validate)

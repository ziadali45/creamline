"""Visitor domain rules: tour overlap, tasting seats, export gate.

One guide walks one tour party at a time; each tour occupies
ninety minutes. Tasting bookings reserve seats atomically and
release them on cancellation. An export consignment ships only
with a customs reference and every required document verified.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import minutes_of_day

if TYPE_CHECKING:
    from creamline.store import Store

TOUR_MINUTES = 90
REQUIRED_EXPORT_DOCUMENTS = (
    "health_certificate",
    "certificate_of_origin",
    "invoice",
    "packing_list",
)


def _tour_validate(store: Store, values: Record, existing: Record | None) -> None:
    start = minutes_of_day(values.get("starts_at"), "starts_at")
    rows = store.conn.execute(
        "SELECT code, starts_at FROM tour_bookings "
        "WHERE tour_on = ? AND status IN ('booked', 'checked_in')",
        (values.get("tour_on"),),
    ).fetchall()
    for code, other_start in rows:
        if existing is not None and code == existing["code"]:
            continue
        other = minutes_of_day(other_start, "starts_at")
        if start < other + TOUR_MINUTES and other < start + TOUR_MINUTES:
            raise conflict(
                "tour_overlap",
                f"tour at {values.get('starts_at')} overlaps booking {code!r} "
                f"at {other_start}; one guide walks one party at a time",
            )


def _tasting_booking_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    session = store.find("tasting_session", str(values.get("session")))
    if session is None:
        return
    if session["status"] != "scheduled":
        raise conflict(
            "session_not_scheduled",
            f"tasting session {session['code']!r} is {session['status']}",
        )
    booked = int(session["booked_seats"] or 0)
    wanted = int(values.get("seats") or 0)
    if booked + wanted > int(session["seats"] or 0):
        raise conflict(
            "tasting_oversold",
            f"session {session['code']!r} has {session['seats']} seats, "
            f"{booked} booked, booking of {wanted} oversells it",
        )


def _tasting_booking_after_create(store: Store, record: Record, actor: str) -> None:
    store.adjust(
        "tasting_session",
        str(record["session"]),
        {},
        actor,
        action="seats_reserved",
        detail=str(record["code"]),
        increments={"booked_seats": int(record["seats"] or 0)},
    )


def _tasting_booking_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] in ("cancelled", "no_show"):
        store.adjust(
            "tasting_session",
            str(record["session"]),
            {},
            actor,
            action="seats_released",
            detail=str(record["code"]),
            increments={"booked_seats": -int(record["seats"] or 0)},
        )


def missing_export_documents(store: Store, consignment: str) -> list[str]:
    """Required export document kinds not yet verified, in order."""
    verified = {
        str(row["kind"])
        for row in store.all_records("export_document", filters={"consignment": consignment})
        if row["status"] == "verified"
    }
    return [kind for kind in REQUIRED_EXPORT_DOCUMENTS if kind not in verified]


def _consignment_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "shipped":
        return
    if not str(record.get("customs_reference") or "").strip():
        raise conflict(
            "customs_reference_required",
            f"consignment {record['code']!r} cannot ship without a customs reference",
        )
    missing = missing_export_documents(store, str(record["code"]))
    if missing:
        raise conflict(
            "export_documents_missing",
            f"consignment {record['code']!r} cannot ship; unverified "
            f"documents: {', '.join(missing)}",
        )


def tours_on(store: Store, on: date) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = [
        {
            "code": row["code"],
            "visitor_name": row["visitor_name"],
            "starts_at": row["starts_at"],
            "party_size": row["party_size"],
            "status": row["status"],
            "revenue_cents": int(row["party_size"] or 0) * int(row["price_cents_per_person"] or 0),
        }
        for row in store.all_records("tour_booking")
        if row["tour_on"] == on.isoformat() and row["status"] != "cancelled"
    ]
    return sorted(rows, key=lambda row: str(row["starts_at"]))


def visitors_summary(store: Store, today: date) -> dict[str, object]:
    tours = tours_on(store, today)
    return merged_summary(
        store,
        {
            "tours_today": tours,
            "tour_revenue_today_cents": sum(int(str(row["revenue_cents"])) for row in tours),
            "tasting_seats_booked": sum(
                int(row["booked_seats"] or 0)
                for row in store.all_records("tasting_session", filters={"status": "scheduled"})
            ),
        },
        tours="tour_booking",
        tastings="tasting_session",
        consignments="export_consignment",
        documents="export_document",
    )


register("tour_booking", Hooks(validate=_tour_validate))
register(
    "tasting_booking",
    Hooks(
        validate=_tasting_booking_validate,
        after_create=_tasting_booking_after_create,
        after_transition=_tasting_booking_after_transition,
    ),
)


def _consignment_line_validate(store: Store, values: Record, existing: Record | None) -> None:
    consignment = store.find("export_consignment", str(values.get("consignment")))
    if existing is None and consignment is not None and consignment["status"] != "prepared":
        raise conflict(
            "consignment_not_prepared",
            f"consignment {consignment['code']!r} is {consignment['status']}; "
            "lines pack while prepared",
        )
    lot = store.find("finished_lot", str(values.get("finished_lot")))
    if lot is None:
        return
    if lot["status"] in ("recalled", "expired"):
        raise conflict(
            "lot_not_exportable",
            f"lot {lot['code']!r} is {lot['status']} and cannot be exported",
        )
    packed = sum(
        int(row["units"] or 0)
        for row in store.all_records("consignment_line", filters={"finished_lot": lot["code"]})
        if row["status"] == "packed" and (existing is None or row["code"] != existing["code"])
    )
    if packed + int(values.get("units") or 0) > int(lot["units"] or 0):
        raise conflict(
            "consignment_exceeds_lot",
            f"packing {values.get('units')} more units exceeds lot "
            f"{lot['code']!r} quantity {lot['units']} ({packed} already packed)",
        )


def consignment_manifest(store: Store, consignment_code: str) -> dict[str, object]:
    """Packed lines for one consignment with weight and value totals."""
    consignment = store.get("export_consignment", consignment_code)
    lines: list[dict[str, object]] = []
    for row in store.all_records("consignment_line", filters={"consignment": consignment_code}):
        if row["status"] != "packed":
            continue
        lot = store.get("finished_lot", str(row["finished_lot"]))
        units = int(row["units"] or 0)
        lines.append(
            {
                "code": row["code"],
                "finished_lot": row["finished_lot"],
                "product_name": lot["product_name"],
                "units": units,
                "weight_grams": units * int(lot["unit_weight_grams"] or 0),
                "value_cents": units * int(lot["unit_price_cents"] or 0),
                "expires_on": lot["expires_on"],
            }
        )
    lines.sort(key=lambda row: str(row["code"]))
    return {
        "consignment": consignment["code"],
        "destination_country": consignment["destination_country"],
        "status": consignment["status"],
        "lines": lines,
        "total_units": sum(int(str(row["units"])) for row in lines),
        "total_weight_grams": sum(int(str(row["weight_grams"])) for row in lines),
        "total_value_cents": sum(int(str(row["value_cents"])) for row in lines),
        "missing_documents": missing_export_documents(store, consignment_code),
    }


register("export_consignment", Hooks(before_transition=_consignment_before_transition))

register("consignment_line", Hooks(validate=_consignment_line_validate))

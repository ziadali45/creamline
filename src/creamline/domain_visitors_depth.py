"""Private events, visitor feedback, freight cost, customs duty.

Venue capacity and overlap are enforced at booking, not discovered
on the day. Feedback reporting keeps low ratings visible with their
comments. Freight cost per kilogram divides by manifest weight.
Customs duty variance is expected minus paid, to the cent.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.domain_export_analytics import manifest_weights_by_consignment
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    grouped_by,
    period_report,
    period_rows,
    pick,
    sorted_by,
)
from creamline.units import date_of, minutes_of_day, ratio_bp

VENUE_CAPACITY = {"tasting_room": 24, "cave": 12, "courtyard": 60}


def _event_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    starts = minutes_of_day(values.get("starts_at"), "starts_at")
    ends = minutes_of_day(values.get("ends_at"), "ends_at")
    if ends <= starts:
        raise ValidationError(
            "event_window", f"event ends {values.get('ends_at')} before it starts"
        )
    venue = str(values.get("venue"))
    guests = int(values.get("guests") or 0)
    capacity = VENUE_CAPACITY.get(venue, 0)
    if guests > capacity:
        raise conflict(
            "event_over_capacity", f"{venue} holds {capacity} guests; {guests} were booked"
        )
    fee, deposit = int(values.get("hire_fee_cents") or 0), int(values.get("deposit_cents") or 0)
    if deposit > fee:
        raise ValidationError(
            "event_deposit_exceeds_fee", f"deposit {deposit} exceeds hire fee {fee}"
        )
    if values.get("status") not in (None, "confirmed"):
        return
    own = str(existing["code"]) if existing else ""
    rivals = [
        event
        for event in store.all_records(
            "private_event", filters={"venue": venue, "event_on": values.get("event_on")}
        )
        if event["status"] in ("confirmed", "completed") and str(event["code"]) != own
    ]
    for other in rivals:
        other_start = minutes_of_day(other["starts_at"], "starts_at")
        other_end = minutes_of_day(other["ends_at"], "ends_at")
        if starts < other_end and other_start < ends:
            raise conflict(
                "event_venue_overlap",
                f"{venue} already hosts {other['code']!r} "
                f"{other['starts_at']}-{other['ends_at']} that day",
            )


def _live_consignment(store: Store, values: dict[str, Value], area: str, refusal: str) -> None:
    """Freight and customs both refuse a cancelled consignment."""
    consignment = store.get("export_consignment", str(values.get("consignment")))
    if consignment["status"] == "cancelled":
        raise conflict(
            f"{area}_cancelled_consignment",
            f"consignment {consignment['code']!r} is cancelled; {refusal}",
        )


def _freight_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    booked = date_of(values.get("booked_on"))
    departs = date_of(values.get("departs_on"))
    arrives = date_of(values.get("arrives_on"))
    if booked and departs and departs < booked:
        raise ValidationError(
            "freight_dates", f"freight departs {departs} before it was booked {booked}"
        )
    if departs and arrives and arrives < departs:
        raise ValidationError(
            "freight_dates", f"freight arrives {arrives} before departing {departs}"
        )
    _live_consignment(store, values, "freight", "freight cannot be booked")


def _customs_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    _live_consignment(store, values, "customs", "nothing to declare")


register("private_event", validate=_event_validate)
register("freight_booking", validate=_freight_validate)
register("customs_declaration", validate=_customs_validate)


def _field(rows: list[Record], field: str) -> int:
    return sum(int(row[field] or 0) for row in rows)


def _venue_row(venue: str, rows: list[Record]) -> dict[str, object]:
    return {
        "venue": venue,
        "capacity": VENUE_CAPACITY.get(venue, 0),
        "events": len(rows),
        "guests": _field(rows, "guests"),
        "fee_cents": _field(rows, "hire_fee_cents"),
        "minutes": sum(
            minutes_of_day(row["ends_at"], "ends_at")
            - minutes_of_day(row["starts_at"], "starts_at")
            for row in rows
        ),
    }


def events_report(store: Store, period: str) -> dict[str, object]:
    """Private-event revenue, deposits held, and venue use."""
    events = period_rows(store, "private_event", "event_on", period)
    live = [e for e in events if e["status"] in ("confirmed", "completed")]
    confirmed = [e for e in live if e["status"] == "confirmed"]
    events_report_figures: dict[str, object] = {
        "events": len(events),
        "confirmed_or_completed": len(live),
        "enquiries": count_where(events, "status", "enquiry"),
        "cancelled": count_where(events, "status", "cancelled"),
        "hire_revenue_cents": _field(live, "hire_fee_cents"),
        "deposits_held_cents": _field(confirmed, "deposit_cents"),
        "balance_due_cents": _field(confirmed, "hire_fee_cents")
        - _field(confirmed, "deposit_cents"),
        "by_venue": [
            _venue_row(venue, rows) for venue, rows in sorted(grouped_by(live, "venue").items())
        ],
    }
    return period_report(period, **events_report_figures)


def _share(part: int, rows: list[Record]) -> int:
    """Basis-point share; an empty period reports zero, as before."""
    return ratio_bp(part, len(rows)) if rows else 0


def _source_row(source: str, rows: list[Record]) -> dict[str, object]:
    return {
        "source": source,
        "responses": len(rows),
        "average_rating_tenths": _field(rows, "rating") * 10 // len(rows),
        "would_return": sum(1 for row in rows if row["would_return"]),
    }


def feedback_report(store: Store, period: str) -> dict[str, object]:
    """Ratings by source, would-return share, low ratings named."""
    rows = period_rows(store, "visitor_feedback", "visit_on", period, only_statuses=("recorded",))
    feedback_report_figures: dict[str, object] = {
        "responses": len(rows),
        "average_rating_tenths": _field(rows, "rating") * 10 // len(rows) if rows else 0,
        "would_return_bp": _share(sum(1 for r in rows if r["would_return"]), rows),
        "five_star_share_bp": _share(sum(1 for r in rows if int(r["rating"] or 0) == 5), rows),
        "by_source": [
            _source_row(source, own) for source, own in sorted(grouped_by(rows, "source").items())
        ],
        "low_ratings": [
            pick(row, "code", "visit_on", "source", "rating", "comment")
            for row in sorted(rows, key=lambda r: (int(r["rating"] or 0), str(r["visit_on"])))
            if int(row["rating"] or 0) <= 2
        ],
    }
    return period_report(period, **feedback_report_figures)


def _mode_row(mode: str, rows: list[Record]) -> dict[str, object]:
    return {
        "mode": mode,
        "bookings": len(rows),
        "freight_cents": _field(rows, "freight_cost_cents"),
        "insurance_cents": _field(rows, "insurance_cents"),
    }


def freight_report(store: Store, period: str) -> dict[str, object]:
    """Freight spend by mode and carrier, cost per manifest kilogram.

    Manifest weight comes from one batched scan grouped by
    consignment, not a manifest query per booking; a booking
    whose consignment packed nothing weighs zero, as before.
    """
    bookings = period_rows(
        store, "freight_booking", "departs_on", period, exclude_statuses=("cancelled",)
    )
    weights = manifest_weights_by_consignment(store)
    total_weight = sum(weights.get(str(b["consignment"]), 0) for b in bookings)
    transit = [
        (arrives - departs).days
        for b in bookings
        if (departs := date_of(b["departs_on"])) and (arrives := date_of(b["arrives_on"]))
    ]
    freight_total = _field(bookings, "freight_cost_cents")
    freight_report_figures: dict[str, object] = {
        "bookings": len(bookings),
        "freight_cents": freight_total,
        "insurance_cents": _field(bookings, "insurance_cents"),
        "manifest_weight_grams": total_weight,
        "freight_cents_per_kg": freight_total * 1000 // total_weight if total_weight else 0,
        "average_transit_days_tenths": sum(transit) * 10 // len(transit) if transit else 0,
        "by_mode": [
            _mode_row(mode, rows) for mode, rows in sorted(grouped_by(bookings, "mode").items())
        ],
        "in_transit": count_where(bookings, "status", "in_transit"),
        "delivered": count_where(bookings, "status", "delivered"),
    }
    return period_report(period, **freight_report_figures)


def _customs_row(declaration: Record, today: date) -> dict[str, object]:
    expected = int(declaration["customs_value_cents"] or 0) * int(declaration["duty_bp"] or 0)
    paid = int(declaration["duty_paid_cents"] or 0)
    return {
        **pick(declaration, "code", "consignment", "declaration_number", "declared_on", "status"),
        "customs_value_cents": int(declaration["customs_value_cents"] or 0),
        "expected_duty_cents": expected // 10000,
        "duty_paid_cents": paid,
        "variance_cents": paid - expected // 10000,
        "days_since_declared": (today - (date_of(declaration["declared_on"]) or today)).days,
    }


def customs_register(store: Store, today: date) -> dict[str, object]:
    """Declarations by state with expected-versus-paid duty variance."""
    rows = [_customs_row(d, today) for d in store.all_records("customs_declaration")]
    held = [row for row in rows if row["status"] == "held"]

    def total(field: str, subset: list[dict[str, object]] = rows) -> int:
        return sum(int(str(row[field])) for row in subset)

    customs_register_figures: dict[str, object] = {
        "declarations": sorted_by(rows, "declared_on"),
        "held_count": len(held),
        "held_value_cents": total("customs_value_cents", held),
        "cleared_count": count_where(rows, "status", "cleared"),
        "total_expected_duty_cents": total("expected_duty_cents"),
        "total_duty_paid_cents": total("duty_paid_cents"),
        "total_variance_cents": total("variance_cents"),
    }
    return as_of_report(today, **customs_register_figures)

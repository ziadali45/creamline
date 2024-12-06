"""Private events, visitor feedback, freight cost, customs duty.

Venue capacity and overlap are enforced at booking, not discovered
on the day. Feedback reporting keeps low ratings visible with their
comments. Freight cost per kilogram divides by manifest weight.
Customs duty variance is expected minus paid, to the cent.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.domain_visitors import consignment_manifest
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.store_api import Store
from creamline.summaries import pick
from creamline.units import date_of, minutes_of_day, period_bounds, ratio_bp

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
            "event_over_capacity",
            f"{venue} holds {capacity} guests; {guests} were booked",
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
    consignment = store.get("export_consignment", str(values.get("consignment")))
    if consignment["status"] == "cancelled":
        raise conflict(
            "freight_cancelled_consignment",
            f"consignment {consignment['code']!r} is cancelled; freight cannot be booked",
        )


def _customs_validate(store: Store, values: dict[str, Value], existing: Record | None) -> None:
    consignment = store.get("export_consignment", str(values.get("consignment")))
    if consignment["status"] == "cancelled":
        raise conflict(
            "customs_cancelled_consignment",
            f"consignment {consignment['code']!r} is cancelled; nothing to declare",
        )


register("private_event", validate=_event_validate)
register("freight_booking", validate=_freight_validate)
register("customs_declaration", validate=_customs_validate)


def events_report(store: Store, period: str) -> dict[str, object]:
    """Private-event revenue, deposits held, and venue use."""
    start, end = period_bounds(period)
    events = [
        event
        for event in store.all_records("private_event")
        if start.isoformat() <= str(event["event_on"]) <= end.isoformat()
    ]
    live = [e for e in events if e["status"] in ("confirmed", "completed")]
    by_venue: dict[str, dict[str, int]] = {}
    for event in live:
        bucket = by_venue.setdefault(
            str(event["venue"]), {"events": 0, "guests": 0, "fee_cents": 0, "minutes": 0}
        )
        bucket["events"] += 1
        bucket["guests"] += int(event["guests"] or 0)
        bucket["fee_cents"] += int(event["hire_fee_cents"] or 0)
        bucket["minutes"] += minutes_of_day(event["ends_at"], "ends_at") - minutes_of_day(
            event["starts_at"], "starts_at"
        )
    return {
        "period": period,
        "events": len(events),
        "confirmed_or_completed": len(live),
        "enquiries": sum(1 for e in events if e["status"] == "enquiry"),
        "cancelled": sum(1 for e in events if e["status"] == "cancelled"),
        "hire_revenue_cents": sum(int(e["hire_fee_cents"] or 0) for e in live),
        "deposits_held_cents": sum(
            int(e["deposit_cents"] or 0) for e in live if e["status"] == "confirmed"
        ),
        "balance_due_cents": sum(
            int(e["hire_fee_cents"] or 0) - int(e["deposit_cents"] or 0)
            for e in live
            if e["status"] == "confirmed"
        ),
        "by_venue": [
            {"venue": venue, "capacity": VENUE_CAPACITY.get(venue, 0), **totals}
            for venue, totals in sorted(by_venue.items())
        ],
    }


def feedback_report(store: Store, period: str) -> dict[str, object]:
    """Ratings by source, would-return share, low ratings named."""
    start, end = period_bounds(period)
    rows = [
        row
        for row in store.all_records("visitor_feedback", filters={"status": "recorded"})
        if start.isoformat() <= str(row["visit_on"]) <= end.isoformat()
    ]
    by_source: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = by_source.setdefault(
            str(row["source"]), {"responses": 0, "rating_total": 0, "would_return": 0}
        )
        bucket["responses"] += 1
        bucket["rating_total"] += int(row["rating"] or 0)
        bucket["would_return"] += 1 if row["would_return"] else 0
    low = [
        pick(row, "code", "visit_on", "source", "rating", "comment")
        for row in sorted(rows, key=lambda r: (int(r["rating"] or 0), str(r["visit_on"])))
        if int(row["rating"] or 0) <= 2
    ]
    total_rating = sum(int(row["rating"] or 0) for row in rows)
    return {
        "period": period,
        "responses": len(rows),
        "average_rating_tenths": total_rating * 10 // len(rows) if rows else 0,
        "would_return_bp": ratio_bp(sum(1 for row in rows if row["would_return"]), len(rows))
        if rows
        else 0,
        "five_star_share_bp": ratio_bp(
            sum(1 for row in rows if int(row["rating"] or 0) == 5), len(rows)
        )
        if rows
        else 0,
        "by_source": [
            {
                "source": source,
                "responses": totals["responses"],
                "average_rating_tenths": totals["rating_total"] * 10 // totals["responses"],
                "would_return": totals["would_return"],
            }
            for source, totals in sorted(by_source.items())
        ],
        "low_ratings": low,
    }


def freight_report(store: Store, period: str) -> dict[str, object]:
    """Freight spend by mode and carrier, cost per manifest kilogram."""
    start, end = period_bounds(period)
    bookings = [
        booking
        for booking in store.all_records("freight_booking")
        if booking["status"] != "cancelled"
        and start.isoformat() <= str(booking["departs_on"]) <= end.isoformat()
    ]
    by_mode: dict[str, dict[str, int]] = {}
    total_weight = 0
    transit_days: list[int] = []
    for booking in bookings:
        bucket = by_mode.setdefault(
            str(booking["mode"]), {"bookings": 0, "freight_cents": 0, "insurance_cents": 0}
        )
        bucket["bookings"] += 1
        bucket["freight_cents"] += int(booking["freight_cost_cents"] or 0)
        bucket["insurance_cents"] += int(booking["insurance_cents"] or 0)
        manifest = consignment_manifest(store, str(booking["consignment"]))
        total_weight += int(str(manifest["total_weight_grams"]))
        departs, arrives = date_of(booking["departs_on"]), date_of(booking["arrives_on"])
        if departs and arrives:
            transit_days.append((arrives - departs).days)
    freight_total = sum(int(b["freight_cost_cents"] or 0) for b in bookings)
    return {
        "period": period,
        "bookings": len(bookings),
        "freight_cents": freight_total,
        "insurance_cents": sum(int(b["insurance_cents"] or 0) for b in bookings),
        "manifest_weight_grams": total_weight,
        "freight_cents_per_kg": freight_total * 1000 // total_weight if total_weight else 0,
        "average_transit_days_tenths": (
            sum(transit_days) * 10 // len(transit_days) if transit_days else 0
        ),
        "by_mode": [{"mode": mode, **totals} for mode, totals in sorted(by_mode.items())],
        "in_transit": sum(1 for b in bookings if b["status"] == "in_transit"),
        "delivered": sum(1 for b in bookings if b["status"] == "delivered"),
    }


def customs_register(store: Store, today: date) -> dict[str, object]:
    """Declarations by state with expected-versus-paid duty variance."""
    declarations = store.all_records("customs_declaration")
    rows: list[dict[str, object]] = []
    for declaration in declarations:
        expected = (
            int(declaration["customs_value_cents"] or 0) * int(declaration["duty_bp"] or 0) // 10000
        )
        paid = int(declaration["duty_paid_cents"] or 0)
        rows.append(
            {
                **pick(
                    declaration,
                    "code",
                    "consignment",
                    "declaration_number",
                    "declared_on",
                    "status",
                ),
                "customs_value_cents": int(declaration["customs_value_cents"] or 0),
                "expected_duty_cents": expected,
                "duty_paid_cents": paid,
                "variance_cents": paid - expected,
                "days_since_declared": (
                    today - (date_of(declaration["declared_on"]) or today)
                ).days,
            }
        )
    held = [row for row in rows if row["status"] == "held"]
    return {
        "as_of": today.isoformat(),
        "declarations": sorted(rows, key=lambda row: str(row["declared_on"])),
        "held_count": len(held),
        "held_value_cents": sum(int(str(row["customs_value_cents"])) for row in held),
        "cleared_count": sum(1 for row in rows if row["status"] == "cleared"),
        "total_expected_duty_cents": sum(int(str(row["expected_duty_cents"])) for row in rows),
        "total_duty_paid_cents": sum(int(str(row["duty_paid_cents"])) for row in rows),
        "total_variance_cents": sum(int(str(row["variance_cents"])) for row in rows),
    }

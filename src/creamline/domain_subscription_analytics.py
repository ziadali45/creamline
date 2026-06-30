"""Subscription cohort retention and box margin analytics.

Derivations, stated because the schema has gaps: no ``cancelled_on``, so cancellation is
proxied by live churn survey ``surveyed_on`` (after cancellation; lifetimes are upper bounds),
else ``updated_at`` date, the last write. Content lines have no cost field, so content is valued
at the finished lot's ``unit_price_cents``, else the active subscription-channel price entry:
shelf value, not production cost. Credits name a subscription and gifts no box, so both are
allocated as each report states. Waves have no cost/labour fields, so no wave cost per box is
invented. Scanned once, joined in memory; integer arithmetic only.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record, Value
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_by,
    count_where,
    distribution,
    median_of,
    period_report,
    period_rows,
    pick,
    records_by_code,
)
from creamline.summaries import grouped_by as _by
from creamline.summaries import ratio_bp_or_none as _bp
from creamline.units import date_of, int_value

_Row = dict[str, object]
_Grouped = dict[str, list[Record]]
_ByCode = dict[str, Record]
_Prices = dict[str, int]
_Records = list[Record]
CANCELLED_BASIS = (
    "no cancelled_on: live churn survey surveyed_on (after cancellation, so "
    "lifetimes are upper bounds), else updated_at date, the last write"
)


def start_month(row: Record) -> str:
    return str(row["started_on"])[:7]


def monthly_revenue_cents(subscriptions: list[Record], plans: _ByCode) -> int:
    """Active plan prices annualised to 30 days, floored per member."""
    active = [
        plans[str(r["plan"])]
        for r in subscriptions
        if r["status"] == "active" and str(r["plan"]) in plans
    ]
    return sum(
        int_value(p["price_cents"]) * 30 // max(1, int_value(p["interval_days"])) for p in active
    )


def _cancelled_on(row: Record, surveys: _Grouped) -> date | None:
    if row["status"] != "cancelled":
        return None
    live = surveys.get(str(row["code"]), [])
    return date_of(live[0]["surveyed_on"]) if live else date_of(str(row["updated_at"])[:10])


def _cohort_row(month: str, members: list[Record], sent: _Grouped, surveys: _Grouped) -> _Row:
    member_boxes = [box for row in members for box in sent.get(str(row["code"]), [])]
    revenue = sum(int_value(box["price_cents"]) for box in member_boxes)
    cancelled = [row for row in members if row["status"] == "cancelled"]
    lifetimes = [
        (w - started).days
        for r in cancelled
        if (w := _cancelled_on(r, surveys)) and (started := date_of(r["started_on"]))
    ]
    reasons = count_by([s for r in cancelled for s in surveys.get(str(r["code"]), [])], "reason")
    return {
        "cohort": month,
        "members": len(members),
        "active": count_where(members, "status", "active"),
        "paused": count_where(members, "status", "paused"),
        "cancelled": len(cancelled),
        "retention_bp": _bp(len(members) - len(cancelled), len(members)),
        "boxes_per_member_tenths": len(member_boxes) * 10 // len(members),
        "revenue_per_member_cents": revenue // len(members),
        "median_cancelled_lifetime_days": median_of(lifetimes),
        "churn_reasons": dict(sorted(reasons.items())),
    }


def _churn_row(subs: list[Record], gone: dict[Value, str], today: date, back: int) -> _Row:
    month = f"{(i := today.year * 12 + today.month - 1 - back) // 12:04d}-{i % 12 + 1:02d}"
    opening = f"{month}-01"
    gone_in = sum(1 for when in gone.values() if when[:7] == month)
    at_start = sum(1 for r in subs if str(r["started_on"]) < opening and gone[r["code"]] >= opening)
    return {
        "month": month,
        "members_at_start": at_start,
        "cancelled_in_month": gone_in,
        "churn_bp": _bp(gone_in, at_start),
        "new_starts": sum(1 for r in subs if start_month(r) == month),
    }


def _monthly_churn(subs: list[Record], surveys: _Grouped, today: date) -> list[_Row]:
    """Last six complete months: proxied cancellations over opening membership."""
    gone = {
        r["code"]: w.isoformat() if (w := _cancelled_on(r, surveys)) else "9999-12-31" for r in subs
    }
    return [_churn_row(subs, gone, today, back) for back in range(6, 0, -1)]


def cohort_retention_report(store: Store, today: date) -> _Row:
    """Cohorts by start month (last twelve), pause conversion, monthly churn.

    Retention is not-cancelled over cohort size; boxes/revenue join boxes packed by today at
    charged price. A recorded pause predates cancellation (validator refuses a cancelled
    subscription), so paused members split into later-cancelled and still-member.
    """
    scan, day = store.all_records, today.isoformat()
    members = scan("subscription")
    sent = _by(scan("subscription_box"), "subscription", where=lambda b: str(b["packed_on"]) <= day)
    surveys = _by(scan("churn_survey"), "subscription", where=lambda s: s["status"] != "void")
    subscription_held = {
        str(p["subscription"]) for p in scan("subscription_pause") if p["status"] == "recorded"
    }
    cohorts = _by(members, start_month)
    months = sorted(cohorts)
    paused = [r for r in members if str(r["code"]) in subscription_held]
    paused_gone = count_where(paused, "status", "cancelled")
    cohort_retention_report_figures: dict[str, object] = {
        "cohorts": [_cohort_row(m, cohorts[m], sent, surveys) for m in months[-12:]],
        "members_before_shown_cohorts": sum(len(cohorts[m]) for m in months[:-12]),
        "paused_members": len(paused),
        "paused_then_cancelled": paused_gone,
        "paused_still_member": len(paused) - paused_gone,
        "pause_to_cancel_bp": _bp(paused_gone, len(paused)),
        "monthly_churn": _monthly_churn(members, surveys, today),
        "cancelled_on_basis": CANCELLED_BASIS,
    }
    return as_of_report(today, **cohort_retention_report_figures)


def _price(prices: _Prices, product: object) -> int | None:
    return prices.get(str(product).strip().lower())


def _box_figure(
    box: Record, plan: str, lines: _Records, swaps: _Records, lots: _ByCode, prices: _Prices
) -> _Row:
    def unit_value(line: Record) -> int | None:
        lot = lots.get(str(line["lot"])) if line["lot"] else None
        return int_value(lot["unit_price_cents"]) if lot else _price(prices, line["product_name"])

    valued = [(line, unit_value(line)) for line in lines]
    deltas = [
        None
        if (o := _price(prices, s["original_product"])) is None
        or (u := _price(prices, s["substitute_product"])) is None
        else (u - o) * int_value(s["units"])
        for s in swaps
    ]
    content = sum(int_value(line["units"]) * v for line, v in valued if v is not None)
    valued_units = sum(int_value(line["units"]) for line, v in valued if v is not None)
    revenue = int_value(box["price_cents"])
    return {
        "code": str(box["code"]),
        "plan": plan,
        "revenue_cents": revenue,
        "content_value_cents": content,
        "margin_cents": revenue - content,
        "unvalued_units": sum(int_value(line["units"]) for line, v in valued if v is None),
        "fully_valued": valued_units == int_value(box["units"])
        and all(v is not None for _, v in valued),
        "substitution_delta_cents": sum(d for d in deltas if d is not None),
        "unvalued_substitutions": sum(1 for d in deltas if d is None),
    }


def _plan_row(plan: str, figures: list[_Row], credit_cents: int) -> _Row:
    valued = [f for f in figures if f["fully_valued"]]
    revenue = sum(int_value(f["revenue_cents"]) for f in valued)
    margin = sum(int_value(f["margin_cents"]) for f in valued)
    return {
        "plan": plan,
        "boxes": len(figures),
        "fully_valued_boxes": len(valued),
        "revenue_cents": sum(int_value(f["revenue_cents"]) for f in figures),
        "content_value_cents": sum(int_value(f["content_value_cents"]) for f in valued),
        "margin_cents": margin,
        "margin_bp": _bp(margin, revenue),
        "margin_per_valued_box_cents": margin // len(valued) if valued else None,
        "substitution_delta_cents": sum(int_value(f["substitution_delta_cents"]) for f in figures),
        "credit_redeemed_cents": credit_cents,
        "credit_per_box_cents": credit_cents // len(figures) if figures else 0,
        "margin_after_credit_cents": margin - credit_cents,
    }


def box_margin_report(store: Store, period: str) -> _Row:
    """Box margin by plan for boxes packed in a YYYY-MM period.

    Margin is charged price over content shelf value (module docstring), over fully valued
    boxes only, unvalued boxes/units named. Substitution delta (substitute minus original at
    subscription prices) sits beside margin, not subtracted: content lines record what was
    actually packed. Redeemed credit allocates to the member's plan, spread per period box.
    Gift share is claimed boxes on gifts started in the period over those plus period boxes.
    Quartiles are exclusive-median halves.
    """
    scan = store.all_records
    boxes = period_rows(store, "subscription_box", "packed_on", period)
    members, lots = records_by_code(store, "subscription"), records_by_code(store, "finished_lot")
    live = scan("price_entry", filters={"status": "active"})
    prices = {
        str(e["product_name"]).strip().lower(): int_value(e["price_cents"])
        for e in live
        if e["channel"] == "subscription"
    }
    lines = _by(scan("box_content_line"), "box", where=lambda x: x["status"] != "removed")
    swaps = _by(scan("box_substitution"), "box", where=lambda x: x["status"] == "recorded")

    plan_by_sub = {code: str(member["plan"]) for code, member in members.items()}
    figures: list[_Row] = []
    for box in boxes:
        code = str(box["code"])
        figures.append(
            _box_figure(
                box,
                plan_by_sub.get(str(box["subscription"]), ""),
                lines.get(code, []),
                swaps.get(code, []),
                lots,
                prices,
            )
        )
    by_plan: dict[str, list[_Row]] = {}
    for figure in figures:
        by_plan.setdefault(str(figure["plan"]), []).append(figure)
    redeemed = scan("subscription_credit", filters={"status": "redeemed"})
    credits = [c for c in redeemed if str(c["redeemed_on"] or "")[:7] == period]
    plan_credit: dict[str, int] = {}
    for plan, group in _by(credits, lambda c: plan_by_sub.get(str(c["subscription"]), "")).items():
        plan_credit[plan] = sum(int_value(c["amount_cents"]) for c in group)
    credited = sum(plan_credit.values())
    valued = [f for f in figures if f["fully_valued"]]
    margins = sorted(int_value(f["margin_cents"]) for f in valued)
    half = len(margins) // 2
    gifts = [g for g in scan("gift_subscription") if str(g["starts_on"])[:7] == period]
    gift_claimed = sum(int_value(g["boxes_claimed"]) for g in gifts)
    waves = period_rows(store, "fulfilment_wave", "wave_on", period)
    assigned = [r for r in scan("wave_assignment") if r["wave"] in {w["code"] for w in waves}]
    packed = sum(int_value(w["packed_boxes"]) for w in waves)
    completed = count_where(assigned, "status", ("packed", "shipped"))
    worst = sorted(valued, key=lambda f: (int_value(f["margin_cents"]), str(f["code"])))[:5]
    box_margin_report_figures: dict[str, object] = {
        "boxes": len(figures),
        "by_plan": [
            _plan_row(plan, group, plan_credit.get(plan, 0)) for plan, group in by_plan.items()
        ],
        "margin_distribution": {
            **distribution(margins),
            "q1": median_of(margins[:half]) if half else (margins[0] if margins else None),
            "q3": median_of(margins[-half:]) if half else (margins[0] if margins else None),
        },
        "worst_margin_boxes": [
            {
                **pick(f, "code", "plan", "revenue_cents", "content_value_cents"),
                **pick(f, "margin_cents", "substitution_delta_cents"),
                "margin_bp": _bp(int_value(f["margin_cents"]), int_value(f["revenue_cents"])),
            }
            for f in worst
        ],
        "substitution_swaps": sum(len(swaps.get(str(b["code"]), [])) for b in boxes),
        "substitution_delta_cents": sum(int_value(f["substitution_delta_cents"]) for f in figures),
        "unvalued_substitution_swaps": sum(int_value(f["unvalued_substitutions"]) for f in figures),
        "credit_redeemed_cents": credited,
        "credit_per_box_cents": credited // len(figures) if figures else 0,
        "credit_without_period_box_cents": credited
        - sum(cents for plan, cents in plan_credit.items() if plan in by_plan),
        "gift_boxes_claimed": gift_claimed,
        "gift_share_bp": _bp(gift_claimed, gift_claimed + len(figures)),
        "waves": len(waves),
        "wave_packed_boxes": packed,
        "packed_boxes_per_wave_tenths": packed * 10 // len(waves) if waves else 0,
        "wave_assignments": len(assigned),
        "wave_assignment_completion_bp": _bp(completed, len(assigned)),
        "wave_held_assignments": count_where(assigned, "status", "held"),
        "wave_cost_per_box_cents": None,
        "wave_cost_basis": "fulfilment_wave carries no cost or labour fields",
        "boxes_not_fully_valued": len(figures) - len(valued),
        "unvalued_units": sum(int_value(f["unvalued_units"]) for f in figures),
        "content_value_basis": "no cost field: lot unit_price_cents, else subscription price_entry",
    }
    return period_report(period, **box_margin_report_figures)

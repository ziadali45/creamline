"""Market commands: summary, subscriptions due, send box."""

from __future__ import annotations

from creamline.commands import (
    ON_ARG,
    Context,
    code_arg,
    date_value,
    read_command,
    write_command,
)
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_fulfilment_reports import (
    assignment_board,
    box_content_report,
    churn_report,
    preference_register,
    wave_report,
)
from creamline.domain_market import (
    market_summary,
    send_box,
    subscription_retention,
    subscriptions_due,
)
from creamline.domain_market_analytics import market_analytics_report
from creamline.domain_market_reports import (
    credit_ledger,
    gift_liability,
    pause_calendar,
    substitution_report,
)
from creamline.domain_subscription_analytics import box_margin_report, cohort_retention_report
from creamline.domain_subscription_flow import subscription_flow_report
from creamline.summaries import pick

market = area_commands("market")


market.summary(
    "stalls, market sales by method and stall, subscriptions due, box revenue",
    market_summary,
    dated=True,
)


@read_command(
    "market",
    "subscriptions-due",
    "active subscriptions with a box due on or before a date",
    args=(ON_ARG,),
)
def due(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    on = date_value(args)
    rows = subscriptions_due(ctx.store, on)
    return {"on": on.isoformat(), "subscriptions": rows, "count": len(rows)}


@write_command(
    "market",
    "send-box",
    "pack and send the due subscription box, advancing the cadence",
    args=(
        code_arg("subscription"),
        ON_ARG,
    ),
)
def send(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    box = send_box(ctx.store, str(args["subscription"]), ctx.actor.name, date_value(args))
    subscription = ctx.store.get("subscription", str(args["subscription"]))
    return {
        "box": box["code"],
        "subscription": subscription["code"],
        **pick(box, "units", "price_cents"),
        **pick(subscription, "boxes_sent", "next_box_on"),
    }


market.dated(
    "retention", "subscription status mix, churn, monthly revenue, cohorts", subscription_retention
)


market.on("pause-calendar", "pauses holding boxes and starting soon", pause_calendar)
market.on("credit-ledger", "outstanding subscriber credit and expiry", credit_ledger)
market.period("substitutions", "box swaps by reason for a period", substitution_report)
market.on("gift-liability", "unclaimed gift boxes at plan price", gift_liability)


market.period("wave-report", "fulfilment waves and assignment states", wave_report)

market.code(
    "box-contents", "content lines of one box against its unit count", "box", box_content_report
)

market.dated("preferences", "active member packing preferences", preference_register)

market.period("churn-report", "churn reasons, scores, and return intent", churn_report)

market.code(
    "assignment-board", "one wave's assignments in packing sequence", "wave", assignment_board
)


market.on(
    "cohort-retention",
    "cohort retention by start month, pause conversion, monthly churn",
    cohort_retention_report,
)
market.period("box-margin", "box margin by plan, substitutions, credit, waves", box_margin_report)
market.period(
    "market-analytics",
    "stall sales fee cover, product and payment mix, off-day lines",
    market_analytics_report,
)
market.period(
    "subscription-flow",
    "pause days, credit movement, cadence, boxes, gift pace",
    subscription_flow_report,
)

"""Market declarations: stalls, market sales, subscription plans and boxes."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY
from creamline.units import WEEKDAYS

area = REGISTRY.area("market", "farmers-market stalls and sales, cheese-club subscriptions")

MARKET_STALL = area.declare(
    "market_stall",
    text("name", required=True, help="display name of the market stall"),
    text("location"),
    choice("market_day", *WEEKDAYS, required=True),
    integer("pitch_fee_cents", minimum=0, default=0),
    summary="One farmers-market pitch held on a fixed weekday, with "
    "its pitch fee for market-day margin reporting.",
)

MARKET_SALE = area.declare(
    "market_sale",
    ref("stall", "market_stall", required=True),
    date_field("sold_on", required=True),
    text("product_name", required=True),
    count("units", required=True, minimum=1, help="units covered by this market sale"),
    integer("unit_price_cents", required=True, minimum=0),
    choice("payment_method", "cash", "card", required=True),
    flow="recorded>void",
    summary="One product line sold at a stall. Totals are exact "
    "units times unit price in cents; voided lines leave totals.",
)

SUBSCRIPTION_PLAN = area.declare(
    "subscription_plan",
    text("name", required=True, help="display name of the subscription plan"),
    integer("price_cents", required=True, minimum=1),
    count("interval_days", required=True, minimum=1),
    count("units_per_box", required=True, minimum=1),
    summary="A cheese-club plan: price, cadence, and box size. "
    "Subscriptions snapshot the plan at signup through their boxes.",
)

SUBSCRIPTION = area.declare(
    "subscription",
    ref("customer", "customer", required=True),
    ref("plan", "subscription_plan", required=True),
    date_field("started_on", required=True),
    date_field("next_box_on", required=True),
    count("boxes_sent", minimum=0, default=0),
    flow="active>paused|cancelled; paused>active|cancelled",
    summary="One customer's cheese-club subscription. Sending a box "
    "advances next_box_on by the plan interval from the scheduled "
    "date, so cadence does not drift with late packing.",
)

SUBSCRIPTION_BOX = area.declare(
    "subscription_box",
    ref("subscription", "subscription", required=True),
    date_field("packed_on", required=True),
    count("units", required=True, minimum=1, help="units covered by this subscription box"),
    integer("price_cents", required=True, minimum=0),
    flow="packed>shipped|collected",
    summary="One packed subscription box at the plan price charged "
    "for that cycle, tracked to shipped or collected.",
)

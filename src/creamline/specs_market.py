"""Market declarations: stalls, market sales, subscription plans and boxes."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY
from creamline.units import WEEKDAYS

area = REGISTRY.area("market", "farmers-market stalls and sales, cheese-club subscriptions")

MARKET_STALL = area.declare(
    "market_stall",
    text("name", required=True, help="display name of the market stall"),
    text("location", help="location of this market stall"),
    choice("market_day", *WEEKDAYS, required=True),
    integer("pitch_fee_cents", minimum=0, default=0),
    summary="One farmers-market pitch held on a fixed weekday, with "
    "its pitch fee for market-day margin reporting.",
)

MARKET_SALE = area.declare(
    "market_sale",
    ref("stall", "market_stall", required=True),
    date_field("sold_on", required=True, help="date this market sale was sold"),
    text("product_name", required=True, help="product name of this market sale"),
    count("units", required=True, minimum=1, help="units covered by this market sale"),
    integer("unit_price_cents", required=True, minimum=0, help="market sale unit price cents"),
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
    ref("customer", "customer", required=True, help="customer for this subscription"),
    ref("plan", "subscription_plan", required=True, help="subscription plan for this subscription"),
    date_field("started_on", required=True, help="date this subscription was started"),
    date_field("next_box_on", required=True),
    count("boxes_sent", minimum=0, default=0),
    flow="active>paused|cancelled; paused>active|cancelled",
    summary="One customer's cheese-club subscription. Sending a box "
    "advances next_box_on by the plan interval from the scheduled "
    "date, so cadence does not drift with late packing.",
)

SUBSCRIPTION_BOX = area.declare(
    "subscription_box",
    ref("subscription", "subscription", required=True, help="subscription box subscription"),
    date_field("packed_on", required=True, help="date this subscription box was packed"),
    count("units", required=True, minimum=1, help="units covered by this subscription box"),
    integer("price_cents", required=True, minimum=0, help="price cents of this subscription box"),
    flow="packed>shipped|collected",
    summary="One packed subscription box at the plan price charged "
    "for that cycle, tracked to shipped or collected.",
)

SUBSCRIPTION_PAUSE = area.declare(
    "subscription_pause",
    ref("subscription", "subscription", required=True, help="subscription pause subscription"),
    date_field("starts_on", required=True, help="first day boxes are held"),
    date_field("ends_on", help="last held day; blank for open-ended"),
    choice("reason", "holiday", "freezer_full", "budget", "moving", "other", required=True),
    flow="recorded>void",
    summary="One held period for a subscription. Pauses for the same "
    "subscription may not overlap, and a cancelled subscription "
    "cannot be paused; deferred boxes are estimated from the plan "
    "interval over the held days.",
)

SUBSCRIPTION_CREDIT = area.declare(
    "subscription_credit",
    ref("subscription", "subscription", required=True, help="subscription credit subscription"),
    date_field("issued_on", required=True, help="day the credit was granted"),
    integer("amount_cents", required=True, minimum=1, help="credit value in cents"),
    choice("reason", "missed_box", "damaged_box", "goodwill", "referral", required=True),
    date_field("expires_on", required=True, help="last day the credit can be redeemed"),
    date_field("redeemed_on", help="stamped when the credit is redeemed"),
    flow="issued>redeemed|expired|void",
    summary="Money owed back to a subscriber. Redemption after the "
    "expiry date is refused, expiry before that date is refused, "
    "and the ledger reports outstanding value by reason.",
)

BOX_SUBSTITUTION = area.declare(
    "box_substitution",
    ref("box", "subscription_box", required=True),
    text("original_product", required=True, help="cheese the box should have held"),
    text("substitute_product", required=True, help="cheese packed instead"),
    choice("reason", "out_of_stock", "allergy", "preference", "quality_hold", required=True),
    count("units", required=True, minimum=1, help="substituted units in this box"),
    flow="recorded>void",
    summary="One product swapped inside a subscription box. "
    "Cumulative substituted units may not exceed the box size, "
    "and the substitute must differ from the original.",
)

GIFT_SUBSCRIPTION = area.declare(
    "gift_subscription",
    ref("plan", "subscription_plan", required=True, help="gift subscription plan"),
    text("giver_name", required=True, help="who bought the gift"),
    text("recipient_name", required=True, help="who receives the boxes"),
    date_field("starts_on", required=True, help="first box date for the recipient"),
    date_field("expires_on", required=True, help="unclaimed boxes lapse after this date"),
    count("boxes_total", required=True, minimum=1, help="boxes the gift covers"),
    count("boxes_claimed", minimum=0, default=0, help="boxes already claimed"),
    flow="purchased>active|expired; active>completed|expired",
    summary="A prepaid run of boxes for someone else. Claimed boxes "
    "may not exceed the gift size, completion requires every box "
    "claimed, and unclaimed value is reported as a liability.",
)

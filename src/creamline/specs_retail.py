"""Retail declarations: gift cards and redemptions."""

from creamline.declarations import choice, count, date_field, integer, ref, text
from creamline.registry import REGISTRY

area = REGISTRY.area("retail", "gift cards sold and redeemed in the shop")

GIFT_CARD = area.declare(
    "gift_card",
    integer("initial_cents", required=True, minimum=1),
    integer("balance_cents", minimum=0, default=0),
    date_field("sold_on", required=True, help="date this gift card was sold"),
    date_field("expires_on", help="expires on of this gift card"),
    text("purchaser"),
    flow="active>redeemed|expired|void",
    summary="One gift card. Balance starts at the initial value "
    "when sold, falls only through redemptions, and the card "
    "moves to redeemed exactly when the balance reaches zero. "
    "Expired cards refuse redemption.",
)

GIFT_CARD_REDEMPTION = area.declare(
    "gift_card_redemption",
    ref("card", "gift_card", required=True),
    date_field("redeemed_on", required=True),
    integer("amount_cents", required=True, minimum=1, help="gift card redemption amount cents"),
    text("till_reference"),
    flow="recorded>void",
    summary="One spend against a gift card. Recording decrements "
    "the balance atomically and refuses beyond it; voiding "
    "restores the balance and reactivates a redeemed card.",
)

LOYALTY_MEMBER = area.declare(
    "loyalty_member",
    text("name", required=True, help="display name of the loyalty member"),
    text("email", help="contact email for statements and offers"),
    date_field("joined_on", required=True, help="date the member joined"),
    count("points_balance", minimum=0, default=0, help="points currently held"),
    choice("tier", "bronze", "silver", "gold", default="bronze"),
    flow="active>suspended|closed; suspended>active|closed",
    summary="One shop loyalty member. Points move only through "
    "loyalty transactions, and tier follows the balance: silver "
    "from 500 points, gold from 1000, recomputed on every move.",
)

LOYALTY_TRANSACTION = area.declare(
    "loyalty_transaction",
    ref("member", "loyalty_member", required=True, help="member earning or spending"),
    date_field("transacted_on", required=True, help="date of the points movement"),
    choice("kind", "earn", "redeem", "adjust", "expire", required=True),
    integer("points", required=True, help="signed points movement"),
    integer("spend_cents", minimum=0, default=0, help="till spend behind an earn"),
    text("note", help="why an adjustment was made"),
    flow="recorded>void",
    summary="One points movement. Earns are one point per whole "
    "100 cents spent, redemptions and expiries cannot exceed the "
    "balance, and voiding reverses the movement exactly.",
)

SHOP_PROMOTION = area.declare(
    "shop_promotion",
    text("name", required=True, help="display name of the promotion"),
    text("product_name", help="product discounted; blank means whole shop"),
    date_field("starts_on", required=True, help="first day of the promotion"),
    date_field("ends_on", required=True, help="last day of the promotion"),
    count("discount_bp", required=True, minimum=1, maximum=5000, help="discount in basis points"),
    integer("minimum_spend_cents", minimum=0, default=0, help="basket threshold to qualify"),
    flow="draft>active|ended; active>ended",
    summary="One shop promotion window. Discounts cap at half "
    "price, and two active promotions for the same product may "
    "not overlap, so the till never stacks ambiguous offers.",
)

TILL_RECONCILIATION = area.declare(
    "till_reconciliation",
    text("till", required=True, help="which till was counted"),
    date_field("business_on", required=True, help="trading day reconciled"),
    integer("expected_cents", required=True, minimum=0, help="takings the system expects"),
    integer("cash_cents", required=True, minimum=0, help="cash counted in the drawer"),
    integer("card_cents", required=True, minimum=0, help="card takings settled"),
    text("notes", help="explanation when the variance is large"),
    flow="recorded>approved|void",
    summary="One till count against expected takings. Variance "
    "beyond 500 cents either way requires a written explanation, "
    "and approval is segregated from the person who counted.",
)


PRICE_LABEL = area.declare(
    "price_label",
    text("product_name", required=True, help="product the label prices"),
    integer("price_cents", required=True, minimum=0, help="shelf price"),
    date_field("effective_from", required=True, help="first day the label applies"),
    date_field("effective_to", required=True, help="last day the label applies"),
    flow="active>superseded|expired",
    summary="One shelf price label for a product. A product "
    "holds one active label; superseding is explicit so the "
    "shelf never shows two prices for the same cheese.",
)

STOCK_TRANSFER = area.declare(
    "stock_transfer",
    text("from_location", required=True, help="where stock leaves"),
    text("to_location", required=True, help="where stock arrives"),
    text("product_name", required=True, help="product moved"),
    count("units", required=True, minimum=1, help="units transferred"),
    date_field("transferred_on", required=True, help="date dispatched"),
    flow="dispatched>received|cancelled",
    summary="One stock movement between shop, store, and market "
    "stall. Source and destination differ, and in-transit "
    "transfers older than a week are named as stuck.",
)

CUSTOMER_RETURN = area.declare(
    "customer_return",
    text("product_name", required=True, help="product returned"),
    date_field("returned_on", required=True, help="date returned"),
    count("units", required=True, minimum=1, help="units returned"),
    integer("refund_cents", required=True, minimum=0, help="money refunded"),
    choice("reason", "quality", "damaged", "wrong_item", "changed_mind", required=True),
    choice("condition", "resalable", "quarantine", "disposed", required=True),
    flow="recorded>void",
    summary="One customer return at the till. A quality return "
    "is never resalable; reporting values refunds by reason so "
    "a failing batch shows up as money, not anecdotes.",
)

SHOP_WASTAGE = area.declare(
    "shop_wastage",
    text("product_name", required=True, help="product wasted"),
    date_field("wasted_on", required=True, help="date wasted"),
    count("units", required=True, minimum=1, help="units wasted"),
    integer("unit_cost_cents", required=True, minimum=0, help="cost per unit"),
    choice("reason", "expired", "damaged", "spoiled", "shrinkage", required=True),
    flow="recorded>void",
    summary="One shop wastage line. Value is units at cost, "
    "reported by reason and product; expiry wastage above "
    "damage points at ordering, not handling.",
)

CLICK_COLLECT_ORDER = area.declare(
    "click_collect_order",
    text("customer_name", required=True, help="who collects"),
    date_field("ordered_on", required=True, help="date ordered"),
    date_field("collect_on", required=True, help="promised collection date"),
    integer("total_cents", required=True, minimum=0, help="order total"),
    count("units", required=True, minimum=1, help="items in the order"),
    flow="placed>ready|cancelled; ready>collected|no_show",
    summary="One click-and-collect order. Collection is promised "
    "no earlier than ordering; reporting states fulfilment and "
    "no-show rates with the value left uncollected.",
)

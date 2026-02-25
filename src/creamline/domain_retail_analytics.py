"""Retail loyalty and gift-card liability analytics.

Declared fields only: ``loyalty_member`` (name, joined_on,
points_balance, tier, status) and ``loyalty_transaction`` (member,
transacted_on, kind earn/redeem/adjust/expire, signed points,
spend_cents). There is no programme field, so tier is the only
split, and no points-expiry date is declared anywhere: expiry
exposure ages the surviving earn lots FIFO (redemptions, expiries
and negative adjustments consume the oldest lots first) against a
stated 365-day convention, never presented as a declared policy.
Points are valued at ``POINT_VALUE_CENTS`` (one cent), the same
rate ``loyalty_report`` uses, so the two liabilities agree.
Breakage is the trailing-365-day expired share of all points that
left balances (expired over expired plus redeemed), applied to the
outstanding balance as an estimate beside the gross liability.
Gift cards carry initial/balance cents, sold_on and expires_on;
redemptions carry redeemed_on and amount_cents. Dormancy is no
redemption (or sale, if never redeemed) for over 180 days while a
balance stands. Forfeiture is balance stranded on expired cards
plus active cards already past expires_on.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.domain_retail_depth import POINT_VALUE_CENTS
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    distribution,
    grouped_by,
    ordered_by,
    ratio_bp_or_none,
)
from creamline.units import date_of, per_of

POINTS_EXPIRY_DAYS = 365
DORMANT_DAYS = 180
TIERS = ("bronze", "silver", "gold")


def _points(member: Record) -> int:
    return int(member["points_balance"] or 0)


def _tier_row(tier: str, held: list[Record]) -> dict[str, object]:
    return {"tier": tier, "members": len(held), "points": sum(_points(m) for m in held)}


def points_by_tier(members: list[Record]) -> list[dict[str, object]]:
    """Member count and points per tier, in ladder order."""
    grouped = grouped_by(members, "tier")
    return [_tier_row(tier, grouped.get(tier, [])) for tier in TIERS]


def _flow(txns: list[Record], today: date, days: int) -> dict[str, object]:
    """Earn/burn/expire/adjust movement inside a trailing window."""
    since = (today - timedelta(days=days)).isoformat()
    window = [t for t in txns if since < str(t["transacted_on"]) <= today.isoformat()]

    def total(kind: str) -> int:
        return sum(int(t["points"] or 0) for t in window if t["kind"] == kind)

    earned, redeemed, expired = total("earn"), -total("redeem"), -total("expire")
    spend = sum(int(t["spend_cents"] or 0) for t in window if t["kind"] == "earn")
    return {
        "window_days": days,
        "earned": earned,
        "redeemed": redeemed,
        "expired": expired,
        "adjusted_net": total("adjust"),
        "net_change": earned - redeemed - expired + total("adjust"),
        "burn_ratio_bp": ratio_bp_or_none(redeemed, earned),
        "earn_spend_cents": spend,
        "points_per_1000_spend_cents": per_of(earned, spend, 1000),
    }


def _fifo_lots(txns: list[Record]) -> list[tuple[date, int]]:
    """Surviving positive lots after oldest-first consumption."""
    lots: list[tuple[date, int]] = []
    for txn in ordered_by(txns, "transacted_on"):
        points, when = int(txn["points"] or 0), date_of(txn["transacted_on"])
        if when is None or points == 0:
            continue
        if points > 0:
            lots.append((when, points))
            continue
        owing = -points
        for index, (earned_on, available) in enumerate(lots):
            taken = min(available, owing)
            lots[index] = (earned_on, available - taken)
            owing -= taken
            if not owing:
                break
    return [(earned_on, points) for earned_on, points in lots if points > 0]


def _expiry_exposure(lots: list[tuple[date, int]], today: date) -> dict[str, object]:
    def within(days: int) -> int:
        return sum(
            points
            for earned_on, points in lots
            if 0 <= (earned_on + timedelta(days=POINTS_EXPIRY_DAYS) - today).days <= days
        )

    past = sum(
        p
        for earned_on, p in lots
        if (earned_on + timedelta(days=POINTS_EXPIRY_DAYS) - today).days < 0
    )
    return {
        "convention_days": POINTS_EXPIRY_DAYS,
        "fifo_points": sum(points for _, points in lots),
        "expiring_within_30d": within(30),
        "expiring_within_90d": within(90),
        "past_convention": past,
        "oldest_lot_on": min((d.isoformat() for d, _ in lots), default=None),
    }


def _member_section(members: list[Record], txns: list[Record], today: date) -> dict[str, object]:
    active = [m for m in members if m["status"] == "active"]
    outstanding = sum(_points(m) for m in active)
    ranked = sorted((_points(m) for m in active), reverse=True)
    by_member = grouped_by(txns, "member")
    lots = [lot for member in active for lot in _fifo_lots(by_member.get(str(member["code"]), []))]
    exposure = _expiry_exposure(lots, today)
    trailing = _flow(txns, today, 365)
    left = int(str(trailing["expired"])) + int(str(trailing["redeemed"]))
    breakage_bp = ratio_bp_or_none(int(str(trailing["expired"])), left)
    expected_breakage = outstanding * breakage_bp // 10_000 if breakage_bp is not None else None
    last_seen = {
        code: max(str(t["transacted_on"]) for t in rows) for code, rows in by_member.items()
    }
    dormant = [
        m
        for m in active
        if _points(m) > 0
        and (
            str(m["code"]) not in last_seen
            or (today - (date_of(last_seen[str(m["code"])]) or today)).days > DORMANT_DAYS
        )
    ]
    tiers = points_by_tier(active)
    for row in tiers:
        row["liability_cents"] = int(str(row["points"])) * POINT_VALUE_CENTS
        row["points_share_bp"] = ratio_bp_or_none(int(str(row["points"])), outstanding)
        row["mean_points"] = (
            int(str(row["points"])) // int(str(row["members"])) if row["members"] else None
        )
    return {
        "active_members": len(active),
        "members_by_status": {
            status: sum(1 for m in members if m["status"] == status)
            for status in ("active", "suspended", "closed")
        },
        "points_outstanding": outstanding,
        "liability_cents": outstanding * POINT_VALUE_CENTS,
        "point_value_cents": POINT_VALUE_CENTS,
        "by_tier": tiers,
        "non_active_points": sum(_points(m) for m in members if m["status"] != "active"),
        "zero_balance_members": sum(1 for m in active if _points(m) == 0),
        "concentration_bp": {
            f"top_{n}": ratio_bp_or_none(sum(ranked[:n]), outstanding) for n in (1, 5, 10)
        },
        "dormant_members": len(dormant),
        "dormant_points": sum(_points(m) for m in dormant),
        "flow_90d": _flow(txns, today, 90),
        "flow_365d": trailing,
        "breakage_bp_trailing_365d": breakage_bp,
        "expected_breakage_points": expected_breakage,
        "expected_breakage_cents": (
            expected_breakage * POINT_VALUE_CENTS if expected_breakage is not None else None
        ),
        "liability_after_breakage_cents": outstanding * POINT_VALUE_CENTS
        - (expected_breakage or 0) * POINT_VALUE_CENTS,
        "expiry_exposure": exposure,
        "unaged_points": outstanding - int(str(exposure["fifo_points"])),
    }


def _lag_bucket(days: int) -> str:
    for limit, label in ((7, "0_7d"), (30, "8_30d"), (90, "31_90d"), (180, "91_180d")):
        if days <= limit:
            return label
    return "over_180d"


def _card_section(cards: list[Record], redemptions: list[Record], today: date) -> dict[str, object]:
    live = [c for c in cards if c["status"] != "void"]
    active = [c for c in live if c["status"] == "active"]
    liability = sum(int(c["balance_cents"] or 0) for c in active)
    by_card = grouped_by(redemptions, "card")
    first_lags, dormant, never = [], [], 0
    for card in live:
        spends = by_card.get(str(card["code"]), [])
        sold = date_of(card["sold_on"]) or today
        if spends:
            first = min(str(s["redeemed_on"]) for s in spends)
            first_lags.append(((date_of(first) or sold) - sold).days)
            last_activity = date_of(max(str(s["redeemed_on"]) for s in spends)) or sold
        else:
            never += 1
            last_activity = sold
        if (
            card["status"] == "active"
            and int(card["balance_cents"] or 0) > 0
            and (today - last_activity).days > DORMANT_DAYS
        ):
            dormant.append(card)
    mature = [c for c in live if (today - (date_of(c["sold_on"]) or today)).days > 365]
    mature_initial = sum(int(c["initial_cents"] or 0) for c in mature)
    mature_balance = sum(int(c["balance_cents"] or 0) for c in mature)
    forfeited = sum(int(c["balance_cents"] or 0) for c in live if c["status"] == "expired")
    past_expiry = [
        c
        for c in active
        if date_of(c["expires_on"]) is not None and (date_of(c["expires_on"]) or today) < today
    ]
    dormant_cents = sum(int(c["balance_cents"] or 0) for c in dormant)
    past_expiry_cents = sum(int(c["balance_cents"] or 0) for c in past_expiry)
    redeemed_cents = sum(int(r["amount_cents"] or 0) for r in redemptions)
    initial_cents = sum(int(c["initial_cents"] or 0) for c in live)
    return {
        "cards": len(live),
        "active_cards": len(active),
        "unredeemed_balance_cents": liability,
        "initial_cents": initial_cents,
        "redeemed_cents": redeemed_cents,
        "redemption_rate_bp": ratio_bp_or_none(redeemed_cents, initial_cents),
        "never_redeemed_cards": never,
        "dormant_cards": len(dormant),
        "dormant_balance_cents": dormant_cents,
        "dormant_share_bp": ratio_bp_or_none(dormant_cents, liability),
        "dormant_card_codes": sorted(str(c["code"]) for c in dormant),
        "first_redemption_lag_days": distribution(first_lags),
        "first_redemption_lag_buckets": {
            label: sum(1 for d in first_lags if _lag_bucket(d) == label)
            for label in ("0_7d", "8_30d", "31_90d", "91_180d", "over_180d")
        },
        "mature_cohort_cards": len(mature),
        "mature_breakage_bp": ratio_bp_or_none(mature_balance, mature_initial),
        "mature_unredeemed_cents": mature_balance,
        "expiry_forfeiture_cents": forfeited + past_expiry_cents,
        "forfeited_on_expired_cards_cents": forfeited,
        "active_past_expiry_cards": len(past_expiry),
        "active_past_expiry_cents": past_expiry_cents,
        "fully_redeemed_cards": count_where(live, "status", "redeemed"),
        "mean_active_balance_cents": per_of(liability, len(active)),
    }


def loyalty_liability_report(store: Store, today: date) -> dict[str, object]:
    """Points and gift-card liability with breakage and dormancy."""
    members = store.all_records("loyalty_member")
    txns = store.all_records("loyalty_transaction", filters={"status": "recorded"})
    cards = store.all_records("gift_card")
    redemptions = store.all_records("gift_card_redemption", filters={"status": "recorded"})
    loyalty_liability_report_figures: dict[str, object] = {
        "loyalty": _member_section(members, txns, today),
        "gift_cards": _card_section(cards, redemptions, today),
        "basis": {
            "programme": "no programme field declared; tier is the only split",
            "points_expiry": "no expiry date declared; FIFO earn lots aged "
            f"against a {POINTS_EXPIRY_DAYS}-day convention",
            "breakage": "trailing 365d expired / (expired + redeemed) points",
            "dormant": f"balance standing with no movement for over {DORMANT_DAYS} days",
            "unaged_points": "balance minus FIFO lots; nonzero means points "
            "seeded or moved outside recorded transactions",
        },
    }
    return as_of_report(today, **loyalty_liability_report_figures)

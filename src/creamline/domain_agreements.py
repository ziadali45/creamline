"""Supply agreement, vendor audit, and tender rules.

A vendor holds one active agreement; milestones fall due inside
its window. Vendor audits set their own re-audit interval from
the score. A tender awards only with at least two bids and a
shortlisted winner, and a vendor bids once, before closing.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival, require_unique
from creamline.hooks import register
from creamline.store_api import Store

WEAK_SCORE_BP = 7000


def reaudit_interval_days(score_bp: int) -> int:
    """Days until the next audit is due; weak scores halve the wait."""
    return 182 if score_bp < WEAK_SCORE_BP else 365


def _agreement_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("ends_on")) <= str(values.get("starts_on")):
        raise ValidationError(
            "supply_agreement_window",
            f"agreement ends {values.get('ends_on')} no later than it "
            f"starts {values.get('starts_on')}",
        )
    if values.get("status") != "active":
        return
    rival = first_rival(
        store, "supply_agreement", {"vendor": values.get("vendor"), "status": "active"}, existing
    )
    if rival is not None:
        raise conflict(
            "supply_agreement_already_active",
            f"vendor {values.get('vendor')!r} already stands under active "
            f"agreement {rival['code']!r}",
        )


def _agreement_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "active":
        return
    rival = first_rival(
        store, "supply_agreement", {"vendor": record["vendor"], "status": "active"}, record
    )
    if rival is not None:
        raise conflict(
            "supply_agreement_already_active",
            f"vendor {record['vendor']!r} already stands under active agreement {rival['code']!r}",
        )


def _milestone_validate(store: Store, values: Record) -> None:
    agreement = store.find("supply_agreement", str(values.get("agreement")))
    if agreement is None:
        return
    due = str(values.get("due_on"))
    if not str(agreement["starts_on"]) <= due <= str(agreement["ends_on"]):
        raise conflict(
            "agreement_milestone_outside_window",
            f"milestone due {due} outside agreement {agreement['code']!r} "
            f"window {agreement['starts_on']} to {agreement['ends_on']}",
        )
    if agreement["status"] in ("expired", "terminated"):
        raise conflict(
            "agreement_milestone_closed_agreement",
            f"agreement {agreement['code']!r} is {agreement['status']}; milestones cannot be added",
        )


def _tender_validate(store: Store, values: Record, existing: Record | None) -> None:
    if str(values.get("closes_on")) < str(values.get("issued_on")):
        raise ValidationError(
            "tender_window",
            f"tender closes {values.get('closes_on')} before it was "
            f"issued {values.get('issued_on')}",
        )


def _tender_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "awarded":
        return
    bids = [
        row
        for row in store.all_records("tender_bid", filters={"tender": record["code"]})
        if row["status"] in ("submitted", "shortlisted", "awarded")
    ]
    if len(bids) < 2:
        raise conflict(
            "tender_single_bid",
            f"tender {record['code']!r} has {len(bids)} live bid(s); awarding "
            "needs at least two competing bids",
        )
    if not any(row["status"] == "awarded" for row in bids):
        raise conflict(
            "tender_no_winning_bid",
            f"tender {record['code']!r} has no awarded bid; award a bid first",
        )


def _bid_validate(store: Store, values: Record) -> None:
    tender = store.find("tender", str(values.get("tender")))
    if tender is not None:
        if tender["status"] != "open":
            raise conflict(
                "tender_bid_closed_tender",
                f"tender {tender['code']!r} is {tender['status']}; bids are closed",
            )
        if str(values.get("submitted_on")) > str(tender["closes_on"]):
            raise conflict(
                "tender_bid_late",
                f"bid submitted {values.get('submitted_on')} after tender "
                f"{tender['code']!r} closed {tender['closes_on']}",
            )
    require_unique(
        store,
        "tender_bid",
        {"tender": values.get("tender"), "vendor": values.get("vendor")},
        None,
        "tender_bid_duplicate",
        f"a bid from {values.get('vendor')!r} in tender {values.get('tender')!r}",
        where=lambda row: row["status"] in ("submitted", "shortlisted", "awarded"),
    )


def _bid_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "awarded":
        return
    rival = first_rival(
        store, "tender_bid", {"tender": record["tender"], "status": "awarded"}, record
    )
    if rival is not None:
        raise conflict(
            "tender_bid_already_awarded",
            f"tender {record['tender']!r} already awarded to bid {rival['code']!r}",
        )


register(
    "supply_agreement", validate=_agreement_validate, before_transition=_agreement_before_transition
)
register("agreement_milestone", validate_create=_milestone_validate)
register("tender", validate=_tender_validate, before_transition=_tender_before_transition)
register("tender_bid", validate_create=_bid_validate, before_transition=_bid_before_transition)

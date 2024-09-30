"""Storage domain rules: silo balances and pasteurisation minima.

Balances move only through completed transfers, in the transition
transaction: source sufficiency and destination capacity are
checked against the live rows, then both levels update together.
Pasteurisation completion checks the method's legal minimum
temperature and hold time from the recorded values.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
from creamline.summaries import merged_summary
from creamline.units import date_of, ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store

# method -> (minimum temperature mdeg, minimum hold seconds)
PASTEURISATION_MINIMA = {
    "htst": (72_000, 15),
    "batch": (63_000, 1800),
    "thermisation": (57_000, 15),
}


def _adjust_silo(store: Store, code: str, delta_ml: int, actor: str, note: str) -> None:
    silo = store.get("silo", code)
    new_level = int(silo["current_ml"] or 0) + delta_ml
    if new_level < 0:
        raise conflict(
            "silo_underflow",
            f"silo {code!r} holds {silo['current_ml']} ml; cannot move {-delta_ml} ml out",
        )
    if new_level > int(silo["capacity_ml"] or 0):
        raise conflict(
            "silo_capacity",
            f"silo {code!r} capacity {silo['capacity_ml']} ml would be exceeded at {new_level} ml",
        )
    store.adjust("silo", code, {"current_ml": new_level}, actor, action="silo_balance", detail=note)


def _transfer_validate(store: Store, values: Record, existing: Record | None) -> None:
    if values.get("from_silo") and values.get("from_silo") == values.get("to_silo"):
        raise ValidationError("transfer_self", "a transfer cannot target its source silo")
    if not values.get("from_silo") and not values.get("intake"):
        raise ValidationError("transfer_source", "a transfer needs a source silo or an intake load")


def _transfer_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "completed":
        return
    volume = int(record["volume_ml"] or 0)
    destination = store.get("silo", str(record["to_silo"]))
    if destination["status"] != "active":
        raise conflict(
            "silo_not_active",
            f"destination silo {record['to_silo']!r} is {destination['status']}",
        )
    if record.get("intake"):
        intake = store.get("milk_intake", str(record["intake"]))
        if intake["status"] not in ("accepted", "processed"):
            raise conflict(
                "intake_not_accepted",
                f"intake {record['intake']!r} is {intake['status']}; only accepted "
                "milk enters a silo",
            )
        already = store.conn.execute(
            "SELECT COALESCE(SUM(volume_ml), 0) FROM silo_transfers "
            "WHERE intake = ? AND status = 'completed'",
            (record["intake"],),
        ).fetchone()[0]
        if int(already) + volume > int(intake["volume_ml"] or 0):
            raise conflict(
                "intake_overdrawn",
                f"intake {record['intake']!r} holds {intake['volume_ml']} ml; "
                f"{already} ml already transferred, cannot move {volume} ml more",
            )
    if record.get("from_silo"):
        _adjust_silo(
            store,
            str(record["from_silo"]),
            -volume,
            actor,
            f"transfer {record['code']} out",
        )
    _adjust_silo(store, str(record["to_silo"]), volume, actor, f"transfer {record['code']} in")


def _run_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "completed":
        return
    minimum_temp, minimum_hold = PASTEURISATION_MINIMA[str(record["method"])]
    temperature = int(record["temperature_mdeg"] or 0)
    hold = int(record["hold_seconds"] or 0)
    failures = []
    if temperature < minimum_temp:
        failures.append(f"temperature {temperature} mdeg below {minimum_temp} mdeg")
    if hold < minimum_hold:
        failures.append(f"hold {hold}s below {minimum_hold}s")
    if failures:
        raise conflict(
            "pasteurisation_below_minimum",
            f"run {record['code']!r} ({record['method']}) cannot complete: "
            + "; ".join(failures)
            + "; divert the milk instead",
        )


def _expiry_validate(store: Store, values: Record, existing: Record | None) -> None:
    received, expires = date_of(values.get("received_on")), date_of(values.get("expires_on"))
    if received and expires and expires < received:
        raise ValidationError(
            "expiry_before_receipt", f"expires {expires} before received {received}"
        )


def storage_summary(store: Store) -> dict[str, object]:
    silos = []
    for row in store.all_records("silo"):
        capacity = int(row["capacity_ml"] or 0)
        current = int(row["current_ml"] or 0)
        silos.append(
            {
                "code": row["code"],
                "status": row["status"],
                "contents": row["contents"],
                "current_ml": current,
                "capacity_ml": capacity,
                "utilisation_bp": ratio_bp(current, capacity) if capacity else 0,
            }
        )
    return merged_summary(
        store,
        {
            "silos": silos,
            "total_current_ml": sum(int(str(s["current_ml"])) for s in silos),
        },
        pasteurisation="pasteurisation_run",
        cultures="starter_culture",
        rennet="rennet_lot",
    )


def expiring_inputs(store: Store, today: date, within_days: int) -> dict[str, object]:
    if within_days < 0:
        raise ValidationError("invalid_window", "within-days must not be negative")
    horizon = date.fromordinal(today.toordinal() + within_days).isoformat()
    result: dict[str, object] = {}
    for entity in ("starter_culture", "rennet_lot"):
        rows = [
            {"code": row["code"], "name": row["name"], "expires_on": row["expires_on"]}
            for row in store.all_records(entity, filters={"status": "active"})
            if str(row["expires_on"]) <= horizon
        ]
        result[entity] = rows
    return result


register(
    "silo_transfer", Hooks(validate=_transfer_validate, before_transition=_transfer_transition)
)
register("pasteurisation_run", Hooks(before_transition=_run_transition))
register("starter_culture", Hooks(validate=_expiry_validate))
register("rennet_lot", Hooks(validate=_expiry_validate))


def complete_transfer(store: Store, code: str, values: Record, actor: str) -> Record:
    """Create and complete a transfer atomically; balances move or
    nothing does, and no planned orphan is left on refusal."""
    with store.transaction():
        store.create("silo_transfer", code, values, actor)
        return store.transition("silo_transfer", code, "completed", actor)


def _propagation_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    parent = store.find("starter_culture", str(values.get("parent")))
    if parent is None:
        return
    if parent["status"] != "active":
        raise conflict(
            "culture_not_active",
            f"parent culture {parent['code']!r} is {parent['status']}",
        )
    propagated = date_of(values.get("propagated_on"))
    parent_expiry = date_of(parent["expires_on"])
    if propagated and parent_expiry and propagated > parent_expiry:
        raise conflict(
            "culture_expired",
            f"parent culture {parent['code']!r} expired {parent_expiry}; "
            f"cannot propagate on {propagated}",
        )
    if int(parent["doses"] or 0) < 1:
        raise conflict(
            "culture_no_doses",
            f"parent culture {parent['code']!r} has no doses left to propagate",
        )
    child_expiry = date_of(values.get("child_expires_on"))
    if propagated and child_expiry and child_expiry <= propagated:
        raise ValidationError(
            "child_expiry_window",
            f"child culture expires {child_expiry} on or before propagation {propagated}",
        )
    if store.find("starter_culture", str(values.get("child_code"))) is not None:
        raise conflict(
            "child_code_taken",
            f"starter culture {values.get('child_code')!r} already exists",
        )


def _propagation_after_create(store: Store, record: Record, actor: str) -> None:
    parent = store.get("starter_culture", str(record["parent"]))
    store.adjust(
        "starter_culture",
        str(record["parent"]),
        {},
        actor,
        action="culture_propagated",
        detail=f"child {record['child_code']} via {record['code']}",
        increments={"doses": -1},
    )
    store.create(
        "starter_culture",
        str(record["child_code"]),
        {
            "name": f"{parent['name']} (propagated)",
            "supplier_name": parent["supplier_name"],
            "received_on": record["propagated_on"],
            "expires_on": record["child_expires_on"],
            "doses": record["doses_produced"],
            "storage_temperature_mdeg": parent["storage_temperature_mdeg"],
            "strain": parent["strain"],
        },
        actor,
    )


def _propagation_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "void":
        return
    child = store.find("starter_culture", str(record["child_code"]))
    if child is not None and child["status"] == "active":
        store.transition("starter_culture", str(record["child_code"]), "archived", actor)


def culture_lineage(store: Store, culture_code: str) -> dict[str, object]:
    """Propagation ancestry and descendants for one culture lot."""
    culture = store.get("starter_culture", culture_code)
    propagations = store.all_records("culture_propagation")
    parent_of = {
        str(row["child_code"]): str(row["parent"])
        for row in propagations
        if row["status"] == "recorded"
    }
    children_of: dict[str, list[str]] = {}
    for row in propagations:
        if row["status"] == "recorded":
            children_of.setdefault(str(row["parent"]), []).append(str(row["child_code"]))
    ancestry: list[str] = []
    cursor = culture_code
    while cursor in parent_of and parent_of[cursor] not in ancestry:
        cursor = parent_of[cursor]
        ancestry.append(cursor)
    descendants: list[str] = []
    frontier = [culture_code]
    while frontier:
        current = frontier.pop()
        for child in children_of.get(current, []):
            if child not in descendants:
                descendants.append(child)
                frontier.append(child)
    return {
        "culture": culture["code"],
        "name": culture["name"],
        "status": culture["status"],
        "doses": culture["doses"],
        "ancestry": ancestry,
        "generation": len(ancestry),
        "descendants": sorted(descendants),
    }


register(
    "culture_propagation",
    Hooks(
        validate=_propagation_validate,
        after_create=_propagation_after_create,
        after_transition=_propagation_after_transition,
    ),
)

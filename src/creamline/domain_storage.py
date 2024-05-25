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

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.hooks import Hooks, register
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
    store.conn.execute(
        "UPDATE silos SET current_ml = ?, version = version + 1, updated_at = ? WHERE code = ?",
        (new_level, audit_log.now_iso(), code),
    )
    audit_log.append_entry(store.conn, actor, "silo_balance", "silo", code, note)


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
    return {
        "silos": silos,
        "total_current_ml": sum(int(str(s["current_ml"])) for s in silos),
        "pasteurisation_by_status": store.count_by_status("pasteurisation_run"),
        "cultures_by_status": store.count_by_status("starter_culture"),
        "rennet_by_status": store.count_by_status("rennet_lot"),
    }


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

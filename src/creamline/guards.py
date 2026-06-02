"""Shared domain guards: one home for status refusal wording.

Domain validators repeatedly refuse an operation because a related
record sits in the wrong lifecycle state. The refusal shape — typed
conflict, stable code, record label, actual status, remedy hint —
lives here so codes stay stable and messages cannot drift between
areas. Callers own which states are acceptable and what the remedy
is; this module owns only the refusal itself. The label is derived
from the error code (``quotation_not_draft`` reads "quotation"),
which keeps every call site to the facts that actually vary.
Uniqueness scans live on the store (``Store.first_rival`` and
``Store.require_unique``) beside ``conflicting_code``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.store_api import Store
from creamline.units import date_of


def require_status(
    record: Record,
    allowed: str | tuple[str, ...],
    code: str,
    hint: str = "",
) -> None:
    """Refuse unless ``record`` sits in an allowed state.

    ``allowed`` is one state name or a tuple of them; ``hint``
    states the remedy or rule ("lines are added while draft") and
    is appended after a semicolon. The error code is the caller's
    stable contract and also names the record in the message.
    """
    states = (allowed,) if isinstance(allowed, str) else allowed
    status = str(record["status"])
    if status in states:
        return
    label = code.split("_not_")[0].replace("_", " ")
    message = f"{label} {record['code']!r} is {status}"
    if hint:
        message = f"{message}; {hint}"
    raise conflict(code, message)


def stamp_when(
    entity: str, status: str, field: str, reason: str, note_field: str
) -> Callable[[Store, Record, str], None]:
    """After-transition hook stamping today's date once, on arrival.

    Several registers record when a state was reached in a date
    field the operator may also state; the stamp fills it only
    when empty, through ``adjust`` so the change is audited with
    its reason and never touches status or approval. One factory
    states that shape; callers name entity, arrival state, field,
    audit reason, and the record field quoted as the note.
    """

    def stamp(store: Store, record: Record, actor: str) -> None:
        if record["status"] == status and not record.get(field):
            store.adjust(
                entity,
                str(record["code"]),
                {field: date.today().isoformat()},
                actor,
                reason,
                str(record[note_field]),
            )

    return stamp


def require_window(values: Record, code: str, label: str) -> tuple[date | None, date | None]:
    """Refuse a starts_on/ends_on window that ends before it starts.

    Validators restated the same two date reads and comparison;
    the error code and record label are the caller's contract,
    the refusal wording lives here. The parsed window returns
    for callers that go on to test overlap against it.
    """
    starts, ends = date_of(values.get("starts_on")), date_of(values.get("ends_on"))
    if starts and ends and ends < starts:
        raise ValidationError(code, f"{label} ends {ends} before it starts {starts}")
    return starts, ends

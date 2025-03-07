"""Shared domain guards: one home for status refusal wording.

Domain validators repeatedly refuse an operation because a related
record sits in the wrong lifecycle state. The refusal shape — typed
conflict, stable code, record label, actual status, remedy hint —
lives here so codes stay stable and messages cannot drift between
areas. Callers own which states are acceptable and what the remedy
is; this module owns only the refusal itself. The label is derived
from the error code (``quotation_not_draft`` reads "quotation"),
which keeps every call site to the facts that actually vary.
"""

from __future__ import annotations

from collections.abc import Callable

from creamline.declarations import Record, Value
from creamline.errors import conflict
from creamline.store_api import Store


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


def first_rival(
    store: Store,
    entity: str,
    filters: dict[str, Value],
    existing: Record | None = None,
    *,
    where: Callable[[Record], bool] | None = None,
) -> Record | None:
    """First other record matching ``filters`` (and ``where``), or None.

    Uniqueness validators across areas share this shape: scan the
    filtered siblings, skip the record being edited, and name the
    first rival in the refusal. The filters and predicate are the
    rule; the scan is copied shape. ``where`` carries conditions
    filters cannot state (case-insensitive matches, date overlap,
    status sets).
    """
    own = str(existing["code"]) if existing else ""
    for row in store.all_records(entity, filters=filters):
        if str(row["code"]) != own and (where is None or where(row)):
            return row
    return None


def require_unique(
    store: Store,
    entity: str,
    filters: dict[str, Value],
    existing: Record | None,
    code: str,
    subject: str,
    *,
    where: Callable[[Record], bool] | None = None,
) -> None:
    """Refuse when a rival record already matches ``filters``.

    Uniqueness validators state the rival scan and the subject in
    words ("a live promise for invoice 'inv-1'"); the refusal
    shape — stable code, subject, rival code — lives here so
    messages cannot drift between areas.
    """
    rival = first_rival(store, entity, filters, existing, where=where)
    if rival is not None:
        raise conflict(code, f"{subject} already stands as {rival['code']!r}")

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

from creamline.declarations import Record
from creamline.errors import conflict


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

"""Shared sequence rules for ordered child records.

Make steps and press cycles share one rule set: sequence numbers are
unique within their parent, and an item completes only after every
earlier sequence is done or explicitly skipped. One home for the
rule; each area supplies its entity and parent field.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict

if TYPE_CHECKING:
    from creamline.store import Store


def check_sequence_unique(
    store: Store,
    entity: str,
    parent_field: str,
    values: Record,
    existing: Record | None,
    *,
    sequence_field: str = "sequence",
) -> None:
    parent = str(values.get(parent_field))
    rows = store.all_records(entity, filters={parent_field: parent})
    own = existing["code"] if existing else None
    for row in rows:
        if row["code"] != own and int(row[sequence_field] or 0) == int(
            values.get(sequence_field) or 0
        ):
            raise conflict(
                "sequence_duplicate",
                f"{entity} {parent_field} {parent!r} already has sequence "
                f"{values.get(sequence_field)} ({row['code']!r})",
            )


def check_earlier_settled(
    store: Store,
    entity: str,
    parent_field: str,
    record: Record,
    *,
    sequence_field: str = "sequence",
    label_field: str = "step_name",
    pending_status: str = "pending",
) -> None:
    parent = str(record[parent_field])
    rows = store.all_records(entity, filters={parent_field: parent})
    earlier = [
        row
        for row in rows
        if int(row[sequence_field] or 0) < int(record[sequence_field] or 0)
        and row["status"] == pending_status
    ]
    if earlier:
        names = ", ".join(
            f"{row[sequence_field]}:{row[label_field]}"
            for row in sorted(earlier, key=lambda row: int(row[sequence_field] or 0))
        )
        raise conflict(
            "sequence_out_of_order",
            f"{entity} {record[sequence_field]}:{record[label_field]} cannot "
            f"complete before earlier pending items: {names}",
        )

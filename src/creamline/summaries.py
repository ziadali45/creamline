"""Shared summary and report shapes in one home.

Every area summary reports some entities by lifecycle status.
The shape — ``<key>_by_status`` mapping every declared state to
its count, zeros included — is defined once here so summaries
cannot drift in naming or in omitting empty states.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from creamline.store import Store


def by_status(store: Store, **entities: str) -> dict[str, dict[str, int]]:
    """Status counts for named entities, keyed ``<key>_by_status``."""
    return {f"{key}_by_status": store.count_by_status(entity) for key, entity in entities.items()}


def merged_summary(store: Store, extra: dict[str, object], **entities: str) -> dict[str, object]:
    """Area summary: status counts merged with the area's figures."""
    return {**by_status(store, **entities), **extra}


_T = TypeVar("_T")


def pick(row: Mapping[str, _T], *fields: str) -> dict[str, _T]:
    """Copy named fields from a record row into a report dict.

    Report rows across areas name the same record fields the
    same way; spelling ``"code": row["code"]`` per entry per
    report is copied shape, not information. The field list is
    the information, so it is what the call site states.
    """
    return {field: row[field] for field in fields}

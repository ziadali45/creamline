"""Shared summary shapes: status counts in one home.

Every area summary reports some entities by lifecycle status.
The shape — ``<key>_by_status`` mapping every declared state to
its count, zeros included — is defined once here so summaries
cannot drift in naming or in omitting empty states.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from creamline.store import Store


def by_status(store: Store, **entities: str) -> dict[str, dict[str, int]]:
    """Status counts for named entities, keyed ``<key>_by_status``."""
    return {f"{key}_by_status": store.count_by_status(entity) for key, entity in entities.items()}

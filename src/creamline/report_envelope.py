"""Analytics report envelope: period, basis, sections, gaps.

Every period analytics report states the same envelope, in the same
order, so consumers never guess where a figure's provenance lives:

- ``period``: the ``YYYY-MM`` the figures cover; a malformed period
  refuses here even when a caller forgot to validate it earlier.
- ``basis``: how each figure family was computed -- cohort, joins,
  what is counted beside rather than dropped. Every entry must be
  stated text; an empty basis is a report that cannot be audited.
- named sections: the figures themselves, in the caller's order.
- ``gaps`` last, when given: figures no record carries, stated
  ``None`` with their reason in the basis. A gap that has gained a
  value is no longer a gap; it must move into a section, so a
  non-``None`` gap refuses instead of silently changing meaning.

One home for this shape: twenty-odd analytics modules previously
restated ``period_report(period, basis=_BASIS, ..., gaps=...)`` with
the key order drifting between them (basis last in two, gaps inline
in others). The figures and their basis text stay in each module;
only the envelope construction lives here.
"""

from __future__ import annotations

from collections.abc import Mapping

from creamline.errors import CreamlineError
from creamline.units import period_bounds, previous_period


def _check_basis(basis: Mapping[str, str] | str) -> None:
    """Basis must state its text: entries, or one stated sentence.

    Most reports state basis per figure family; a report whose whole
    basis is one sentence (mass balance: density and rounding) states
    that sentence. Either way it must be present and non-empty.
    """
    if isinstance(basis, str):
        if not basis.strip():
            raise CreamlineError(
                "report_basis_invalid",
                "an analytics report must state the basis of its figures",
            )
        return
    if not basis:
        raise CreamlineError(
            "report_basis_invalid",
            "an analytics report must state the basis of its figures",
        )
    for name, text in basis.items():
        if not isinstance(text, str) or not text.strip():
            raise CreamlineError(
                "report_basis_invalid",
                f"basis entry {name!r} must state how the figure was computed",
            )


def _check_gaps(gaps: Mapping[str, object]) -> None:
    """Gaps are unrecorded figures: every value must still be None."""
    for name, value in gaps.items():
        if value is not None:
            raise CreamlineError(
                "report_gap_figured",
                f"gap {name!r} now has a value; move it into a report section",
            )


def analytics_report(
    period: str,
    basis: Mapping[str, str] | str,
    *section_maps: Mapping[str, object],
    gaps: Mapping[str, object] | None = None,
    **sections: object,
) -> dict[str, object]:
    """Build one period analytics envelope, validating its invariants.

    Sections keep the caller's order between ``basis`` and ``gaps``:
    positional section maps first (a totals dict composed into the
    envelope), then keyword sections. A later section with the same
    name as an earlier one refuses rather than silently replacing
    it. A report with no sections states nothing and refuses.
    Section names cannot shadow ``period``/``basis``/``gaps``.
    """
    period_bounds(period)
    _check_basis(basis)
    merged: dict[str, object] = {}
    for section_map in (*section_maps, sections):
        for name, value in section_map.items():
            if name in merged or name in ("period", "basis", "gaps"):
                raise CreamlineError(
                    "report_section_duplicate",
                    f"section {name!r} is stated twice or shadows the envelope",
                )
            merged[name] = value
    if not merged:
        raise CreamlineError(
            "report_sections_empty",
            "an analytics report must state at least one figure section",
        )
    stated = basis if isinstance(basis, str) else dict(basis)
    report: dict[str, object] = {"period": period, "basis": stated, **merged}
    if gaps is not None:
        _check_gaps(gaps)
        report["gaps"] = dict(gaps)
    return report


def previous_section(
    period: str, previous: Mapping[str, object], **extra: object
) -> dict[str, object]:
    """Previous-period section: its period, headline figures, then extras.

    Flow reports restated ``{"period": previous_period(period),
    **previous, <deltas>}`` in sixteen modules; the order is the
    contract (period first, headline figures, deltas last), so it
    lives here and callers state only their delta derivations.
    """
    return {"period": previous_period(period), **previous, **extra}

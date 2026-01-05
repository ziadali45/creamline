"""Report envelope: one shape, validated invariants, gaps last."""

from __future__ import annotations

from conftest import refuses, refuses_period

from creamline.report_envelope import analytics_report

BASIS = {"cohort": "records dated in period, void beside"}


def test_envelope_order_period_basis_sections_gaps() -> None:
    report = analytics_report(
        "2026-06",
        BASIS,
        headline={"records": 3},
        by_kind={"cheddar": 2},
        gaps={"cost_cents": None},
    )
    assert list(report) == ["period", "basis", "headline", "by_kind", "gaps"]
    assert report["period"] == "2026-06"
    assert report["basis"] == BASIS
    assert report["headline"] == {"records": 3}
    assert report["gaps"] == {"cost_cents": None}


def test_envelope_without_gaps_omits_the_key() -> None:
    report = analytics_report("2026-06", BASIS, headline={"records": 0})
    assert list(report) == ["period", "basis", "headline"]


def test_envelope_copies_basis_and_gaps() -> None:
    basis = {"cohort": "dated in period"}
    gaps: dict[str, object] = {"cost_cents": None}
    report = analytics_report("2026-06", basis, headline={}, gaps=gaps)
    basis["cohort"] = "mutated after"
    gaps["cost_cents"] = 100
    assert report["basis"] == {"cohort": "dated in period"}
    assert report["gaps"] == {"cost_cents": None}


def test_envelope_refuses_malformed_period() -> None:
    refuses_period(lambda: analytics_report("June 2026", BASIS, headline={}))
    refuses_period(lambda: analytics_report("2026-13", BASIS, headline={}))
    refuses_period(lambda: analytics_report("", BASIS, headline={}))


def test_envelope_refuses_empty_basis() -> None:
    with refuses("report_basis_invalid"):
        analytics_report("2026-06", {}, headline={"records": 1})


def test_envelope_refuses_blank_basis_text() -> None:
    with refuses("report_basis_invalid"):
        analytics_report("2026-06", {"cohort": "  "}, headline={"records": 1})
    with refuses("report_basis_invalid"):
        analytics_report("2026-06", {"cohort": ""}, headline={"records": 1})


def test_envelope_refuses_figured_gap() -> None:
    with refuses("report_gap_figured"):
        analytics_report("2026-06", BASIS, headline={"records": 1}, gaps={"cost_cents": 0})


def test_envelope_refuses_no_sections() -> None:
    with refuses("report_sections_empty"):
        analytics_report("2026-06", BASIS)
    with refuses("report_sections_empty"):
        analytics_report("2026-06", BASIS, gaps={"cost_cents": None})


def test_envelope_section_values_pass_through_untouched() -> None:
    section = {"nested": [1, 2, 3], "none_figure": None}
    report = analytics_report("2026-06", BASIS, detail=section)
    assert report["detail"] is section


def test_envelope_accepts_basis_stated_as_one_sentence() -> None:
    report = analytics_report(
        "2026-06", "1 ml counted as 1 g, half up per record", headline={"ml": 10}
    )
    assert report["basis"] == "1 ml counted as 1 g, half up per record"
    with refuses("report_basis_invalid"):
        analytics_report("2026-06", "   ", headline={"ml": 10})


def test_envelope_composes_section_maps_before_keywords() -> None:
    totals = {"lines": 4, "revenue_cents": 900}
    report = analytics_report("2026-06", BASIS, totals, by_status={"open": 1})
    assert list(report) == ["period", "basis", "lines", "revenue_cents", "by_status"]
    assert report["revenue_cents"] == 900


def test_envelope_refuses_duplicate_or_shadowing_sections() -> None:
    with refuses("report_section_duplicate"):
        analytics_report("2026-06", BASIS, {"lines": 1}, lines=2)
    with refuses("report_section_duplicate"):
        analytics_report("2026-06", BASIS, {"basis": "restated"}, headline={})
    with refuses("report_section_duplicate"):
        analytics_report("2026-06", BASIS, {"gaps": {}}, headline={})

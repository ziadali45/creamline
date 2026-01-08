"""Exact-integer units and typed error contract."""

from __future__ import annotations

from datetime import date

import pytest
from conftest import refuses, refuses_period

from creamline import units
from creamline.errors import (
    ConflictError,
    CreamlineError,
    EnvironmentError_,
    NotFoundError,
    PermissionDeniedError,
    TransitionError,
    ValidationError,
)


def test_parse_int_is_strict() -> None:
    assert units.parse_int("42", "volume") == 42
    assert units.parse_int("-7", "volume") == -7
    for raw in ("4.2", "1e3", "", "+42", "0x10"):
        with pytest.raises(ValidationError) as caught:
            units.parse_int(raw, "volume")
        assert caught.value.code == "invalid_integer"
        assert caught.value.exit_status == 2


def test_parse_cents_refuses_fractional_cents() -> None:
    assert units.parse_cents("12.34", "price") == 1234
    assert units.parse_cents("12", "price") == 1200
    assert units.parse_cents("0.01", "price") == 1
    assert units.parse_cents("-3.50", "price") == -350
    for raw in ("12.345", "abc", "", "1,000.00"):
        with pytest.raises(ValidationError) as caught:
            units.parse_cents(raw, "price")
        assert caught.value.code in {"invalid_money", "fractional_cents"}


def test_formatters_are_exact() -> None:
    assert units.format_cents(1234) == "12.34"
    assert units.format_cents(-5) == "-0.05"
    assert units.format_ml(4_200_000) == "4200.000 L"
    assert units.format_ml(250) == "0.250 L"
    assert units.format_grams(12_500) == "12.500 kg"
    assert units.format_grams(900) == "0.900 kg"
    assert units.format_bp(390) == "3.90%"
    assert units.format_mdeg(4200) == "4.200 C"
    assert units.format_mdeg(-1500) == "-1.500 C"


def test_dates() -> None:
    assert units.parse_date("2026-06-01", "received_on") == date(2026, 6, 1)
    with refuses("invalid_date"):
        units.parse_date("2026-13-01", "received_on")
    with refuses("invalid_date"):
        units.parse_date("01/06/2026", "received_on")
    assert units.date_of("2026-06-01") == date(2026, 6, 1)
    assert units.date_of(None) is None
    with refuses("invalid_date"):
        units.date_of("not-a-date")
    assert units.add_days(date(2026, 1, 31), 1) == date(2026, 2, 1)
    assert units.days_between(date(2026, 1, 1), date(2026, 1, 31)) == 30


def test_ratio_bp_half_up_and_zero_refused() -> None:
    assert units.ratio_bp(1, 3) == 3333
    assert units.ratio_bp(1, 8) == 1250
    assert units.ratio_bp(3, 20000) == 2  # 1.5 bp rounds half-up
    with pytest.raises(ValidationError) as caught:
        units.ratio_bp(1, 0)
    assert caught.value.code == "zero_denominator"


def test_apply_bp_and_weighted_average() -> None:
    assert units.apply_bp(10_000, 390) == 390
    assert units.apply_bp(999, 5000) == 500  # 499.5 rounds half-up
    assert units.weighted_average_bp([(100, 390), (300, 410)]) == 405
    with refuses("zero_denominator"):
        units.weighted_average_bp([])
    with refuses("zero_denominator"):
        units.weighted_average_bp([(0, 390)])


def test_split_exact_largest_remainder() -> None:
    assert units.split_exact(100, [1, 1, 1]) == [34, 33, 33]
    assert units.split_exact(101, [2, 1]) == [67, 34]
    assert sum(units.split_exact(99991, [7, 11, 13, 17])) == 99991
    with refuses("empty_split"):
        units.split_exact(100, [])
    with refuses("zero_denominator"):
        units.split_exact(100, [0, 0])
    with refuses("negative_weight"):
        units.split_exact(100, [1, -1])


def test_clamp_refused_never_silently_corrects() -> None:
    assert units.clamp_refused(5, 0, 10, "fat_bp") == 5
    with pytest.raises(ValidationError) as caught:
        units.clamp_refused(11, 0, 10, "fat_bp")
    assert "fat_bp" in str(caught.value)


def test_error_exit_contract() -> None:
    assert ValidationError("x", "y").exit_status == 2
    assert EnvironmentError_("x", "y").exit_status == 2
    assert NotFoundError("x", "y").exit_status == 1
    assert ConflictError("x", "y").exit_status == 1
    assert TransitionError("x", "y").exit_status == 1
    assert PermissionDeniedError("x", "y").exit_status == 1
    err = CreamlineError("stable_code", "message")
    assert err.code == "stable_code"
    assert str(err) == "message"


def test_period_bounds_are_real_calendar_months() -> None:
    from datetime import date

    from creamline.units import period_bounds

    assert period_bounds("2026-06") == (date(2026, 6, 1), date(2026, 6, 30))
    assert period_bounds("2028-02") == (date(2028, 2, 1), date(2028, 2, 29))
    assert period_bounds("2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    for bad in ("2026-13", "2026-00", "2026-6", "June 2026", "202606"):
        refuses_period(lambda bad=bad: period_bounds(bad))


def test_grouped_by_field_filter_and_derived_key() -> None:
    from creamline.summaries import grouped_by

    rows = [
        {"code": "a", "pack": "p-1", "status": "packed"},
        {"code": "b", "pack": "p-1", "status": "void"},
        {"code": "c", "pack": "p-2", "status": "packed"},
    ]
    by_pack = grouped_by(rows, "pack", where=lambda row: row["status"] == "packed")
    assert {key: [row["code"] for row in group] for key, group in by_pack.items()} == {
        "p-1": ["a"],
        "p-2": ["c"],
    }
    assert by_pack.get("missing", []) == []
    derived = grouped_by(rows, lambda row: str(row["status"]).upper())
    assert sorted(derived) == ["PACKED", "VOID"]
    assert grouped_by([], "pack") == {}


def test_record_integer_coercion_variants_keep_their_semantics() -> None:
    row = {"stored": 42, "text": "17", "none": None, "empty": ""}
    assert units.int_field(row, "stored") == 42
    assert units.int_field(row, "text") == 17
    assert units.int_field(row, "missing") == 0
    assert units.int_field(row, "none") == 0
    assert units.int_field(row, "empty") == 0
    assert units.stored_int_field(row, "stored") == 42
    assert units.stored_int_field(row, "text") == 17
    assert units.stored_int_field(row, "none") == 0
    with pytest.raises(KeyError):
        units.stored_int_field(row, "missing")
    assert units.required_int_field(row, "text") == 17
    assert units.required_int_field(row, "none") == 0
    with pytest.raises(KeyError):
        units.required_int_field(row, "missing")
    assert units.int_value("9") == 9
    assert units.int_value(None) == 0
    assert units.int_value("") == 0
    with pytest.raises(ValueError):
        units.int_field({"fraction": "4.2"}, "fraction")

"""Exact integer quantities: money, volumes, masses, ratios, dates.

All arithmetic in Creamline is integer arithmetic. Money is USD
cents, milk volume is millilitres, cheese mass is grams, temperature
is milli-degrees Celsius, and ratios are basis points (10000 = 100%).
Parsing refuses fractional cents and non-integer quantities instead
of rounding them silently.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from creamline.errors import ValidationError

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

_INT_RE = re.compile(r"^-?\d+$")
_MONEY_RE = re.compile(r"^-?\d+(\.\d{1,2})?$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_int(raw: str, field: str) -> int:
    """Parse a strict integer; decimals and junk are refused."""
    text = raw.strip()
    if not _INT_RE.match(text):
        raise ValidationError("invalid_integer", f"{field} must be an integer, got {raw!r}")
    return int(text)


def parse_cents(raw: str, field: str) -> int:
    """Parse a decimal money amount into exact cents.

    Accepts ``12``, ``12.3`` and ``12.34``; refuses fractional cents
    such as ``12.345`` rather than rounding them away.
    """
    text = raw.strip()
    if not _MONEY_RE.match(text):
        raise ValidationError(
            "invalid_money", f"{field} must be an amount with at most two decimals, got {raw!r}"
        )
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValidationError("invalid_money", f"{field} is not a money amount: {raw!r}") from None
    return int(value * 100)


def int_field(row: Mapping[str, object], field: str) -> int:
    """One integer field of a record; missing, ``None`` or empty is zero.

    Stored values may arrive as text, so the value is read through
    ``str`` before ``int``: ``"42"`` and ``42`` both read as 42, while
    a fractional value refuses instead of truncating.
    """
    return int(str(row.get(field) or 0))


def stored_int_field(row: Mapping[str, str | int | None], field: str) -> int:
    """One stored integer field, read directly; the key must be present.

    Unlike :func:`int_field` there is no text round-trip and no
    missing-key default: a missing key raises ``KeyError`` and a
    ``None`` or empty value reads as zero.
    """
    return int(row[field] or 0)


def required_int_field(row: Mapping[str, object], field: str) -> int:
    """One integer field whose key must be present, text parsed as int.

    Missing key raises ``KeyError``; ``None`` or empty reads as zero.
    """
    return int(str(row[field] or 0))


def int_value(value: object) -> int:
    """One bare stored value as int; ``None`` or empty is zero."""
    return int(str(value or 0))


def format_cents(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    whole, part = divmod(abs(cents), 100)
    return f"{sign}{whole}.{part:02d}"


def format_ml(millilitres: int) -> str:
    """Render millilitres as litres with three decimals, exactly."""
    sign = "-" if millilitres < 0 else ""
    whole, part = divmod(abs(millilitres), 1000)
    return f"{sign}{whole}.{part:03d} L"


def format_grams(grams: int) -> str:
    sign = "-" if grams < 0 else ""
    whole, part = divmod(abs(grams), 1000)
    return f"{sign}{whole}.{part:03d} kg"


def format_bp(basis_points: int) -> str:
    """Render basis points as a percentage with two decimals."""
    sign = "-" if basis_points < 0 else ""
    whole, part = divmod(abs(basis_points), 100)
    return f"{sign}{whole}.{part:02d}%"


def format_mdeg(milli_degrees: int) -> str:
    sign = "-" if milli_degrees < 0 else ""
    whole, part = divmod(abs(milli_degrees), 1000)
    return f"{sign}{whole}.{part:03d} C"


def parse_date(raw: str, field: str) -> date:
    text = raw.strip()
    if not _DATE_RE.match(text):
        raise ValidationError("invalid_date", f"{field} must be YYYY-MM-DD, got {raw!r}")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValidationError("invalid_date", f"{field} is not a real date: {raw!r}") from None


_PERIOD_RE = re.compile(r"^(\d{4})-(\d{2})$")


def period_bounds(period: str) -> tuple[date, date]:
    """Inclusive first and last day of a YYYY-MM period.

    One home for period validation: a shape check alone would
    accept 2026-13, so the month must be a real calendar month
    and the bounds come from the calendar, leap years included.
    """
    match = _PERIOD_RE.match(period)
    if match is None:
        raise ValidationError("invalid_period", f"period {period!r} is not YYYY-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValidationError("invalid_period", f"period {period!r} is not YYYY-MM")
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def previous_period(period: str) -> str:
    """The YYYY-MM before a period, refusing a malformed period."""
    start, _end = period_bounds(period)
    year, month = (start.year - 1, 12) if start.month == 1 else (start.year, start.month - 1)
    return f"{year:04d}-{month:02d}"


_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def minutes_of_day(raw: object, field: str) -> int:
    """Parse an HH:MM wall-clock time to minutes since midnight."""
    text = str(raw or "")
    if not _TIME_RE.match(text):
        raise ValidationError("invalid_time", f"{field} must be HH:MM, got {text!r}")
    hours, minutes = text.split(":")
    return int(hours) * 60 + int(minutes)


def date_of(value: object) -> date | None:
    """Coerce a stored date string to a date; missing stays missing."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return parse_date(str(value), "date")


def add_days(day: date, days: int) -> date:
    return day + timedelta(days=days)


def days_between(start: date, end: date) -> int:
    return (end - start).days


def span_days(first: object, last: object) -> int | None:
    """Whole days last minus first; a missing end states None."""
    start, end = date_of(first), date_of(last)
    return (end - start).days if start and end else None


def ratio_bp(part: int, whole: int) -> int:
    """Basis-point ratio, rounded half up; a zero whole is refused.

    Callers that can legitimately see a zero whole must decide what
    it means in the domain instead of receiving a silent zero here.
    """
    if whole == 0:
        raise ValidationError("zero_denominator", "ratio denominator must not be zero")
    scaled = part * 10000
    quotient, remainder = divmod(abs(scaled), abs(whole))
    if remainder * 2 >= abs(whole):
        quotient += 1
    if (scaled < 0) != (whole < 0):
        quotient = -quotient
    return quotient


def delta_bp(current: int, previous: int) -> int | None:
    """Signed change in bp of the previous figure, floored toward zero.

    ``None`` when there is no previous figure to change from; the
    magnitude floors toward zero so a fall never overstates itself
    the way floor division of a negative numerator would.
    """
    if not previous:
        return None
    delta = current - previous
    return delta * 10_000 // previous if delta >= 0 else -((-delta) * 10_000 // previous)


def per_of(total: int, denominator: int, scale: int = 1) -> int | None:
    """``total * scale // denominator``, floored; zero base is None.

    The per-unit spelling restated per report (per kg, per visitor,
    tenths, per 1000L); numerator, denominator and scale are the
    information, the floor and the empty-base None live here.
    """
    return total * scale // denominator if denominator else None


def mean_of(values: Iterable[int]) -> int | None:
    """Floor-divided signed mean; empty is None, never a silent zero."""
    held = list(values)
    return sum(held) // len(held) if held else None


def delta_or_none(current: int | None, previous: int | None) -> int | None:
    """Delta bp, or None when either side does not exist."""
    return None if current is None or previous is None else delta_bp(current, previous)


def apply_bp(amount: int, basis_points: int) -> int:
    """``amount * bp / 10000`` rounded half up, sign aware."""
    product = amount * basis_points
    quotient, remainder = divmod(abs(product), 10000)
    if remainder * 2 >= 10000:
        quotient += 1
    return -quotient if product < 0 else quotient


def weighted_average_bp(pairs: list[tuple[int, int]]) -> int:
    """Volume-weighted average of basis-point values.

    ``pairs`` are (weight, value_bp). Empty or zero-weight input is
    refused: an average of nothing is a domain decision, not zero.
    """
    total_weight = sum(weight for weight, _ in pairs)
    if total_weight <= 0:
        raise ValidationError("zero_denominator", "weighted average needs positive total weight")
    total = sum(weight * value for weight, value in pairs)
    quotient, remainder = divmod(total, total_weight)
    if remainder * 2 >= total_weight:
        quotient += 1
    return quotient


def split_exact(total: int, weights: list[int]) -> list[int]:
    """Split ``total`` across ``weights`` so parts sum exactly.

    Largest-remainder allocation: every part is the floor share, and
    the leftover units go to the largest fractional remainders, ties
    broken by position so the result is deterministic.
    """
    if not weights:
        raise ValidationError("empty_split", "cannot split across no weights")
    if any(weight < 0 for weight in weights):
        raise ValidationError("negative_weight", "split weights must not be negative")
    weight_sum = sum(weights)
    if weight_sum == 0:
        raise ValidationError("zero_denominator", "split weights must not all be zero")
    floors = [total * weight // weight_sum for weight in weights]
    leftover = total - sum(floors)
    order = sorted(
        range(len(weights)), key=lambda i: (-(total * weights[i] - floors[i] * weight_sum), i)
    )
    for index in order[:leftover]:
        floors[index] += 1
    return floors


def clamp_refused(value: int, minimum: int, maximum: int, field: str) -> int:
    """Return value if inside bounds; refuse instead of clamping."""
    if value < minimum or value > maximum:
        raise ValidationError(
            "out_of_range", f"{field} must be between {minimum} and {maximum}, got {value}"
        )
    return value

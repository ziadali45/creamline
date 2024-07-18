"""Declaration guards and value validation refusal paths."""

from __future__ import annotations

import pytest
from conftest import SeedStore, refuses

from creamline.declarations import Field, choice, count, plural_name, ref, text
from creamline.registry import entity
from creamline.validation import validate_values

WIDGET = entity(
    "widget",
    (
        text("name", required=True),
        count("size", minimum=1, maximum=10, default=3),
        choice("colour", ("red", "blue"), default="red"),
    ),
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("silo", "silos"),
        ("shift", "shifts"),
        ("batch", "batches"),
        ("box", "boxes"),
        ("utility", "utilities"),
        ("day", "days"),
        ("class", "classes"),
    ],
)
def test_plural_name_rules(name: str, expected: str) -> None:
    assert plural_name(name) == expected


def test_field_declaration_guards() -> None:
    with refuses("unknown_kind"):
        Field("thing", kind="blob")
    with refuses("missing_choices"):
        Field("colour", kind="choice")
    with refuses("missing_ref"):
        Field("owner", kind="ref")
    assert ref("owner", "actor").ref == "actor"


def test_field_named_lookup() -> None:
    assert WIDGET.field_named("size") is not None
    assert WIDGET.field_named("ghost") is None
    assert WIDGET.table_name() == "widgets"


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({"name": None}, "missing_field"),
        ({"name": "   "}, "missing_field"),
        ({}, "missing_field"),
        ({"name": "w", "size": True}, "invalid_integer"),
        ({"name": "w", "size": "big"}, "invalid_integer"),
        ({"name": "w", "size": 0}, "out_of_range"),
        ({"name": "w", "size": 11}, "out_of_range"),
        ({"name": 42}, "invalid_text"),
        ({"name": "w", "colour": "green"}, "invalid_choice"),
        ({"name": "w", "surprise": 1}, "unknown_field"),
    ],
)
def test_validate_values_refusals(values: dict, code: str) -> None:
    with refuses(code):
        validate_values(WIDGET, values)


def test_validate_values_defaults_and_partial() -> None:
    cleaned = validate_values(WIDGET, {"name": "  sprocket  "})
    assert cleaned == {"name": "sprocket", "size": 3, "colour": "red"}
    assert validate_values(WIDGET, {"size": 5}, partial=True) == {"size": 5}
    assert validate_values(WIDGET, {}, partial=True) == {}


def test_bool_field_accepts_only_zero_or_one(seeded: SeedStore) -> None:
    actor = seeded.make("actor", "temp", display_name="Temp", role="viewer", must_rotate=True)
    assert actor["must_rotate"] == 1
    with refuses("invalid_bool"):
        seeded.make("actor", "temp2", display_name="Temp", role="viewer", must_rotate=2)

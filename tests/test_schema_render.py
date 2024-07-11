"""Schema DDL derivation and output rendering outcomes."""

from __future__ import annotations

import pytest
from conftest import refuses

from creamline.declarations import count, ref, text
from creamline.registry import Registry, entity
from creamline.render import (
    human_value,
    render_json,
    render_record,
    render_rows,
    render_value,
)
from creamline.schema import (
    column_ddl,
    ddl_for,
    ident,
    index_ddl,
    known_columns,
    migration_statements,
)

WIDGET = entity(
    "widget",
    (
        text("name", required=True, unique=True),
        count("size", default=3),
        text("note", default="o'clock"),
        ref("owner", "actor"),
    ),
    flow="new>done|void",
)


def test_ident_allowlist_refuses_injection_shapes() -> None:
    assert ident("silo_transfers") == '"silo_transfers"'
    for bad in ("Silo", "silo; DROP TABLE actors", "silo-name", "9lives", ""):
        with refuses("bad_identifier"):
            ident(bad)


def test_column_ddl_required_unique_and_defaults() -> None:
    assert column_ddl(text("name", required=True, unique=True)) == ('"name" TEXT NOT NULL UNIQUE')
    assert column_ddl(count("size", default=3)) == '"size" INTEGER DEFAULT 3'
    # String defaults are single-quote escaped, never interpolated raw.
    assert column_ddl(text("note", default="o'clock")) == "\"note\" TEXT DEFAULT 'o''clock'"
    assert column_ddl(text("plain")) == '"plain" TEXT'


def test_ddl_and_indexes_derive_from_declaration() -> None:
    ddl = ddl_for(WIDGET)
    assert ddl.startswith('CREATE TABLE IF NOT EXISTS "widgets" (')
    assert '"name" TEXT NOT NULL UNIQUE' in ddl
    assert "code TEXT NOT NULL UNIQUE" in ddl
    indexes = index_ddl(WIDGET)
    assert indexes[0].endswith('"widgets" (status)')
    assert any('"idx_widgets_owner"' in item for item in indexes)
    statements = migration_statements([WIDGET])
    assert statements[0] == ddl
    assert len(statements) == 1 + len(indexes)


def test_known_columns_is_the_closed_filter_set() -> None:
    columns = known_columns(Registry(), WIDGET)
    assert {"code", "status", "name", "size", "note", "owner"} <= columns
    assert "password" not in columns


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("amount_cents", 123456, "1234.56"),
        ("volume_ml", 4_200_000, "4200.000 L"),
        ("weight_grams", 10_500, "10.500 kg"),
        ("fat_bp", 3750, "37.50%"),
        ("temperature_mdeg", 72_500, "72.500 C"),
        ("name", "Hill Farm", "Hill Farm"),
        ("count", 7, "7"),
        ("missing", None, "-"),
    ],
)
def test_human_value_formats_by_unit_suffix(key: str, value: object, expected: str) -> None:
    assert human_value(key, value) == expected  # type: ignore[arg-type]


def test_render_record_orders_code_status_version_first() -> None:
    rendered = render_record(
        {
            "name": "Silo 1",
            "version": 2,
            "status": "active",
            "code": "silo-1",
            "capacity_ml": 10_000_000,
            "note": None,
        }
    )
    lines = rendered.splitlines()
    assert lines[:3] == ["code: silo-1", "status: active", "version: 2"]
    assert "capacity_ml: 10000.000 L" in lines
    assert "note: -" in lines


def test_render_rows_table_and_empty() -> None:
    assert render_rows([], 0) == "no records (total 0)"
    rows = [
        {
            "code": "silo-1",
            "status": "active",
            "current_ml": 1000,
            "created_at": "x",
            "updated_at": "y",
            "created_by": "mia",
        },
        {
            "code": "silo-2",
            "status": "active",
            "current_ml": 2_500_000,
            "created_at": "x",
            "updated_at": "y",
            "created_by": "mia",
        },
    ]
    rendered = render_rows(rows, 5)
    assert "created_at" not in rendered
    assert "silo-1" in rendered and "2500.000 L" in rendered
    assert rendered.endswith("(2 of 5)")


def test_render_value_nested_shapes() -> None:
    payload = {
        "total_cents": 1500,
        "by_status": {"active": 2, "archived": 1},
        "rows": [{"code": "a", "units": 3}, {"code": "b", "units": 4}],
        "tags": ["fresh", "local"],
        "ok": True,
        "missing": None,
    }
    rendered = render_value(payload)
    assert "total_cents: 15.00" in rendered
    assert "by_status:" in rendered and "  active: 2" in rendered
    assert "rows: 2 item(s)" in rendered and "code=a" in rendered
    assert "  fresh" in rendered
    assert "ok: True" in rendered
    assert "missing: -" in rendered
    assert render_value("plain") == "plain"
    assert render_value([{"code": "a"}, {"code": "b"}]).count("code:") == 2
    assert render_value(42) == "42"


def test_render_json_is_sorted_and_stable() -> None:
    assert render_json({"b": 1, "a": [2]}) == '{\n  "a": [\n    2\n  ],\n  "b": 1\n}'

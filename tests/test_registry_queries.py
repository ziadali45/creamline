"""Registry refusal paths and set-based query aggregates."""

from __future__ import annotations

from conftest import SeedStore, refuses
from test_suppliers import seed_supplier

from creamline.declarations import count, text
from creamline.registry import Registry, entity, parse_flow
from creamline.store_queries import codes_exist, registry_counts


def declared(name: str = "widget", group: str = "things", **kwargs: object) -> object:
    base = entity(name, (text("name"),), **kwargs)  # type: ignore[arg-type]
    from dataclasses import replace

    return replace(base, group=group)


def test_registry_refuses_duplicates_and_unknowns() -> None:
    registry = Registry()
    registry.group("things", "test things")
    registry.group("things", "test things")  # same summary is idempotent
    with refuses("duplicate_group"):
        registry.group("things", "different summary")
    registry.add(declared())  # type: ignore[arg-type]
    with refuses("duplicate_entity"):
        registry.add(declared())  # type: ignore[arg-type]
    with refuses("unknown_group"):
        registry.add(declared("gadget", group="nowhere"))  # type: ignore[arg-type]
    with refuses("duplicate_table"):
        registry.add(declared("gadget", table="widgets"))  # type: ignore[arg-type]
    with refuses("unknown_entity"):
        registry.get("ghost")
    assert [item.name for item in registry.in_group("things")] == ["widget"]
    assert registry.in_group("nowhere") == []


def test_registry_refuses_bad_declarations() -> None:
    registry = Registry()
    registry.group("things", "test things")
    with refuses("duplicate_field"):
        registry.add(_with_fields((text("name"), text("name"))))  # type: ignore[arg-type]
    with refuses("reserved_field"):
        registry.add(_with_fields((text("status"),)))
    with refuses("bad_initial_state"):
        registry.add(_with_fields((text("name"),), flow="new>done", initial="ghost"))


def _with_fields(fields: tuple, **kwargs: object) -> object:
    from dataclasses import replace

    initial = kwargs.pop("initial", None)
    base = entity("widget", fields, **kwargs)  # type: ignore[arg-type]
    if initial is not None:
        base = replace(base, initial=str(initial))
    return replace(base, group="things")


def test_parse_flow_and_default_lifecycle() -> None:
    states, initial, transitions = parse_flow("draft>approved|void; approved>done")
    assert initial == "draft"
    assert states == ("draft", "approved", "void", "done")
    assert dict(transitions) == {"draft": ("approved", "void"), "approved": ("done",)}
    with refuses("bad_flow"):
        parse_flow("no arrows here")
    plain = entity("plain", (count("size"),))
    assert plain.states == ("active", "archived")
    assert plain.initial == "active"
    assert plain.transition_map() == {"active": ("archived",)}


def test_area_declare_registers_into_group() -> None:
    registry = Registry()
    area = registry.area("things", "test things")
    made = area.declare("widget", text("name"), flow="new>done", summary="A widget.")
    assert made.group == "things"
    assert registry.get("widget").summary == "A widget."


def test_set_based_aggregates(seeded: SeedStore) -> None:
    seed_supplier(seeded, "hill-farm")
    seed_supplier(seeded, "vale-farm")
    seeded.make(
        "utility_reading",
        "elec-1",
        utility="electricity_kwh",
        reading_on="2026-06-01",
        quantity=100,
        cost_cents=1500,
    )
    seeded.make(
        "utility_reading",
        "elec-2",
        utility="electricity_kwh",
        reading_on="2026-06-02",
        quantity=200,
        cost_cents=3000,
    )
    seeded.make(
        "utility_reading",
        "water-1",
        utility="water_litres",
        reading_on="2026-06-01",
        quantity=9000,
        cost_cents=450,
    )
    assert seeded.sum_column("utility_reading", "cost_cents") == 4950
    assert (
        seeded.sum_column("utility_reading", "cost_cents", {"utility": "electricity_kwh"}) == 4500
    )
    assert seeded.group_sum("utility_reading", "utility", "quantity") == {
        "electricity_kwh": 300,
        "water_litres": 9000,
    }
    with refuses("unknown_column"):
        seeded.sum_column("utility_reading", "cost_cents; DROP TABLE actors")
    counts = registry_counts(seeded.conn, seeded.registry)
    assert counts["supplier"] == 2
    assert counts["utility_reading"] == 3
    assert counts["actor"] == 4
    supplier = seeded.entity("supplier")
    assert codes_exist(seeded.conn, supplier, ["hill-farm", "ghost"]) == {"hill-farm"}
    assert codes_exist(seeded.conn, supplier, []) == set()

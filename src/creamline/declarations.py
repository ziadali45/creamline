"""Entity declarations: the one home for record shape knowledge.

Each operational area declares its entities as data — fields, kinds,
choices, references, lifecycle states and allowed transitions. The
store, validator, CLI, importer, and command reference all read the
same declarations, so a field exists in exactly one place. Domain
rules that need arithmetic live in domain modules and register as
hooks; declarations carry only shape.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field, replace
from typing import TypedDict

if sys.version_info >= (3, 11):
    from typing import Unpack
else:  # Python 3.10 has no typing.Unpack
    from typing_extensions import Unpack

from creamline.errors import ValidationError

Value = str | int | None
Record = dict[str, Value]

KINDS = (
    "text",
    "int",
    "cents",
    "ml",
    "grams",
    "bp",
    "mdeg",
    "count",
    "date",
    "bool",
    "choice",
    "ref",
)

# States that need a second pair of eyes: the actor who created the
# record may not move it into one of these (segregation of duties).
APPROVAL_STATES = frozenset({"approved", "released", "published", "verified", "accepted"})


def plural_name(name: str) -> str:
    """Table name for an entity: one rule shared by DDL and summaries."""
    if name.endswith(("s", "x", "z", "ch", "sh")):
        return name + "es"
    if name.endswith("y") and name[-2:-1] not in "aeiou":
        return name[:-1] + "ies"
    return name + "s"


@dataclass(frozen=True)
class Field:
    name: str
    kind: str = "text"
    required: bool = False
    choices: tuple[str, ...] = ()
    ref: str = ""
    secret: bool = False
    unique: bool = False
    minimum: int | None = None
    maximum: int | None = None
    default: Value = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValidationError("unknown_kind", f"field {self.name}: unknown kind {self.kind!r}")
        if self.kind == "choice" and not self.choices:
            raise ValidationError("missing_choices", f"field {self.name}: choice needs choices")
        if self.kind == "ref" and not self.ref:
            raise ValidationError("missing_ref", f"field {self.name}: ref needs a target entity")


@dataclass(frozen=True)
class Entity:
    name: str
    group: str
    fields: tuple[Field, ...]
    states: tuple[str, ...] = ("active", "archived")
    initial: str = "active"
    transitions: tuple[tuple[str, tuple[str, ...]], ...] = ()
    table: str = ""
    summary: str = ""

    def table_name(self) -> str:
        return self.table or plural_name(self.name)

    def field_named(self, name: str) -> Field | None:
        for item in self.fields:
            if item.name == name:
                return item
        return None

    def transition_map(self) -> dict[str, tuple[str, ...]]:
        if self.transitions:
            declared = dict(self.transitions)
            return {state: declared.get(state, ()) for state in self.states}
        # Default lifecycle: anything may be archived; archived is final.
        return {state: ("archived",) for state in self.states if state != "archived"}

    def searchable(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.fields if item.kind in ("text", "choice", "ref"))


class FieldOptions(TypedDict, total=False):
    required: bool
    secret: bool
    unique: bool
    minimum: int | None
    maximum: int | None
    default: Value


# Field constructors keep declarations one line per field without
# repeating kind strings; each returns a plain Field.
def _field(
    name: str,
    kind: str,
    *,
    required: bool = False,
    choices: tuple[str, ...] = (),
    ref: str = "",
    secret: bool = False,
    unique: bool = False,
    minimum: int | None = None,
    maximum: int | None = None,
    default: Value = None,
) -> Field:
    return Field(
        name,
        kind,
        required=required,
        choices=choices,
        ref=ref,
        secret=secret,
        unique=unique,
        minimum=minimum,
        maximum=maximum,
        default=default,
    )


def text(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "text", **kw)


def integer(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "int", **kw)


def cents(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "cents", **kw)


def ml(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "ml", **kw)


def grams(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "grams", **kw)


def bp(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "bp", **kw)


def mdeg(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "mdeg", **kw)


def count(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "count", **kw)


def date_field(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "date", **kw)


def boolean(name: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "bool", **kw)


def choice(name: str, choices: tuple[str, ...], **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "choice", choices=choices, **kw)


def ref(name: str, target: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "ref", ref=target, **kw)


@dataclass
class Registry:
    """All declared entities; duplicate registration is refused."""

    entities: dict[str, Entity] = field(default_factory=dict)
    groups: dict[str, str] = field(default_factory=dict)

    def group(self, name: str, summary: str) -> None:
        existing = self.groups.get(name)
        if existing is not None and existing != summary:
            raise ValidationError("duplicate_group", f"group {name!r} already declared")
        self.groups[name] = summary

    def add(self, entity: Entity) -> Entity:
        if entity.name in self.entities:
            raise ValidationError("duplicate_entity", f"entity {entity.name!r} already declared")
        if entity.group not in self.groups:
            raise ValidationError(
                "unknown_group", f"entity {entity.name!r} uses undeclared group {entity.group!r}"
            )
        tables = {item.table_name() for item in self.entities.values()}
        if entity.table_name() in tables:
            raise ValidationError(
                "duplicate_table", f"table {entity.table_name()!r} already declared"
            )
        if entity.initial not in entity.states:
            raise ValidationError(
                "bad_initial_state", f"entity {entity.name!r}: initial state not in states"
            )
        names = [item.name for item in entity.fields]
        if len(names) != len(set(names)):
            raise ValidationError("duplicate_field", f"entity {entity.name!r} repeats a field")
        reserved = {"id", "code", "status", "version", "created_at", "updated_at", "created_by"}
        clash = reserved.intersection(names)
        if clash:
            raise ValidationError(
                "reserved_field", f"entity {entity.name!r} redeclares reserved {sorted(clash)}"
            )
        self.entities[entity.name] = entity
        return entity

    def area(self, name: str, summary: str) -> AreaRegistrar:
        self.group(name, summary)
        return AreaRegistrar(self, name)

    def get(self, name: str) -> Entity:
        entity = self.entities.get(name)
        if entity is None:
            raise ValidationError("unknown_entity", f"unknown entity {name!r}")
        return entity

    def in_group(self, group: str) -> list[Entity]:
        return [item for item in self.entities.values() if item.group == group]


def parse_flow(spec: str) -> tuple[tuple[str, ...], str, tuple[tuple[str, tuple[str, ...]], ...]]:
    """Parse a lifecycle flow string into states, initial, transitions.

    ``"draft>approved|terminated; approved>active|terminated"`` reads
    as: draft may move to approved or terminated, approved may move
    to active or terminated; states never named as a source are
    final. The first source is the initial state. One line in a
    declaration replaces a states tuple plus a transitions tuple,
    and the two can never disagree.
    """
    transitions: list[tuple[str, tuple[str, ...]]] = []
    states: list[str] = []
    for clause in spec.split(";"):
        clause = clause.strip()
        if not clause:
            continue
        source, _, targets = clause.partition(">")
        source = source.strip()
        target_tuple = tuple(t.strip() for t in targets.split("|") if t.strip())
        if not source or not target_tuple:
            raise ValidationError("bad_flow", f"flow clause {clause!r} needs source>targets")
        transitions.append((source, target_tuple))
        if source not in states:
            states.append(source)
    # Final states (targets never named as a source) come last, in
    # first-appearance order, matching hand-written states tuples.
    for _, target_tuple in transitions:
        for state in target_tuple:
            if state not in states:
                states.append(state)
    if not transitions:
        raise ValidationError("bad_flow", "flow spec declares no transitions")
    return tuple(states), transitions[0][0], tuple(transitions)


def entity(
    name: str,
    fields: tuple[Field, ...],
    *,
    flow: str = "",
    summary: str = "",
    table: str = "",
) -> Entity:
    """Declare an entity compactly; the area registrar fills the group.

    Without a flow the default active/archived lifecycle applies.
    """
    if flow:
        states, initial, transitions = parse_flow(flow)
    else:
        states, initial, transitions = ("active", "archived"), "active", ()
    return Entity(
        name=name,
        group="",
        fields=fields,
        states=states,
        initial=initial,
        transitions=transitions,
        table=table,
        summary=summary,
    )


class AreaRegistrar:
    """Registers entities into one group without repeating its name."""

    def __init__(self, registry: Registry, group: str) -> None:
        self._registry = registry
        self._group = group

    def add(self, declared: Entity) -> Entity:
        return self._registry.add(replace(declared, group=self._group))


REGISTRY = Registry()

# Spec modules in load order; each registers its group and entities.
# Areas append their module here in the commit that lands the specs.
SPEC_MODULES: tuple[str, ...] = (
    "specs_access",
    "specs_suppliers",
    "specs_intake",
    "specs_storage",
    "specs_vats",
    "specs_moulding",
    "specs_aging",
    "specs_grading",
    "specs_packaging",
    "specs_sales",
)

_loaded = False


def load_all() -> Registry:
    """Import every spec module once so the registry is complete."""
    global _loaded
    if not _loaded:
        import importlib

        REGISTRY.group("system", "health, metrics, audit, export, import, backup")

        for module in SPEC_MODULES:
            importlib.import_module(f"creamline.{module}")
        _loaded = True
    return REGISTRY

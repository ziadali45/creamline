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
from dataclasses import dataclass
from typing import Protocol, TypedDict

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

# Choice vocabularies several areas share verbatim; one home so a
# severity or channel means the same set everywhere it is declared.
SEVERITIES = ("minor", "major", "critical")
SALES_CHANNELS = ("wholesale", "retail", "market", "subscription")
CIP_CHEMICALS = ("caustic", "acid", "sanitiser", "detergent")
UTILITIES = ("electricity_kwh", "water_litres", "steam_kg", "gas_m3", "refrigerant_kg")

# States that need a second pair of eyes: the actor who created the
# record may not move it into one of these (segregation of duties).
APPROVAL_STATES = frozenset({"approved", "released", "published", "verified", "accepted"})


def derived_help(entity_name: str, field: Field) -> str:
    """Formulaic field help, stated once instead of per declaration.

    A ref reads ``"<target> for this <entity>"``, a ``*_on`` date
    ``"date this <entity> was <stem>"``, anything else ``"<field>
    of this <entity>"``. Declarations state help only where it
    says more than the formula; choice fields stay empty so the
    CLI can list the choices instead.
    """
    entity = entity_name.replace("_", " ")
    if field.kind == "ref" and field.ref:
        return f"{field.ref.replace('_', ' ')} for this {entity}"
    if field.kind == "date" and field.name.endswith("_on"):
        return f"date this {entity} was {field.name[:-3].replace('_', ' ')}"
    return f"{field.name.replace('_', ' ')} of this {entity}"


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
    help: str = ""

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

    def public_fields(self) -> tuple[Field, ...]:
        """Fields that may leave the store: everything but secrets.

        CLI flags, import/export, and the bundle schema all state
        this exclusion; it lives here so a secret field cannot leak
        through one surface that forgot to skip it.
        """
        return tuple(item for item in self.fields if not item.secret)

    def ref_fields(self) -> tuple[Field, ...]:
        """Reference fields in declaration order, for batched checks."""
        return tuple(item for item in self.fields if item.kind == "ref")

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
    help: str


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
    help: str = "",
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
        help=help,
    )


class FieldConstructor(Protocol):
    def __call__(self, name: str, **kw: Unpack[FieldOptions]) -> Field: ...


def _constructor(kind: str) -> FieldConstructor:
    def make(name: str, **kw: Unpack[FieldOptions]) -> Field:
        return _field(name, kind, **kw)

    make.__name__ = kind
    return make


text = _constructor("text")
integer = _constructor("int")
cents = _constructor("cents")
ml = _constructor("ml")
grams = _constructor("grams")
bp = _constructor("bp")
mdeg = _constructor("mdeg")
count = _constructor("count")
date_field = _constructor("date")
boolean = _constructor("bool")


def choice(name: str, *choices: str, **kw: Unpack[FieldOptions]) -> Field:
    """A choice field; values are stated inline, not as a tuple.

    ``choice("channel", "wholesale", "retail", default="retail")``
    reads as the declaration table it is, and a shared tuple
    constant unpacks the same way: ``choice("utility", *UTILITIES)``.
    """
    return _field(name, "choice", choices=choices, **kw)


def ref(name: str, target: str, **kw: Unpack[FieldOptions]) -> Field:
    return _field(name, "ref", ref=target, **kw)

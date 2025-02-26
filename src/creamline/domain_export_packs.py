"""Export pack rules: weight identity, sealing, inspection gate.

A pack's gross weight is tare plus net exactly — the scale, the
packaging, and the cheese must agree before anyone seals it.
Pack lines live inside the net weight and change only while the
pack is open. Sealing records the tamper seal; shipping needs
the latest inspection to be a pass. Pallets hold one live
position per consignment and never stack beyond rated load.
Temperature indicators are read once, on a recorded date.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.errors import ValidationError, conflict
from creamline.guards import first_rival, require_status
from creamline.hooks import register
from creamline.store_api import Store

LIVE_PACK_STATUSES = ("packed", "sealed", "opened")
OPEN_PACK_STATUSES = ("packed", "opened")


def _int(values: Record, field: str) -> int:
    return int(str(values.get(field) or 0))


def _pack_validate(store: Store, values: Record, existing: Record | None) -> None:
    gross, tare, net = (_int(values, f) for f in ("gross_grams", "tare_grams", "net_grams"))
    if gross != tare + net:
        raise ValidationError(
            "export_pack_weight_identity",
            f"gross {gross}g is not tare {tare}g plus net {net}g; "
            "reweigh the pack or correct the packaging weight",
        )
    rival = first_rival(
        store,
        "export_pack",
        {"consignment": values.get("consignment"), "pack_number": values.get("pack_number")},
        existing,
        where=lambda row: row["status"] in LIVE_PACK_STATUSES,
    )
    if rival is not None:
        raise conflict(
            "export_pack_number_live",
            f"pack number {values.get('pack_number')!r} is already live on "
            f"pack {rival['code']!r} in this consignment",
        )
    pallet_code = values.get("pallet")
    if pallet_code:
        pallet = store.find("export_pallet", str(pallet_code))
        if pallet is not None and str(pallet["consignment"]) != str(values.get("consignment")):
            raise conflict(
                "export_pack_pallet_consignment",
                f"pallet {pallet_code!r} belongs to consignment "
                f"{pallet['consignment']!r}, not {values.get('consignment')!r}",
            )
        if pallet is not None:
            stacked = sum(
                _int(row, "gross_grams")
                for row in store.all_records("export_pack", filters={"pallet": pallet_code})
                if row["status"] in LIVE_PACK_STATUSES
                and (existing is None or row["code"] != existing["code"])
            )
            if stacked + gross > _int(pallet, "max_load_grams"):
                raise conflict(
                    "export_pallet_overloaded",
                    f"stacking {gross}g on {stacked}g exceeds pallet "
                    f"{pallet_code!r} rated load {pallet['max_load_grams']}g",
                )


def _latest_inspection(store: Store, pack_code: str) -> Record | None:
    rows = [
        row
        for row in store.all_records("pack_inspection", filters={"pack": pack_code})
        if row["status"] == "recorded"
    ]
    if not rows:
        return None
    return max(rows, key=lambda row: (str(row["inspected_on"]), str(row["code"])))


def _pack_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "sealed" and not str(record.get("seal_number") or "").strip():
        raise ValidationError(
            "export_pack_seal_missing",
            f"record the tamper seal number before sealing pack {record['code']!r}",
        )
    if target == "shipped":
        latest = _latest_inspection(store, str(record["code"]))
        if latest is None or latest["result"] != "pass":
            verdict = "no inspection" if latest is None else f"latest inspection {latest['result']}"
            raise conflict(
                "export_pack_inspection_gate",
                f"pack {record['code']!r} cannot ship: {verdict}; "
                "a passing inspection is the shipping gate",
            )
        triggered = [
            row
            for row in store.all_records("temperature_indicator", filters={"pack": record["code"]})
            if row["status"] == "read" and int(str(row["triggered"] or 0))
        ]
        if triggered:
            raise conflict(
                "export_pack_indicator_triggered",
                f"pack {record['code']!r} has {len(triggered)} triggered "
                "temperature indicator(s); quarantine it instead of shipping",
            )


def _line_validate(store: Store, values: Record, existing: Record | None) -> None:
    pack = store.find("export_pack", str(values.get("pack")))
    if pack is None:
        return
    require_status(
        pack, OPEN_PACK_STATUSES, "export_pack_not_open", "lines change only while the pack is open"
    )
    line_weight = _int(values, "units") * _int(values, "unit_weight_grams")
    packed_weight = sum(
        _int(row, "units") * _int(row, "unit_weight_grams")
        for row in store.all_records("pack_line", filters={"pack": values.get("pack")})
        if row["status"] == "packed" and (existing is None or row["code"] != existing["code"])
    )
    if packed_weight + line_weight > _int(pack, "net_grams"):
        raise conflict(
            "pack_line_exceeds_net",
            f"line weight {line_weight}g on {packed_weight}g exceeds pack "
            f"{pack['code']!r} net {_int(pack, 'net_grams')}g",
        )
    lot = store.find("finished_lot", str(values.get("finished_lot")))
    if lot is not None and _int(values, "unit_weight_grams") != _int(lot, "unit_weight_grams"):
        raise ValidationError(
            "pack_line_unit_weight",
            f"unit weight {_int(values, 'unit_weight_grams')}g disagrees with lot "
            f"{lot['code']!r} unit weight {_int(lot, 'unit_weight_grams')}g",
        )


def _pallet_validate(store: Store, values: Record, existing: Record | None) -> None:
    rival = first_rival(
        store,
        "export_pallet",
        {"consignment": values.get("consignment"), "position": values.get("position")},
        existing,
        where=lambda row: row["status"] in ("built", "wrapped"),
    )
    if rival is not None:
        raise conflict(
            "export_pallet_position_live",
            f"position {values.get('position')} is already live on pallet "
            f"{rival['code']!r} in this consignment",
        )


def _pallet_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "wrapped":
        return
    packs = [
        row
        for row in store.all_records("export_pack", filters={"pallet": record["code"]})
        if row["status"] in LIVE_PACK_STATUSES
    ]
    if not packs:
        raise conflict(
            "export_pallet_empty",
            f"pallet {record['code']!r} has no live packs stacked; "
            "wrap only what is actually stacked",
        )
    unsealed = [row for row in packs if row["status"] != "sealed"]
    if unsealed:
        raise conflict(
            "export_pallet_unsealed_packs",
            f"pallet {record['code']!r} carries {len(unsealed)} unsealed "
            "pack(s); seal every pack before wrapping the pallet",
        )


def _inspection_validate(store: Store, values: Record, existing: Record | None) -> None:
    defects = _int(values, "defect_count")
    if values.get("result") == "pass" and defects:
        raise ValidationError(
            "pack_inspection_pass_with_defects",
            f"a pass cannot carry {defects} defect(s); record the fail honestly",
        )
    if values.get("result") == "fail" and not defects:
        raise ValidationError(
            "pack_inspection_fail_without_defects",
            "a fail names at least one defect; count what was found",
        )
    pack = store.find("export_pack", str(values.get("pack")))
    if pack is not None and str(values.get("inspected_on") or "") < str(pack["packed_on"]):
        raise ValidationError(
            "pack_inspection_before_packing",
            f"inspection on {values.get('inspected_on')} predates pack "
            f"{pack['code']!r} packed on {pack['packed_on']}",
        )


def _indicator_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None and existing["status"] == "read":
        raise conflict(
            "temperature_indicator_already_read",
            f"indicator {existing['code']!r} was read on {existing['read_on']}; "
            "a read indicator is history, not a draft",
        )
    if int(str(values.get("triggered") or 0)) and not values.get("read_on"):
        raise ValidationError(
            "temperature_indicator_triggered_unread",
            "a triggered indicator states the date it was read",
        )


def _indicator_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target == "read" and not record.get("read_on"):
        raise ValidationError(
            "temperature_indicator_read_on_missing",
            f"stamp read_on before reading indicator {record['code']!r}",
        )


register("export_pack", validate=_pack_validate, before_transition=_pack_before_transition)
register("pack_line", validate=_line_validate)
register("export_pallet", validate=_pallet_validate, before_transition=_pallet_before_transition)
register("pack_inspection", validate=_inspection_validate)
register(
    "temperature_indicator",
    validate=_indicator_validate,
    before_transition=_indicator_before_transition,
)

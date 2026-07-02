"""Export integrity: consignments, documents, manifest, freight."""

from __future__ import annotations

from conftest import QA, SeedStore


def _cell(parent: dict[str, object], name: str) -> dict[str, object]:
    found = parent[name]
    assert isinstance(found, dict)
    return found


def _dist(value: object) -> tuple[object, ...]:
    assert isinstance(value, dict)
    return tuple(value[key] for key in ("count", "total", "mean", "median", "min", "max"))


def _export_scenario(seeded: SeedStore) -> None:
    make, move = seeded.make, seeded.move
    for code, name in (("cust-a", "Alpha Foods"), ("cust-b", "Beta Stores"),
                       ("cust-c", "Gamma Retail")):  # fmt: skip
        make("customer", code, name=name)
    make("packaging_run", "run-may", product_name="Gouda", packed_on="2026-05-01",
         units=160, unit_weight_grams=250, shelf_life_days=90)  # fmt: skip
    lots = (
        ("lot-a", "Gouda", 100, 250, 500),
        ("lot-b", "Edam", 40, 500, 900),
        ("lot-c", "Brie", 20, 1000, 2000),
    )
    for code, product, units, weight, price in lots:
        make("finished_lot", code, run="run-may", product_name=product, units=units,
             unit_weight_grams=weight, packed_on="2026-05-01", expires_on="2026-07-30",
             unit_price_cents=price)  # fmt: skip
    consignments = (
        ("exp0", "cust-a", "France", "2026-05-15", "SeaCo", "FR-0", "shipped"),
        ("exp1", "cust-a", "France", "2026-06-10", "SeaCo", "FR-1", "shipped"),
        ("exp2", "cust-b", "Germany", "2026-06-20", "RoadCo", "DE-1", "delivered"),
        ("exp3", "cust-a", "France", None, "SeaCo", None, "prepared"),
        ("exp4", "cust-c", "Spain", None, "AirCo", "ES-1", "prepared"),
        ("exp5", "cust-b", "Germany", None, "RoadCo", None, "cancelled"),
    )
    for code, customer, destination, shipped_on, carrier, customs_ref, _status in consignments:
        make("export_consignment", code, customer=customer, destination_country=destination,
             shipped_on=shipped_on, carrier=carrier, customs_reference=customs_ref)  # fmt: skip
    lines = (
        ("line0", "exp0", "lot-a", 10, "packed"),
        ("line1", "exp1", "lot-a", 40, "packed"),
        ("line2", "exp1", "lot-b", 10, "packed"),
        ("line3", "exp2", "lot-b", 20, "packed"),
        ("line4", "exp2", "lot-c", 5, "packed"),
        ("line5", "exp3", "lot-a", 10, "packed"),
        ("line6", "exp4", "lot-c", 5, "packed"),
        ("line7", "exp5", "lot-a", 5, "removed"),
    )
    for code, consignment, lot, units, status in lines:
        make("consignment_line", code, consignment=consignment, finished_lot=lot, units=units)
        if status == "removed":
            move("consignment_line", code, "removed")
    kinds = ("health_certificate", "certificate_of_origin", "invoice", "packing_list")
    document_plan = (
        ("exp0", "2026-05-10", kinds, "verified"),
        ("exp1", "2026-06-01", kinds, "verified"),
        ("exp2", "2026-06-11", kinds, "verified"),
    )
    for consignment, issued_on, own_kinds, status in document_plan:
        for index, kind in enumerate(own_kinds):
            code = f"doc-{consignment}-{index}"
            make("export_document", code, consignment=consignment, kind=kind,
                 reference=f"{consignment}-{kind}", issued_on=issued_on)  # fmt: skip
            move("export_document", code, status, actor=QA)
    extra_documents = (
        ("doc-exp3-health", "exp3", "health_certificate", "2026-06-05", "verified"),
        ("doc-exp3-origin", "exp3", "certificate_of_origin", "2026-06-06", "prepared"),
        ("doc-exp3-invoice", "exp3", "invoice", "2026-06-07", "rejected"),
        ("doc-exp4-health", "exp4", "health_certificate", "2026-06-08", "verified"),
        ("doc-exp4-origin", "exp4", "certificate_of_origin", "2026-06-08", "verified"),
        ("doc-exp4-invoice", "exp4", "invoice", "2026-06-08", "verified"),
        ("doc-exp4-packing", "exp4", "packing_list", "2026-06-09", "prepared"),
    )
    for code, consignment, kind, issued_on, status in extra_documents:
        make("export_document", code, consignment=consignment, kind=kind,
             reference=code, issued_on=issued_on)  # fmt: skip
        if status != "prepared":
            move("export_document", code, status, actor=QA)
    freight = (
        (
            "fr0",
            "exp0",
            "SeaCo",
            "sea",
            "2026-05-10",
            "2026-05-15",
            "2026-05-22",
            12000,
            1000,
            "delivered",
        ),
        (
            "fr1",
            "exp1",
            "SeaCo",
            "sea",
            "2026-06-01",
            "2026-06-10",
            "2026-06-17",
            30000,
            2000,
            "delivered",
        ),
        (
            "fr2",
            "exp2",
            "RoadCo",
            "road",
            "2026-06-12",
            "2026-06-20",
            "2026-06-23",
            15000,
            1000,
            "delivered",
        ),
        (
            "fr3",
            "exp3",
            "SeaCo",
            "sea",
            "2026-06-05",
            "2026-07-01",
            "2026-07-08",
            10000,
            500,
            "booked",
        ),
        (
            "fr4",
            "exp4",
            "AirCo",
            "air",
            "2026-06-06",
            "2026-06-25",
            "2026-06-26",
            20000,
            3000,
            "cancelled",
        ),
    )
    for (
        code,
        consignment,
        carrier,
        mode,
        booked,
        departs,
        arrives,
        cost,
        insurance,
        status,
    ) in freight:
        make("freight_booking", code, consignment=consignment, carrier=carrier, mode=mode,
             booked_on=booked, departs_on=departs, arrives_on=arrives,
             freight_cost_cents=cost, insurance_cents=insurance)  # fmt: skip
        if status == "delivered":
            move("freight_booking", code, "in_transit", actor=QA)
            move("freight_booking", code, "delivered", actor=QA)
        if status == "cancelled":
            move("freight_booking", code, "cancelled", actor=QA)
    customs = (
        ("cu0", "exp0", "2026-05-12", 5000, 1000, 500, "cleared"),
        ("cu1", "exp1", "2026-06-09", 29000, 1000, 2900, "cleared"),
        ("cu2", "exp2", "2026-06-19", 28000, 500, 1500, "cleared"),
        ("cu3", "exp3", "2026-06-15", 5000, 2000, 0, "held"),
        ("cu4", "exp4", "2026-06-16", 10000, 0, 0, "lodged"),
    )
    for code, consignment, declared_on, value, duty_bp, paid, status in customs:
        make("customs_declaration", code, consignment=consignment,
             declaration_number=f"DEC-{code}", declared_on=declared_on,
             customs_value_cents=value, duty_bp=duty_bp, duty_paid_cents=paid)  # fmt: skip
        if status != "lodged":
            move("customs_declaration", code, status, actor=QA)
    pallets = (
        ("pal0", "exp0", 1, "2026-05-14", 12000, "wrapped"),
        ("pal1", "exp1", 1, "2026-06-09", 20000, "wrapped"),
        ("pal2", "exp2", 1, "2026-06-19", 16000, "wrapped"),
        ("pal3", "exp3", 1, "2026-06-13", 4000, "built"),
        ("pal4", "exp4", 1, "2026-06-15", 6000, "built"),
    )
    for code, consignment, position, stacked_on, max_load, _status in pallets:
        make("export_pallet", code, consignment=consignment, position=position,
             stacked_on=stacked_on, max_load_grams=max_load)  # fmt: skip
    packs = (
        ("pack0", "exp0", "P1", "2026-05-13", 10500, 500, 10000, "S0", "pal0", "shipped"),
        ("pack1", "exp1", "P1", "2026-06-08", 16000, 1000, 15000, "S1", "pal1", "shipped"),
        ("pack2", "exp2", "P1", "2026-06-18", 15500, 500, 15000, "S2", "pal2", "sealed"),
        ("pack3", "exp3", "P1", "2026-06-12", 3000, 500, 2500, None, "pal3", "packed"),
        ("pack4", "exp4", "P1", "2026-06-14", 5500, 500, 5000, "S4", "pal4", "opened"),
    )
    for code, consignment, number, packed_on, gross, tare, net, seal, pallet, _status in packs:
        make("export_pack", code, consignment=consignment, pack_number=number,
             packed_on=packed_on, gross_grams=gross, tare_grams=tare, net_grams=net,
             seal_number=seal, pallet=pallet)  # fmt: skip
    pack_lines = (
        ("pl0", "pack0", "lot-a", 40, 250),
        ("pl1", "pack1", "lot-a", 40, 250),
        ("pl2", "pack1", "lot-b", 10, 500),
        ("pl3", "pack2", "lot-b", 20, 500),
        ("pl4", "pack2", "lot-c", 5, 1000),
        ("pl5", "pack3", "lot-a", 10, 250),
        ("pl6", "pack4", "lot-c", 5, 1000),
    )
    for code, pack, lot, units, weight in pack_lines:
        make("pack_line", code, pack=pack, finished_lot=lot, units=units,
             unit_weight_grams=weight)  # fmt: skip
    inspections = (
        ("ins0", "pack0", "2026-05-14", "Mia", "pass", 0),
        ("ins1", "pack1", "2026-06-09", "Mia", "pass", 0),
        ("ins2", "pack2", "2026-06-19", "Quinn", "fail", 2),
        ("ins3", "pack2", "2026-06-20", "Mia", "pass", 0),
        ("ins4", "pack3", "2026-06-13", "Quinn", "fail", 1),
    )
    for code, pack, inspected_on, inspector, result, defects in inspections:
        make("pack_inspection", code, pack=pack, inspected_on=inspected_on,
             inspector=inspector, result=result, defect_count=defects)  # fmt: skip
    indicators = (
        ("ind1", "pack1", "chemical", 8000, 0, "2026-06-17", "read"),
        ("ind2", "pack2", "electronic", 8000, 1, "2026-06-23", "read"),
        ("ind3", "pack3", "chemical", 8000, 0, None, "armed"),
        ("ind4", "pack4", "electronic", 8000, 1, "2026-06-26", "read"),
    )
    for code, pack, kind, threshold, triggered, read_on, status in indicators:
        make("temperature_indicator", code, pack=pack, indicator_type=kind,
             threshold_mdeg=threshold, triggered=triggered, read_on=read_on)  # fmt: skip
        if status == "read":
            move("temperature_indicator", code, "read", actor=QA)
    for code in ("pack0", "pack1", "pack2", "pack4"):
        move("export_pack", code, "sealed", actor=QA)
    move("export_pack", "pack4", "opened", actor=QA)
    for code in ("pal0", "pal1", "pal2"):
        move("export_pallet", code, "wrapped", actor=QA)
    for code in ("pack0", "pack1"):
        move("export_pack", code, "shipped", actor=QA)
    for code, _customer, _destination, _shipped, _carrier, _ref, status in consignments:
        if status in ("shipped", "delivered"):
            move("export_consignment", code, "shipped", actor=QA)
        if status == "delivered":
            move("export_consignment", code, "delivered", actor=QA)
        if status == "cancelled":
            move("export_consignment", code, "cancelled", actor=QA)

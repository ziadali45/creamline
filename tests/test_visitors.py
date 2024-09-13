"""Visitors area: tour overlap, tasting seats, export document gate."""

from __future__ import annotations

from datetime import date

from conftest import ADMIN, Cli, SeedStore, refuses, seed, seeder

from creamline.domain_visitors import missing_export_documents, visitors_summary

seed_tour_booking = seeder(
    "tour_booking",
    {
        "visitor_name": "Ana",
        "tour_on": "2026-06-13",
        "starts_at": "10:00",
        "party_size": 6,
        "price_cents_per_person": 1500,
    },
)


seed_session = seeder(
    "tasting_session",
    {
        "session_on": "2026-06-13",
        "host": "mia",
        "theme": "aged cheddar",
        "seats": 10,
        "price_cents_per_seat": 2500,
    },
    code="taste-1",
)


def test_tours_cannot_overlap_the_guide(seeded: SeedStore) -> None:
    seed_tour_booking(seeded, "tour-1")
    with refuses("tour_overlap"):
        seed_tour_booking(seeded, "tour-2", starts_at="11:00")
    seed_tour_booking(seeded, "tour-2", starts_at="11:30")  # exactly after
    seeded.move("tour_booking", "tour-1", "cancelled")
    seed_tour_booking(seeded, "tour-3", starts_at="08:30")  # before tour-2
    summary = visitors_summary(seeded, date(2026, 6, 13))
    assert summary["tour_revenue_today_cents"] == 2 * 6 * 1500


def test_tasting_seats_reserve_and_release(seeded: SeedStore) -> None:
    seed_session(seeded)
    seeded.make("tasting_booking", "book-1", session="taste-1", visitor_name="Ana", seats=7)
    assert seeded.get("tasting_session", "taste-1")["booked_seats"] == 7
    with refuses("tasting_oversold"):
        seeded.make("tasting_booking", "book-2", session="taste-1", visitor_name="Ben", seats=4)
    seeded.make("tasting_booking", "book-2", session="taste-1", visitor_name="Ben", seats=3)
    seeded.move("tasting_booking", "book-1", "cancelled")
    assert seeded.get("tasting_session", "taste-1")["booked_seats"] == 3
    seeded.move("tasting_session", "taste-1", "held")
    with refuses("session_not_scheduled"):
        seeded.make("tasting_booking", "book-3", session="taste-1", visitor_name="Cid", seats=1)


def seed_consignment(seeded: SeedStore, **overrides: object) -> None:
    if seeded.find("customer", "deli") is None:
        seeded.make("customer", "deli", name="Deli Co")
    seed(
        seeded,
        "export_consignment",
        "exp-1",
        {"customer": "deli", "destination_country": "FR", "customs_reference": "CUS-42"},
        overrides,
    )


def test_export_ships_only_with_verified_documents(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    assert missing_export_documents(seeded, "exp-1") == [
        "health_certificate",
        "certificate_of_origin",
        "invoice",
        "packing_list",
    ]
    with refuses("export_documents_missing"):
        seeded.move("export_consignment", "exp-1", "shipped")
    kinds = ["health_certificate", "certificate_of_origin", "invoice", "packing_list"]
    for index, kind in enumerate(kinds):
        seeded.make(
            "export_document",
            f"doc-{index}",
            consignment="exp-1",
            kind=kind,
            reference=f"REF-{index}",
        )
        seeded.move("export_document", f"doc-{index}", "verified", actor=ADMIN)
    assert missing_export_documents(seeded, "exp-1") == []
    assert seeded.move("export_consignment", "exp-1", "shipped")["status"] == "shipped"


def test_export_needs_customs_reference(seeded: SeedStore) -> None:
    seed_consignment(seeded, customs_reference=None)
    with refuses("customs_reference_required"):
        seeded.move("export_consignment", "exp-1", "shipped")


def test_visitors_cli(cli_admin: Cli) -> None:
    today = date.today().isoformat()
    cli_admin.add(
        "visitors",
        "tour-booking",
        "tour-1",
        visitor_name="Ana",
        tour_on=today,
        starts_at="10:00",
        party_size=6,
        price_cents_per_person=1500,
    )
    sheet = cli_admin.json("visitors", "tour-sheet", "--on", today)
    assert sheet["count"] == 1
    assert sheet["tours"][0]["revenue_cents"] == 9000
    cli_admin.add("sales", "customer", "deli", name="Deli Co")
    cli_admin.add(
        "visitors",
        "export-consignment",
        "exp-1",
        customer="deli",
        destination_country="FR",
    )
    check = cli_admin.json("visitors", "consignment-check", "exp-1")
    assert check["ready_to_ship"] is False
    assert len(check["missing_documents"]) == 4
    summary = cli_admin.json("visitors", "summary")
    assert summary["tour_revenue_today_cents"] == 9000


def test_consignment_lines_bounded_by_lot(seeded: SeedStore) -> None:
    seed_consignment(seeded)
    from test_packaging import seed_lot

    seed_lot(seeded, "lot-1", units=100)
    seeded.make(
        "consignment_line",
        "line-1",
        consignment="exp-1",
        finished_lot="lot-1",
        units=60,
    )
    with refuses("consignment_exceeds_lot"):
        seeded.make(
            "consignment_line",
            "line-2",
            consignment="exp-1",
            finished_lot="lot-1",
            units=41,
        )
    seeded.make(
        "consignment_line",
        "line-2",
        consignment="exp-1",
        finished_lot="lot-1",
        units=40,
    )
    from creamline.domain_visitors import consignment_manifest

    manifest = consignment_manifest(seeded, "exp-1")
    assert manifest["total_units"] == 100
    assert manifest["total_weight_grams"] == 100 * 500
    assert manifest["total_value_cents"] == 100 * 850
    seeded.move("consignment_line", "line-2", "removed")
    manifest = consignment_manifest(seeded, "exp-1")
    assert manifest["total_units"] == 60
    seeded.move("export_consignment", "exp-1", "cancelled")
    with refuses("consignment_not_prepared"):
        seeded.make(
            "consignment_line",
            "line-3",
            consignment="exp-1",
            finished_lot="lot-1",
            units=1,
        )

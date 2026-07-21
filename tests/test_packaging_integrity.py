"""Packaging integrity: runs, labels, lots, pallets, and reprints agreed."""

from __future__ import annotations

from conftest import QA, SeedStore, section

from creamline.domain_packaging_integrity import packaging_integrity_report


def _packaging_scenario(seeded: SeedStore) -> None:
    packaging_packaging_run_fields = (
        "product_name",
        "packed_on",
        "units",
        "unit_weight_grams",
        "shelf_life_days",
    )
    # fmt: off
    packaging_packaging_run_rows = (
        ('packaging-run-0', 'product name 0', '2026-05-06', 500, 2500, 92),
        ('packaging-run-1', 'product name 1', '2026-06-02', 600, 3340, 92),
        ('packaging-run-2', 'product name 2', '2026-06-09', 700, 4180, 92),
        ('packaging-run-3', 'product name 3', '2026-06-16', 500, 5020, 92),
        ('packaging-run-4', 'product name 4', '2026-06-23', 600, 5860, 92),
        ('packaging-run-5', 'product name 5', '2026-06-27', 700, 6700, 92),
        ('packaging-run-6', 'product name 6', '2026-07-04', 500, 7540, 92),
        ('packaging-run-7', 'product name 7', '2026-06-12', 600, 8380, 92),
        ('packaging-run-8', 'product name 8', '2026-05-20', 700, 9220, 92),
    )
    # fmt: on
    for prun_row in packaging_packaging_run_rows:
        prun_vals = {
            k: v
            for k, v in zip(packaging_packaging_run_fields, prun_row[1:], strict=True)
            if v is not None
        }
        seeded.make("packaging_run", prun_row[0], **prun_vals)
    packaging_label_batch_fields = ("run", "label_count", "printed_on", "template")
    # fmt: off
    packaging_label_batch_rows = (
        ('label-batch-0', 'packaging-run-0', 500, '2026-05-06', 'template 0'),
        ('label-batch-1', 'packaging-run-1', 600, '2026-06-02', 'template 1'),
        ('label-batch-2', 'packaging-run-2', 700, '2026-06-09', None),
        ('label-batch-3', 'packaging-run-3', 500, '2026-06-16', 'template 3'),
        ('label-batch-4', 'packaging-run-4', 600, '2026-06-23', 'template 4'),
        ('label-batch-5', 'packaging-run-5', 700, '2026-06-27', None),
        ('label-batch-6', 'packaging-run-6', 500, '2026-07-04', 'template 6'),
        ('label-batch-7', 'packaging-run-7', 600, '2026-06-12', 'template 7'),
        ('label-batch-8', 'packaging-run-8', 700, '2026-05-20', None),
    )
    # fmt: on
    for lbatch_row in packaging_label_batch_rows:
        lbatch_vals = {
            k: v
            for k, v in zip(packaging_label_batch_fields, lbatch_row[1:], strict=True)
            if v is not None
        }
        seeded.make("label_batch", lbatch_row[0], **lbatch_vals)
    packaging_finished_lot_fields = (
        "run",
        "product_name",
        "units",
        "unit_weight_grams",
        "packed_on",
        "expires_on",
        "unit_price_cents",
        "channel",
    )
    # fmt: off
    packaging_finished_lot_rows = (
        ('finished-lot-0', 'packaging-run-0', 'product name 0', 100, 2500, '2026-05-06',
            '2026-08-06', 40, 'wholesale'),
        ('finished-lot-1', 'packaging-run-1', 'product name 1', 120, 3340, '2026-06-02',
            '2026-09-02', 60, 'retail'),
        ('finished-lot-2', 'packaging-run-2', 'product name 2', 140, 4180, '2026-06-09',
            '2026-09-09', 80, None),
        ('finished-lot-3', 'packaging-run-3', 'product name 3', 100, 5020, '2026-06-16',
            '2026-09-16', 100, 'subscription'),
        ('finished-lot-4', 'packaging-run-4', 'product name 4', 120, 5860, '2026-06-23',
            '2026-09-23', 120, 'wholesale'),
        ('finished-lot-5', 'packaging-run-5', 'product name 5', 140, 6700, '2026-06-27',
            '2026-09-27', 140, None),
        ('finished-lot-6', 'packaging-run-6', 'product name 6', 100, 7540, '2026-07-04',
            '2026-10-04', 160, 'market'),
        ('finished-lot-7', 'packaging-run-7', 'product name 7', 120, 8380, '2026-06-12',
            '2026-09-12', 180, 'subscription'),
        ('finished-lot-8', 'packaging-run-8', 'product name 8', 140, 9220, '2026-05-20',
            '2026-08-20', 200, None),
    )
    # fmt: on
    for flot_row in packaging_finished_lot_rows:
        flot_vals = {
            k: v
            for k, v in zip(packaging_finished_lot_fields, flot_row[1:], strict=True)
            if v is not None
        }
        seeded.make("finished_lot", flot_row[0], **flot_vals)
    packaging_pallet_fields = ("lot", "location", "units")
    # fmt: off
    packaging_pallet_rows = (
        ('pallet-0', 'finished-lot-0', 'location 0', 20),
        ('pallet-1', 'finished-lot-1', 'location 1', 30),
        ('pallet-2', 'finished-lot-2', 'location 2', 40),
        ('pallet-3', 'finished-lot-3', 'location 3', 20),
        ('pallet-4', 'finished-lot-4', 'location 4', 30),
        ('pallet-5', 'finished-lot-5', 'location 5', 40),
        ('pallet-6', 'finished-lot-6', 'location 6', 20),
        ('pallet-7', 'finished-lot-7', 'location 7', 30),
        ('pallet-8', 'finished-lot-8', 'location 8', 40),
    )
    # fmt: on
    for pallet_row in packaging_pallet_rows:
        pallet_vals = {
            k: v
            for k, v in zip(packaging_pallet_fields, pallet_row[1:], strict=True)
            if v is not None
        }
        seeded.make("pallet", pallet_row[0], **pallet_vals)
    packaging_label_reprint_fields = ("label_batch", "units", "reason", "reprinted_on", "note")
    # fmt: off
    packaging_label_reprint_rows = (
        ('label-reprint-0', 'label-batch-0', 5, 'damaged', '2026-05-06', 'note 0'),
        ('label-reprint-1', 'label-batch-1', 10, 'misprinted', '2026-06-02', 'note 1'),
        ('label-reprint-2', 'label-batch-2', 15, 'lost', '2026-06-09', None),
        ('label-reprint-3', 'label-batch-3', 5, 'template_change', '2026-06-16', 'note 3'),
        ('label-reprint-4', 'label-batch-4', 10, 'damaged', '2026-06-23', 'note 4'),
        ('label-reprint-5', 'label-batch-5', 15, 'misprinted', '2026-06-27', None),
        ('label-reprint-6', 'label-batch-6', 5, 'lost', '2026-07-04', 'note 6'),
        ('label-reprint-7', 'label-batch-7', 10, 'template_change', '2026-06-12', 'note 7'),
        ('label-reprint-8', 'label-batch-8', 15, 'damaged', '2026-05-20', None),
    )
    # fmt: on
    for lreprint_row in packaging_label_reprint_rows:
        lreprint_vals = {
            k: v
            for k, v in zip(packaging_label_reprint_fields, lreprint_row[1:], strict=True)
            if v is not None
        }
        seeded.make("label_reprint", lreprint_row[0], **lreprint_vals)
    for packaging_run_code, packaging_run_target in [
        ("packaging-run-1", "abandoned"),
        ("packaging-run-2", "packing"),
        ("packaging-run-4", "packing"),
        ("packaging-run-5", "abandoned"),
        ("packaging-run-7", "abandoned"),
        ("packaging-run-8", "packing"),
    ]:
        seeded.move("packaging_run", packaging_run_code, packaging_run_target, actor=QA)
    for label_batch_code, label_batch_target in [
        ("label-batch-1", "void"),
        ("label-batch-2", "applied"),
        ("label-batch-4", "applied"),
        ("label-batch-5", "void"),
        ("label-batch-7", "void"),
        ("label-batch-8", "applied"),
    ]:
        seeded.move("label_batch", label_batch_code, label_batch_target, actor=QA)
    for finished_lot_code, finished_lot_target in [
        ("finished-lot-1", "shipped"),
        ("finished-lot-2", "expired"),
        ("finished-lot-4", "reserved"),
        ("finished-lot-5", "shipped"),
        ("finished-lot-7", "recalled"),
        ("finished-lot-8", "reserved"),
    ]:
        seeded.move("finished_lot", finished_lot_code, finished_lot_target, actor=QA)
    for pallet_code, pallet_target in [
        ("pallet-1", "archived"),
        ("pallet-2", "shipped"),
        ("pallet-4", "shipped"),
        ("pallet-5", "archived"),
        ("pallet-7", "archived"),
        ("pallet-8", "shipped"),
    ]:
        seeded.move("pallet", pallet_code, pallet_target, actor=QA)
    for label_reprint_code, label_reprint_target in [
        ("label-reprint-1", "void"),
        ("label-reprint-2", "void"),
        ("label-reprint-4", "void"),
        ("label-reprint-5", "void"),
        ("label-reprint-7", "void"),
        ("label-reprint-8", "void"),
    ]:
        seeded.move("label_reprint", label_reprint_code, label_reprint_target, actor=QA)


def test_packaging_integrity_previous_month(seeded: SeedStore) -> None:
    _packaging_scenario(seeded)
    may_report = packaging_integrity_report(seeded, "2026-05")
    assert section(may_report, "packaging_run")["prun_period_count"] == 2
    assert section(may_report, "packaging_run")["prun_live_count"] == 2
    assert section(may_report, "label_batch")["lbatch_period_count"] == 2
    assert section(may_report, "label_batch")["lbatch_live_count"] == 1
    assert section(may_report, "finished_lot")["flot_period_count"] == 2
    assert section(may_report, "finished_lot")["flot_live_count"] == 2
    assert section(may_report, "pallet")["pallet_period_count"] == 9
    assert section(may_report, "pallet")["pallet_live_count"] == 3
    assert section(may_report, "label_reprint")["lreprint_period_count"] == 2
    assert section(may_report, "label_reprint")["lreprint_live_count"] == 1

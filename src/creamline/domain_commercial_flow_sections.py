"""Cell builders for commercial flow reporting."""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field


def quotation_cells(
    quotations: list[Record],
    lines: list[Record],
    end: date,
) -> dict[str, object]:
    """Quotations quoted in the period and their lines."""
    by_quotation = grouped_by(lines, "quotation")
    values = {
        str(row["code"]): sum(
            int_field(line, "units") * int_field(line, "unit_price_cents")
            for line in by_quotation.get(str(row["code"]), [])
            if line["status"] == "quoted"
        )
        for row in quotations
    }
    accepted = [row for row in quotations if row["status"] == "accepted"]
    decided = [
        row
        for row in quotations
        if row["status"] in ("accepted", "declined", "expired", "withdrawn")
    ]
    return {
        "quotations": len(quotations),
        "by_status": count_by(quotations, "status"),
        "by_customer": {
            customer: {
                "quotations": len(group),
                "value_cents": sum(values[str(row["code"])] for row in group),
            }
            for customer, group in sorted(grouped_by(quotations, "customer").items())
        },
        "value_cents": sum(values.values()),
        "accepted_value_cents": sum(values[str(row["code"])] for row in accepted),
        "acceptance_bp": ratio_bp_or_none(len(accepted), len(decided)),
        "value_distribution_cents": distribution(values.values()),
        "validity_days": distribution(
            (valid - quoted).days
            for row in quotations
            if (quoted := date_of(row.get("quoted_on"))) is not None
            and (valid := date_of(row.get("valid_until"))) is not None
        ),
        "expiring_codes": sorted(
            str(row["code"])
            for row in quotations
            if row["status"] in ("draft", "sent")
            and (valid := date_of(row.get("valid_until"))) is not None
            and valid <= end
        ),
        "lines": len(lines),
        "quoted_units": sum(int_field(row, "units") for row in lines if row["status"] == "quoted"),
        "lines_by_product": count_by(lines, "product_name"),
    }


def price_discount_cells(
    prices: list[Record],
    discounts: list[Record],
    end: date,
) -> dict[str, object]:
    """Price entries effective and discounts starting in the period."""
    return {
        "prices": len(prices),
        "prices_by_status": count_by(prices, "status"),
        "prices_by_channel": count_by(prices, "channel"),
        "price_cents": distribution(int_field(row, "price_cents") for row in prices),
        "products_priced": sorted({str(row["product_name"]) for row in prices}),
        "discounts": len(discounts),
        "discounts_by_status": count_by(discounts, "status"),
        "discount_bp": distribution(int_field(row, "discount_bp") for row in discounts),
        "minimum_units": distribution(int_field(row, "minimum_units") for row in discounts),
        "active_discount_codes": sorted(
            str(row["code"])
            for row in discounts
            if row["status"] == "active"
            and (starts := date_of(row.get("starts_on"))) is not None
            and (ends := date_of(row.get("ends_on"))) is not None
            and starts <= end <= ends
        ),
        "discount_window_days": distribution(
            (ends - starts).days + 1
            for row in discounts
            if (starts := date_of(row.get("starts_on"))) is not None
            and (ends := date_of(row.get("ends_on"))) is not None
        ),
    }


def terms_target_cells(
    terms: list[Record],
    targets: list[Record],
) -> dict[str, object]:
    """Customer terms effective and sales targets for the period."""
    return {
        "terms": len(terms),
        "terms_by_status": count_by(terms, "status"),
        "credit_limit_cents": total_of(terms, "credit_limit_cents"),
        "payment_terms_days": distribution(int_field(row, "payment_terms_days") for row in terms),
        "early_discount_bp": distribution(
            int_field(row, "early_payment_discount_bp") for row in terms
        ),
        "early_window_days": distribution(int_field(row, "early_window_days") for row in terms),
        "targets": len(targets),
        "targets_by_status": count_by(targets, "status"),
        "targets_by_channel": {
            channel: {
                "targets": len(group),
                "target_cents": total_of(group, "target_cents"),
                "target_units": total_of(group, "target_units"),
            }
            for channel, group in sorted(grouped_by(targets, "channel").items())
        },
        "target_cents": total_of(targets, "target_cents"),
        "target_units": total_of(targets, "target_units"),
    }

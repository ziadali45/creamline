"""Cell builders for culture and rennet input expiry reporting."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none
from creamline.units import date_of


def _int(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _shelf_days(row: Record) -> int | None:
    received = date_of(row.get("received_on"))
    expires = date_of(row.get("expires_on"))
    return (expires - received).days if received and expires else None


def _expiry_bucket(row: Mapping[str, object], end: date) -> str:
    expires = date_of(row.get("expires_on"))
    if expires is None:
        return "unstated"
    remaining = (expires - end).days
    if remaining < 0:
        return "overdue"
    if remaining <= 30:
        return "within_30d"
    if remaining <= 90:
        return "within_90d"
    return "beyond_90d"


def culture_cells(
    cultures: list[Record],
    received: list[Record],
    expiring: list[Record],
    doses: list[Record],
    end: date,
) -> dict[str, object]:
    """Starter culture lots received, expiring, held, and dosed."""
    active = [row for row in cultures if row["status"] == "active"]
    shelf = [days for row in received if (days := _shelf_days(row)) is not None]
    remaining = [
        (expires - end).days
        for row in active
        if (expires := date_of(row.get("expires_on"))) is not None
    ]
    by_strain = {
        strain: {
            "lots": len(group),
            "active_lots": sum(1 for row in group if row["status"] == "active"),
            "doses_held": sum(_int(row, "doses") for row in group if row["status"] == "active"),
        }
        for strain, group in sorted(grouped_by(cultures, "strain").items())
    }
    by_supplier = {
        supplier: {
            "lots_received": len(group),
            "doses_held": sum(_int(row, "doses") for row in group),
        }
        for supplier, group in sorted(grouped_by(received, "supplier_name").items())
    }
    return {
        "lots": len(cultures),
        "by_status": count_by(cultures, "status"),
        "received_in_period": len(received),
        "received_doses_held": sum(_int(row, "doses") for row in received),
        "shelf_life_days": distribution(shelf),
        "expiring_in_period": len(expiring),
        "expiring_codes": sorted(str(row["code"]) for row in expiring),
        "expiring_doses_held": sum(_int(row, "doses") for row in expiring),
        "active_lots": len(active),
        "active_doses_held": sum(_int(row, "doses") for row in active),
        "active_remaining_days": distribution(remaining),
        "expiry_buckets": count_by(active, lambda row: _expiry_bucket(row, end)),
        "overdue_active_codes": sorted(
            str(row["code"]) for row in active if _expiry_bucket(row, end) == "overdue"
        ),
        "by_strain": by_strain,
        "received_by_supplier": by_supplier,
        "doses_used_in_period": sum(_int(row, "doses") for row in doses),
        "dose_records": len(doses),
        "cultures_dosed": len({str(row["culture"]) for row in doses}),
    }


def rennet_cells(
    lots: list[Record],
    received: list[Record],
    expiring: list[Record],
    end: date,
) -> dict[str, object]:
    """Rennet lots received, expiring, and held by strength."""
    active = [row for row in lots if row["status"] == "active"]
    shelf = [days for row in received if (days := _shelf_days(row)) is not None]
    remaining_ml = sum(_int(row, "remaining_ml") for row in active)
    strength_weighted = (
        sum(_int(row, "remaining_ml") * _int(row, "strength_imcu") for row in active) // 1000
    )
    by_source = {
        source: {
            "lots": len(group),
            "active_lots": sum(1 for row in group if row["status"] == "active"),
            "remaining_ml": sum(
                _int(row, "remaining_ml") for row in group if row["status"] == "active"
            ),
        }
        for source, group in sorted(grouped_by(lots, "source").items())
    }
    return {
        "lots": len(lots),
        "by_status": count_by(lots, "status"),
        "received_in_period": len(received),
        "received_remaining_ml": sum(_int(row, "remaining_ml") for row in received),
        "shelf_life_days": distribution(shelf),
        "expiring_in_period": len(expiring),
        "expiring_codes": sorted(str(row["code"]) for row in expiring),
        "expiring_remaining_ml": sum(_int(row, "remaining_ml") for row in expiring),
        "active_lots": len(active),
        "active_remaining_ml": remaining_ml,
        "strength_weighted_ml": strength_weighted,
        "mean_strength_imcu": (
            sum(_int(row, "strength_imcu") for row in active) // len(active) if active else None
        ),
        "expiry_buckets": count_by(active, lambda row: _expiry_bucket(row, end)),
        "overdue_active_codes": sorted(
            str(row["code"]) for row in active if _expiry_bucket(row, end) == "overdue"
        ),
        "by_source": by_source,
    }


def wastage_cells(
    cultures: list[Record],
    rennet: list[Record],
    start: date,
    end: date,
) -> dict[str, object]:
    """Expired and used-up lots whose expiry fell in the period."""
    expired_cultures = [
        row
        for row in cultures
        if row["status"] == "expired"
        and (expires := date_of(row.get("expires_on"))) is not None
        and start <= expires <= end
    ]
    expired_rennet = [
        row
        for row in rennet
        if row["status"] == "expired"
        and (expires := date_of(row.get("expires_on"))) is not None
        and start <= expires <= end
    ]
    horizon = end + timedelta(days=30)
    return {
        "expired_culture_lots": len(expired_cultures),
        "expired_culture_codes": sorted(str(row["code"]) for row in expired_cultures),
        "expired_culture_doses_held": sum(_int(row, "doses") for row in expired_cultures),
        "expired_rennet_lots": len(expired_rennet),
        "expired_rennet_codes": sorted(str(row["code"]) for row in expired_rennet),
        "expired_rennet_remaining_ml": sum(_int(row, "remaining_ml") for row in expired_rennet),
        "culture_doses_at_risk_30d": sum(
            _int(row, "doses")
            for row in cultures
            if row["status"] == "active"
            and (expires := date_of(row.get("expires_on"))) is not None
            and expires <= horizon
        ),
        "rennet_ml_at_risk_30d": sum(
            _int(row, "remaining_ml")
            for row in rennet
            if row["status"] == "active"
            and (expires := date_of(row.get("expires_on"))) is not None
            and expires <= horizon
        ),
        "used_up_culture_lots": sum(1 for row in cultures if row["status"] == "used_up"),
        "used_up_rennet_lots": sum(1 for row in rennet if row["status"] == "used_up"),
        "expiry_share_of_active_culture_doses_bp": ratio_bp_or_none(
            sum(_int(row, "doses") for row in expired_cultures),
            sum(_int(row, "doses") for row in cultures if row["status"] == "active"),
        ),
    }

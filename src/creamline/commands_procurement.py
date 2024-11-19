"""Procurement commands: summary and order total."""

from __future__ import annotations

from creamline.commands_rows import (
    code_command,
    summary_command,
)
from creamline.domain_procurement import order_total_cents, procurement_summary

summary_command(
    "procurement",
    "vendors, orders, overdue deliveries, open order value",
    procurement_summary,
    dated=True,
)


code_command(
    "procurement",
    "order-total",
    "line totals and exact order value for one purchase order",
    "order",
    order_total_cents,
    help="purchase order code",
)

"""Validation, anomaly flags and deduplication.

Issue codes are stable strings so downstream spreadsheets and scripts
can filter on them.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from .models import Invoice

# An invoice older than this many days is flagged EXPIRED_DATE.
# Five years matches common expense-record retention windows; adjust
# per policy with the ``max_age_days`` parameter.
DEFAULT_MAX_AGE_DAYS = 365 * 5

# Tolerance for subtotal + tax == total (rounding to cents).
AMOUNT_TOLERANCE = Decimal("0.02")

REQUIRED_FIELDS = ("invoice_number", "issue_date", "vendor", "total")


def validate_invoice(
    inv: Invoice,
    today: Optional[date] = None,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> list[str]:
    """Return the list of issue codes for one invoice (also stored on it)."""
    today = today or date.today()
    issues: list[str] = []

    # Missing required fields
    if not inv.invoice_number:
        issues.append("MISSING_INVOICE_NUMBER")
    if inv.issue_date is None:
        issues.append("MISSING_DATE")
    if not inv.vendor:
        issues.append("MISSING_VENDOR")
    if inv.total is None:
        issues.append("MISSING_TOTAL")
    if not inv.tax_id:
        issues.append("MISSING_TAX_ID")

    # Amount anomalies
    if inv.total is not None:
        if inv.total < 0:
            issues.append("NEGATIVE_TOTAL")
        elif inv.total == 0:
            issues.append("ZERO_TOTAL")
    if inv.tax_amount is not None and inv.tax_amount < 0:
        issues.append("NEGATIVE_TAX")
    if (
        inv.tax_amount is not None
        and inv.total is not None
        and inv.total >= 0
        and inv.tax_amount > inv.total
    ):
        issues.append("TAX_EXCEEDS_TOTAL")
    if inv.subtotal is not None and inv.subtotal < 0:
        issues.append("NEGATIVE_SUBTOTAL")
    if (
        inv.subtotal is not None
        and inv.tax_amount is not None
        and inv.total is not None
        and abs((inv.subtotal + inv.tax_amount) - inv.total) > AMOUNT_TOLERANCE
    ):
        issues.append("AMOUNT_MISMATCH")

    # Date anomalies
    if inv.issue_date is not None:
        if inv.issue_date > today:
            issues.append("FUTURE_DATE")
        elif (today - inv.issue_date).days > max_age_days:
            issues.append("EXPIRED_DATE")

    inv.issues = issues
    return issues


def mark_duplicates(invoices: list[Invoice]) -> int:
    """Flag later occurrences of the same fingerprint as duplicates.

    The fingerprint is invoice number + vendor + total. Invoices
    without an invoice number are never marked duplicate, because a
    vendor/amount match alone is too weak to call a duplicate.
    Returns the number of duplicates flagged.
    """
    seen: dict[tuple[str, str, str], Invoice] = {}
    count = 0
    for inv in invoices:
        if not inv.invoice_number:
            continue
        fp = inv.fingerprint()
        if fp in seen:
            inv.is_duplicate = True
            if "DUPLICATE" not in inv.issues:
                inv.issues.append("DUPLICATE")
            count += 1
        else:
            seen[fp] = inv
    return count


def validate_all(
    invoices: list[Invoice],
    today: Optional[date] = None,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
) -> list[Invoice]:
    """Validate every invoice, then run duplicate detection."""
    for inv in invoices:
        validate_invoice(inv, today=today, max_age_days=max_age_days)
    mark_duplicates(invoices)
    return invoices

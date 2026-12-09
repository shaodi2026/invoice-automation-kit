"""Data models for invoice-automation-kit."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Optional


@dataclass
class Invoice:
    """One parsed invoice.

    Money fields use Decimal so tax arithmetic (subtotal + tax == total)
    is exact to the cent instead of floating-point approximate.
    """

    invoice_number: Optional[str] = None
    issue_date: Optional[date] = None
    vendor: Optional[str] = None
    tax_id: Optional[str] = None
    currency: Optional[str] = None
    subtotal: Optional[Decimal] = None  # amount excluding tax
    tax_amount: Optional[Decimal] = None
    total: Optional[Decimal] = None  # amount including tax (价税合计)
    source_file: str = ""
    raw_text: str = ""
    issues: list[str] = field(default_factory=list)
    is_duplicate: bool = False
    # v2: base-currency normalization (filled by currency.normalize_invoice)
    base_currency: Optional[str] = None
    exchange_rate: Optional[Decimal] = None
    subtotal_base: Optional[Decimal] = None
    tax_base: Optional[Decimal] = None
    total_base: Optional[Decimal] = None

    def fingerprint(self) -> tuple[str, str, str]:
        """Deduplication fingerprint: invoice number + vendor + total."""
        number = (self.invoice_number or "").strip().upper()
        vendor = " ".join((self.vendor or "").strip().lower().split())
        total = f"{self.total:.2f}" if self.total is not None else ""
        return (number, vendor, total)

    def fingerprint_hash(self) -> str:
        """v2 SHA-256 fingerprint: number + amount + date + seller tax ID.

        Delegates to :func:`invoice_automation_kit.dedup.invoice_fingerprint`
        (imported lazily to keep the model module dependency-free).
        """
        from .dedup import invoice_fingerprint

        return invoice_fingerprint(self)

    @property
    def has_issues(self) -> bool:
        return bool(self.issues)

    def to_dict(self) -> dict:
        def money(value: Optional[Decimal]) -> str:
            return f"{value:.2f}" if value is not None else ""

        return {
            "invoice_number": self.invoice_number or "",
            "issue_date": self.issue_date.isoformat() if self.issue_date else "",
            "vendor": self.vendor or "",
            "tax_id": self.tax_id or "",
            "currency": self.currency or "",
            "subtotal": money(self.subtotal),
            "tax_amount": money(self.tax_amount),
            "total": money(self.total),
            "source_file": self.source_file,
            "is_duplicate": "yes" if self.is_duplicate else "no",
            "issues": ";".join(self.issues),
        }


@dataclass
class FileLogEntry:
    """One processing-log record per input file."""

    file: str
    status: str  # "ok" | "error" | "skipped"
    invoices_found: int = 0
    issues: list[str] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "status": self.status,
            "invoices_found": self.invoices_found,
            "issues": self.issues,
            "error": self.error,
        }


@dataclass
class ProcessResult:
    """Result of processing a directory of invoice texts."""

    invoices: list[Invoice] = field(default_factory=list)
    log_entries: list[FileLogEntry] = field(default_factory=list)
    input_dir: str = ""
    out_dir: str = ""
    # v2: populated when the corresponding options are requested
    base_currency: str = ""
    dedup_report: object = None
    reconciliation: object = None

    @property
    def total_count(self) -> int:
        return len(self.invoices)

    @property
    def anomaly_count(self) -> int:
        return sum(1 for inv in self.invoices if inv.has_issues)

    @property
    def duplicate_count(self) -> int:
        return sum(1 for inv in self.invoices if inv.is_duplicate)

    @property
    def grand_total(self) -> Decimal:
        return sum(
            (inv.total for inv in self.invoices if inv.total is not None and not inv.is_duplicate),
            Decimal("0"),
        )

    @property
    def grand_tax(self) -> Decimal:
        return sum(
            (inv.tax_amount for inv in self.invoices if inv.tax_amount is not None and not inv.is_duplicate),
            Decimal("0"),
        )

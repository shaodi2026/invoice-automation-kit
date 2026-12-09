"""Batch reconciliation reports (v2).

Three layers, all Decimal-exact and duplicates-aware:

1. **Summaries** — totals grouped by vendor, by month, and by
   currency, plus a tax roll-up. Duplicates are excluded from money
   sums (counted separately) so a double submission cannot inflate a
   period. When a rate table is supplied, every group also carries
   base-currency totals.
2. **Anomaly list** — every invoice with issue codes, in one place.
3. **Ledger reconciliation** — compare the batch against an accounting
   ledger CSV and locate every difference to a row: matched,
   amount-mismatched (with the exact delta), in-invoices-but-not-
   ledger, and in-ledger-but-not-invoices. Ledger rows carry their
   1-based file line number so a human can open the CSV and land on
   the offending row immediately.

Ledger CSV shape: a header row plus one row per entry. Recognized
columns (case-insensitive, Chinese aliases included): invoice number
(``invoice_number`` / 发票号码）, total (``total`` / 价税合计 / 金额）,
and optionally currency, vendor, date. UTF-8 with or without BOM.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .currency import RateTable, normalize_invoice
from .models import Invoice
from .normalize import parse_amount, parse_date

ZERO = Decimal("0")


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------


@dataclass
class GroupSummary:
    """Money roll-up for one group (vendor / month / currency)."""

    key: str
    invoice_count: int = 0
    duplicate_count: int = 0
    anomaly_count: int = 0
    subtotal: Decimal = ZERO
    tax_amount: Decimal = ZERO
    total: Decimal = ZERO
    total_base: Optional[Decimal] = None
    tax_base: Optional[Decimal] = None

    def to_dict(self) -> dict:
        row = {
            "key": self.key,
            "invoice_count": self.invoice_count,
            "duplicate_count": self.duplicate_count,
            "anomaly_count": self.anomaly_count,
            "subtotal": _money(self.subtotal),
            "tax_amount": _money(self.tax_amount),
            "total": _money(self.total),
        }
        if self.total_base is not None:
            row["total_base"] = _money(self.total_base)
            row["tax_base"] = _money(self.tax_base or ZERO)
        return row


def _summarize(invoices: list[Invoice], key_fn, table: Optional[RateTable]) -> list[GroupSummary]:
    groups: dict[str, GroupSummary] = {}
    for inv in invoices:
        key = key_fn(inv)
        group = groups.setdefault(key, GroupSummary(key=key))
        if inv.has_issues:
            group.anomaly_count += 1
        if inv.is_duplicate:
            group.duplicate_count += 1
            continue
        group.invoice_count += 1
        if inv.subtotal is not None:
            group.subtotal += inv.subtotal
        if inv.tax_amount is not None:
            group.tax_amount += inv.tax_amount
        if inv.total is not None:
            group.total += inv.total
        if table is not None:
            normalized = normalize_invoice(inv, table, strict=True)
            group.total_base = (group.total_base or ZERO) + (normalized.total_base or ZERO)
            group.tax_base = (group.tax_base or ZERO) + (normalized.tax_base or ZERO)
    return [groups[key] for key in sorted(groups)]


def summarize_by_vendor(invoices: list[Invoice], table: Optional[RateTable] = None) -> list[GroupSummary]:
    """Per-vendor roll-up (unknown vendor grouped as ``(unknown vendor)``)."""
    return _summarize(invoices, lambda inv: inv.vendor or "(unknown vendor)", table)


def summarize_by_month(invoices: list[Invoice], table: Optional[RateTable] = None) -> list[GroupSummary]:
    """Per-month roll-up (``YYYY-MM``; undated invoices under ``unknown``)."""
    return _summarize(
        invoices,
        lambda inv: inv.issue_date.strftime("%Y-%m") if inv.issue_date else "unknown",
        table,
    )


def summarize_by_currency(invoices: list[Invoice], table: Optional[RateTable] = None) -> list[GroupSummary]:
    """Per-currency roll-up (missing currency under ``(none)``)."""
    return _summarize(invoices, lambda inv: inv.currency or "(none)", table)


def summarize_by_vendor_month(
    invoices: list[Invoice], table: Optional[RateTable] = None
) -> list[GroupSummary]:
    """Per vendor+month roll-up, key ``vendor|YYYY-MM``."""
    return _summarize(
        invoices,
        lambda inv: f"{inv.vendor or '(unknown vendor)'}|"
                    f"{inv.issue_date.strftime('%Y-%m') if inv.issue_date else 'unknown'}",
        table,
    )


@dataclass
class TaxSummary:
    """Tax roll-up across the batch."""

    invoice_count: int = 0
    taxed_count: int = 0
    subtotal: Decimal = ZERO
    tax_amount: Decimal = ZERO
    total: Decimal = ZERO
    tax_base: Optional[Decimal] = None
    total_base: Optional[Decimal] = None

    @property
    def effective_tax_rate(self) -> Optional[Decimal]:
        """tax / subtotal, or None when there is no taxed subtotal."""
        if self.subtotal == 0:
            return None
        return self.tax_amount / self.subtotal

    def to_dict(self) -> dict:
        row = {
            "invoice_count": self.invoice_count,
            "taxed_count": self.taxed_count,
            "subtotal": _money(self.subtotal),
            "tax_amount": _money(self.tax_amount),
            "total": _money(self.total),
            "effective_tax_rate": (
                f"{self.effective_tax_rate:.4f}" if self.effective_tax_rate is not None else ""
            ),
        }
        if self.total_base is not None:
            row["tax_base"] = _money(self.tax_base or ZERO)
            row["total_base"] = _money(self.total_base)
        return row


def tax_summary(invoices: list[Invoice], table: Optional[RateTable] = None) -> TaxSummary:
    """Batch tax roll-up; duplicates excluded from every sum."""
    summary = TaxSummary()
    for inv in invoices:
        if inv.is_duplicate:
            continue
        summary.invoice_count += 1
        if inv.tax_amount is not None and inv.tax_amount != 0:
            summary.taxed_count += 1
        if inv.subtotal is not None:
            summary.subtotal += inv.subtotal
        if inv.tax_amount is not None:
            summary.tax_amount += inv.tax_amount
        if inv.total is not None:
            summary.total += inv.total
        if table is not None:
            normalized = normalize_invoice(inv, table, strict=True)
            summary.tax_base = (summary.tax_base or ZERO) + (normalized.tax_base or ZERO)
            summary.total_base = (summary.total_base or ZERO) + (normalized.total_base or ZERO)
    return summary


@dataclass
class AnomalyEntry:
    """One flagged invoice in the anomaly list."""

    index: int
    invoice_number: str
    source_file: str
    vendor: str
    total: str
    currency: str
    issues: list[str]

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "invoice_number": self.invoice_number,
            "source_file": self.source_file,
            "vendor": self.vendor,
            "total": self.total,
            "currency": self.currency,
            "issues": ";".join(self.issues),
        }


def anomaly_list(invoices: list[Invoice]) -> list[AnomalyEntry]:
    """Every invoice carrying at least one issue code, in batch order."""
    entries = []
    for idx, inv in enumerate(invoices):
        if inv.has_issues:
            entries.append(AnomalyEntry(
                index=idx,
                invoice_number=inv.invoice_number or "",
                source_file=inv.source_file,
                vendor=inv.vendor or "",
                total=_money(inv.total) if inv.total is not None else "",
                currency=inv.currency or "",
                issues=list(inv.issues),
            ))
    return entries


# ---------------------------------------------------------------------------
# Ledger reconciliation
# ---------------------------------------------------------------------------

_NUMBER_HEADERS = {"invoice_number", "invoice number", "invoice no.", "invoice no", "发票号码", "发票编号", "发票号", "票据号码", "number", "no."}
_TOTAL_HEADERS = {"total", "total_amount", "total amount", "amount", "价税合计", "合计金额", "总金额", "金额", "应付金额"}
_CURRENCY_HEADERS = {"currency", "币种", "货币"}
_VENDOR_HEADERS = {"vendor", "supplier", "销售方", "供应商", "卖方"}
_DATE_HEADERS = {"issue_date", "invoice date", "date", "开票日期", "日期"}


@dataclass
class LedgerRow:
    """One parsed ledger entry, with its 1-based source line number."""

    line_number: int
    invoice_number: str
    total: Optional[Decimal]
    currency: str = ""
    vendor: str = ""
    issue_date: str = ""
    raw: dict = field(default_factory=dict)


@dataclass
class LedgerDiff:
    """One reconciliation difference, located to a row."""

    kind: str  # matched | amount_mismatch | missing_in_ledger | missing_in_invoices
    invoice_number: str
    invoice_total: str = ""
    ledger_total: str = ""
    delta: str = ""
    invoice_source: str = ""
    ledger_line: int = 0
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "invoice_number": self.invoice_number,
            "invoice_total": self.invoice_total,
            "ledger_total": self.ledger_total,
            "delta": self.delta,
            "invoice_source": self.invoice_source,
            "ledger_line": self.ledger_line,
            "detail": self.detail,
        }


class LedgerFormatError(ValueError):
    """Raised when a ledger CSV has no recognizable number/total columns."""


def _pick(row: dict, headers: set[str]) -> str:
    for key, value in row.items():
        if key is not None and key.strip().lower() in headers:
            return (value or "").strip()
    return ""


def read_ledger(path: str | Path) -> list[LedgerRow]:
    """Read a ledger CSV into rows with 1-based line numbers.

    Line numbers count physical file lines (header = line 1), matching
    what a human sees when opening the file in an editor.
    """
    p = Path(path)
    rows: list[LedgerRow] = []
    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise LedgerFormatError(f"ledger {p} has no header row")
        normalized = {(name or "").strip().lower() for name in reader.fieldnames}
        if not (normalized & _NUMBER_HEADERS):
            raise LedgerFormatError(
                f"ledger {p} has no invoice-number column; headers: {reader.fieldnames}"
            )
        if not (normalized & _TOTAL_HEADERS):
            raise LedgerFormatError(
                f"ledger {p} has no total column; headers: {reader.fieldnames}"
            )
        for offset, raw in enumerate(reader):
            line_number = offset + 2  # header is line 1
            number = _pick(raw, _NUMBER_HEADERS).upper().replace(" ", "")
            total_text = _pick(raw, _TOTAL_HEADERS)
            total = parse_amount(total_text) if total_text else None
            date_text = _pick(raw, _DATE_HEADERS)
            parsed_date = parse_date(date_text) if date_text else None
            rows.append(LedgerRow(
                line_number=line_number,
                invoice_number=number,
                total=total,
                currency=_pick(raw, _CURRENCY_HEADERS).upper(),
                vendor=_pick(raw, _VENDOR_HEADERS),
                issue_date=parsed_date.isoformat() if parsed_date else date_text,
                raw={k: (v or "") for k, v in raw.items() if k is not None},
            ))
    return rows


def reconcile_ledger(
    invoices: list[Invoice],
    ledger_rows: list[LedgerRow],
    *,
    tolerance: Decimal = Decimal("0.01"),
) -> list[LedgerDiff]:
    """Diff a batch against ledger rows, matching on invoice number.

    Matching is one-to-one in order: the first invoice with a number
    pairs with the first ledger row carrying it, the second with the
    second, and so on, so a duplicated number on either side surfaces
    as an unmatched row instead of a false match. Invoices without a
    number cannot match and are reported ``missing_in_ledger`` with an
    explanatory detail. Amounts within *tolerance* count as matched.
    """
    ledger_by_number: dict[str, list[LedgerRow]] = {}
    for row in ledger_rows:
        if row.invoice_number:
            ledger_by_number.setdefault(row.invoice_number, []).append(row)

    diffs: list[LedgerDiff] = []
    used_ledger_ids: set[int] = set()

    for inv in invoices:
        number = (inv.invoice_number or "").strip().upper().replace(" ", "")
        inv_total = _money(inv.total) if inv.total is not None else ""
        if not number:
            diffs.append(LedgerDiff(
                kind="missing_in_ledger",
                invoice_number="",
                invoice_total=inv_total,
                invoice_source=inv.source_file,
                detail="invoice has no number; cannot match a ledger row",
            ))
            continue
        candidates = ledger_by_number.get(number, [])
        row = next((r for r in candidates if id(r) not in used_ledger_ids), None)
        if row is None:
            diffs.append(LedgerDiff(
                kind="missing_in_ledger",
                invoice_number=number,
                invoice_total=inv_total,
                invoice_source=inv.source_file,
                detail="no ledger row with this invoice number",
            ))
            continue
        used_ledger_ids.add(id(row))
        ledger_total = _money(row.total) if row.total is not None else ""
        if inv.total is None or row.total is None:
            diffs.append(LedgerDiff(
                kind="amount_mismatch",
                invoice_number=number,
                invoice_total=inv_total,
                ledger_total=ledger_total,
                invoice_source=inv.source_file,
                ledger_line=row.line_number,
                detail="one side has no amount",
            ))
            continue
        delta = inv.total - row.total
        if abs(delta) <= tolerance:
            diffs.append(LedgerDiff(
                kind="matched",
                invoice_number=number,
                invoice_total=inv_total,
                ledger_total=ledger_total,
                delta=_money(delta),
                invoice_source=inv.source_file,
                ledger_line=row.line_number,
            ))
        else:
            diffs.append(LedgerDiff(
                kind="amount_mismatch",
                invoice_number=number,
                invoice_total=inv_total,
                ledger_total=ledger_total,
                delta=_money(delta),
                invoice_source=inv.source_file,
                ledger_line=row.line_number,
                detail=f"invoice total differs from ledger by {_money(delta)}",
            ))

    for row in ledger_rows:
        if id(row) in used_ledger_ids:
            continue
        diffs.append(LedgerDiff(
            kind="missing_in_invoices",
            invoice_number=row.invoice_number,
            ledger_total=_money(row.total) if row.total is not None else "",
            ledger_line=row.line_number,
            detail="ledger row has no matching invoice in the batch",
        ))
    return diffs


# ---------------------------------------------------------------------------
# Full report
# ---------------------------------------------------------------------------


@dataclass
class ReconciliationReport:
    """Everything a month-end review needs, in one object."""

    invoice_count: int = 0
    duplicate_count: int = 0
    anomaly_count: int = 0
    by_vendor: list[GroupSummary] = field(default_factory=list)
    by_month: list[GroupSummary] = field(default_factory=list)
    by_currency: list[GroupSummary] = field(default_factory=list)
    tax: TaxSummary = field(default_factory=TaxSummary)
    anomalies: list[AnomalyEntry] = field(default_factory=list)
    ledger_diffs: list[LedgerDiff] = field(default_factory=list)
    base_currency: str = ""

    @property
    def matched_count(self) -> int:
        return sum(1 for d in self.ledger_diffs if d.kind == "matched")

    @property
    def mismatch_count(self) -> int:
        return sum(1 for d in self.ledger_diffs if d.kind == "amount_mismatch")

    @property
    def missing_in_ledger_count(self) -> int:
        return sum(1 for d in self.ledger_diffs if d.kind == "missing_in_ledger")

    @property
    def missing_in_invoices_count(self) -> int:
        return sum(1 for d in self.ledger_diffs if d.kind == "missing_in_invoices")

    @property
    def total_delta(self) -> Decimal:
        """Sum of (invoice - ledger) over amount-mismatched rows."""
        return sum(
            (Decimal(d.delta) for d in self.ledger_diffs if d.kind == "amount_mismatch" and d.delta),
            ZERO,
        )

    @property
    def is_clean(self) -> bool:
        """True when every ledger row matched and nothing is anomalous."""
        return (
            self.mismatch_count == 0
            and self.missing_in_ledger_count == 0
            and self.missing_in_invoices_count == 0
            and self.anomaly_count == 0
        )

    def to_dict(self) -> dict:
        return {
            "invoice_count": self.invoice_count,
            "duplicate_count": self.duplicate_count,
            "anomaly_count": self.anomaly_count,
            "base_currency": self.base_currency,
            "by_vendor": [g.to_dict() for g in self.by_vendor],
            "by_month": [g.to_dict() for g in self.by_month],
            "by_currency": [g.to_dict() for g in self.by_currency],
            "tax": self.tax.to_dict(),
            "anomalies": [a.to_dict() for a in self.anomalies],
            "ledger": {
                "matched": self.matched_count,
                "amount_mismatch": self.mismatch_count,
                "missing_in_ledger": self.missing_in_ledger_count,
                "missing_in_invoices": self.missing_in_invoices_count,
                "total_delta": _money(self.total_delta),
                "diffs": [d.to_dict() for d in self.ledger_diffs],
            },
        }


def build_reconciliation(
    invoices: list[Invoice],
    ledger_path: Optional[str | Path] = None,
    ledger_rows: Optional[list[LedgerRow]] = None,
    table: Optional[RateTable] = None,
    *,
    tolerance: Decimal = Decimal("0.01"),
) -> ReconciliationReport:
    """Build the full reconciliation report for a batch."""
    if ledger_rows is None and ledger_path is not None:
        ledger_rows = read_ledger(ledger_path)
    report = ReconciliationReport(
        invoice_count=len(invoices),
        duplicate_count=sum(1 for inv in invoices if inv.is_duplicate),
        anomaly_count=sum(1 for inv in invoices if inv.has_issues),
        by_vendor=summarize_by_vendor(invoices, table),
        by_month=summarize_by_month(invoices, table),
        by_currency=summarize_by_currency(invoices, table),
        tax=tax_summary(invoices, table),
        anomalies=anomaly_list(invoices),
        base_currency=table.base if table else "",
    )
    if ledger_rows is not None:
        report.ledger_diffs = reconcile_ledger(invoices, ledger_rows, tolerance=tolerance)
    return report


def format_reconciliation(report: ReconciliationReport) -> str:
    """Human-readable reconciliation report (CLI/demo friendly)."""
    lines = [
        f"Reconciliation: {report.invoice_count} invoice(s), "
        f"{report.duplicate_count} duplicate(s), {report.anomaly_count} with anomalies.",
    ]
    tax = report.tax
    rate = f"{tax.effective_tax_rate:.2%}" if tax.effective_tax_rate is not None else "n/a"
    lines.append(
        f"Tax roll-up: subtotal {_money(tax.subtotal)}, tax {_money(tax.tax_amount)}, "
        f"total {_money(tax.total)}, effective rate {rate}."
    )
    if report.base_currency:
        lines.append(
            f"Base currency {report.base_currency}: total {_money(tax.total_base or ZERO)}, "
            f"tax {_money(tax.tax_base or ZERO)}."
        )
    lines.append("By vendor:")
    for group in report.by_vendor:
        extra = f" | base {_money(group.total_base)}" if group.total_base is not None else ""
        lines.append(
            f"  {group.key}: {group.invoice_count} invoice(s), total {_money(group.total)}, "
            f"tax {_money(group.tax_amount)}{extra}"
        )
    lines.append("By month:")
    for group in report.by_month:
        lines.append(
            f"  {group.key}: {group.invoice_count} invoice(s), total {_money(group.total)}, "
            f"tax {_money(group.tax_amount)}"
        )
    lines.append("By currency:")
    for group in report.by_currency:
        lines.append(
            f"  {group.key}: {group.invoice_count} invoice(s), total {_money(group.total)}"
        )
    if report.anomalies:
        lines.append("Anomalies:")
        for entry in report.anomalies:
            lines.append(
                f"  {entry.invoice_number or '(no number)'} [{entry.source_file}]: "
                f"{', '.join(entry.issues)}"
            )
    if report.ledger_diffs:
        lines.append(
            f"Ledger: {report.matched_count} matched, {report.mismatch_count} amount "
            f"mismatch(es) (delta {_money(report.total_delta)}), "
            f"{report.missing_in_ledger_count} missing in ledger, "
            f"{report.missing_in_invoices_count} missing in invoices."
        )
        for diff in report.ledger_diffs:
            if diff.kind == "matched":
                continue
            where = f"ledger line {diff.ledger_line}" if diff.ledger_line else diff.invoice_source
            lines.append(
                f"  {diff.kind}: {diff.invoice_number or '(no number)'} at {where} "
                f"(invoice {diff.invoice_total or '-'}, ledger {diff.ledger_total or '-'}, "
                f"delta {diff.delta or '-'})"
            )
    return "\n".join(lines)


SUMMARY_CSV_COLUMNS = [
    "group_kind", "key", "invoice_count", "duplicate_count", "anomaly_count",
    "subtotal", "tax_amount", "total", "total_base", "tax_base",
]

DIFF_CSV_COLUMNS = [
    "kind", "invoice_number", "invoice_total", "ledger_total", "delta",
    "invoice_source", "ledger_line", "detail",
]


def write_reconciliation_csvs(report: ReconciliationReport, out_dir: str | Path) -> dict[str, Path]:
    """Write reconciliation_summary.csv, anomalies.csv, ledger_diffs.csv."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    summary_path = out / "reconciliation_summary.csv"
    with summary_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_CSV_COLUMNS)
        writer.writeheader()
        for kind, groups in (
            ("vendor", report.by_vendor),
            ("month", report.by_month),
            ("currency", report.by_currency),
        ):
            for group in groups:
                row = group.to_dict()
                row["group_kind"] = kind
                writer.writerow({col: row.get(col, "") for col in SUMMARY_CSV_COLUMNS})
    written["summary"] = summary_path

    anomalies_path = out / "anomalies.csv"
    with anomalies_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=["index", "invoice_number", "source_file", "vendor", "total", "currency", "issues"],
        )
        writer.writeheader()
        for entry in report.anomalies:
            writer.writerow(entry.to_dict())
    written["anomalies"] = anomalies_path

    diffs_path = out / "ledger_diffs.csv"
    with diffs_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=DIFF_CSV_COLUMNS)
        writer.writeheader()
        for diff in report.ledger_diffs:
            writer.writerow(diff.to_dict())
    written["ledger_diffs"] = diffs_path
    return written

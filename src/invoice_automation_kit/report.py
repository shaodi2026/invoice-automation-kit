"""Exports: Excel-compatible CSV, monthly summary, processing log."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .models import FileLogEntry, Invoice, ProcessResult
from .parser import iter_invoice_files, parse_file
from .validate import DEFAULT_MAX_AGE_DAYS, validate_all

CSV_COLUMNS = [
    "invoice_number", "issue_date", "vendor", "tax_id", "currency",
    "subtotal", "tax_amount", "total", "source_file", "is_duplicate",
    "issues",
]

SUMMARY_COLUMNS = ["month", "vendor", "invoice_count", "total_amount", "tax_amount", "anomaly_count"]


def write_csv(invoices: list[Invoice], path: str | Path) -> Path:
    """Write invoices to an Excel-compatible CSV (utf-8-sig with BOM)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for inv in invoices:
            writer.writerow(inv.to_dict())
    return out


def monthly_summary(invoices: list[Invoice]) -> list[dict]:
    """Aggregate by (month, vendor): count, total, tax, anomaly count.

    Duplicates are excluded from money sums and counts so a double
    submission cannot inflate a month; they are counted in the
    anomaly count of their group. Invoices without a date fall into
    month ``unknown``; without a vendor into ``(unknown vendor)``.
    """
    groups: dict[tuple[str, str], dict] = defaultdict(
        lambda: {"invoice_count": 0, "total_amount": Decimal("0"),
                 "tax_amount": Decimal("0"), "anomaly_count": 0}
    )
    for inv in invoices:
        month = inv.issue_date.strftime("%Y-%m") if inv.issue_date else "unknown"
        vendor = inv.vendor or "(unknown vendor)"
        group = groups[(month, vendor)]
        if inv.has_issues:
            group["anomaly_count"] += 1
        if inv.is_duplicate:
            continue
        group["invoice_count"] += 1
        if inv.total is not None:
            group["total_amount"] += inv.total
        if inv.tax_amount is not None:
            group["tax_amount"] += inv.tax_amount

    rows = []
    for (month, vendor) in sorted(groups):
        group = groups[(month, vendor)]
        rows.append({
            "month": month,
            "vendor": vendor,
            "invoice_count": group["invoice_count"],
            "total_amount": f"{group['total_amount']:.2f}",
            "tax_amount": f"{group['tax_amount']:.2f}",
            "anomaly_count": group["anomaly_count"],
        })
    return rows


def write_monthly_summary_csv(invoices: list[Invoice], path: str | Path) -> Path:
    """Write the monthly/vendor summary to an Excel-compatible CSV."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        for row in monthly_summary(invoices):
            writer.writerow(row)
    return out


def write_log(entries: list[FileLogEntry], path: str | Path) -> Path:
    """Write the per-file processing log as JSON Lines."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
    return out


def format_summary_text(result: ProcessResult) -> str:
    """Human-readable summary used by the CLI and the demo."""
    lines = [
        f"Processed {len(result.log_entries)} file(s), found {result.total_count} invoice(s).",
        f"Grand total (duplicates excluded): {result.grand_total:.2f}",
        f"Grand tax (duplicates excluded): {result.grand_tax:.2f}",
        f"Anomalies: {result.anomaly_count} invoice(s) with issues, "
        f"{result.duplicate_count} duplicate(s).",
        "",
        "Monthly summary (month | vendor | count | total | tax | anomalies):",
    ]
    for row in monthly_summary(result.invoices):
        lines.append(
            f"  {row['month']} | {row['vendor']} | {row['invoice_count']} | "
            f"{row['total_amount']} | {row['tax_amount']} | {row['anomaly_count']}"
        )
    flagged = [inv for inv in result.invoices if inv.has_issues]
    if flagged:
        lines.append("")
        lines.append("Flagged invoices:")
        for inv in flagged:
            label = inv.invoice_number or "(no number)"
            lines.append(f"  {label} [{inv.source_file}]: {', '.join(inv.issues)}")
    return "\n".join(lines)


def process_directory(
    input_dir: str | Path,
    out_dir: str | Path,
    today: Optional[date] = None,
    recursive: bool = False,
    max_age_days: int = DEFAULT_MAX_AGE_DAYS,
    rates=None,
    base_currency: Optional[str] = None,
    ledger_path: Optional[str | Path] = None,
    dedup_report: bool = False,
    near_window_days: int = 3,
    excel_csv: bool = False,
    reconciliation: bool = False,
) -> ProcessResult:
    """Parse, validate and export every invoice text in a directory.

    Writes ``invoices.csv``, ``monthly_summary.csv`` and
    ``processing_log.jsonl`` into *out_dir* and returns the result.

    v2 options (all off by default, so v1 behavior is unchanged):

    - ``rates`` / ``base_currency``: a :class:`RateTable` (or a path to
      a rates JSON file) used to normalize amounts to the base
      currency. A missing rate raises ``MissingRateError``.
    - ``dedup_report``: also write ``dedup_report.csv`` /
      ``dedup_report.json`` (exact + near duplicates).
    - ``reconciliation`` or ``ledger_path``: also write
      ``reconciliation_summary.csv``, ``anomalies.csv`` and
      ``ledger_diffs.csv``.
    - ``excel_csv``: also write ``invoices_excel.csv`` in the strict
      Excel dialect (BOM, CRLF, formula guard, base columns when
      rates are active).
    """
    in_path = Path(input_dir)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    result = ProcessResult(input_dir=str(in_path), out_dir=str(out_path))
    for file_path in iter_invoice_files(in_path, recursive=recursive):
        try:
            invoices = parse_file(file_path)
            result.invoices.extend(invoices)
            result.log_entries.append(FileLogEntry(
                file=file_path.name, status="ok", invoices_found=len(invoices),
            ))
        except Exception as exc:  # keep the batch running, record the failure
            result.log_entries.append(FileLogEntry(
                file=file_path.name, status="error", error=f"{type(exc).__name__}: {exc}",
            ))

    validate_all(result.invoices, today=today, max_age_days=max_age_days)

    # Back-fill per-file issue codes into the log.
    issues_by_file: dict[str, list[str]] = defaultdict(list)
    for inv in result.invoices:
        for issue in inv.issues:
            if issue not in issues_by_file[inv.source_file]:
                issues_by_file[inv.source_file].append(issue)
    for entry in result.log_entries:
        entry.issues = issues_by_file.get(entry.file, [])

    # --- v2 pipeline stages (opt-in; v1 outputs above are untouched) ---
    table = None
    if rates is not None or base_currency is not None:
        from .currency import RateTable, load_rates, normalize_batch

        if rates is None:
            table = RateTable.default()
            if base_currency and base_currency.upper() != table.base:
                raise ValueError(
                    "base_currency without rates only supports the default "
                    f"base {table.base!r}; pass a rates table/file for {base_currency!r}"
                )
        elif isinstance(rates, (str, Path)):
            table = load_rates(rates)
        else:
            table = rates
        normalize_batch(result.invoices, table, strict=True)
        result.base_currency = table.base

    if dedup_report:
        from .dedup import find_duplicates, write_dedup_report_csv, write_dedup_report_json

        report = find_duplicates(result.invoices, near_window_days=near_window_days)
        result.dedup_report = report
        write_dedup_report_csv(report, result.invoices, out_path / "dedup_report.csv")
        write_dedup_report_json(report, result.invoices, out_path / "dedup_report.json")

    if reconciliation or ledger_path is not None:
        from .reconcile import build_reconciliation, write_reconciliation_csvs

        recon = build_reconciliation(
            result.invoices, ledger_path=ledger_path, table=table
        )
        result.reconciliation = recon
        write_reconciliation_csvs(recon, out_path)

    if excel_csv:
        from .excel_csv import write_excel_csv

        write_excel_csv(
            result.invoices,
            out_path / "invoices_excel.csv",
            include_base=table is not None,
        )

    write_csv(result.invoices, out_path / "invoices.csv")
    write_monthly_summary_csv(result.invoices, out_path / "monthly_summary.csv")
    write_log(result.log_entries, out_path / "processing_log.jsonl")
    return result

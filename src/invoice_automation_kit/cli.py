"""Command-line interface.

Usage:
    python -m invoice_automation_kit process <dir> --out <dir>
    python -m invoice_automation_kit process <dir> --out <dir> --recursive
    python -m invoice_automation_kit process <dir> --out <dir> --today 2026-12-09
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Optional, Sequence

from .normalize import parse_date
from .report import format_summary_text, process_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="invoice-automation-kit",
        description="Batch-parse invoice texts, flag anomalies, export CSV reports.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    proc = sub.add_parser("process", help="Process a directory of invoice .txt/.md/.csv files.")
    proc.add_argument("input_dir", help="Directory containing invoice text files.")
    proc.add_argument("--out", required=True, help="Output directory for CSV reports and the log.")
    proc.add_argument("--recursive", action="store_true", help="Recurse into subdirectories.")
    proc.add_argument(
        "--today",
        default=None,
        help="Reference date for future/expired checks (e.g. 2026-12-09). Defaults to today.",
    )
    proc.add_argument(
        "--max-age-days",
        type=int,
        default=None,
        help="Invoices older than this many days are flagged EXPIRED_DATE (default 1825).",
    )
    proc.add_argument(
        "--rates",
        default=None,
        help="Path to a rates JSON file; enables base-currency normalization (v2).",
    )
    proc.add_argument(
        "--base-currency",
        default=None,
        help="Base currency for normalization (default CNY with built-in rates).",
    )
    proc.add_argument(
        "--ledger",
        default=None,
        help="Path to a ledger CSV to reconcile against (v2); implies reconciliation output.",
    )
    proc.add_argument(
        "--dedup-report",
        action="store_true",
        help="Also write dedup_report.csv/.json with exact + near duplicates (v2).",
    )
    proc.add_argument(
        "--near-window-days",
        type=int,
        default=3,
        help="Near-duplicate date window in days (default 3).",
    )
    proc.add_argument(
        "--reconcile",
        action="store_true",
        help="Also write reconciliation summary, anomalies and ledger diff CSVs (v2).",
    )
    proc.add_argument(
        "--excel-csv",
        action="store_true",
        help="Also write invoices_excel.csv in the strict Excel dialect (v2).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "process":
        input_dir = Path(args.input_dir)
        if not input_dir.is_dir():
            print(f"error: input directory not found: {input_dir}", file=sys.stderr)
            return 2

        today = None
        if args.today:
            today = parse_date(args.today)
            if today is None:
                print(f"error: could not parse --today value: {args.today}", file=sys.stderr)
                return 2
            today = today if isinstance(today, date) else None

        kwargs = {}
        if args.max_age_days is not None:
            kwargs["max_age_days"] = args.max_age_days
        if args.rates:
            kwargs["rates"] = args.rates
        if args.base_currency:
            kwargs["base_currency"] = args.base_currency
        if args.ledger:
            kwargs["ledger_path"] = args.ledger
        kwargs["dedup_report"] = args.dedup_report
        kwargs["near_window_days"] = args.near_window_days
        kwargs["reconciliation"] = args.reconcile
        kwargs["excel_csv"] = args.excel_csv

        try:
            result = process_directory(
                input_dir,
                args.out,
                today=today,
                recursive=args.recursive,
                **kwargs,
            )
        except Exception as exc:
            print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        print(format_summary_text(result))
        if result.base_currency:
            from decimal import Decimal

            base_total = sum(
                (inv.total_base for inv in result.invoices
                 if inv.total_base is not None and not inv.is_duplicate),
                Decimal("0"),
            )
            print(f"Grand total in {result.base_currency} (duplicates excluded): "
                  f"{base_total:.2f}")
        if result.dedup_report is not None:
            from .dedup import format_dedup_report

            print("")
            print(format_dedup_report(result.dedup_report, result.invoices))
        if result.reconciliation is not None:
            from .reconcile import format_reconciliation

            print("")
            print(format_reconciliation(result.reconciliation))
        print("")
        print(f"Wrote: {Path(args.out) / 'invoices.csv'}")
        print(f"Wrote: {Path(args.out) / 'monthly_summary.csv'}")
        print(f"Wrote: {Path(args.out) / 'processing_log.jsonl'}")
        if result.dedup_report is not None:
            print(f"Wrote: {Path(args.out) / 'dedup_report.csv'}")
            print(f"Wrote: {Path(args.out) / 'dedup_report.json'}")
        if result.reconciliation is not None:
            print(f"Wrote: {Path(args.out) / 'reconciliation_summary.csv'}")
            print(f"Wrote: {Path(args.out) / 'anomalies.csv'}")
            print(f"Wrote: {Path(args.out) / 'ledger_diffs.csv'}")
        if args.excel_csv:
            print(f"Wrote: {Path(args.out) / 'invoices_excel.csv'}")
        return 0

    parser.print_help()
    return 2

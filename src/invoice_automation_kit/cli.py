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

        result = process_directory(
            input_dir,
            args.out,
            today=today,
            recursive=args.recursive,
            **kwargs,
        )
        print(format_summary_text(result))
        print("")
        print(f"Wrote: {Path(args.out) / 'invoices.csv'}")
        print(f"Wrote: {Path(args.out) / 'monthly_summary.csv'}")
        print(f"Wrote: {Path(args.out) / 'processing_log.jsonl'}")
        return 0

    parser.print_help()
    return 2

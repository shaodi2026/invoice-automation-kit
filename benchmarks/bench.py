"""Performance benchmark: 10,000 invoices through the full v2 pipeline.

Run from the repository root:

    python benchmarks/bench.py

Generates 10,000 synthetic invoice texts (mixed Chinese/English
labels, five currencies, planted exact and near duplicates), then
times each stage: parse -> validate -> currency normalize -> dedup
scan -> reconciliation (with a synthetic ledger) -> Excel CSV render.
Everything is in-memory except a temp-dir file-batch stage, so the
numbers measure this package, not your disk. Deterministic seed.
"""
from __future__ import annotations

import random
import sys
import tempfile
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir():
    sys.path.insert(0, str(_SRC))

from invoice_automation_kit import (  # noqa: E402
    LedgerRow,
    RateTable,
    build_reconciliation,
    find_duplicates,
    normalize_batch,
    parse_text,
    render_excel_csv,
    validate_all,
)
from invoice_automation_kit.excel_csv import EXCEL_COLUMNS_WITH_BASE, invoice_row_excel  # noqa: E402

N = 10_000
REFERENCE_DATE = date(2026, 12, 9)

VENDORS = [
    ("杭州云帆科技有限公司", "91330106MA2KX12345", "CNY", "¥"),
    ("上海明州贸易有限公司", "91310115MA1KABCDE1", "CNY", "¥"),
    ("Acme Cloud Services Inc.", "471234567", "USD", "$"),
    ("Beta Studio", "US123", "USD", "$"),
    ("Euro Media GmbH", "DE136695976", "EUR", "€"),
    ("Tokyo Parts KK", "JP5010001234567", "JPY", "¥"),
    ("London Design Ltd", "GB123456789", "GBP", "£"),
]


def make_text(rng: random.Random, idx: int) -> str:
    vendor, tax_id, currency, symbol = VENDORS[idx % len(VENDORS)]
    day = date(2026, 1, 1) + timedelta(days=rng.randrange(0, 340))
    subtotal = Decimal(rng.randrange(100, 500_000)) / Decimal(100)
    tax = (subtotal * Decimal("0.06")).quantize(Decimal("0.01"))
    total = subtotal + tax
    if currency == "CNY":
        return (
            f"增值税电子普通发票\n发票号码：{440019000000 + idx}\n"
            f"开票日期：{day.year}年{day.month}月{day.day}日\n"
            f"销售方：{vendor}\n纳税人识别号：{tax_id}\n币种：人民币\n"
            f"不含税金额：¥{subtotal:,.2f}\n税额：¥{tax:,.2f}\n价税合计：¥{total:,.2f}\n"
        )
    return (
        f"Invoice\nInvoice No.: INV-{idx:06d}\nInvoice Date: {day.isoformat()}\n"
        f"Vendor: {vendor}\nTax ID: {tax_id}\nCurrency: {currency}\n"
        f"Subtotal: {symbol}{subtotal:,.2f}\nTax: {symbol}{tax:,.2f}\nTotal: {symbol}{total:,.2f}\n"
    )


def timed(label: str, fn):
    start = time.perf_counter()
    result = fn()
    elapsed = time.perf_counter() - start
    print(f"{label:<38} {elapsed:7.3f} s  ({N / elapsed:>10,.0f} invoices/s)")
    return result, elapsed


def main() -> int:
    rng = random.Random(20261210)
    texts = [make_text(rng, i) for i in range(N)]
    # Plant duplicates: 2% exact copies, 1% near copies (same seller and
    # amount, re-issued under a different invoice number).
    for i in range(50, N, 50):
        texts[i] = texts[i - 1]
    for i in range(25, N, 100):
        src = texts[i - 1]
        if "Invoice No.:" in src:
            texts[i] = src.replace("Invoice No.: INV-", "Invoice No.: INV-R", 1)
        else:
            import re

            texts[i] = re.sub(r"发票号码：(\d+)", lambda m: f"发票号码：{int(m.group(1)) + 7}", src, count=1)

    print(f"invoice-automation-kit benchmark: {N:,} invoices (seed 20261210)")
    print(f"Python {sys.version.split()[0]}")
    total_start = time.perf_counter()

    invoices, t_parse = timed("parse_text x10,000", lambda: [parse_text(t) for t in texts])
    _, t_validate = timed(
        "validate_all (incl. v1 dedup)",
        lambda: validate_all(invoices, today=REFERENCE_DATE),
    )
    table = RateTable.default()
    _, t_norm = timed("normalize_batch -> CNY", lambda: normalize_batch(invoices, table))
    report, t_dedup = timed("find_duplicates (exact+near)", lambda: find_duplicates(invoices))

    ledger_rows = [
        LedgerRow(line_number=i + 2, invoice_number=inv.invoice_number or "", total=inv.total)
        for i, inv in enumerate(invoices[: N // 2])
        if inv.invoice_number
    ]
    recon, t_recon = timed(
        "build_reconciliation (+ledger)",
        lambda: build_reconciliation(invoices, ledger_rows=ledger_rows, table=table),
    )
    rows = [invoice_row_excel(inv, include_base=True) for inv in invoices]
    payload, t_csv = timed(
        "render_excel_csv (with base cols)",
        lambda: render_excel_csv(rows, EXCEL_COLUMNS_WITH_BASE),
    )

    def file_batch() -> int:
        from invoice_automation_kit import process_directory

        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            in_dir.mkdir()
            for i, text in enumerate(texts[:2000]):
                (in_dir / f"inv_{i:05d}.txt").write_text(text, encoding="utf-8")
            result = process_directory(
                in_dir, Path(tmp) / "out", today=REFERENCE_DATE,
                rates=table, dedup_report=True, reconciliation=True, excel_csv=True,
            )
            return result.total_count

    start = time.perf_counter()
    file_count = file_batch()
    t_files = time.perf_counter() - start
    print(f"{'process_directory 2,000 files (v2 on)':<38} {t_files:7.3f} s  "
          f"({2000 / t_files:>10,.0f} invoices/s)")

    total_elapsed = time.perf_counter() - total_start
    print(f"\nParsed: {len(invoices):,}  exact duplicates: {report.exact_duplicate_count}  "
          f"near pairs: {report.near_duplicate_count}")
    print(f"Ledger matched: {recon.matched_count}  Excel CSV bytes: {len(payload):,}  "
          f"file batch invoices: {file_count:,}")
    pipeline = t_parse + t_validate + t_norm + t_dedup + t_recon + t_csv
    print(f"In-memory pipeline total: {pipeline:.3f} s for {N:,} invoices "
          f"({N / pipeline:,.0f} invoices/s); wall incl. file stage: {total_elapsed:.3f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

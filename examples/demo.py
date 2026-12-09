"""End-to-end demo: generate sample invoices and run the full v2 pipeline.

Run from the repository root:

    python examples/demo.py

The samples cover a normal Chinese invoice, a normal English invoice,
an exact duplicate, a near duplicate (same seller and amount re-issued
under a new number one day later), an anomalous invoice (tax exceeds
total, amounts do not add up, future date), an invoice with missing
fields, a CSV table export, and an invoice whose total only exists as
a Chinese uppercase amount. The run also normalizes amounts to CNY
with a rates file, reconciles against a small ledger CSV, and writes
the strict Excel-dialect CSV. A fixed reference date keeps the output
reproducible.
"""
from __future__ import annotations

import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

# Allow running from a fresh clone without installing the package.
_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir():
    sys.path.insert(0, str(_SRC))

from invoice_automation_kit import (  # noqa: E402
    check_excel_dialect,
    format_dedup_report,
    format_reconciliation,
    load_rates,
)
from invoice_automation_kit.report import format_summary_text, process_directory  # noqa: E402

REFERENCE_DATE = date(2026, 12, 9)

SAMPLES: dict[str, str] = {
    "01_cn_normal.txt": """增值税电子普通发票
发票号码：044001900111
开票日期：2026年11月15日
销售方：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：人民币
不含税金额：¥10,000.00
税额：¥600.00
价税合计：¥10,600.00
""",
    "02_en_normal.txt": """Invoice
Invoice No.: INV-2026-0042
Invoice Date: Dec 1, 2026
Vendor: Acme Cloud Services Inc.
Tax ID: 47-1234567
Currency: USD
Subtotal: $1,000.00
Tax: $80.00
Total: $1,080.00
""",
    "03_cn_duplicate.txt": """增值税电子普通发票
发票号码：044001900111
开票日期：2026年11月15日
销售方：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：人民币
不含税金额：¥10,000.00
税额：¥600.00
价税合计：¥10,600.00
""",
    "04_anomaly.txt": """Invoice
Invoice No.: INV-FUTURE-7
Invoice Date: 2027-01-15
Vendor: Gamma Consulting
Tax ID: 99-7654321
Currency: USD
Subtotal: $100.00
Tax: $60.00
Total: $50.00
""",
    "05_missing_fields.txt": """Vendor: Delta Design Co.
Total: $300.00
""",
    "06_csv_export.csv": """Invoice Number,Invoice Date,Vendor,Tax ID,Currency,Subtotal,Tax,Total
INV-B1,2026-11-02,Beta Studio,US123,USD,500.00,40.00,540.00
INV-B2,2026-11-20,Beta Studio,US123,USD,200.00,16.00,216.00
""",
    "07_cn_uppercase.txt": """增值税电子普通发票
发票号码：044001900222
开票日期：2026/11/20
销售方：上海明州贸易有限公司
税号：91310115MA1KABCDE1
大写金额：壹万贰仟元整
""",
    "08_cn_neardup.txt": """增值税电子普通发票
发票号码：044001900118
开票日期：2026年11月16日
销售方：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：人民币
不含税金额：¥10,000.00
税额：¥600.00
价税合计：¥10,600.00
""",
}

RATES_JSON = """{
  "base": "CNY",
  "rates": {"CNY": "1", "USD": "7.20", "EUR": "7.80", "JPY": "0.048", "GBP": "9.10"}
}
"""

# Ledger: INV-B2 is booked 0.50 too high, INV-GHOST has no invoice,
# and several invoices were never booked.
LEDGER_CSV = """invoice_number,total,currency,vendor
044001900111,10600.00,CNY,杭州云帆科技有限公司
INV-2026-0042,1080.00,USD,Acme Cloud Services Inc.
INV-B1,540.00,USD,Beta Studio
INV-B2,216.50,USD,Beta Studio
044001900222,12000.00,CNY,上海明州贸易有限公司
INV-GHOST,999.00,USD,Ghost Co
"""


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        in_dir = Path(tmp) / "invoices"
        out_dir = Path(tmp) / "out"
        in_dir.mkdir()
        for name, content in SAMPLES.items():
            (in_dir / name).write_text(content, encoding="utf-8")
        rates_path = Path(tmp) / "rates.json"
        rates_path.write_text(RATES_JSON, encoding="utf-8")
        ledger_path = Path(tmp) / "ledger.csv"
        ledger_path.write_text(LEDGER_CSV, encoding="utf-8")

        print(f"Sample invoices written: {len(SAMPLES)} files")
        print(f"Reference date for date checks: {REFERENCE_DATE.isoformat()}")
        print("")

        table = load_rates(rates_path)
        result = process_directory(
            in_dir,
            out_dir,
            today=REFERENCE_DATE,
            rates=table,
            ledger_path=ledger_path,
            dedup_report=True,
            excel_csv=True,
        )
        print(format_summary_text(result))

        print("")
        print("--- v2: base-currency normalization (rates.json, base CNY) ---")
        base_total = sum(
            (inv.total_base for inv in result.invoices
             if inv.total_base is not None and not inv.is_duplicate),
            Decimal("0"),
        )
        for inv in result.invoices:
            if inv.is_duplicate:
                continue
            print(
                f"  {inv.invoice_number or '(no number)'}: {inv.total:.2f} {inv.currency} "
                f"-> {inv.total_base:.2f} CNY (rate {inv.exchange_rate})"
            )
        print(f"Grand total in CNY (duplicates excluded): {base_total:.2f}")

        print("")
        print("--- v2: duplicate report (SHA-256 fingerprint) ---")
        print(format_dedup_report(result.dedup_report, result.invoices))

        print("")
        print("--- v2: reconciliation vs ledger ---")
        print(format_reconciliation(result.reconciliation))

        print("")
        print("--- v2: Excel dialect check ---")
        check = check_excel_dialect(out_dir / "invoices_excel.csv")
        print(
            f"invoices_excel.csv: BOM={check['bom']}, CRLF={check['crlf']}, "
            f"parseable={check['parseable']}, rows={check['rows']}"
        )

        for filename in (
            "invoices.csv",
            "monthly_summary.csv",
            "processing_log.jsonl",
            "dedup_report.csv",
            "ledger_diffs.csv",
        ):
            print("")
            print(f"--- {filename} ---")
            print((out_dir / filename).read_text(encoding="utf-8-sig").rstrip("\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

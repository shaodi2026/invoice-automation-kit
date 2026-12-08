"""End-to-end demo: generate sample invoices and run the full pipeline.

Run from the repository root:

    python examples/demo.py

The samples cover a normal Chinese invoice, a normal English invoice,
a duplicate, an anomalous invoice (tax exceeds total, amounts do not
add up, future date), an invoice with missing fields, a CSV table
export, and an invoice whose total only exists as a Chinese uppercase
amount. A fixed reference date keeps the output reproducible.
"""
from __future__ import annotations

import sys
import tempfile
from datetime import date
from pathlib import Path

# Allow running from a fresh clone without installing the package.
_SRC = Path(__file__).resolve().parents[1] / "src"
if _SRC.is_dir():
    sys.path.insert(0, str(_SRC))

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
}


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        in_dir = Path(tmp) / "invoices"
        out_dir = Path(tmp) / "out"
        in_dir.mkdir()
        for name, content in SAMPLES.items():
            (in_dir / name).write_text(content, encoding="utf-8")

        print(f"Sample invoices written: {len(SAMPLES)} files")
        print(f"Reference date for date checks: {REFERENCE_DATE.isoformat()}")
        print("")

        result = process_directory(in_dir, out_dir, today=REFERENCE_DATE)
        print(format_summary_text(result))

        for filename in ("invoices.csv", "monthly_summary.csv", "processing_log.jsonl"):
            print("")
            print(f"--- {filename} ---")
            print((out_dir / filename).read_text(encoding="utf-8-sig").rstrip("\n"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

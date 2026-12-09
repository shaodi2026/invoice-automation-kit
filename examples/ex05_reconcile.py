"""Example 5: reconcile a batch against a ledger CSV, diff located to the row."""
import tempfile
from pathlib import Path

from invoice_automation_kit import build_reconciliation, format_reconciliation, parse_text

TEXTS = {
    "inv1.txt": "Invoice No.: INV-1\nIssue Date: 2026-11-02\nVendor: Beta Studio\n"
                "Tax ID: US123\nCurrency: USD\nSubtotal: 500.00\nTax: 40.00\nTotal: 540.00\n",
    "inv2.txt": "Invoice No.: INV-2\nIssue Date: 2026-11-20\nVendor: Beta Studio\n"
                "Tax ID: US123\nCurrency: USD\nSubtotal: 200.00\nTax: 16.00\nTotal: 216.00\n",
    "inv3.txt": "Invoice No.: INV-3\nIssue Date: 2026-11-21\nVendor: Acme\n"
                "Tax ID: US9\nCurrency: USD\nSubtotal: 100.00\nTax: 8.00\nTotal: 108.00\n",
}
LEDGER = """invoice_number,total,currency
INV-1,540.00,USD
INV-2,216.50,USD
INV-GHOST,999.00,USD
"""

invoices = [parse_text(text, source_file=name) for name, text in TEXTS.items()]
with tempfile.TemporaryDirectory() as tmp:
    ledger = Path(tmp) / "ledger.csv"
    ledger.write_text(LEDGER, encoding="utf-8")
    report = build_reconciliation(invoices, ledger_path=ledger)

print(format_reconciliation(report))

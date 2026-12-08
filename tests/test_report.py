import csv
import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit.models import Invoice
from invoice_automation_kit.report import (
    monthly_summary,
    process_directory,
    write_csv,
)

TODAY = date(2026, 12, 9)


def make_invoice(**overrides) -> Invoice:
    inv = Invoice(
        invoice_number="INV-1",
        issue_date=date(2026, 11, 5),
        vendor="Acme Inc.",
        tax_id="US123",
        currency="USD",
        subtotal=Decimal("100.00"),
        tax_amount=Decimal("8.00"),
        total=Decimal("108.00"),
        source_file="a.txt",
    )
    for key, value in overrides.items():
        setattr(inv, key, value)
    return inv


class TestWriteCsv(unittest.TestCase):
    def test_utf8_sig_and_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_csv([make_invoice()], Path(tmp) / "out.csv")
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))  # Excel BOM
            rows = list(csv.DictReader(path.read_text(encoding="utf-8-sig").splitlines()))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["invoice_number"], "INV-1")
            self.assertEqual(rows[0]["total"], "108.00")
            self.assertEqual(rows[0]["issue_date"], "2026-11-05")


class TestMonthlySummary(unittest.TestCase):
    def test_grouping_and_sums(self):
        invoices = [
            make_invoice(invoice_number="A1"),
            make_invoice(invoice_number="A2", total=Decimal("216.00"), tax_amount=Decimal("16.00"),
                         subtotal=Decimal("200.00")),
            make_invoice(invoice_number="B1", vendor="Beta LLC", issue_date=date(2026, 12, 2),
                         total=Decimal("50.00"), tax_amount=Decimal("0.00"), subtotal=Decimal("50.00")),
        ]
        rows = monthly_summary(invoices)
        self.assertEqual(len(rows), 2)
        acme = next(r for r in rows if r["vendor"] == "Acme Inc.")
        self.assertEqual(acme["month"], "2026-11")
        self.assertEqual(acme["invoice_count"], 2)
        self.assertEqual(acme["total_amount"], "324.00")
        self.assertEqual(acme["tax_amount"], "24.00")

    def test_duplicate_excluded_from_sums_but_counted_as_anomaly(self):
        dup = make_invoice(invoice_number="A1")
        dup.is_duplicate = True
        dup.issues = ["DUPLICATE"]
        rows = monthly_summary([make_invoice(invoice_number="A1"), dup])
        self.assertEqual(rows[0]["invoice_count"], 1)
        self.assertEqual(rows[0]["total_amount"], "108.00")
        self.assertEqual(rows[0]["anomaly_count"], 1)

    def test_unknown_month_and_vendor(self):
        rows = monthly_summary([Invoice(total=Decimal("10.00"))])
        self.assertEqual(rows[0]["month"], "unknown")
        self.assertEqual(rows[0]["vendor"], "(unknown vendor)")


class TestProcessDirectory(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            out_dir = Path(tmp) / "out"
            in_dir.mkdir()
            (in_dir / "a_good.txt").write_text(
                "Invoice No.: INV-1\nInvoice Date: 2026-11-05\nVendor: Acme Inc.\n"
                "Tax ID: US123\nSubtotal: $100.00\nTax: $8.00\nTotal: $108.00\n",
                encoding="utf-8",
            )
            (in_dir / "b_dup.txt").write_text(
                "Invoice No.: INV-1\nInvoice Date: 2026-11-05\nVendor: Acme Inc.\n"
                "Tax ID: US123\nSubtotal: $100.00\nTax: $8.00\nTotal: $108.00\n",
                encoding="utf-8",
            )
            (in_dir / "notes.pdf").write_bytes(b"%PDF-fake")  # unsupported suffix: ignored

            result = process_directory(in_dir, out_dir, today=TODAY)

            self.assertEqual(result.total_count, 2)
            self.assertEqual(result.duplicate_count, 1)
            self.assertEqual(result.grand_total, Decimal("108.00"))

            for name in ("invoices.csv", "monthly_summary.csv", "processing_log.jsonl"):
                self.assertTrue((out_dir / name).exists(), name)

            log_lines = (out_dir / "processing_log.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(log_lines), 2)
            entries = [json.loads(line) for line in log_lines]
            self.assertTrue(all(e["status"] == "ok" for e in entries))
            dup_entry = next(e for e in entries if e["file"] == "b_dup.txt")
            self.assertIn("DUPLICATE", dup_entry["issues"])

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            in_dir = Path(tmp) / "in"
            in_dir.mkdir()
            result = process_directory(in_dir, Path(tmp) / "out", today=TODAY)
            self.assertEqual(result.total_count, 0)
            self.assertEqual(result.grand_total, Decimal("0"))


if __name__ == "__main__":
    unittest.main()

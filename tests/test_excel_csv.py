"""v2: Excel-compatible CSV dialect (BOM, quoting, formula guard)."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit import Invoice
from invoice_automation_kit.currency import normalize_invoice
from invoice_automation_kit.excel_csv import (
    BOM,
    check_excel_dialect,
    guard_cell,
    has_bom,
    read_excel_csv,
    render_excel_csv,
    write_excel_csv,
    write_rows_excel_csv,
)


def make_invoice(**kw) -> Invoice:
    base = dict(
        invoice_number="INV-1",
        issue_date=date(2026, 11, 15),
        vendor="杭州云帆科技有限公司",
        tax_id="91330106MA2KX12345",
        currency="CNY",
        subtotal=Decimal("10000.00"),
        tax_amount=Decimal("600.00"),
        total=Decimal("10600.00"),
        source_file="a.txt",
    )
    base.update(kw)
    return Invoice(**base)


class TestDialectBytes(unittest.TestCase):
    def test_starts_with_bom(self):
        data = render_excel_csv([{"a": "1"}], ["a"])
        self.assertTrue(data.startswith(BOM))
        self.assertEqual(data[:3], b"\xef\xbb\xbf")

    def test_crlf_line_endings(self):
        data = render_excel_csv([{"a": "1"}, {"a": "2"}], ["a"])
        self.assertIn(b"\r\n", data)
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    def test_chinese_roundtrips_without_mojibake(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([make_invoice()], Path(tmp) / "out.csv")
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["vendor"], "杭州云帆科技有限公司")
            self.assertEqual(rows[0]["total"], "10600.00")

    def test_comma_in_vendor_quoted(self):
        data = render_excel_csv([{"vendor": "Acme, Inc."}], ["vendor"]).decode("utf-8-sig")
        self.assertIn('"Acme, Inc."', data)

    def test_embedded_quotes_doubled(self):
        data = render_excel_csv([{"vendor": 'Say "Hi" Co'}], ["vendor"]).decode("utf-8-sig")
        self.assertIn('"Say ""Hi"" Co"', data)

    def test_embedded_newline_roundtrips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_rows_excel_csv(
                [{"vendor": "Line1\nLine2", "total": "1.00"}], ["vendor", "total"], Path(tmp) / "o.csv"
            )
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["vendor"], "Line1\nLine2")

    def test_has_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([make_invoice()], Path(tmp) / "out.csv")
            self.assertTrue(has_bom(path))
            plain = Path(tmp) / "plain.csv"
            plain.write_text("a\n1\n", encoding="utf-8")
            self.assertFalse(has_bom(plain))

    def test_check_dialect(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([make_invoice(), make_invoice(invoice_number="INV-2")], Path(tmp) / "o.csv")
            result = check_excel_dialect(path)
            self.assertTrue(result["bom"])
            self.assertTrue(result["crlf"])
            self.assertTrue(result["parseable"])
            self.assertEqual(result["rows"], 2)


class TestFormulaGuard(unittest.TestCase):
    def test_guard_prefixes_formula_leaders(self):
        for leader in ("=", "+", "-", "@"):
            self.assertEqual(guard_cell(f"{leader}2+5"), f"'{leader}2+5")

    def test_guard_leaves_normal_text(self):
        self.assertEqual(guard_cell("Acme Inc."), "Acme Inc.")
        self.assertEqual(guard_cell("10600.00"), "10600.00")
        self.assertEqual(guard_cell(None), "")

    def test_formula_vendor_defused_in_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([make_invoice(vendor="=SUM(A1:A9)")], Path(tmp) / "o.csv")
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["vendor"], "'=SUM(A1:A9)")

    def test_guard_can_be_disabled(self):
        data = render_excel_csv([{"v": "=1+1"}], ["v"], guard_formulas=False).decode("utf-8-sig")
        self.assertIn("=1+1", data)
        self.assertNotIn("'=1+1", data)


class TestInvoiceExport(unittest.TestCase):
    def test_columns_and_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([make_invoice()], Path(tmp) / "o.csv")
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["invoice_number"], "INV-1")
            self.assertEqual(rows[0]["issue_date"], "2026-11-15")
            self.assertEqual(rows[0]["is_duplicate"], "no")
            self.assertNotIn("total_base", rows[0])

    def test_include_base_columns(self):
        inv = make_invoice(currency="USD", total=Decimal("108.00"),
                           subtotal=Decimal("100.00"), tax_amount=Decimal("8.00"))
        normalize_invoice(inv)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([inv], Path(tmp) / "o.csv", include_base=True)
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["base_currency"], "CNY")
            self.assertEqual(rows[0]["total_base"], "777.60")
            self.assertEqual(rows[0]["exchange_rate"], "7.200000")

    def test_empty_batch_writes_header_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([], Path(tmp) / "o.csv")
            self.assertEqual(read_excel_csv(path), [])
            self.assertTrue(has_bom(path))

    def test_issues_joined_with_semicolon(self):
        inv = make_invoice(issues=["MISSING_DATE", "FUTURE_DATE"])
        with tempfile.TemporaryDirectory() as tmp:
            path = write_excel_csv([inv], Path(tmp) / "o.csv")
            rows = read_excel_csv(path)
            self.assertEqual(rows[0]["issues"], "MISSING_DATE;FUTURE_DATE")


if __name__ == "__main__":
    unittest.main()

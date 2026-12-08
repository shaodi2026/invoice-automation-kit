import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit.parser import parse_file, parse_text

CHINESE_INVOICE = """增值税电子普通发票
发票号码：044001900111
开票日期：2026年11月15日
销售方：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：人民币
不含税金额：¥10,000.00
税额：¥600.00
价税合计：¥10,600.00
价税合计（大写）：壹万零陆佰元整
"""

ENGLISH_INVOICE = """Invoice
Invoice No.: INV-2026-0042
Invoice Date: Dec 1, 2026
Vendor: Acme Cloud Services Inc.
Tax ID: 47-1234567
Currency: USD
Subtotal: $1,000.00
Tax: $80.00
Total: $1,080.00
"""

CSV_TABLE = """Invoice Number,Invoice Date,Vendor,Tax ID,Currency,Subtotal,Tax,Total
INV-1,2026-11-02,Beta Studio,US123,USD,500.00,40.00,540.00
INV-2,2026-11-20,Beta Studio,US123,USD,200.00,16.00,216.00
"""


class TestParseText(unittest.TestCase):
    def test_chinese_invoice(self):
        inv = parse_text(CHINESE_INVOICE, source_file="a.txt")
        self.assertEqual(inv.invoice_number, "044001900111")
        self.assertEqual(inv.issue_date, date(2026, 11, 15))
        self.assertEqual(inv.vendor, "杭州云帆科技有限公司")
        self.assertEqual(inv.tax_id, "91330106MA2KX12345")
        self.assertEqual(inv.currency, "CNY")
        self.assertEqual(inv.subtotal, Decimal("10000.00"))
        self.assertEqual(inv.tax_amount, Decimal("600.00"))
        self.assertEqual(inv.total, Decimal("10600.00"))

    def test_english_invoice(self):
        inv = parse_text(ENGLISH_INVOICE)
        self.assertEqual(inv.invoice_number, "INV-2026-0042")
        self.assertEqual(inv.issue_date, date(2026, 12, 1))
        self.assertEqual(inv.vendor, "Acme Cloud Services Inc.")
        self.assertEqual(inv.tax_id, "471234567")
        self.assertEqual(inv.currency, "USD")
        self.assertEqual(inv.subtotal, Decimal("1000.00"))
        self.assertEqual(inv.tax_amount, Decimal("80.00"))
        self.assertEqual(inv.total, Decimal("1080.00"))

    def test_currency_inferred_from_symbol(self):
        inv = parse_text("发票号码：X1\n价税合计：€250.00\n")
        self.assertEqual(inv.currency, "EUR")
        self.assertEqual(inv.total, Decimal("250.00"))

    def test_chinese_uppercase_fills_total(self):
        inv = parse_text("发票号码：X2\n销售方：测试公司\n大写金额：壹万贰仟元整\n")
        self.assertEqual(inv.total, Decimal("12000"))
        self.assertEqual(inv.currency, "CNY")

    def test_missing_fields_stay_none(self):
        inv = parse_text("这是一张没有字段的纸\n")
        self.assertIsNone(inv.invoice_number)
        self.assertIsNone(inv.total)
        self.assertIsNone(inv.vendor)

    def test_markdown_noise(self):
        inv = parse_text("**发票号码**：MD-001\n| 价税合计 | ¥88.00 |\n")
        self.assertEqual(inv.invoice_number, "MD-001")

    def test_label_variants(self):
        inv = parse_text("Invoice #: Z-9\nSupplier: Gamma Ltd\nAmount Due: $42.00\n")
        self.assertEqual(inv.invoice_number, "Z-9")
        self.assertEqual(inv.vendor, "Gamma Ltd")
        self.assertEqual(inv.total, Decimal("42.00"))


class TestParseFile(unittest.TestCase):
    def _write(self, name: str, content: str) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_txt_file(self):
        invoices = parse_file(self._write("inv.txt", ENGLISH_INVOICE))
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0].source_file, "inv.txt")

    def test_md_multi_invoice_separator(self):
        content = ENGLISH_INVOICE + "\n---\n" + CHINESE_INVOICE
        invoices = parse_file(self._write("multi.md", content))
        self.assertEqual(len(invoices), 2)
        self.assertEqual(invoices[1].invoice_number, "044001900111")

    def test_csv_table(self):
        invoices = parse_file(self._write("export.csv", CSV_TABLE))
        self.assertEqual(len(invoices), 2)
        self.assertEqual(invoices[0].invoice_number, "INV-1")
        self.assertEqual(invoices[0].total, Decimal("540.00"))
        self.assertEqual(invoices[1].issue_date, date(2026, 11, 20))

    def test_empty_file_yields_blank_invoice(self):
        invoices = parse_file(self._write("empty.txt", ""))
        self.assertEqual(len(invoices), 1)
        self.assertIsNone(invoices[0].invoice_number)


if __name__ == "__main__":
    unittest.main()

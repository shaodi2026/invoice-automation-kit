"""Randomized ground-truth tests.

Generates invoices with known field values, renders them as text with
random label variants, date formats and amount formatting, then checks
that the parser recovers exactly the ground truth.
"""
import random
import unittest
from datetime import date, timedelta
from decimal import Decimal

from invoice_automation_kit.parser import parse_text
from invoice_automation_kit.validate import validate_invoice

TODAY = date(2026, 12, 9)

VENDORS = [
    "Acme Cloud Services Inc.",
    "Beta Studio LLC",
    "Gamma Consulting",
    "杭州云帆科技有限公司",
    "上海明州贸易有限公司",
    "Delta Design Co.",
]

# (chinese labels, english labels)
LABEL_SETS = [
    {"number": "发票号码", "date": "开票日期", "vendor": "销售方", "tax_id": "纳税人识别号",
     "subtotal": "不含税金额", "tax": "税额", "total": "价税合计", "currency": "币种"},
    {"number": "Invoice No.", "date": "Invoice Date", "vendor": "Vendor", "tax_id": "Tax ID",
     "subtotal": "Subtotal", "tax": "Tax", "total": "Total", "currency": "Currency"},
    {"number": "Invoice Number", "date": "Issue Date", "vendor": "Supplier", "tax_id": "VAT ID",
     "subtotal": "Net Amount", "tax": "Tax Amount", "total": "Amount Due", "currency": "Currency"},
    {"number": "发票号", "date": "发票日期", "vendor": "供应商", "tax_id": "税号",
     "subtotal": "金额（不含税）", "tax": "税额", "total": "合计金额", "currency": "货币"},
]

DATE_FORMATS = [
    lambda d: d.isoformat(),
    lambda d: f"{d.year}/{d.month}/{d.day}",
    lambda d: f"{d.year}年{d.month}月{d.day}日",
    lambda d: d.strftime("%b ") + f"{d.day}, {d.year}",
    lambda d: f"{d.day:02d}.{d.month:02d}.{d.year}",
    lambda d: f"{d.month:02d}/{d.day:02d}/{d.year}",
]


def format_amount(value: Decimal, rng: random.Random, symbol: str) -> str:
    style = rng.randrange(3)
    if style == 0:
        return f"{symbol}{value:,.2f}"
    if style == 1:
        return f"{value:,.2f}"
    return f"{value:.2f}"


def generate_case(rng: random.Random):
    labels = rng.choice(LABEL_SETS)
    chinese = labels["number"].startswith("发票")
    vendor = rng.choice(VENDORS)
    number = f"INV-{rng.randrange(1000, 9999)}-{rng.randrange(100, 999)}"
    tax_id = "".join(rng.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", k=12))
    issue = TODAY - timedelta(days=rng.randrange(0, 300))
    subtotal = (Decimal(rng.randrange(100, 100000)) / Decimal(100)).quantize(Decimal("0.01"))
    tax_rate = rng.choice([Decimal("0"), Decimal("0.06"), Decimal("0.08"), Decimal("0.13")])
    tax = (subtotal * tax_rate).quantize(Decimal("0.01"))
    total = subtotal + tax
    currency = "CNY" if chinese else "USD"
    symbol = "¥" if chinese else "$"
    date_text = rng.choice(DATE_FORMATS)(issue)

    lines = [
        f"{labels['number']}：{number}" if chinese else f"{labels['number']}: {number}",
        f"{labels['date']}：{date_text}" if chinese else f"{labels['date']}: {date_text}",
        f"{labels['vendor']}：{vendor}" if chinese else f"{labels['vendor']}: {vendor}",
        f"{labels['tax_id']}：{tax_id}" if chinese else f"{labels['tax_id']}: {tax_id}",
        f"{labels['currency']}：{currency}" if chinese else f"{labels['currency']}: {currency}",
        f"{labels['subtotal']}：{format_amount(subtotal, rng, symbol)}" if chinese
        else f"{labels['subtotal']}: {format_amount(subtotal, rng, symbol)}",
        f"{labels['tax']}：{format_amount(tax, rng, symbol)}" if chinese
        else f"{labels['tax']}: {format_amount(tax, rng, symbol)}",
        f"{labels['total']}：{format_amount(total, rng, symbol)}" if chinese
        else f"{labels['total']}: {format_amount(total, rng, symbol)}",
    ]
    rng.shuffle(lines)
    truth = {
        "invoice_number": number,
        "issue_date": issue,
        "vendor": vendor,
        "tax_id": tax_id,
        "currency": currency,
        "subtotal": subtotal,
        "tax_amount": tax,
        "total": total,
    }
    return "\n".join(lines) + "\n", truth


class TestRandomGroundTruth(unittest.TestCase):
    def test_200_random_invoices_match_truth(self):
        rng = random.Random(20261208)
        for i in range(200):
            text, truth = generate_case(rng)
            inv = parse_text(text, source_file=f"random-{i}.txt")
            with self.subTest(case=i):
                self.assertEqual(inv.invoice_number, truth["invoice_number"])
                self.assertEqual(inv.issue_date, truth["issue_date"])
                self.assertEqual(inv.vendor, truth["vendor"])
                self.assertEqual(inv.tax_id, truth["tax_id"])
                self.assertEqual(inv.currency, truth["currency"])
                self.assertEqual(inv.subtotal, truth["subtotal"])
                self.assertEqual(inv.tax_amount, truth["tax_amount"])
                self.assertEqual(inv.total, truth["total"])
                self.assertEqual(validate_invoice(inv, today=TODAY), [])

    def test_second_seed(self):
        rng = random.Random(42)
        for i in range(50):
            text, truth = generate_case(rng)
            inv = parse_text(text)
            with self.subTest(case=i):
                self.assertEqual(inv.invoice_number, truth["invoice_number"])
                self.assertEqual(inv.total, truth["total"])
                self.assertEqual(inv.issue_date, truth["issue_date"])


if __name__ == "__main__":
    unittest.main()

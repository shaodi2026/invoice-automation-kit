import unittest
from datetime import date
from decimal import Decimal

from invoice_automation_kit.models import Invoice
from invoice_automation_kit.validate import mark_duplicates, validate_all, validate_invoice

TODAY = date(2026, 12, 9)


def good_invoice(**overrides) -> Invoice:
    inv = Invoice(
        invoice_number="INV-1",
        issue_date=date(2026, 12, 1),
        vendor="Acme Inc.",
        tax_id="US123456",
        currency="USD",
        subtotal=Decimal("100.00"),
        tax_amount=Decimal("8.00"),
        total=Decimal("108.00"),
        source_file="a.txt",
    )
    for key, value in overrides.items():
        setattr(inv, key, value)
    return inv


class TestValidateInvoice(unittest.TestCase):
    def test_good_invoice_has_no_issues(self):
        self.assertEqual(validate_invoice(good_invoice(), today=TODAY), [])

    def test_missing_fields(self):
        issues = validate_invoice(Invoice(), today=TODAY)
        for code in ("MISSING_INVOICE_NUMBER", "MISSING_DATE", "MISSING_VENDOR",
                     "MISSING_TOTAL", "MISSING_TAX_ID"):
            self.assertIn(code, issues)

    def test_negative_total(self):
        issues = validate_invoice(good_invoice(total=Decimal("-5.00"), subtotal=None, tax_amount=None), today=TODAY)
        self.assertIn("NEGATIVE_TOTAL", issues)

    def test_zero_total(self):
        issues = validate_invoice(good_invoice(total=Decimal("0.00"), subtotal=None, tax_amount=None), today=TODAY)
        self.assertIn("ZERO_TOTAL", issues)

    def test_tax_exceeds_total(self):
        issues = validate_invoice(
            good_invoice(total=Decimal("50.00"), tax_amount=Decimal("60.00"), subtotal=None),
            today=TODAY,
        )
        self.assertIn("TAX_EXCEEDS_TOTAL", issues)

    def test_amount_mismatch(self):
        issues = validate_invoice(
            good_invoice(subtotal=Decimal("100.00"), tax_amount=Decimal("8.00"), total=Decimal("120.00")),
            today=TODAY,
        )
        self.assertIn("AMOUNT_MISMATCH", issues)

    def test_amount_within_tolerance_ok(self):
        issues = validate_invoice(
            good_invoice(subtotal=Decimal("100.00"), tax_amount=Decimal("8.00"), total=Decimal("108.01")),
            today=TODAY,
        )
        self.assertNotIn("AMOUNT_MISMATCH", issues)

    def test_future_date(self):
        issues = validate_invoice(good_invoice(issue_date=date(2027, 1, 15)), today=TODAY)
        self.assertIn("FUTURE_DATE", issues)

    def test_expired_date(self):
        issues = validate_invoice(good_invoice(issue_date=date(2015, 1, 1)), today=TODAY)
        self.assertIn("EXPIRED_DATE", issues)

    def test_recent_date_not_expired(self):
        issues = validate_invoice(good_invoice(issue_date=date(2024, 1, 1)), today=TODAY)
        self.assertNotIn("EXPIRED_DATE", issues)


class TestDuplicates(unittest.TestCase):
    def test_duplicate_flagged(self):
        first, second = good_invoice(), good_invoice()
        second.source_file = "b.txt"
        count = mark_duplicates([first, second])
        self.assertEqual(count, 1)
        self.assertFalse(first.is_duplicate)
        self.assertTrue(second.is_duplicate)
        self.assertIn("DUPLICATE", second.issues)

    def test_different_amount_not_duplicate(self):
        first = good_invoice()
        second = good_invoice(total=Decimal("200.00"))
        self.assertEqual(mark_duplicates([first, second]), 0)

    def test_missing_number_never_duplicate(self):
        first = good_invoice(invoice_number=None)
        second = good_invoice(invoice_number=None)
        self.assertEqual(mark_duplicates([first, second]), 0)

    def test_validate_all_combines(self):
        invoices = validate_all([good_invoice(), good_invoice()], today=TODAY)
        self.assertEqual(invoices[0].issues, [])
        self.assertEqual(invoices[1].issues, ["DUPLICATE"])


if __name__ == "__main__":
    unittest.main()

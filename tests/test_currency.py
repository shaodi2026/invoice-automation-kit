"""v2: multi-currency rate table and base-currency normalization."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit import Invoice
from invoice_automation_kit.currency import (
    DEFAULT_RATES,
    CurrencyConfigError,
    MissingRateError,
    RateTable,
    convert_amount,
    grand_total_base,
    load_rates,
    normalize_batch,
    normalize_invoice,
    save_rates,
)


def make_invoice(**kw) -> Invoice:
    base = dict(
        invoice_number="INV-1",
        issue_date=date(2026, 11, 1),
        vendor="Acme",
        tax_id="TAX1",
        currency="USD",
        subtotal=Decimal("100.00"),
        tax_amount=Decimal("8.00"),
        total=Decimal("108.00"),
    )
    base.update(kw)
    return Invoice(**base)


class TestRateTable(unittest.TestCase):
    def test_default_table_has_required_currencies(self):
        table = RateTable.default()
        for code in ("CNY", "USD", "EUR", "JPY", "GBP"):
            self.assertTrue(table.has(code), code)
            self.assertGreater(table.rate_to_base(code), 0)

    def test_base_rate_is_one(self):
        self.assertEqual(RateTable.default().rate_to_base("CNY"), Decimal("1"))

    def test_convert_usd_to_cny(self):
        self.assertEqual(
            RateTable.default().convert(Decimal("100"), "USD", "CNY"),
            Decimal("720.00"),
        )

    def test_convert_cny_to_usd(self):
        self.assertEqual(
            RateTable.default().convert(Decimal("720"), "CNY", "USD"),
            Decimal("100.00"),
        )

    def test_cross_rate_through_base(self):
        table = RateTable.default()
        eur_in_usd = table.convert(Decimal("78"), "EUR", "USD")
        # 78 EUR = 608.40 CNY = 84.50 USD at the default snapshot rates.
        self.assertEqual(eur_in_usd, Decimal("84.50"))

    def test_identity_conversion_needs_no_rate(self):
        table = RateTable(base="CNY", rates={"USD": "7.2"})
        self.assertEqual(table.convert(Decimal("5"), "EUR", "EUR"), Decimal("5.00"))

    def test_missing_rate_raises_not_silent(self):
        with self.assertRaises(MissingRateError):
            RateTable.default().convert(Decimal("1"), "XXX", "CNY")

    def test_missing_rate_message_names_currency(self):
        with self.assertRaises(MissingRateError) as ctx:
            RateTable.default().rate_to_base("ZZZ")
        self.assertIn("ZZZ", str(ctx.exception))

    def test_from_dict_full_shape(self):
        table = RateTable.from_dict({"base": "USD", "rates": {"CNY": "0.14", "EUR": "1.08"}})
        self.assertEqual(table.base, "USD")
        self.assertEqual(table.rate_to_base("EUR"), Decimal("1.08"))
        self.assertEqual(table.rate_to_base("USD"), Decimal("1"))

    def test_from_dict_flat_shape_defaults_cny(self):
        table = RateTable.from_dict({"USD": "7.0"})
        self.assertEqual(table.base, "CNY")
        self.assertEqual(table.rate_to_base("USD"), Decimal("7.0"))

    def test_from_dict_rejects_non_positive_rate(self):
        with self.assertRaises(CurrencyConfigError):
            RateTable.from_dict({"USD": "0"})

    def test_from_dict_rejects_non_numeric_rate(self):
        with self.assertRaises(CurrencyConfigError):
            RateTable.from_dict({"USD": "soon"})

    def test_from_dict_rejects_empty(self):
        with self.assertRaises(CurrencyConfigError):
            RateTable.from_dict({"base": "CNY", "rates": {}})

    def test_currency_aliases_normalize(self):
        table = RateTable.default()
        self.assertTrue(table.has("usd"))
        self.assertTrue(table.has("人民币"))
        self.assertEqual(table.rate_to_base("$"), Decimal("7.20"))

    def test_jpy_small_rate_precision(self):
        # 10000 JPY * 0.048 = 480.00 CNY exactly.
        self.assertEqual(
            RateTable.default().convert(Decimal("10000"), "JPY", "CNY"),
            Decimal("480.00"),
        )

    def test_convert_rounds_half_up(self):
        table = RateTable(base="CNY", rates={"USD": "7.205"})
        # 1 * 7.205 -> 7.21 with HALF_UP (banker's would give 7.20).
        self.assertEqual(table.convert(Decimal("1"), "USD"), Decimal("7.21"))


class TestLoadSaveRates(unittest.TestCase):
    def test_load_json_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rates.json"
            path.write_text(json.dumps({"base": "CNY", "rates": {"USD": "7.15"}}), encoding="utf-8")
            table = load_rates(path)
            self.assertEqual(table.rate_to_base("USD"), Decimal("7.15"))

    def test_load_missing_file_raises_config_error(self):
        with self.assertRaises(CurrencyConfigError):
            load_rates("/nonexistent/rates.json")

    def test_load_invalid_json_raises_config_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rates.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(CurrencyConfigError):
                load_rates(path)

    def test_save_load_roundtrip(self):
        table = RateTable.from_dict({"base": "EUR", "rates": {"USD": "1.08", "CNY": "7.8"}})
        with tempfile.TemporaryDirectory() as tmp:
            path = save_rates(table, Path(tmp) / "rates.json")
            loaded = load_rates(path)
            self.assertEqual(loaded.base, "EUR")
            self.assertEqual(loaded.rate_to_base("CNY"), Decimal("7.8"))


class TestNormalizeInvoice(unittest.TestCase):
    def test_normalize_fills_base_fields(self):
        inv = make_invoice()
        result = normalize_invoice(inv)
        self.assertEqual(result.total_base, Decimal("777.60"))
        self.assertEqual(result.tax_base, Decimal("57.60"))
        self.assertEqual(inv.total_base, Decimal("777.60"))
        self.assertEqual(inv.base_currency, "CNY")
        self.assertEqual(inv.exchange_rate, Decimal("7.20"))

    def test_normalize_cny_is_identity(self):
        inv = make_invoice(currency="CNY", total=Decimal("10600.00"))
        self.assertEqual(normalize_invoice(inv).total_base, Decimal("10600.00"))

    def test_normalize_missing_currency_strict_raises(self):
        with self.assertRaises(MissingRateError):
            normalize_invoice(make_invoice(currency=None))

    def test_normalize_missing_currency_lenient_returns_none(self):
        result = normalize_invoice(make_invoice(currency=None), strict=False)
        self.assertIsNone(result.total_base)

    def test_normalize_unknown_currency_strict_raises(self):
        with self.assertRaises(MissingRateError):
            normalize_invoice(make_invoice(currency="XXX"))

    def test_normalize_unknown_currency_lenient(self):
        result = normalize_invoice(make_invoice(currency="XXX"), strict=False)
        self.assertIsNone(result.total_base)
        self.assertEqual(result.currency, "XXX")

    def test_normalize_missing_amounts_stay_none(self):
        inv = make_invoice(subtotal=None, tax_amount=None)
        result = normalize_invoice(inv)
        self.assertIsNone(result.subtotal_base)
        self.assertEqual(result.total_base, Decimal("777.60"))

    def test_normalize_batch(self):
        invoices = [make_invoice(invoice_number="A"), make_invoice(invoice_number="B", currency="EUR")]
        results = normalize_batch(invoices)
        self.assertEqual(results[0].total_base, Decimal("777.60"))
        self.assertEqual(results[1].total_base, Decimal("842.40"))  # 108 * 7.8

    def test_grand_total_base_excludes_duplicates(self):
        a = make_invoice(invoice_number="A")
        b = make_invoice(invoice_number="B", currency="CNY", total=Decimal("100.00"))
        dup = make_invoice(invoice_number="A")
        dup.is_duplicate = True
        self.assertEqual(grand_total_base([a, b, dup]), Decimal("877.60"))

    def test_convert_amount_helper(self):
        self.assertEqual(convert_amount(Decimal("10"), "GBP", "CNY"), Decimal("91.00"))

    def test_default_rates_cover_documented_set(self):
        for code in ("CNY", "USD", "EUR", "JPY", "GBP", "HKD"):
            self.assertIn(code, DEFAULT_RATES)


if __name__ == "__main__":
    unittest.main()

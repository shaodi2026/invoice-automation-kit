import unittest
from datetime import date
from decimal import Decimal

from invoice_automation_kit.normalize import (
    detect_currency,
    normalize_tax_id,
    parse_amount,
    parse_chinese_amount,
    parse_date,
)


class TestParseDate(unittest.TestCase):
    def test_iso(self):
        self.assertEqual(parse_date("2026-12-08"), date(2026, 12, 8))

    def test_slash_year_first(self):
        self.assertEqual(parse_date("2026/12/8"), date(2026, 12, 8))

    def test_chinese(self):
        self.assertEqual(parse_date("2026年12月8日"), date(2026, 12, 8))

    def test_english_long(self):
        self.assertEqual(parse_date("Dec 8, 2026"), date(2026, 12, 8))
        self.assertEqual(parse_date("December 8, 2026"), date(2026, 12, 8))

    def test_english_day_first(self):
        self.assertEqual(parse_date("8 Dec 2026"), date(2026, 12, 8))

    def test_dotted_european(self):
        self.assertEqual(parse_date("08.12.2026"), date(2026, 12, 8))

    def test_slash_us(self):
        self.assertEqual(parse_date("12/08/2026"), date(2026, 12, 8))

    def test_compact(self):
        self.assertEqual(parse_date("20261208"), date(2026, 12, 8))

    def test_embedded_in_text(self):
        self.assertEqual(parse_date("开票日期：2026-11-30 已开具"), date(2026, 11, 30))

    def test_invalid(self):
        self.assertIsNone(parse_date("not a date"))
        self.assertIsNone(parse_date(""))
        self.assertIsNone(parse_date("2026-13-40"))


class TestParseAmount(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_amount("1234.56"), Decimal("1234.56"))

    def test_thousands(self):
        self.assertEqual(parse_amount("1,234,567.89"), Decimal("1234567.89"))

    def test_yen_symbol(self):
        self.assertEqual(parse_amount("¥1,200.00"), Decimal("1200.00"))

    def test_dollar_symbol(self):
        self.assertEqual(parse_amount("$99.5"), Decimal("99.5"))

    def test_trailing_yuan(self):
        self.assertEqual(parse_amount("3,000.00元"), Decimal("3000.00"))

    def test_negative(self):
        self.assertEqual(parse_amount("-250.00"), Decimal("-250.00"))

    def test_accounting_parentheses(self):
        self.assertEqual(parse_amount("(1,200.00)"), Decimal("-1200.00"))

    def test_zero(self):
        self.assertEqual(parse_amount("0.00"), Decimal("0.00"))

    def test_no_amount(self):
        self.assertIsNone(parse_amount("no money here"))


class TestChineseAmount(unittest.TestCase):
    def test_wan_qian(self):
        self.assertEqual(parse_chinese_amount("壹万贰仟元整"), Decimal("12000"))

    def test_full(self):
        self.assertEqual(parse_chinese_amount("叁仟伍佰陆拾元整"), Decimal("3560"))

    def test_with_jiao_fen(self):
        self.assertEqual(parse_chinese_amount("壹佰元伍角叁分"), Decimal("100.53"))

    def test_yi(self):
        self.assertEqual(parse_chinese_amount("壹亿元整"), Decimal("100000000"))

    def test_shi_alone(self):
        self.assertEqual(parse_chinese_amount("拾元整"), Decimal("10"))

    def test_zero_inside(self):
        self.assertEqual(parse_chinese_amount("壹万零伍拾元整"), Decimal("10050"))

    def test_parse_amount_fallback(self):
        self.assertEqual(parse_amount("壹万贰仟元整"), Decimal("12000"))

    def test_none(self):
        self.assertIsNone(parse_chinese_amount("hello"))


class TestCurrencyAndTaxId(unittest.TestCase):
    def test_detect_symbols(self):
        self.assertEqual(detect_currency("¥100"), "CNY")
        self.assertEqual(detect_currency("$100"), "USD")
        self.assertEqual(detect_currency("€100"), "EUR")

    def test_detect_words(self):
        self.assertEqual(detect_currency("人民币"), "CNY")
        self.assertEqual(detect_currency("USD"), "USD")

    def test_tax_id_normalize(self):
        self.assertEqual(normalize_tax_id("9131 0115 ma1k 1234"), "91310115MA1K1234")
        self.assertIsNone(normalize_tax_id(""))


if __name__ == "__main__":
    unittest.main()

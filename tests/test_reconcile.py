"""v2: batch reconciliation summaries and ledger diffing."""
from __future__ import annotations

import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit import Invoice
from invoice_automation_kit.currency import RateTable
from invoice_automation_kit.reconcile import (
    LedgerFormatError,
    anomaly_list,
    build_reconciliation,
    format_reconciliation,
    read_ledger,
    reconcile_ledger,
    summarize_by_currency,
    summarize_by_month,
    summarize_by_vendor,
    summarize_by_vendor_month,
    tax_summary,
    write_reconciliation_csvs,
)


def make_invoice(**kw) -> Invoice:
    base = dict(
        invoice_number="INV-1",
        issue_date=date(2026, 11, 15),
        vendor="Acme",
        tax_id="TAX1",
        currency="USD",
        subtotal=Decimal("100.00"),
        tax_amount=Decimal("8.00"),
        total=Decimal("108.00"),
        source_file="a.txt",
    )
    base.update(kw)
    return Invoice(**base)


def sample_batch() -> list[Invoice]:
    return [
        make_invoice(invoice_number="A1", vendor="Acme", issue_date=date(2026, 11, 3)),
        make_invoice(invoice_number="A2", vendor="Acme", issue_date=date(2026, 11, 20),
                     subtotal=Decimal("200.00"), tax_amount=Decimal("16.00"), total=Decimal("216.00")),
        make_invoice(invoice_number="B1", vendor="Beta", issue_date=date(2026, 12, 1),
                     currency="CNY", subtotal=Decimal("1000.00"), tax_amount=Decimal("60.00"),
                     total=Decimal("1060.00")),
        make_invoice(invoice_number="B2", vendor="Beta", issue_date=date(2026, 12, 2),
                     currency="CNY", subtotal=Decimal("1000.00"), tax_amount=Decimal("60.00"),
                     total=Decimal("1060.00"), is_duplicate=True, issues=["DUPLICATE"]),
        make_invoice(invoice_number="C1", vendor="Gamma", issue_date=None,
                     total=Decimal("50.00"), subtotal=None, tax_amount=None,
                     issues=["MISSING_DATE"]),
    ]


class TestSummaries(unittest.TestCase):
    def test_by_vendor_excludes_duplicates_from_sums(self):
        groups = {g.key: g for g in summarize_by_vendor(sample_batch())}
        self.assertEqual(groups["Acme"].invoice_count, 2)
        self.assertEqual(groups["Acme"].total, Decimal("324.00"))
        self.assertEqual(groups["Acme"].tax_amount, Decimal("24.00"))
        self.assertEqual(groups["Beta"].invoice_count, 1)
        self.assertEqual(groups["Beta"].duplicate_count, 1)
        self.assertEqual(groups["Beta"].total, Decimal("1060.00"))

    def test_by_month_unknown_bucket(self):
        groups = {g.key: g for g in summarize_by_month(sample_batch())}
        self.assertEqual(groups["2026-11"].invoice_count, 2)
        self.assertEqual(groups["2026-12"].invoice_count, 1)
        self.assertEqual(groups["unknown"].invoice_count, 1)

    def test_by_currency(self):
        groups = {g.key: g for g in summarize_by_currency(sample_batch())}
        self.assertEqual(groups["USD"].total, Decimal("374.00"))  # 324 + 50
        self.assertEqual(groups["CNY"].total, Decimal("1060.00"))

    def test_by_vendor_month(self):
        groups = {g.key: g for g in summarize_by_vendor_month(sample_batch())}
        self.assertIn("Acme|2026-11", groups)
        self.assertEqual(groups["Acme|2026-11"].invoice_count, 2)

    def test_anomaly_counts_in_groups(self):
        groups = {g.key: g for g in summarize_by_vendor(sample_batch())}
        self.assertEqual(groups["Beta"].anomaly_count, 1)  # the duplicate
        self.assertEqual(groups["Gamma"].anomaly_count, 1)

    def test_base_currency_totals_with_table(self):
        groups = {g.key: g for g in summarize_by_currency(sample_batch(), RateTable.default())}
        # USD 374 * 7.2 = 2692.80
        self.assertEqual(groups["USD"].total_base, Decimal("2692.80"))
        self.assertEqual(groups["CNY"].total_base, Decimal("1060.00"))

    def test_group_to_dict_strings(self):
        row = summarize_by_vendor(sample_batch())[0].to_dict()
        self.assertIsInstance(row["total"], str)
        self.assertRegex(row["total"], r"^-?\d+\.\d{2}$")


class TestTaxSummary(unittest.TestCase):
    def test_tax_rollup(self):
        summary = tax_summary(sample_batch())
        self.assertEqual(summary.invoice_count, 4)  # duplicate excluded
        self.assertEqual(summary.subtotal, Decimal("1300.00"))
        self.assertEqual(summary.tax_amount, Decimal("84.00"))
        self.assertEqual(summary.total, Decimal("1434.00"))
        self.assertEqual(summary.taxed_count, 3)

    def test_effective_rate(self):
        summary = tax_summary([make_invoice()])
        self.assertEqual(summary.effective_tax_rate, Decimal("0.08"))

    def test_effective_rate_none_without_subtotal(self):
        summary = tax_summary([make_invoice(subtotal=None, tax_amount=None)])
        self.assertIsNone(summary.effective_tax_rate)

    def test_tax_base_with_table(self):
        summary = tax_summary(sample_batch(), RateTable.default())
        # USD tax 24*7.2=172.80 + CNY tax 60 = 232.80
        self.assertEqual(summary.tax_base, Decimal("232.80"))


class TestAnomalyList(unittest.TestCase):
    def test_lists_only_flagged(self):
        entries = anomaly_list(sample_batch())
        self.assertEqual([e.invoice_number for e in entries], ["B2", "C1"])
        self.assertEqual(entries[0].issues, ["DUPLICATE"])

    def test_empty_when_clean(self):
        self.assertEqual(anomaly_list([make_invoice()]), [])


LEDGER = """invoice_number,total,currency,vendor
A1,108.00,USD,Acme
A2,216.50,USD,Acme
B1,1060.00,CNY,Beta
Z9,999.00,USD,Ghost Co
"""


class TestLedger(unittest.TestCase):
    def _ledger_path(self, tmp: str, content: str = LEDGER) -> Path:
        path = Path(tmp) / "ledger.csv"
        path.write_text(content, encoding="utf-8-sig")
        return path

    def test_read_ledger_line_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = read_ledger(self._ledger_path(tmp))
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[0].line_number, 2)
            self.assertEqual(rows[0].invoice_number, "A1")
            self.assertEqual(rows[0].total, Decimal("108.00"))

    def test_read_ledger_chinese_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._ledger_path(tmp, "发票号码，价税合计\nA1,108.00\n".replace("，", ","))
            rows = read_ledger(path)
            self.assertEqual(rows[0].invoice_number, "A1")
            self.assertEqual(rows[0].total, Decimal("108.00"))

    def test_read_ledger_rejects_missing_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._ledger_path(tmp, "foo,bar\n1,2\n")
            with self.assertRaises(LedgerFormatError):
                read_ledger(path)

    def test_reconcile_kinds_and_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = read_ledger(self._ledger_path(tmp))
            diffs = reconcile_ledger(sample_batch(), rows)
            by_kind = {}
            for diff in diffs:
                by_kind.setdefault(diff.kind, []).append(diff)
            self.assertEqual([d.invoice_number for d in by_kind["matched"]], ["A1", "B1"])
            mismatch = by_kind["amount_mismatch"]
            self.assertEqual(len(mismatch), 1)
            self.assertEqual(mismatch[0].invoice_number, "A2")
            self.assertEqual(mismatch[0].delta, "-0.50")
            self.assertEqual(mismatch[0].ledger_line, 3)
            missing_ledger = {d.invoice_number for d in by_kind["missing_in_ledger"]}
            self.assertEqual(missing_ledger, {"B2", "C1"})
            missing_inv = by_kind["missing_in_invoices"]
            self.assertEqual([d.invoice_number for d in missing_inv], ["Z9"])
            self.assertEqual(missing_inv[0].ledger_line, 5)

    def test_reconcile_tolerance(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = read_ledger(self._ledger_path(tmp))
            diffs = reconcile_ledger(sample_batch(), rows, tolerance=Decimal("1.00"))
            kinds = {d.invoice_number: d.kind for d in diffs if d.invoice_number == "A2"}
            self.assertEqual(kinds["A2"], "matched")

    def test_unnumbered_invoice_cannot_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = read_ledger(self._ledger_path(tmp))
            diffs = reconcile_ledger([make_invoice(invoice_number=None)], rows)
            self.assertEqual(diffs[0].kind, "missing_in_ledger")
            self.assertIn("no number", diffs[0].detail)

    def test_duplicate_number_pairs_one_to_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._ledger_path(tmp, "invoice_number,total\nA1,108.00\nA1,108.00\n")
            rows = read_ledger(path)
            diffs = reconcile_ledger([make_invoice(invoice_number="A1")], rows)
            kinds = [d.kind for d in diffs]
            self.assertEqual(kinds.count("matched"), 1)
            self.assertEqual(kinds.count("missing_in_invoices"), 1)


class TestFullReport(unittest.TestCase):
    def test_build_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.csv"
            path.write_text(LEDGER, encoding="utf-8-sig")
            report = build_reconciliation(sample_batch(), ledger_path=path, table=RateTable.default())
            self.assertEqual(report.matched_count, 2)
            self.assertEqual(report.mismatch_count, 1)
            self.assertEqual(report.total_delta, Decimal("-0.50"))
            self.assertFalse(report.is_clean)
            self.assertEqual(report.base_currency, "CNY")
            self.assertEqual(report.tax.total_base, Decimal("3752.80"))  # 374*7.2+1060

    def test_clean_report(self):
        invoices = [make_invoice(invoice_number="A1")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.csv"
            path.write_text("invoice_number,total\nA1,108.00\n", encoding="utf-8")
            report = build_reconciliation(invoices, ledger_path=path)
            self.assertTrue(report.is_clean)

    def test_format_text_sections(self):
        report = build_reconciliation(sample_batch(), table=RateTable.default())
        text = format_reconciliation(report)
        self.assertIn("By vendor:", text)
        self.assertIn("By month:", text)
        self.assertIn("By currency:", text)
        self.assertIn("Tax roll-up:", text)
        self.assertIn("Base currency CNY:", text)

    def test_write_csvs(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.csv"
            ledger.write_text(LEDGER, encoding="utf-8-sig")
            report = build_reconciliation(sample_batch(), ledger_path=ledger)
            written = write_reconciliation_csvs(report, Path(tmp) / "out")
            self.assertEqual(set(written), {"summary", "anomalies", "ledger_diffs"})
            diffs_text = written["ledger_diffs"].read_text(encoding="utf-8-sig")
            self.assertIn("amount_mismatch", diffs_text)
            self.assertIn("A2", diffs_text)
            anomalies_text = written["anomalies"].read_text(encoding="utf-8-sig")
            self.assertIn("MISSING_DATE", anomalies_text)

    def test_to_dict_shape(self):
        report = build_reconciliation(sample_batch())
        data = report.to_dict()
        self.assertEqual(data["invoice_count"], 5)
        self.assertIn("by_vendor", data)
        self.assertIn("ledger", data)


if __name__ == "__main__":
    unittest.main()

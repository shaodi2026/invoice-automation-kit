"""v2: SHA-256 fingerprints, exact + near duplicate detection, reports."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_automation_kit import Invoice
from invoice_automation_kit.dedup import (
    apply_exact_duplicates,
    find_duplicates,
    fingerprint_parts,
    fingerprint_strength,
    fingerprint_string,
    format_dedup_report,
    invoice_fingerprint,
    is_near_duplicate,
    write_dedup_report_csv,
    write_dedup_report_json,
)


def make_invoice(**kw) -> Invoice:
    base = dict(
        invoice_number="INV-100",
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


class TestFingerprint(unittest.TestCase):
    def test_fingerprint_is_sha256_of_canonical_string(self):
        inv = make_invoice()
        expected = hashlib.sha256(
            "INV-100|10600.00|2026-11-15|91330106MA2KX12345".encode("utf-8")
        ).hexdigest()
        self.assertEqual(invoice_fingerprint(inv), expected)
        self.assertEqual(len(invoice_fingerprint(inv)), 64)

    def test_fingerprint_string_components(self):
        self.assertEqual(
            fingerprint_parts(make_invoice()),
            ("INV-100", "10600.00", "2026-11-15", "91330106MA2KX12345"),
        )
        self.assertEqual(
            fingerprint_string(make_invoice()),
            "INV-100|10600.00|2026-11-15|91330106MA2KX12345",
        )

    def test_fingerprint_normalizes_case_and_spaces(self):
        a = make_invoice(invoice_number="inv-100", tax_id="91330106 ma2kx-12345")
        b = make_invoice()
        self.assertEqual(invoice_fingerprint(a), invoice_fingerprint(b))

    def test_fingerprint_amount_format_insensitive(self):
        a = make_invoice(total=Decimal("10600"))
        b = make_invoice(total=Decimal("10600.00"))
        self.assertEqual(invoice_fingerprint(a), invoice_fingerprint(b))

    def test_fingerprint_changes_with_each_field(self):
        base_fp = invoice_fingerprint(make_invoice())
        variants = [
            make_invoice(invoice_number="INV-101"),
            make_invoice(total=Decimal("10600.01")),
            make_invoice(issue_date=date(2026, 11, 16)),
            make_invoice(tax_id="91330106MA2KX99999"),
        ]
        for variant in variants:
            self.assertNotEqual(invoice_fingerprint(variant), base_fp)

    def test_fingerprint_ignores_vendor_name_spelling(self):
        # v2 fingerprint keys on tax ID, not the (variable) vendor name.
        a = make_invoice(vendor="杭州云帆科技有限公司")
        b = make_invoice(vendor="杭州云帆科技")
        self.assertEqual(invoice_fingerprint(a), invoice_fingerprint(b))

    def test_model_method_matches_module(self):
        inv = make_invoice()
        self.assertEqual(inv.fingerprint_hash(), invoice_fingerprint(inv))

    def test_strength_counts_present_fields(self):
        self.assertEqual(fingerprint_strength(make_invoice()), 4)
        self.assertEqual(fingerprint_strength(make_invoice(tax_id=None)), 3)
        self.assertEqual(fingerprint_strength(Invoice()), 0)


class TestExactDuplicates(unittest.TestCase):
    def test_exact_group_detected(self):
        invoices = [make_invoice(), make_invoice(source_file="b.txt"), make_invoice(invoice_number="INV-200")]
        report = find_duplicates(invoices)
        self.assertEqual(len(report.exact_groups), 1)
        self.assertEqual(report.exact_groups[0].indices, [0, 1])
        self.assertEqual(report.exact_duplicate_count, 1)
        self.assertEqual(report.exact_duplicate_indices, [1])

    def test_three_copies_one_group(self):
        invoices = [make_invoice() for _ in range(3)]
        report = find_duplicates(invoices)
        self.assertEqual(report.exact_groups[0].duplicate_indices, [1, 2])
        self.assertEqual(report.exact_duplicate_count, 2)

    def test_no_duplicates_clean_batch(self):
        invoices = [make_invoice(invoice_number=f"INV-{i}") for i in range(5)]
        report = find_duplicates(invoices)
        self.assertEqual(report.exact_groups, [])
        self.assertEqual(report.exact_duplicate_count, 0)

    def test_apply_flags_only_later_copies(self):
        invoices = [make_invoice(), make_invoice(source_file="b.txt")]
        report = find_duplicates(invoices)
        flagged = apply_exact_duplicates(invoices, report)
        self.assertEqual(flagged, 1)
        self.assertFalse(invoices[0].is_duplicate)
        self.assertTrue(invoices[1].is_duplicate)
        self.assertIn("DUPLICATE", invoices[1].issues)

    def test_apply_is_idempotent(self):
        invoices = [make_invoice(), make_invoice()]
        report = find_duplicates(invoices)
        apply_exact_duplicates(invoices, report)
        self.assertEqual(apply_exact_duplicates(invoices, report), 0)
        self.assertEqual(invoices[1].issues.count("DUPLICATE"), 1)

    def test_weak_fingerprints_listed(self):
        invoices = [make_invoice(), Invoice(vendor="Delta", total=Decimal("300"))]
        report = find_duplicates(invoices)
        self.assertEqual(report.weak_fingerprints, [1])


class TestNearDuplicates(unittest.TestCase):
    def test_same_seller_amount_adjacent_date(self):
        a = make_invoice()
        b = make_invoice(invoice_number="INV-100-R", issue_date=date(2026, 11, 16))
        self.assertTrue(is_near_duplicate(a, b))

    def test_exact_is_not_near(self):
        a = make_invoice()
        b = make_invoice(source_file="b.txt")
        self.assertFalse(is_near_duplicate(a, b))

    def test_far_apart_dates_not_near(self):
        a = make_invoice()
        b = make_invoice(invoice_number="INV-9", issue_date=date(2026, 12, 20))
        self.assertFalse(is_near_duplicate(a, b))

    def test_window_boundary_inclusive(self):
        a = make_invoice(issue_date=date(2026, 11, 15))
        b = make_invoice(invoice_number="X", issue_date=date(2026, 11, 18))
        self.assertTrue(is_near_duplicate(a, b, window_days=3))
        c = make_invoice(invoice_number="Y", issue_date=date(2026, 11, 19))
        self.assertFalse(is_near_duplicate(a, c, window_days=3))

    def test_different_amount_not_near(self):
        a = make_invoice()
        b = make_invoice(invoice_number="X", total=Decimal("9999.00"))
        self.assertFalse(is_near_duplicate(a, b))

    def test_different_seller_not_near(self):
        a = make_invoice()
        b = make_invoice(invoice_number="X", tax_id="91330106MA2KX99999")
        self.assertFalse(is_near_duplicate(a, b))

    def test_different_currency_not_near(self):
        a = make_invoice()
        b = make_invoice(invoice_number="X", currency="USD")
        self.assertFalse(is_near_duplicate(a, b))

    def test_missing_date_not_near(self):
        a = make_invoice()
        b = make_invoice(invoice_number="X", issue_date=None)
        self.assertFalse(is_near_duplicate(a, b))

    def test_vendor_fallback_when_tax_id_missing(self):
        a = make_invoice(tax_id=None)
        b = make_invoice(tax_id=None, invoice_number="X", issue_date=date(2026, 11, 17))
        self.assertTrue(is_near_duplicate(a, b))

    def test_find_reports_near_pair_with_reason(self):
        invoices = [
            make_invoice(),
            make_invoice(invoice_number="INV-100-R", issue_date=date(2026, 11, 16), source_file="b.txt"),
            make_invoice(invoice_number="INV-300", total=Decimal("500.00")),
        ]
        report = find_duplicates(invoices)
        self.assertEqual(report.near_duplicate_count, 1)
        pair = report.near_pairs[0]
        self.assertEqual((pair.first_index, pair.second_index), (0, 1))
        self.assertEqual(pair.date_gap_days, 1)
        self.assertIn("different invoice number", pair.reason)

    def test_near_not_auto_flagged(self):
        invoices = [make_invoice(), make_invoice(invoice_number="X", issue_date=date(2026, 11, 16))]
        report = find_duplicates(invoices)
        apply_exact_duplicates(invoices, report)
        self.assertFalse(invoices[1].is_duplicate)


class TestDedupReportOutput(unittest.TestCase):
    def _batch(self):
        return [
            make_invoice(),
            make_invoice(source_file="copy.txt"),
            make_invoice(invoice_number="INV-100-R", issue_date=date(2026, 11, 16), source_file="near.txt"),
        ]

    def test_format_text_mentions_both_kinds(self):
        invoices = self._batch()
        text = format_dedup_report(find_duplicates(invoices), invoices)
        self.assertIn("1 exact duplicate(s)", text)
        # Both the original and its exact copy are near the re-issued one.
        self.assertIn("2 near-duplicate pair(s)", text)
        self.assertIn("EXACT", text)
        self.assertIn("NEAR", text)

    def test_csv_report_rows(self):
        invoices = self._batch()
        report = find_duplicates(invoices)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_dedup_report_csv(report, invoices, Path(tmp) / "dedup.csv")
            content = path.read_text(encoding="utf-8-sig")
            self.assertIn("exact", content)
            self.assertIn("near", content)
            self.assertIn("copy.txt", content)

    def test_json_report_structure(self):
        invoices = self._batch()
        report = find_duplicates(invoices)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_dedup_report_json(report, invoices, Path(tmp) / "dedup.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["exact_duplicate_count"], 1)
            self.assertEqual(data["near_duplicate_count"], 2)
            self.assertEqual(data["exact_groups"][0]["canonical"], "INV-100")

    def test_empty_batch(self):
        report = find_duplicates([])
        self.assertEqual(report.invoice_count, 0)
        self.assertEqual(report.exact_duplicate_count, 0)
        self.assertEqual(report.near_duplicate_count, 0)


if __name__ == "__main__":
    unittest.main()

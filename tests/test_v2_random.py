"""v2 randomized tests with brute-force oracles.

Each fast implementation is checked against a naive reference written
independently in this file:

- duplicate scan (grouping + bucketing) vs O(n^2) all-pairs comparison;
- reconciliation summaries vs naive per-group accumulation;
- ledger diffing vs a naive dict-based matcher;
- currency conversion vs direct Decimal arithmetic from the raw rates;
- Excel CSV write/read vs the in-memory rows.
"""
from __future__ import annotations

import random
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from invoice_automation_kit import Invoice
from invoice_automation_kit.currency import DEFAULT_RATES, RateTable, normalize_batch
from invoice_automation_kit.dedup import (
    find_duplicates,
    invoice_fingerprint,
    is_near_duplicate,
)
from invoice_automation_kit.excel_csv import read_excel_csv, write_excel_csv
from invoice_automation_kit.reconcile import (
    LedgerRow,
    reconcile_ledger,
    summarize_by_currency,
    summarize_by_month,
    summarize_by_vendor,
    tax_summary,
)

VENDORS = ["Acme", "Beta Studio", "杭州云帆科技有限公司", "Delta, Inc.", "Gamma"]
TAX_IDS = ["91330106MA2KX12345", "US123", "997654321", "91310115MA1KABCDE1"]
CURRENCIES = ["CNY", "USD", "EUR", "JPY", "GBP"]


def random_invoice(rng: random.Random, idx: int) -> Invoice:
    total = Decimal(rng.randrange(1, 200000)) / Decimal(100)
    tax = (total * Decimal("0.06")).quantize(Decimal("0.01"))
    return Invoice(
        invoice_number=f"INV-{rng.randrange(0, 40)}" if rng.random() < 0.9 else None,
        issue_date=date(2026, 1, 1) + timedelta(days=rng.randrange(0, 365)) if rng.random() < 0.95 else None,
        vendor=rng.choice(VENDORS),
        tax_id=rng.choice(TAX_IDS) if rng.random() < 0.9 else None,
        currency=rng.choice(CURRENCIES),
        subtotal=total - tax,
        tax_amount=tax,
        total=total,
        source_file=f"f{idx}.txt",
    )


def random_batch(rng: random.Random, size: int) -> list[Invoice]:
    invoices = [random_invoice(rng, i) for i in range(size)]
    # Plant exact copies and near copies so the oracles have work to do.
    for _ in range(size // 5):
        src = rng.choice(invoices)
        clone = Invoice(
            invoice_number=src.invoice_number, issue_date=src.issue_date,
            vendor=src.vendor, tax_id=src.tax_id, currency=src.currency,
            subtotal=src.subtotal, tax_amount=src.tax_amount, total=src.total,
            source_file="clone.txt",
        )
        invoices.append(clone)
    for _ in range(size // 7):
        src = rng.choice(invoices)
        if src.issue_date is None:
            continue
        near = Invoice(
            invoice_number=(src.invoice_number or "INV") + "-R",
            issue_date=src.issue_date + timedelta(days=rng.randrange(0, 3)),
            vendor=src.vendor, tax_id=src.tax_id, currency=src.currency,
            subtotal=src.subtotal, tax_amount=src.tax_amount, total=src.total,
            source_file="near.txt",
        )
        invoices.append(near)
    rng.shuffle(invoices)
    return invoices


def brute_force_duplicates(invoices, window=3):
    """O(n^2) oracle: every pair compared directly."""
    exact_pairs = set()
    near_pairs = set()
    fps = [invoice_fingerprint(inv) for inv in invoices]
    for i in range(len(invoices)):
        for j in range(i + 1, len(invoices)):
            if fps[i] == fps[j]:
                exact_pairs.add((i, j))
            elif is_near_duplicate(invoices[i], invoices[j], window):
                near_pairs.add((i, j))
    # Exact duplicates: every non-first member of each fingerprint class.
    first_seen = {}
    exact_dup_indices = set()
    for idx, fp in enumerate(fps):
        if fp in first_seen:
            exact_dup_indices.add(idx)
        else:
            first_seen[fp] = idx
    return exact_pairs, near_pairs, exact_dup_indices


class TestDedupVsBruteForce(unittest.TestCase):
    def test_matches_brute_force_many_seeds(self):
        for seed in range(12):
            rng = random.Random(seed)
            invoices = random_batch(rng, 30)
            with self.subTest(seed=seed):
                report = find_duplicates(invoices, near_window_days=3)
                _, near_oracle, dup_oracle = brute_force_duplicates(invoices, 3)
                near_fast = {(p.first_index, p.second_index) for p in report.near_pairs}
                self.assertEqual(near_fast, near_oracle)
                self.assertEqual(set(report.exact_duplicate_indices), dup_oracle)

    def test_matches_brute_force_wider_window(self):
        for seed in range(100, 106):
            rng = random.Random(seed)
            invoices = random_batch(rng, 25)
            with self.subTest(seed=seed):
                report = find_duplicates(invoices, near_window_days=7)
                _, near_oracle, _ = brute_force_duplicates(invoices, 7)
                near_fast = {(p.first_index, p.second_index) for p in report.near_pairs}
                self.assertEqual(near_fast, near_oracle)

    def test_fingerprint_collision_free_on_random_fields(self):
        rng = random.Random(42)
        seen = {}
        for i in range(500):
            inv = random_invoice(rng, i)
            fp = invoice_fingerprint(inv)
            key = (inv.invoice_number, str(inv.total), str(inv.issue_date), inv.tax_id)
            if fp in seen:
                self.assertEqual(seen[fp], key)
            seen[fp] = key


def naive_group_totals(invoices, key_fn):
    totals = {}
    for inv in invoices:
        if inv.is_duplicate:
            continue
        key = key_fn(inv)
        bucket = totals.setdefault(key, {"count": 0, "total": Decimal("0"), "tax": Decimal("0")})
        bucket["count"] += 1
        if inv.total is not None:
            bucket["total"] += inv.total
        if inv.tax_amount is not None:
            bucket["tax"] += inv.tax_amount
    return totals


class TestReconcileVsNaive(unittest.TestCase):
    def test_vendor_month_currency_match_naive(self):
        for seed in range(8):
            rng = random.Random(1000 + seed)
            invoices = random_batch(rng, 40)
            # Mark a random subset duplicate, as validate_all would.
            for inv in invoices:
                if rng.random() < 0.15:
                    inv.is_duplicate = True
            with self.subTest(seed=seed):
                for summarize, key_fn in (
                    (summarize_by_vendor, lambda inv: inv.vendor or "(unknown vendor)"),
                    (summarize_by_month, lambda inv: inv.issue_date.strftime("%Y-%m") if inv.issue_date else "unknown"),
                    (summarize_by_currency, lambda inv: inv.currency or "(none)"),
                ):
                    oracle = naive_group_totals(invoices, key_fn)
                    fast = {g.key: g for g in summarize(invoices)}
                    # Fast path also emits groups whose only members are duplicates.
                    for key, expected in oracle.items():
                        self.assertIn(key, fast)
                        self.assertEqual(fast[key].invoice_count, expected["count"])
                        self.assertEqual(fast[key].total, expected["total"])
                        self.assertEqual(fast[key].tax_amount, expected["tax"])

    def test_tax_summary_matches_naive(self):
        for seed in range(6):
            rng = random.Random(2000 + seed)
            invoices = random_batch(rng, 35)
            for inv in invoices:
                if rng.random() < 0.1:
                    inv.is_duplicate = True
            with self.subTest(seed=seed):
                expected_tax = sum(
                    (inv.tax_amount for inv in invoices if not inv.is_duplicate and inv.tax_amount is not None),
                    Decimal("0"),
                )
                expected_total = sum(
                    (inv.total for inv in invoices if not inv.is_duplicate and inv.total is not None),
                    Decimal("0"),
                )
                summary = tax_summary(invoices)
                self.assertEqual(summary.tax_amount, expected_tax)
                self.assertEqual(summary.total, expected_total)


class TestLedgerVsNaive(unittest.TestCase):
    def test_diff_kinds_match_naive_matcher(self):
        for seed in range(8):
            rng = random.Random(3000 + seed)
            invoices = random_batch(rng, 25)
            # Ledger: half the invoices copied, some amounts perturbed, plus ghosts.
            rows = []
            line = 2
            for inv in invoices:
                if inv.invoice_number and rng.random() < 0.5:
                    total = inv.total
                    if rng.random() < 0.3:
                        total = total + Decimal("1.00")
                    rows.append(LedgerRow(line_number=line, invoice_number=inv.invoice_number, total=total))
                    line += 1
            for ghost in range(3):
                rows.append(LedgerRow(line_number=line, invoice_number=f"GHOST-{ghost}", total=Decimal("9.99")))
                line += 1

            diffs = reconcile_ledger(invoices, rows)

            # Naive oracle: first-match pairing by number.
            pool = {}
            for row in rows:
                pool.setdefault(row.invoice_number, []).append(row)
            expected_kinds = []
            for inv in invoices:
                number = (inv.invoice_number or "").upper()
                if not number or not pool.get(number):
                    expected_kinds.append("missing_in_ledger")
                    continue
                row = pool[number].pop(0)
                if inv.total is not None and row.total is not None and abs(inv.total - row.total) <= Decimal("0.01"):
                    expected_kinds.append("matched")
                else:
                    expected_kinds.append("amount_mismatch")
            leftover = sum(len(v) for v in pool.values())
            with self.subTest(seed=seed):
                self.assertEqual([d.kind for d in diffs[: len(invoices)]], expected_kinds)
                self.assertEqual(
                    sum(1 for d in diffs if d.kind == "missing_in_invoices"), leftover
                )
                for diff in diffs:
                    if diff.kind == "amount_mismatch" and diff.delta:
                        self.assertEqual(
                            Decimal(diff.delta),
                            Decimal(diff.invoice_total) - Decimal(diff.ledger_total),
                        )


class TestCurrencyVsNaive(unittest.TestCase):
    def test_conversion_matches_direct_arithmetic(self):
        table = RateTable.default()
        rng = random.Random(7)
        for _ in range(200):
            amount = Decimal(rng.randrange(1, 1000000)) / Decimal(100)
            src, dst = rng.choice(CURRENCIES), rng.choice(CURRENCIES)
            expected = (amount * Decimal(DEFAULT_RATES[src]) / Decimal(DEFAULT_RATES[dst])).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            self.assertEqual(table.convert(amount, src, dst), expected)

    def test_batch_base_total_matches_naive_sum(self):
        for seed in range(5):
            rng = random.Random(4000 + seed)
            invoices = random_batch(rng, 30)
            results = normalize_batch(invoices)
            expected = sum(
                (
                    (inv.total * Decimal(DEFAULT_RATES[inv.currency])).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    for inv in invoices
                ),
                Decimal("0"),
            )
            actual = sum((r.total_base for r in results), Decimal("0"))
            self.assertEqual(actual, expected)


class TestExcelRoundtripRandom(unittest.TestCase):
    def test_random_batch_roundtrips(self):
        for seed in range(4):
            rng = random.Random(5000 + seed)
            invoices = random_batch(rng, 20)
            with tempfile.TemporaryDirectory() as tmp:
                path = write_excel_csv(invoices, Path(tmp) / "o.csv", guard_formulas=False)
                rows = read_excel_csv(path)
                with self.subTest(seed=seed):
                    self.assertEqual(len(rows), len(invoices))
                    for inv, row in zip(invoices, rows):
                        self.assertEqual(row["invoice_number"], inv.invoice_number or "")
                        self.assertEqual(row["vendor"], inv.vendor or "")
                        self.assertEqual(row["total"], f"{inv.total:.2f}")


if __name__ == "__main__":
    unittest.main()

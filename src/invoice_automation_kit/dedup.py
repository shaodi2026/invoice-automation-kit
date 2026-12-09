"""Invoice deduplication fingerprints and duplicate reports (v2).

The v1 duplicate check (``validate.mark_duplicates``) keys on invoice
number + vendor + total. The v2 fingerprint keys on the four fields
that identify a real-world invoice document:

    invoice number + total amount + issue date + seller tax ID

hashed with SHA-256 over a canonical string, so the fingerprint is a
stable 64-char hex value that can be stored in a ledger or database
and compared across batches and machines.

Two duplicate classes are reported:

- **Exact duplicates** — identical fingerprint. The same document
  imported twice.
- **Near duplicates** — same seller (tax ID, falling back to vendor),
  same total and currency, issue dates within a small window
  (default 3 days), but a *different* fingerprint (e.g. re-issued
  with a new invoice number, or the date keyed one day off). These
  need human review; they are reported, never auto-excluded.
"""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Optional

from .models import Invoice
from .normalize import normalize_tax_id

DEFAULT_NEAR_WINDOW_DAYS = 3


def _canonical_amount(value: Optional[Decimal]) -> str:
    return f"{value:.2f}" if value is not None else ""


def fingerprint_parts(inv: Invoice) -> tuple[str, str, str, str]:
    """The four normalized fingerprint components of an invoice."""
    number = (inv.invoice_number or "").strip().upper().replace(" ", "")
    amount = _canonical_amount(inv.total)
    day = inv.issue_date.isoformat() if inv.issue_date else ""
    tax_id = normalize_tax_id(inv.tax_id) or ""
    return (number, amount, day, tax_id)


def fingerprint_string(inv: Invoice) -> str:
    """Canonical ``number|amount|date|tax_id`` string before hashing."""
    return "|".join(fingerprint_parts(inv))


def invoice_fingerprint(inv: Invoice) -> str:
    """SHA-256 hex fingerprint of number + amount + date + seller tax ID."""
    return hashlib.sha256(fingerprint_string(inv).encode("utf-8")).hexdigest()


def fingerprint_strength(inv: Invoice) -> int:
    """How many of the 4 fingerprint fields are present (0-4)."""
    return sum(1 for part in fingerprint_parts(inv) if part)


def _seller_key(inv: Invoice) -> str:
    tax_id = normalize_tax_id(inv.tax_id)
    if tax_id:
        return f"tax:{tax_id}"
    vendor = " ".join((inv.vendor or "").strip().lower().split())
    return f"vendor:{vendor}" if vendor else ""


def is_near_duplicate(a: Invoice, b: Invoice, window_days: int = DEFAULT_NEAR_WINDOW_DAYS) -> bool:
    """True when *a*/*b* look like the same purchase re-entered.

    Same seller, same total, same currency, dates within the window,
    but not an exact fingerprint match. Pairs missing a total or a
    date are never near duplicates: the evidence is too weak.
    """
    if invoice_fingerprint(a) == invoice_fingerprint(b):
        return False
    if a.total is None or b.total is None or a.total != b.total:
        return False
    if (a.currency or "") != (b.currency or ""):
        return False
    seller_a, seller_b = _seller_key(a), _seller_key(b)
    if not seller_a or seller_a != seller_b:
        return False
    if a.issue_date is None or b.issue_date is None:
        return False
    return abs((a.issue_date - b.issue_date).days) <= window_days


@dataclass
class DuplicateGroup:
    """Invoices sharing one exact fingerprint (first seen is canonical)."""

    fingerprint: str
    indices: list[int]

    @property
    def canonical_index(self) -> int:
        return self.indices[0]

    @property
    def duplicate_indices(self) -> list[int]:
        return self.indices[1:]


@dataclass
class NearDuplicatePair:
    """Two invoices that look like the same purchase re-entered."""

    first_index: int
    second_index: int
    seller: str
    total: str
    currency: str
    date_gap_days: int
    reason: str


@dataclass
class DedupReport:
    """Result of a batch duplicate scan."""

    invoice_count: int = 0
    exact_groups: list[DuplicateGroup] = field(default_factory=list)
    near_pairs: list[NearDuplicatePair] = field(default_factory=list)
    weak_fingerprints: list[int] = field(default_factory=list)
    near_window_days: int = DEFAULT_NEAR_WINDOW_DAYS

    @property
    def exact_duplicate_count(self) -> int:
        return sum(len(g.duplicate_indices) for g in self.exact_groups)

    @property
    def exact_duplicate_indices(self) -> list[int]:
        out: list[int] = []
        for group in self.exact_groups:
            out.extend(group.duplicate_indices)
        return sorted(out)

    @property
    def near_duplicate_count(self) -> int:
        return len(self.near_pairs)

    def to_dict(self, invoices: Optional[list[Invoice]] = None) -> dict:
        def label(idx: int) -> str:
            if invoices is None or idx >= len(invoices):
                return f"#{idx}"
            inv = invoices[idx]
            return inv.invoice_number or f"#{idx}"

        return {
            "invoice_count": self.invoice_count,
            "near_window_days": self.near_window_days,
            "exact_duplicate_count": self.exact_duplicate_count,
            "near_duplicate_count": self.near_duplicate_count,
            "exact_groups": [
                {
                    "fingerprint": g.fingerprint,
                    "canonical": label(g.canonical_index),
                    "duplicates": [label(i) for i in g.duplicate_indices],
                    "indices": g.indices,
                }
                for g in self.exact_groups
            ],
            "near_pairs": [
                {
                    "first": label(p.first_index),
                    "second": label(p.second_index),
                    "first_index": p.first_index,
                    "second_index": p.second_index,
                    "seller": p.seller,
                    "total": p.total,
                    "currency": p.currency,
                    "date_gap_days": p.date_gap_days,
                    "reason": p.reason,
                }
                for p in self.near_pairs
            ],
            "weak_fingerprint_indices": self.weak_fingerprints,
        }


def find_duplicates(
    invoices: list[Invoice],
    near_window_days: int = DEFAULT_NEAR_WINDOW_DAYS,
) -> DedupReport:
    """Scan a batch for exact and near duplicates.

    Exact duplicates are grouped by fingerprint in O(n). Near
    duplicates are found by bucketing on (seller, total, currency) and
    comparing dates inside each bucket, which yields exactly the pairs
    an O(n^2) all-pairs scan would find (verified by randomized tests).
    Invoices with fewer than 3 fingerprint fields are listed as weak:
    their fingerprint is computed but should not drive exclusions.
    """
    report = DedupReport(invoice_count=len(invoices), near_window_days=near_window_days)

    by_fingerprint: dict[str, list[int]] = {}
    for idx, inv in enumerate(invoices):
        by_fingerprint.setdefault(invoice_fingerprint(inv), []).append(idx)
        if fingerprint_strength(inv) < 3:
            report.weak_fingerprints.append(idx)

    for fp in sorted(by_fingerprint):
        indices = by_fingerprint[fp]
        if len(indices) > 1:
            report.exact_groups.append(DuplicateGroup(fingerprint=fp, indices=indices))

    exact_pairs = {
        (g.indices[i], g.indices[j])
        for g in report.exact_groups
        for i in range(len(g.indices))
        for j in range(i + 1, len(g.indices))
    }

    buckets: dict[tuple[str, str, str], list[int]] = {}
    for idx, inv in enumerate(invoices):
        if inv.total is None or inv.issue_date is None:
            continue
        seller = _seller_key(inv)
        if not seller:
            continue
        key = (seller, _canonical_amount(inv.total), inv.currency or "")
        buckets.setdefault(key, []).append(idx)

    pairs: list[NearDuplicatePair] = []
    for (seller, total, currency), indices in buckets.items():
        ordered = sorted(indices, key=lambda i: (invoices[i].issue_date, i))
        for pos, i in enumerate(ordered):
            for j in ordered[pos + 1:]:
                gap = abs((invoices[j].issue_date - invoices[i].issue_date).days)
                if gap > near_window_days:
                    break  # sorted by date: later j only gets farther
                pair = (min(i, j), max(i, j))
                if pair in exact_pairs:
                    continue
                if invoice_fingerprint(invoices[i]) == invoice_fingerprint(invoices[j]):
                    continue
                a, b = invoices[pair[0]], invoices[pair[1]]
                reason_bits = ["same seller", "same total"]
                if (a.invoice_number or "") != (b.invoice_number or ""):
                    reason_bits.append("different invoice number")
                if a.issue_date != b.issue_date:
                    reason_bits.append(f"dates {gap} day(s) apart")
                pairs.append(NearDuplicatePair(
                    first_index=pair[0],
                    second_index=pair[1],
                    seller=seller.split(":", 1)[1],
                    total=total,
                    currency=currency,
                    date_gap_days=gap,
                    reason=", ".join(reason_bits),
                ))
    report.near_pairs = sorted(pairs, key=lambda p: (p.first_index, p.second_index))
    return report


def apply_exact_duplicates(invoices: list[Invoice], report: DedupReport) -> int:
    """Flag exact duplicates on the invoices (canonical copies stay clean).

    Sets ``is_duplicate`` and appends ``DUPLICATE`` to issues, matching
    the v1 convention so money sums exclude them. Near duplicates are
    *not* flagged here; they need human review. Returns how many were
    newly flagged.
    """
    count = 0
    for idx in report.exact_duplicate_indices:
        inv = invoices[idx]
        if not inv.is_duplicate:
            inv.is_duplicate = True
            count += 1
        if "DUPLICATE" not in inv.issues:
            inv.issues.append("DUPLICATE")
    return count


def format_dedup_report(report: DedupReport, invoices: list[Invoice]) -> str:
    """Human-readable duplicate report (also used by the demo)."""
    lines = [
        f"Duplicate scan: {report.invoice_count} invoice(s), "
        f"{report.exact_duplicate_count} exact duplicate(s) in "
        f"{len(report.exact_groups)} group(s), "
        f"{report.near_duplicate_count} near-duplicate pair(s) "
        f"(window {report.near_window_days} day(s)).",
    ]

    def label(idx: int) -> str:
        inv = invoices[idx]
        return f"{inv.invoice_number or '(no number)'} [{inv.source_file}]"

    for group in report.exact_groups:
        lines.append(f"  EXACT {group.fingerprint[:12]}... canonical {label(group.canonical_index)}")
        for idx in group.duplicate_indices:
            lines.append(f"        duplicate {label(idx)}")
    for pair in report.near_pairs:
        lines.append(
            f"  NEAR  {label(pair.first_index)} ~ {label(pair.second_index)} "
            f"({pair.reason}; total {pair.total} {pair.currency})"
        )
    if report.weak_fingerprints:
        labels = ", ".join(label(i) for i in report.weak_fingerprints)
        lines.append(f"  Weak fingerprints (<3 of 4 fields, review manually): {labels}")
    return "\n".join(lines)


DEDUP_CSV_COLUMNS = [
    "kind", "fingerprint", "invoice_number", "source_file",
    "canonical_invoice_number", "canonical_source_file",
    "total", "currency", "date_gap_days", "reason",
]


def write_dedup_report_csv(report: DedupReport, invoices: list[Invoice], path: str | Path) -> Path:
    """Write the duplicate report as Excel-compatible CSV (utf-8-sig)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=DEDUP_CSV_COLUMNS)
        writer.writeheader()
        for group in report.exact_groups:
            canonical = invoices[group.canonical_index]
            for idx in group.duplicate_indices:
                inv = invoices[idx]
                writer.writerow({
                    "kind": "exact",
                    "fingerprint": group.fingerprint,
                    "invoice_number": inv.invoice_number or "",
                    "source_file": inv.source_file,
                    "canonical_invoice_number": canonical.invoice_number or "",
                    "canonical_source_file": canonical.source_file,
                    "total": _canonical_amount(inv.total),
                    "currency": inv.currency or "",
                    "date_gap_days": "",
                    "reason": "identical fingerprint (number+amount+date+tax id)",
                })
        for pair in report.near_pairs:
            first, second = invoices[pair.first_index], invoices[pair.second_index]
            writer.writerow({
                "kind": "near",
                "fingerprint": invoice_fingerprint(second),
                "invoice_number": second.invoice_number or "",
                "source_file": second.source_file,
                "canonical_invoice_number": first.invoice_number or "",
                "canonical_source_file": first.source_file,
                "total": pair.total,
                "currency": pair.currency,
                "date_gap_days": pair.date_gap_days,
                "reason": pair.reason,
            })
    return out


def write_dedup_report_json(report: DedupReport, invoices: list[Invoice], path: str | Path) -> Path:
    """Write the duplicate report as JSON."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(report.to_dict(invoices), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out

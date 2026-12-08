# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-08

### Added

- Rule-based field extraction from invoice text (`.txt`, `.md`, `.csv`):
  invoice number, issue date, vendor, tax ID, currency, subtotal, tax
  amount and total, with Chinese and English label variants.
- Date normalization for ISO, slash, dotted European, US, Chinese
  (`2026年12月8日`), English month-name and compact formats.
- Amount normalization with thousand separators, currency symbols
  (¥/$/€/£), accounting parentheses, and a simple Chinese uppercase
  amount parser (壹万贰仟元整).
- Anomaly flags: missing fields, negative/zero totals, tax exceeding
  total, subtotal + tax mismatch, future dates, expired dates.
- Deduplication by invoice number + vendor + total fingerprint.
- Excel-compatible CSV export (`utf-8-sig`), a monthly summary grouped
  by month and vendor, and a per-file JSONL processing log.
- CLI: `python -m invoice_automation_kit process <dir> --out <dir>`.
- Runnable demo (`examples/demo.py`), sample invoices, and a unittest
  suite including randomized ground-truth extraction tests.

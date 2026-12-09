# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [2.0.1] - 2026-12-10

Packaging and documentation release; no behavior changes.

### Added

- PyPI-ready packaging: completed `pyproject.toml` metadata (project
  URLs, classifiers, keywords, typed marker `py.typed`) and
  `MANIFEST.in` so the sdist ships docs, examples, and sample invoices.
  Distribution name `invoice-automation-kit` verified available on PyPI
  (2026-12-10); sdist + wheel build and clean-venv install verified
  locally.
- Documentation site (`docs/`): quick start, API reference generated
  from live signatures/docstrings (`docs/build_docs.py`), six runnable
  examples with output captured by actually running them, FAQ, and an
  internal-link checker (`docs/check_links.py`). GitHub Pages workflow
  in `ci/pages.yml`.
- Six runnable examples (`examples/ex01`–`ex06`): parse one invoice,
  batch processing, multi-currency normalization, duplicate
  fingerprints, ledger reconciliation, Excel-dialect CSV.
- Measured comparison with similar tools in the README: same 1,000
  synthetic invoices run through this kit and invoice2data 1.2.1
  locally (extraction accuracy, timings, PDF route), plus documented
  comparisons with Invoice-Downloader and invoice-parser.
- `RELEASE-NOTES.md`, `CONTRIBUTING.md`, and GitHub issue templates
  (bug report, feature request).

### Changed

- `__version__` bumped to 2.0.1; README first screen now leads with the
  `pip install` command, comparison table, and documentation links.

## [2.0.0] - 2026-12-10

### Added

- Multi-currency support (`currency.py`): configurable exchange-rate
  table from a JSON file or dict (built-in snapshot covers CNY, USD,
  EUR, JPY, GBP, HKD, AUD, CAD, INR, RUB), cross rates derived
  through the base currency, and per-invoice normalization to the
  accounting currency (`normalize_invoice`, `normalize_batch`,
  `grand_total_base`). A missing rate or missing currency raises
  `MissingRateError` instead of silently assuming 1.0.
- Duplicate fingerprints (`dedup.py`): SHA-256 over invoice number +
  amount + issue date + seller tax ID (`invoice_fingerprint`,
  `Invoice.fingerprint_hash()`), exact-duplicate grouping, and
  near-duplicate detection (same seller and amount, dates within a
  configurable window, different fingerprint) with CSV/JSON reports
  (`find_duplicates`, `--dedup-report`). Near duplicates are reported
  for human review, never auto-excluded.
- Batch reconciliation (`reconcile.py`): roll-ups by vendor, month,
  and currency with tax totals and effective tax rate, an anomaly
  list, and ledger CSV diffing that locates every difference to a row
  (matched / amount mismatch with exact delta / missing on either
  side, with ledger line numbers). Outputs
  `reconciliation_summary.csv`, `anomalies.csv`, `ledger_diffs.csv`.
- Excel CSV dialect (`excel_csv.py`): UTF-8 BOM, RFC 4180 quoting,
  CRLF endings, spreadsheet formula-injection guard, and optional
  base-currency columns (`write_excel_csv`, `--excel-csv`), plus a
  `check_excel_dialect` verifier. The v1 exporter is unchanged.
- CLI flags: `--rates`, `--base-currency`, `--ledger`,
  `--dedup-report`, `--near-window-days`, `--reconcile`,
  `--excel-csv`. `process_directory` accepts the same options;
  defaults preserve v1 behavior and outputs exactly.
- Performance benchmark (`benchmarks/bench.py`): 10,000-invoice
  pipeline timing (parse, validate, normalize, dedup, reconcile,
  Excel render, plus a 2,000-file directory run).
- Examples: near-duplicate sample invoice, `examples/rates.json`,
  `examples/ledger.csv`; the demo now runs the full v2 pipeline.
- 110 new tests (173 total), including randomized brute-force oracle
  tests: duplicate scan vs O(n²) all-pairs, reconciliation vs naive
  accumulation, ledger diffing vs a naive matcher, currency
  conversion vs direct Decimal arithmetic.

### Changed

- `Invoice` gained optional base-currency fields (`base_currency`,
  `exchange_rate`, `subtotal_base`, `tax_base`, `total_base`) and a
  `fingerprint_hash()` method; `ProcessResult` gained optional
  `base_currency`, `dedup_report`, and `reconciliation` slots. All
  additions are backward compatible.
- Cross-currency conversion multiplies before dividing
  (`amount * rate_src / rate_dst`) to keep full Decimal precision.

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

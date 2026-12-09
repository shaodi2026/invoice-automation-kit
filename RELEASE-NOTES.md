# Release notes — v2.0.1

invoice-automation-kit 2.0.1 is a packaging and documentation release on
top of the v2.0.0 feature set. No parsing, validation, deduplication,
reconciliation, or export behavior changes; every v1/v2 API and output
file is unchanged.

## What's in v2.0.x

- **Multi-currency normalization** — configurable rate table (JSON file or
  dict), cross rates via the base currency, `Decimal`-exact conversion.
  A missing rate raises `MissingRateError`; amounts are never silently
  treated as converted.
- **SHA-256 duplicate fingerprints** — exact-duplicate grouping plus
  near-duplicate pairs (same seller + amount, dates within a window)
  reported for human review, never auto-excluded.
- **Batch reconciliation** — vendor/month/currency roll-ups, tax summary
  with effective rate, anomaly list, and ledger CSV diffing that locates
  every difference to a row (matched / amount mismatch with exact delta /
  missing on either side, with ledger line numbers).
- **Excel CSV dialect** — UTF-8 BOM, RFC 4180 quoting, CRLF endings,
  spreadsheet formula-injection guard, optional base-currency columns.
- **Chinese + English extraction** — label variants for 发票号码 / Invoice
  No., 价税合计 / Total, 税号 / Tax ID and friends; Chinese uppercase
  amounts （壹万贰仟元整 → 12000); 7+ date formats.

## New in 2.0.1

- PyPI-ready packaging: `pyproject.toml` metadata (project URLs,
  classifiers, keywords), `py.typed` marker, `MANIFEST.in` so the sdist
  ships docs, examples, and sample invoices. The distribution name
  `invoice-automation-kit` was verified available on PyPI on 2026-12-10.
- Documentation site in `docs/` (quick start, generated API reference,
  six runnable examples with verified output, FAQ), deployable via the
  GitHub Pages workflow in `ci/pages.yml`; internal links are checked by
  `docs/check_links.py`.
- Six runnable examples in `examples/` (`ex01`–`ex06`) covering parsing,
  batch processing, multi-currency, dedup, reconciliation, and the Excel
  dialect.
- Measured comparison against similar tools in the README (same 1,000
  synthetic invoices, both tools run locally).
- `CONTRIBUTING.md` and GitHub issue templates.

## Benchmarks (measured locally, Python 3.12.3)

| Workload | Result |
|---|---|
| Full pipeline, 10,000 synthetic invoices (`benchmarks/bench.py`) | 5.075 s (≈1,970 invoices/s) |
| Parse + validate + dedup + reconcile, 1,000 invoices (comparison run) | 0.291 s |
| Test suite | 173 tests, all passing |

Numbers are from the development machine; reproduce with
`python3 benchmarks/bench.py`.

## Install

```bash
pip install invoice-automation-kit   # effective once the PyPI release lands
```

Until the PyPI release is published, install from the repository:

```bash
git clone https://github.com/shaodi2026/invoice-automation-kit.git
cd invoice-automation-kit
pip install .
```

Requires Python 3.11+. Zero runtime dependencies.

## Upgrade notes

- 2.0.1 is a drop-in replacement for 2.0.0: `__version__` and package
  metadata changed, behavior did not.
- The console entry point `invoice-automation-kit` and
  `python -m invoice_automation_kit` are equivalent.

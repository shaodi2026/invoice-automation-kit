# invoice-automation-kit

[![Tests](https://github.com/shaodi2026/invoice-automation-kit/actions/workflows/tests.yml/badge.svg)](https://github.com/shaodi2026/invoice-automation-kit/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) [![PyPI: release pending](https://img.shields.io/badge/PyPI-release%20pending-lightgrey)](https://pypi.org/project/invoice-automation-kit/) [![Docs](https://img.shields.io/badge/docs-GitHub%20Pages-blue)](https://shaodi2026.github.io/invoice-automation-kit/)

**Turn a folder of mixed Chinese/English invoice texts into reconciled, deduplicated, base-currency books — one command, zero dependencies.**

Point it at invoice `.txt` / `.md` / `.csv` files (including PDF text layers) and get back an Excel-ready CSV, a monthly summary, a duplicate report, and a ledger reconciliation that locates every difference to a row. Built for freelancers, small businesses, and bookkeepers who need invoices reconciled before tax time — not another SaaS subscription.

```bash
pip install invoice-automation-kit
```

PyPI 发布后生效，当前可用本地构建 (the PyPI release is prepared and the name is verified available; until it lands, install from a local build: `git clone https://github.com/shaodi2026/invoice-automation-kit.git && cd invoice-automation-kit && pip install .`). Documentation: https://shaodi2026.github.io/invoice-automation-kit/

**v2.0.0** added multi-currency normalization with a configurable rate table, SHA-256 duplicate fingerprints with near-duplicate detection, batch reconciliation reports with ledger diffing, and a strict Excel CSV dialect. **v2.0.1** adds PyPI-ready packaging, a documentation site, six runnable examples, and a measured comparison with similar tools (below). Every v1 API and output file is unchanged; the v2 stages are opt-in flags.

## Quick start (3 steps)

```bash
pip install invoice-automation-kit   # or: pip install . from a clone (see above)
python -m invoice_automation_kit process sample_invoices --out out --today 2026-12-09
python -m invoice_automation_kit process sample_invoices --out out --today 2026-12-09 --rates examples/rates.json --ledger examples/ledger.csv --dedup-report --excel-csv
```

Step 2 writes `invoices.csv`, `monthly_summary.csv`, and `processing_log.jsonl`. Step 3 (v2) additionally normalizes amounts to CNY, writes `dedup_report.csv`/`.json`, `reconciliation_summary.csv`, `anomalies.csv`, `ledger_diffs.csv`, and `invoices_excel.csv`. Or run the full demo: `python3 examples/demo.py`. Working from a source checkout without installing? Prefix commands with `PYTHONPATH=src`.

## Features

| Area | What it does |
|---|---|
| Field extraction | Invoice number, date, vendor, tax ID, currency, subtotal, tax, total from Chinese + English label variants （发票号码 / Invoice No., 价税合计 / Total, 税号 / Tax ID …), anchored matching so `Tax` never matches inside `Tax ID` |
| Normalization | 7+ date formats (`2026-12-08`, `2026年12月8日`, `Dec 8, 2026`, `08.12.2026` …), thousand separators, ¥/$/€/£ symbols, accounting parentheses, Chinese uppercase amounts （壹万贰仟元整 → 12000) |
| Anomaly flags | Missing fields, negative/zero totals, tax > total, subtotal+tax mismatch, future/expired dates — stable machine-readable codes |
| Deduplication (v1) | Invoice number + vendor + total fingerprint; later copies flagged `DUPLICATE` and excluded from sums |
| Multi-currency (v2) | Configurable rate table (JSON file or dict; CNY/USD/EUR/JPY/GBP/HKD/AUD/CAD/INR/RUB built in), cross rates via base currency, amounts normalized to your accounting currency. A missing rate raises `MissingRateError` — never a silent 1.0 |
| Duplicate fingerprints (v2) | SHA-256 over invoice number + amount + date + seller tax ID, storable across batches. Exact-duplicate groups plus near duplicates (same seller + amount, dates within a window, different fingerprint) reported for human review, never auto-excluded |
| Reconciliation (v2) | Roll-ups by vendor, month, and currency with tax totals and effective tax rate; anomaly list; ledger CSV diffing (matched / amount mismatch with exact delta / missing on either side) located to the ledger line number |
| Excel CSV dialect (v2) | UTF-8 BOM, comma delimiter, RFC 4180 quoting, CRLF endings, spreadsheet formula-injection guard, optional base-currency columns. Opens in Excel with no mojibake |
| Exports | `invoices.csv`, `monthly_summary.csv`, `processing_log.jsonl` (v1) plus the v2 reports above; money is `Decimal`-exact to the cent |
| Zero dependencies | Python 3.11+ standard library only; 173 automated tests including brute-force oracle tests |

## Performance (本机实测 / measured locally)

`python3 benchmarks/bench.py` generates 10,000 synthetic invoices (mixed Chinese/English, 5 currencies, planted exact + near duplicates) and times every stage. Measured on the development machine (Python 3.12.3); your numbers will vary:

| Stage | Time | Throughput |
|---|---|---|
| `parse_text` ×10,000 | 3.175 s | 3,150 invoices/s |
| `validate_all` (incl. v1 dedup) | 0.041 s | 244,399 invoices/s |
| `normalize_batch` → CNY | 0.157 s | 63,775 invoices/s |
| `find_duplicates` (exact + near) | 0.514 s | 19,458 invoices/s |
| `build_reconciliation` (+5,000-row ledger) | 0.959 s | 10,424 invoices/s |
| `render_excel_csv` (with base columns) | 0.229 s | 43,661 invoices/s |
| **In-memory pipeline total** | **5.075 s** | **1,970 invoices/s** |
| `process_directory`, 2,000 files, all v2 stages on | 1.770 s | 1,130 invoices/s |

The duplicate scan is O(n) grouping + bucketed date comparison, and the randomized tests verify it finds exactly the pairs an O(n²) all-pairs scan finds.

## Demo

`python3 examples/demo.py` generates 8 sample invoices (normal CN/EN, exact duplicate, near duplicate, anomaly, missing fields, CSV export, Chinese-uppercase total), a rates file, and a ledger, then runs the full v2 pipeline. Its complete, verbatim output:

```text
Sample invoices written: 8 files
Reference date for date checks: 2026-12-09

Processed 8 file(s), found 9 invoice(s).
Grand total (duplicates excluded): 35386.00
Grand tax (duplicates excluded): 1396.00
Anomalies: 3 invoice(s) with issues, 1 duplicate(s).

Monthly summary (month | vendor | count | total | tax | anomalies):
  2026-11 | Beta Studio | 2 | 756.00 | 56.00 | 0
  2026-11 | 上海明州贸易有限公司 | 1 | 12000.00 | 0.00 | 0
  2026-11 | 杭州云帆科技有限公司 | 2 | 21200.00 | 1200.00 | 1
  2026-12 | Acme Cloud Services Inc. | 1 | 1080.00 | 80.00 | 0
  2027-01 | Gamma Consulting | 1 | 50.00 | 60.00 | 1
  unknown | Delta Design Co. | 1 | 300.00 | 0.00 | 1

Flagged invoices:
  044001900111 [03_cn_duplicate.txt]: DUPLICATE
  INV-FUTURE-7 [04_anomaly.txt]: TAX_EXCEEDS_TOTAL, AMOUNT_MISMATCH, FUTURE_DATE
  (no number) [05_missing_fields.txt]: MISSING_INVOICE_NUMBER, MISSING_DATE, MISSING_TAX_ID

--- v2: base-currency normalization (rates.json, base CNY) ---
  044001900111: 10600.00 CNY -> 10600.00 CNY (rate 1)
  INV-2026-0042: 1080.00 USD -> 7776.00 CNY (rate 7.20)
  INV-FUTURE-7: 50.00 USD -> 360.00 CNY (rate 7.20)
  (no number): 300.00 USD -> 2160.00 CNY (rate 7.20)
  INV-B1: 540.00 USD -> 3888.00 CNY (rate 7.20)
  INV-B2: 216.00 USD -> 1555.20 CNY (rate 7.20)
  044001900222: 12000.00 CNY -> 12000.00 CNY (rate 1)
  044001900118: 10600.00 CNY -> 10600.00 CNY (rate 1)
Grand total in CNY (duplicates excluded): 48939.20

--- v2: duplicate report (SHA-256 fingerprint) ---
Duplicate scan: 9 invoice(s), 1 exact duplicate(s) in 1 group(s), 2 near-duplicate pair(s) (window 3 day(s)).
  EXACT 97bdf0ee2ba1... canonical 044001900111 [01_cn_normal.txt]
        duplicate 044001900111 [03_cn_duplicate.txt]
  NEAR  044001900111 [01_cn_normal.txt] ~ 044001900118 [08_cn_neardup.txt] (same seller, same total, different invoice number, dates 1 day(s) apart; total 10600.00 CNY)
  NEAR  044001900111 [03_cn_duplicate.txt] ~ 044001900118 [08_cn_neardup.txt] (same seller, same total, different invoice number, dates 1 day(s) apart; total 10600.00 CNY)
  Weak fingerprints (<3 of 4 fields, review manually): (no number) [05_missing_fields.txt]

--- v2: reconciliation vs ledger ---
Reconciliation: 9 invoice(s), 1 duplicate(s), 3 with anomalies.
Tax roll-up: subtotal 21800.00, tax 1396.00, total 35386.00, effective rate 6.40%.
Base currency CNY: total 48939.20, tax 2611.20.
By vendor:
  Acme Cloud Services Inc.: 1 invoice(s), total 1080.00, tax 80.00 | base 7776.00
  Beta Studio: 2 invoice(s), total 756.00, tax 56.00 | base 5443.20
  Delta Design Co.: 1 invoice(s), total 300.00, tax 0.00 | base 2160.00
  Gamma Consulting: 1 invoice(s), total 50.00, tax 60.00 | base 360.00
  上海明州贸易有限公司: 1 invoice(s), total 12000.00, tax 0.00 | base 12000.00
  杭州云帆科技有限公司: 2 invoice(s), total 21200.00, tax 1200.00 | base 21200.00
By month:
  2026-11: 5 invoice(s), total 33956.00, tax 1256.00
  2026-12: 1 invoice(s), total 1080.00, tax 80.00
  2027-01: 1 invoice(s), total 50.00, tax 60.00
  unknown: 1 invoice(s), total 300.00, tax 0.00
By currency:
  CNY: 3 invoice(s), total 33200.00
  USD: 5 invoice(s), total 2186.00
Anomalies:
  044001900111 [03_cn_duplicate.txt]: DUPLICATE
  INV-FUTURE-7 [04_anomaly.txt]: TAX_EXCEEDS_TOTAL, AMOUNT_MISMATCH, FUTURE_DATE
  (no number) [05_missing_fields.txt]: MISSING_INVOICE_NUMBER, MISSING_DATE, MISSING_TAX_ID
Ledger: 4 matched, 1 amount mismatch(es) (delta -0.50), 4 missing in ledger, 1 missing in invoices.
  missing_in_ledger: 044001900111 at 03_cn_duplicate.txt (invoice 10600.00, ledger -, delta -)
  missing_in_ledger: INV-FUTURE-7 at 04_anomaly.txt (invoice 50.00, ledger -, delta -)
  missing_in_ledger: (no number) at 05_missing_fields.txt (invoice 300.00, ledger -, delta -)
  amount_mismatch: INV-B2 at ledger line 5 (invoice 216.00, ledger 216.50, delta -0.50)
  missing_in_ledger: 044001900118 at 08_cn_neardup.txt (invoice 10600.00, ledger -, delta -)
  missing_in_invoices: INV-GHOST at ledger line 7 (invoice -, ledger 999.00, delta -)

--- v2: Excel dialect check ---
invoices_excel.csv: BOM=True, CRLF=True, parseable=True, rows=9

--- invoices.csv ---
invoice_number,issue_date,vendor,tax_id,currency,subtotal,tax_amount,total,source_file,is_duplicate,issues
044001900111,2026-11-15,杭州云帆科技有限公司,91330106MA2KX12345,CNY,10000.00,600.00,10600.00,01_cn_normal.txt,no,
INV-2026-0042,2026-12-01,Acme Cloud Services Inc.,471234567,USD,1000.00,80.00,1080.00,02_en_normal.txt,no,
044001900111,2026-11-15,杭州云帆科技有限公司,91330106MA2KX12345,CNY,10000.00,600.00,10600.00,03_cn_duplicate.txt,yes,DUPLICATE
INV-FUTURE-7,2027-01-15,Gamma Consulting,997654321,USD,100.00,60.00,50.00,04_anomaly.txt,no,TAX_EXCEEDS_TOTAL;AMOUNT_MISMATCH;FUTURE_DATE
,,Delta Design Co.,,USD,,,300.00,05_missing_fields.txt,no,MISSING_INVOICE_NUMBER;MISSING_DATE;MISSING_TAX_ID
INV-B1,2026-11-02,Beta Studio,US123,USD,500.00,40.00,540.00,06_csv_export.csv,no,
INV-B2,2026-11-20,Beta Studio,US123,USD,200.00,16.00,216.00,06_csv_export.csv,no,
044001900222,2026-11-20,上海明州贸易有限公司,91310115MA1KABCDE1,CNY,,,12000.00,07_cn_uppercase.txt,no,
044001900118,2026-11-16,杭州云帆科技有限公司,91330106MA2KX12345,CNY,10000.00,600.00,10600.00,08_cn_neardup.txt,no,

--- monthly_summary.csv ---
month,vendor,invoice_count,total_amount,tax_amount,anomaly_count
2026-11,Beta Studio,2,756.00,56.00,0
2026-11,上海明州贸易有限公司,1,12000.00,0.00,0
2026-11,杭州云帆科技有限公司,2,21200.00,1200.00,1
2026-12,Acme Cloud Services Inc.,1,1080.00,80.00,0
2027-01,Gamma Consulting,1,50.00,60.00,1
unknown,Delta Design Co.,1,300.00,0.00,1

--- processing_log.jsonl ---
{"file": "01_cn_normal.txt", "status": "ok", "invoices_found": 1, "issues": [], "error": ""}
{"file": "02_en_normal.txt", "status": "ok", "invoices_found": 1, "issues": [], "error": ""}
{"file": "03_cn_duplicate.txt", "status": "ok", "invoices_found": 1, "issues": ["DUPLICATE"], "error": ""}
{"file": "04_anomaly.txt", "status": "ok", "invoices_found": 1, "issues": ["TAX_EXCEEDS_TOTAL", "AMOUNT_MISMATCH", "FUTURE_DATE"], "error": ""}
{"file": "05_missing_fields.txt", "status": "ok", "invoices_found": 1, "issues": ["MISSING_INVOICE_NUMBER", "MISSING_DATE", "MISSING_TAX_ID"], "error": ""}
{"file": "06_csv_export.csv", "status": "ok", "invoices_found": 2, "issues": [], "error": ""}
{"file": "07_cn_uppercase.txt", "status": "ok", "invoices_found": 1, "issues": [], "error": ""}
{"file": "08_cn_neardup.txt", "status": "ok", "invoices_found": 1, "issues": [], "error": ""}

--- dedup_report.csv ---
kind,fingerprint,invoice_number,source_file,canonical_invoice_number,canonical_source_file,total,currency,date_gap_days,reason
exact,97bdf0ee2ba1ba5e8adbbeb900ffaf6e60e3b9f6ec3f63355d67c10dc6c56c18,044001900111,03_cn_duplicate.txt,044001900111,01_cn_normal.txt,10600.00,CNY,,identical fingerprint (number+amount+date+tax id)
near,cb4c50460965f9a4d90ac81ef0d2cac91d6a2b165eaf8de786dccddd3962ff0b,044001900118,08_cn_neardup.txt,044001900111,01_cn_normal.txt,10600.00,CNY,1,"same seller, same total, different invoice number, dates 1 day(s) apart"
near,cb4c50460965f9a4d90ac81ef0d2cac91d6a2b165eaf8de786dccddd3962ff0b,044001900118,08_cn_neardup.txt,044001900111,03_cn_duplicate.txt,10600.00,CNY,1,"same seller, same total, different invoice number, dates 1 day(s) apart"

--- ledger_diffs.csv ---
kind,invoice_number,invoice_total,ledger_total,delta,invoice_source,ledger_line,detail
matched,044001900111,10600.00,10600.00,0.00,01_cn_normal.txt,2,
matched,INV-2026-0042,1080.00,1080.00,0.00,02_en_normal.txt,3,
missing_in_ledger,044001900111,10600.00,,,03_cn_duplicate.txt,0,no ledger row with this invoice number
missing_in_ledger,INV-FUTURE-7,50.00,,,04_anomaly.txt,0,no ledger row with this invoice number
missing_in_ledger,,300.00,,,05_missing_fields.txt,0,invoice has no number; cannot match a ledger row
matched,INV-B1,540.00,540.00,0.00,06_csv_export.csv,4,
amount_mismatch,INV-B2,216.00,216.50,-0.50,06_csv_export.csv,5,invoice total differs from ledger by -0.50
matched,044001900222,12000.00,12000.00,0.00,07_cn_uppercase.txt,6,
missing_in_ledger,044001900118,10600.00,,,08_cn_neardup.txt,0,no ledger row with this invoice number
missing_in_invoices,INV-GHOST,,999.00,,,7,ledger row has no matching invoice in the batch
```

## Library usage

```python
from datetime import date
from invoice_automation_kit import (
    RateTable, build_reconciliation, find_duplicates, parse_text,
    process_directory, validate_invoice,
)

invoice = parse_text(open("invoice.txt", encoding="utf-8").read())
print(invoice.invoice_number, invoice.total, invoice.currency)
print(validate_invoice(invoice, today=date(2026, 12, 9)))  # [] when clean
print(invoice.fingerprint_hash())  # v2 SHA-256 fingerprint

# v2: full pipeline with rates, ledger reconciliation and Excel CSV
result = process_directory(
    "invoices/", "out/", today=date(2026, 12, 9),
    rates="rates.json",            # or RateTable.from_dict({...})
    ledger_path="ledger.csv",
    dedup_report=True, excel_csv=True,
)
print(result.grand_total, result.anomaly_count, result.duplicate_count)
print(result.dedup_report.exact_duplicate_count, result.reconciliation.matched_count)
```

### Rates file

```json
{"base": "CNY", "rates": {"USD": "7.20", "EUR": "7.80", "JPY": "0.048", "GBP": "9.10"}}
```

Rates mean "1 unit of the currency = X units of base". A flat `{"USD": "7.20"}` object also works (base defaults to CNY). Built-in rates are an illustrative snapshot for demos; load your accounting source's table for real books. Converting with a currency that has no rate raises `MissingRateError` naming the currency — by design.

### Ledger CSV

A header row plus one row per entry. Recognized columns (Chinese aliases work too): `invoice_number` / 发票号码， `total` / 价税合计， optionally `currency`, `vendor`, `issue_date`. Matching is one-to-one in order by invoice number, so a duplicated number on either side surfaces as an unmatched row instead of a false match. See `examples/ledger.csv`.

## CLI reference

```
python -m invoice_automation_kit process <dir> --out <dir> [options]
  --recursive            descend into subdirectories
  --today YYYY-MM-DD     reference date for future/expired checks
  --max-age-days N       expired threshold (default 1825)
  --rates FILE           rates JSON; enables base-currency normalization (v2)
  --base-currency CODE   base currency (default CNY with built-in rates)
  --ledger FILE          ledger CSV to reconcile against (v2)
  --dedup-report         also write dedup_report.csv/.json (v2)
  --near-window-days N   near-duplicate date window (default 3)
  --reconcile            also write reconciliation CSVs (v2)
  --excel-csv            also write invoices_excel.csv, strict Excel dialect (v2)
```

### PDFs

This package parses **text-layer** content only and has no PDF dependency. Extract text first, then process the `.txt` files: `pdftotext -layout invoice.pdf invoice.txt`. Scanned invoices need OCR before this step (see Limitations).

## Extracted fields and label variants

Matching is anchored to the start of a line, longest label first, so short labels cannot match inside longer words (`Tax` never matches `Tax ID`, `Total` never matches `Subtotal`). Fields that share a line （销售方：X 纳税人识别号：Y) are picked up by a separator-based fallback pass.

| Field | Chinese labels | English labels |
|---|---|---|
| `invoice_number` | 发票号码、发票编号、发票号、票据号码 | Invoice Number, Invoice No., Invoice #, Inv No, Bill No. |
| `issue_date` | 开票日期、发票日期、开具日期、日期 | Issue Date, Invoice Date, Date of Issue, Date |
| `vendor` | 销售方名称、供应商名称、销售方、供应商、卖方、开票方、收款方 | Vendor Name, Supplier Name, Vendor, Supplier, Seller, Issued By, From |
| `tax_id` | 纳税人识别号、统一社会信用代码、税号 | Tax ID, Tax No., VAT ID, VAT No., TIN, Taxpayer ID |
| `total` | 价税合计（小写）、价税合计、合计金额、应付金额、总金额、应付总计、总计 | Grand Total, Total Amount, Amount Due, Total Due, Balance Due, Total |
| `subtotal` | 不含税金额、金额（不含税）、税前金额、小计 | Subtotal, Sub-total, Net Amount, Amount Excl. Tax |
| `tax_amount` | 税额合计、税额、税金 | Tax Amount, VAT Amount, Tax, VAT |
| `currency` | 币种、货币 | Currency |
| Chinese uppercase total | 价税合计（大写）、金额大写、大写金额、人民币大写 | Amount in Words |

CSV files with a recognizable header row yield one invoice per data row. Markdown/text files may contain several invoices separated by a line of `---`, `===`, or `***`.

## Anomaly rules

| Code | Rule |
|---|---|
| `MISSING_INVOICE_NUMBER` / `MISSING_DATE` / `MISSING_VENDOR` / `MISSING_TOTAL` / `MISSING_TAX_ID` | Field could not be extracted |
| `NEGATIVE_TOTAL` / `ZERO_TOTAL` | Total is below / equal to zero |
| `NEGATIVE_TAX` / `NEGATIVE_SUBTOTAL` | Tax or subtotal is below zero |
| `TAX_EXCEEDS_TOTAL` | Tax amount is greater than the total |
| `AMOUNT_MISMATCH` | subtotal + tax differs from total by more than 0.02 |
| `FUTURE_DATE` | Issue date is after the reference date |
| `EXPIRED_DATE` | Issue date is older than `--max-age-days` (default 1825) |
| `DUPLICATE` | Same invoice number + vendor + total seen earlier in the batch (v1 rule; v2 fingerprint report is separate) |

Invoices without an invoice number are never marked duplicate by the v1 rule — a vendor/amount match alone is too weak to call. The v2 report lists such invoices as weak fingerprints for manual review instead.

## 与同类工具对比 / Comparison with similar tools

Measured, not marketing. On 2026-12-10 we ran this kit and
[invoice2data](https://pypi.org/project/invoice2data/) 1.2.1 over the
**same 1,000 synthetic invoices** (500 English layout + 500 Chinese
layout, seed 42, 50 planted exact duplicates) on the development
machine (Python 3.12.3; timings are the median of 5 runs on a shared
CPU and vary run to run). Reproduce it with
`benchmarks/compare_invoice2data.py` (invoice2data is installed only
for the comparison; it is not a dependency of this package).

### Head-to-head: field extraction on identical text files

| Metric (1,000 invoices) | invoice-automation-kit 2.0.1 | invoice2data 1.2.1 |
|---|---|---|
| Invoice number accuracy | 1000/1000 | 1000/1000 |
| Date accuracy | 1000/1000 | 1000/1000 |
| Total accuracy | 1000/1000 | 1000/1000 |
| Vendor accuracy | 1000/1000 | not extracted per invoice (the template's `issuer` is a per-layout constant by design) |
| Fields per invoice | 8 (number, date, vendor, tax ID, currency, subtotal, tax, total) + anomaly codes | 3 extracted (number, date, amount) + template constants |
| Extraction time | 0.37 s (parse) | **0.16 s** |
| Validate + dedup + reconcile | 0.40 s total pipeline; all 50 planted duplicates found | not provided |
| Setup for these layouts | none (generic label rules) | 2 hand-written templates (one per layout — its intended workflow; it ships 200 issuer templates) |
| With only bundled templates, unseen layouts | n/a | 0/40 matched (expected: a template per issuer layout is required) |
| Runtime dependencies | **0** | 5 (click, python-dateutil, PyYAML, regex, tzdata) |

invoice2data is faster at pure extraction — it does less per invoice.
On its home turf the gap closes: with 500 generated PDFs, invoice2data
(pdftotext backend) took ≈11.0 s and this kit (`pdftotext` + parse)
≈10.8 s, both 500/500 on number and total; both are dominated by the
`pdftotext` subprocess. Where invoice2data is genuinely stronger:
direct PDF/image input with many backends (pdfminer, OCR extras,
opt-in AI fallback), line-item table parsing, and 200 ready-made
issuer templates. If your invoices are PDFs from known issuers and you
need line items, use it — or chain it upstream of this kit's
validation, dedup, currency, and reconciliation stages.

### Feature coverage

| Capability | invoice-automation-kit | invoice2data 1.2.1 | Invoice-Downloader | invoice-parser 0.0.6 |
|---|---|---|---|---|
| Input | invoice text (.txt/.md/.csv, PDF text layer via pdftotext) | PDF/image via pluggable backends incl. OCR extras | QQ/163 mailbox (IMAP) PDF/OFD/XML attachments | PDF (pdfplumber/pypdf) |
| Extraction model | generic CN+EN label rules, zero setup | regex template per issuer layout | GLM OCR/vision (API key; images sent to the provider when enabled) | LLM-based (dreamai/langchain) |
| Chinese labels & uppercase amounts | yes | via custom template | yes (OCR) | model-dependent |
| Line items | no | yes | summary-level | model-dependent |
| Anomaly validation codes | yes | no | low-confidence flagging for review | no |
| Duplicate detection | SHA-256 fingerprints + near duplicates | no | archiving/dedup at file level (per its README) | no |
| Multi-currency normalization | yes (rate table, Decimal) | currency field only | no | no |
| Ledger reconciliation | yes (row-located diffs) | no | Excel reimbursement summary | no |
| Excel-dialect CSV (BOM/CRLF/formula guard) | yes | CSV output (plain) | Excel summary | no |
| Runtime dependencies | 0 | 5 core (+ optional OCR/AI extras) | desktop app (Windows/macOS) + GLM key | LLM stack (dreamai, langchain-ray, einops, …) |
| License | MIT | MIT | Apache-2.0 | see PyPI page |

Sources, accessed 2026-12-10: invoice2data measured locally (PyPI
1.2.1, MIT, 200 bundled templates counted in the installed package);
[Invoice-Downloader](https://github.com/EthanYoQ/Invoice-Downloader)
from its GitHub README (InvoiceFlowAI: IMAP collection from QQ/163
mail, GLM-4.5V/GLM-OCR extraction, Excel reimbursement summary,
Windows/macOS desktop, ~567 stars as of 2026-12-04) — it solves the
adjacent collection problem and needs a mailbox plus a GLM API key, so
it was compared on documented features rather than run head-to-head;
[invoice-parser](https://pypi.org/project/invoice-parser/) 0.0.6 from
PyPI metadata (LLM-based, last upload 2023-08-23) — not run locally
because it requires LLM credentials and its output is not
deterministic, so a like-for-like offline benchmark does not apply.

### Where the alternatives fit better

- **Scanned invoices / image PDFs:** use an OCR tool first
  (invoice2data's OCR backends, Invoice-Downloader, or Tesseract),
  then feed the text here for validation and reconciliation.
- **Known-issuer PDFs with line items:** invoice2data's templates and
  table parsing are built for that.
- **Mailbox collection:** Invoice-Downloader fetches e-invoices from
  QQ/163 mailboxes; this kit starts once the files are on disk.
- **vs. OCR SaaS / LLM extraction:** deterministic rules + `Decimal`
  arithmetic mean the same input always yields the same output, money
  math is exact to the cent, and 173 tests (including brute-force
  oracle tests) pin the behavior down. No API keys, no per-call cost,
  no hallucinated totals — and your invoices never leave the machine.

## Use it to deliver client work

- **Expense-cleanup jobs:** run a client's folder of invoice exports through the CLI, hand back `invoices_excel.csv` plus the anomaly and ledger-diff reports as your review sheet, and bill for the reconciliation rather than the typing. It fits naturally as the engine behind a Fiverr data-cleaning / Excel-automation service.
- **Template packs:** bundle the reconciliation outputs with your own spreadsheet templates (e.g. a Gumroad bookkeeping kit) so buyers get extraction + reporting, not just blank tables.
- **Monthly bookkeeping routine:** drop each month's invoice texts into a folder, run one command with `--rates` and `--ledger`, and archive the CSVs + JSONL log as the audit trail. Every run is reproducible.

## Limitations

- **Text-layer invoices only.** Scanned images and image-only PDFs must go through OCR (e.g. Tesseract) or a text extractor such as `pdftotext` first; this package intentionally ships no OCR/PDF engine.
- **Label-based extraction.** Invoices that print amounts without labels (bare tables with no headers) may miss fields; such invoices surface as `MISSING_*` flags rather than wrong numbers.
- **Ambiguous dates follow fixed conventions:** dotted dates are `DD.MM.YYYY`, slash dates with the year last are `MM/DD/YYYY`, and year-first dates are always year-month-day.
- **Rates are yours to maintain.** Built-in rates are an illustrative snapshot, not live market data; conversions use the table you supply, and a missing rate is an error, not a guess.
- **Chinese uppercase parsing is intentionally simple:** it covers 零壹贰叁肆伍陆柒捌玖， 拾佰仟， 万亿， and 角/分， which handles typical invoice totals but is not a general Chinese numeral engine.
- **Near duplicates need human review.** The v2 report flags same-seller/same-amount pairs inside a date window; only exact fingerprint matches are safe to auto-exclude.
- Duplicate detection (v1 rule) requires an invoice number (see Anomaly rules).

## Documentation

Full documentation lives at https://shaodi2026.github.io/invoice-automation-kit/
(quick start, API reference, runnable examples with verified output, FAQ);
the source is in [`docs/`](docs/) and deploys via the GitHub Pages workflow
in `ci/pages.yml`. Release history: [CHANGELOG.md](CHANGELOG.md) ·
[RELEASE-NOTES.md](RELEASE-NOTES.md) · [CONTRIBUTING.md](CONTRIBUTING.md).

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v   # 173 tests
python3 benchmarks/bench.py                               # 10,000-invoice benchmark
python3 benchmarks/compare_invoice2data.py                # comparison vs invoice2data (needs it installed)
python3 examples/demo.py                                  # full v2 demo
python3 docs/build_docs.py && python3 docs/check_links.py # regenerate + verify docs
python -m build                                           # sdist + wheel into dist/
```

The suite covers normalization, parsing, validation, reporting, currency conversion, deduplication, reconciliation, the Excel dialect, and randomized tests that check the fast implementations against brute-force oracles (O(n²) duplicate scan, naive accumulation, direct Decimal arithmetic).

## License

MIT — see [LICENSE](LICENSE).

## FAQ

### How can I automate invoice processing with Python?

Run invoice-automation-kit on a folder of invoice text exports: `python3 -m invoice_automation_kit process sample_invoices --out out`. It extracts the key fields from each file, validates them, and writes an Excel-ready CSV plus a monthly summary and a per-file processing log. No third-party packages are needed — Python 3.11+ standard library only.

### Does it handle Chinese invoices （发票）?

Yes. The extraction rules cover Chinese labels such as 发票号码 (invoice number), 价税合计 (total), and 税号 (tax ID), Chinese date formats like 2026年12月8日， and simple Chinese uppercase amounts （壹万贰仟元整 → 12000), alongside English variants. Chinese vendor names survive the Excel export intact thanks to the UTF-8 BOM dialect.

### How do I convert invoices in USD/EUR/JPY to my home currency?

Pass a rates file: `--rates rates.json` (see `examples/rates.json`), or build a `RateTable` in code. Every amount is normalized to the base currency with `Decimal` arithmetic, cross rates are derived through the base, and the Excel export gains base-currency columns. If a currency has no rate, the run stops with `MissingRateError` naming it — add the rate and rerun; amounts are never silently treated as already converted.

### How are duplicate invoices handled?

Two layers. The v1 rule flags later copies of the same invoice number + vendor + total as `DUPLICATE` and excludes them from money sums. The v2 report (`--dedup-report`) computes a SHA-256 fingerprint from invoice number + amount + date + seller tax ID, groups exact duplicates, and also lists near duplicates — same seller and amount within a few days under a different fingerprint, e.g. an invoice re-issued with a new number. Near duplicates are reported for review, not auto-excluded.

### How do I reconcile a batch against my accounting ledger?

Export your ledger as CSV with at least an invoice-number and a total column, then pass `--ledger ledger.csv`. You get matched counts, amount mismatches with the exact delta and the ledger line number to open, invoices missing from the ledger, and ledger rows with no invoice — in `ledger_diffs.csv`, plus vendor/month/currency roll-ups and a tax summary in `reconciliation_summary.csv`.

### What if an invoice has errors, like tax exceeding the total?

It is flagged with a stable machine-readable anomaly code (missing field, negative or zero total, tax exceeding total, subtotal + tax mismatch, future or expired date), listed in `anomalies.csv` and the processing log, and counted in the summaries instead of being silently summed.

### Why does the Excel CSV start with a BOM and quote some cells?

The BOM (`EF BB BF`) is how Excel on Windows detects UTF-8; without it, Chinese vendor names open as mojibake. Quoting follows RFC 4180 (commas/newlines inside quotes, embedded quotes doubled), line endings are CRLF, and cells starting with `=`, `+`, `-`, or `@` are prefixed with a single quote so a vendor name can never execute as a spreadsheet formula.

---

*Need this adapted to your files and rules, or done for you? Custom service: [Data Cleaning — Excel/CSV to analysis-ready files](https://www.fiverr.com/dishaodev/clean-your-messy-excel-or-csv-data-and-return-a-tidy-analysis-ready-file) (from $30). Related open-source tools: [expense-tracker-pro](https://github.com/shaodi2026/expense-tracker-pro), [data-quality-checker](https://github.com/shaodi2026/data-quality-checker), [spreadsheet-automation-pro](https://github.com/shaodi2026/spreadsheet-automation-pro).*

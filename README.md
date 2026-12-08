# invoice-automation-kit

[![Tests](https://github.com/xx6708603-sys/invoice-automation-kit/actions/workflows/tests.yml/badge.svg)](https://github.com/xx6708603-sys/invoice-automation-kit/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

Batch-parse invoice texts into clean, validated expense data — with zero
third-party dependencies. Point it at a folder of invoice `.txt`, `.md` or
`.csv` files and get back an Excel-ready CSV, a monthly summary, and a
per-file processing log, with duplicates and amount anomalies flagged
instead of silently summed.

Built for freelancers, small businesses, and bookkeepers who receive
invoices as text exports (or PDF text layers) in mixed Chinese and English
formats and need them reconciled before tax time — not another SaaS
subscription.

## Features

- **Field extraction rule engine** — invoice number, issue date, vendor,
  tax ID, currency, subtotal, tax amount, and total, matched against
  Chinese and English label variants （发票号码 / Invoice No., 价税合计 /
  Total, 税号 / Tax ID, and more).
- **Normalization** — many date formats (`2026-12-08`, `2026/12/8`,
  `2026年12月8日`, `Dec 8, 2026`, `08.12.2026`, `12/08/2026`, `20261208`)
  and amounts with thousand separators, currency symbols (¥/$/€/£),
  accounting parentheses, and simple Chinese uppercase amounts
  （壹万贰仟元整 → 12000).
- **Deduplication** — invoice number + vendor + total fingerprint; later
  copies are flagged `DUPLICATE` and excluded from money sums.
- **Anomaly flags** — missing fields, negative or zero totals, tax
  exceeding the total, subtotal + tax not adding up, future dates, and
  expired dates, each with a stable machine-readable code.
- **Exports** — `invoices.csv` and `monthly_summary.csv` in Excel-friendly
  `utf-8-sig`, plus `processing_log.jsonl` recording every file's result.
- **Zero dependencies** — Python 3.11+ standard library only. Money is
  handled with `Decimal`, so tax arithmetic is exact to the cent.

## Installation

```bash
git clone <this-repo>
cd invoice-automation-kit
pip install .
```

Or run without installing, from the repository root:

```bash
PYTHONPATH=src python -m invoice_automation_kit --help
```

## Quick start

The repository ships with sample invoices (normal, duplicate, anomalous,
missing-field, CSV export, and Chinese-uppercase cases):

```bash
python -m invoice_automation_kit process sample_invoices --out out --today 2026-12-09
```

This writes three files into `out/`:

| File | Contents |
|---|---|
| `invoices.csv` | One row per invoice: number, date, vendor, tax ID, currency, subtotal, tax, total, source file, duplicate flag, issue codes |
| `monthly_summary.csv` | Per month + vendor: invoice count, total amount, tax amount, anomaly count (duplicates excluded from sums) |
| `processing_log.jsonl` | One JSON record per input file: status, invoices found, issue codes, error |

CLI options: `--recursive` to descend into subdirectories, `--today
YYYY-MM-DD` to set the reference date for future/expired checks (defaults
to today), and `--max-age-days N` to change the expired threshold
(default 1825 days).

### PDFs

This package parses **text-layer** content only and has no PDF dependency.
Extract text from a PDF first with an external tool, then process the
resulting `.txt` files:

```bash
pdftotext -layout invoice.pdf invoice.txt
python -m invoice_automation_kit process ./invoice-texts --out out
```

Scanned invoices need OCR before this step (see Limitations).

## Demo

`examples/demo.py` generates the sample invoices in a temporary folder and
runs the full pipeline. Its complete output:

```bash
python examples/demo.py
```

```text
Sample invoices written: 7 files
Reference date for date checks: 2026-12-09

Processed 7 file(s), found 8 invoice(s).
Grand total (duplicates excluded): 24786.00
Grand tax (duplicates excluded): 796.00
Anomalies: 3 invoice(s) with issues, 1 duplicate(s).

Monthly summary (month | vendor | count | total | tax | anomalies):
  2026-11 | Beta Studio | 2 | 756.00 | 56.00 | 0
  2026-11 | 上海明州贸易有限公司 | 1 | 12000.00 | 0.00 | 0
  2026-11 | 杭州云帆科技有限公司 | 1 | 10600.00 | 600.00 | 1
  2026-12 | Acme Cloud Services Inc. | 1 | 1080.00 | 80.00 | 0
  2027-01 | Gamma Consulting | 1 | 50.00 | 60.00 | 1
  unknown | Delta Design Co. | 1 | 300.00 | 0.00 | 1

Flagged invoices:
  044001900111 [03_cn_duplicate.txt]: DUPLICATE
  INV-FUTURE-7 [04_anomaly.txt]: TAX_EXCEEDS_TOTAL, AMOUNT_MISMATCH, FUTURE_DATE
  (no number) [05_missing_fields.txt]: MISSING_INVOICE_NUMBER, MISSING_DATE, MISSING_TAX_ID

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

--- monthly_summary.csv ---
month,vendor,invoice_count,total_amount,tax_amount,anomaly_count
2026-11,Beta Studio,2,756.00,56.00,0
2026-11,上海明州贸易有限公司,1,12000.00,0.00,0
2026-11,杭州云帆科技有限公司,1,10600.00,600.00,1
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
```

## Library usage

```python
from datetime import date
from invoice_automation_kit import parse_text, process_directory, validate_invoice

invoice = parse_text(open("invoice.txt", encoding="utf-8").read())
print(invoice.invoice_number, invoice.total, invoice.currency)
print(validate_invoice(invoice, today=date(2026, 12, 9)))  # [] when clean

result = process_directory("invoices/", "out/", today=date(2026, 12, 9))
print(result.grand_total, result.anomaly_count, result.duplicate_count)
```

## Extracted fields and label variants

Matching is anchored to the start of a line, longest label first, so short
labels cannot match inside longer words (`Tax` never matches `Tax ID`,
`Total` never matches `Subtotal`). Fields that share a line
（销售方：X 纳税人识别号：Y) are picked up by a separator-based fallback pass.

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

CSV files with a recognizable header row (any of the labels above) yield
one invoice per data row. Markdown/text files may contain several
invoices separated by a line of `---`, `===`, or `***`.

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
| `DUPLICATE` | Same invoice number + vendor + total seen earlier in the batch |

Invoices without an invoice number are never marked duplicate — a
vendor/amount match alone is too weak to call.

## Use it to deliver client work

- **Use it to deliver expense-cleanup jobs**: run a client's folder of
  invoice exports through the CLI, hand back `invoices.csv` plus the
  anomaly list as your review sheet, and bill for the reconciliation
  rather than the typing. It fits naturally as the engine behind a
  Fiverr data-cleaning / Excel-automation service.
- **Use it to power a template pack**: bundle the monthly summary output
  with your own spreadsheet templates (e.g. a Gumroad bookkeeping kit)
  so buyers get extraction + reporting, not just blank tables.
- **Use it in a monthly bookkeeping routine**: drop each month's invoice
  texts into a folder, run one command, and archive the CSV + log as the
  audit trail. The JSONL log makes every run reproducible.

## Limitations

- **Text-layer invoices only.** Scanned images and image-only PDFs must
  go through OCR (e.g. Tesseract) or a text extractor such as
  `pdftotext` first; this package intentionally ships no OCR/PDF engine.
- **Label-based extraction.** Invoices that print amounts without labels
  (bare tables with no headers) may miss fields; such invoices surface as
  `MISSING_*` flags rather than wrong numbers.
- **Ambiguous dates follow fixed conventions**: dotted dates are
  `DD.MM.YYYY`, slash dates with the year last are `MM/DD/YYYY`, and
  year-first dates are always year-month-day.
- **No currency conversion.** Sums are arithmetic; if a batch mixes
  currencies, read totals per vendor/currency group rather than as one
  converted figure.
- **Chinese uppercase parsing is intentionally simple**: it covers
  零壹贰叁肆伍陆柒捌玖， 拾佰仟， 万亿， and 角/分， which handles typical
  invoice totals but is not a general Chinese numeral engine.
- Duplicate detection requires an invoice number (see Anomaly rules).

## Roadmap

- Optional OCR adapter hooks (Tesseract / cloud OCR) feeding the same
  parser.
- More locales and label packs (German/French/Japanese invoice terms).
- Currency conversion via a user-supplied rates file.
- Vendor alias merging (same supplier, slightly different names).
- Direct `.xlsx` writer alongside CSV.
- Email-inbox ingestion for invoices that arrive as attachments.

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The suite covers normalization, parsing, validation, reporting, and
randomized ground-truth tests that generate invoices with known field
values and verify the parser recovers them exactly.

## License

MIT — see [LICENSE](LICENSE).


## FAQ
### How can I automate invoice processing with Python?

Run invoice-automation-kit on a folder of invoice text exports: `python -m invoice_automation_kit process sample_invoices --out out`. It extracts the key fields from each file, validates them, and writes an Excel-ready CSV plus a monthly summary and a per-file processing log. No third-party packages are needed — Python 3.11+ standard library only.
### Does it handle Chinese invoices (发票)?

Yes. The extraction rules cover Chinese labels such as 发票号码 (invoice number), 价税合计 (total), and 税号 (tax ID), Chinese date formats like 2026年12月8日, and simple Chinese uppercase amounts (壹万贰仟元整 → 12000), alongside English variants.
### How are duplicate invoices handled?

Each invoice gets a fingerprint of invoice number + vendor + total. Later copies are flagged DUPLICATE and excluded from money sums, so the same invoice submitted twice is never counted twice.
### What if an invoice has errors, like tax exceeding the total?

It is flagged with a stable machine-readable anomaly code (missing field, negative or zero total, tax exceeding total, subtotal + tax mismatch, future or expired date) and listed in the processing log instead of being silently summed.
---

*Need this adapted to your files and rules, or done for you? Custom service: [Data Cleaning — Excel/CSV to analysis-ready files](https://www.fiverr.com/dishaodev/clean-your-messy-excel-or-csv-data-and-return-a-tidy-analysis-ready-file) (from $30). Related open-source tools: [expense-tracker-pro](https://github.com/xx6708603-sys/expense-tracker-pro), [data-quality-checker](https://github.com/xx6708603-sys/data-quality-checker), [spreadsheet-automation-pro](https://github.com/xx6708603-sys/spreadsheet-automation-pro).*

"""invoice-automation-kit: batch invoice text parsing, dedup, reconciliation.

v2 adds multi-currency normalization with a configurable rate table,
SHA-256 duplicate fingerprints with near-duplicate detection, batch
reconciliation reports (vendor/month/currency roll-ups, tax summary,
ledger diffing down to the row), and a strict Excel CSV dialect.
All v1 APIs keep their signatures and behavior.
"""

from .currency import (
    DEFAULT_RATES,
    SUPPORTED_CURRENCIES,
    CurrencyConfigError,
    MissingRateError,
    NormalizedAmounts,
    RateTable,
    convert_amount,
    grand_total_base,
    load_rates,
    normalize_batch,
    normalize_invoice,
    save_rates,
)
from .dedup import (
    DedupReport,
    DuplicateGroup,
    NearDuplicatePair,
    apply_exact_duplicates,
    find_duplicates,
    fingerprint_parts,
    fingerprint_string,
    format_dedup_report,
    invoice_fingerprint,
    is_near_duplicate,
    write_dedup_report_csv,
    write_dedup_report_json,
)
from .excel_csv import (
    check_excel_dialect,
    guard_cell,
    has_bom,
    read_excel_csv,
    render_excel_csv,
    write_excel_csv,
    write_rows_excel_csv,
)
from .models import FileLogEntry, Invoice, ProcessResult
from .normalize import parse_amount, parse_chinese_amount, parse_date
from .parser import parse_file, parse_text
from .reconcile import (
    AnomalyEntry,
    GroupSummary,
    LedgerDiff,
    LedgerFormatError,
    LedgerRow,
    ReconciliationReport,
    TaxSummary,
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
from .report import monthly_summary, process_directory, write_csv
from .validate import mark_duplicates, validate_all, validate_invoice

__version__ = "2.0.1"

__all__ = [
    # v1 API (unchanged)
    "FileLogEntry",
    "Invoice",
    "ProcessResult",
    "mark_duplicates",
    "monthly_summary",
    "parse_amount",
    "parse_chinese_amount",
    "parse_date",
    "parse_file",
    "parse_text",
    "process_directory",
    "validate_all",
    "validate_invoice",
    "write_csv",
    # v2: currency
    "DEFAULT_RATES",
    "SUPPORTED_CURRENCIES",
    "CurrencyConfigError",
    "MissingRateError",
    "NormalizedAmounts",
    "RateTable",
    "convert_amount",
    "grand_total_base",
    "load_rates",
    "normalize_batch",
    "normalize_invoice",
    "save_rates",
    # v2: dedup
    "DedupReport",
    "DuplicateGroup",
    "NearDuplicatePair",
    "apply_exact_duplicates",
    "find_duplicates",
    "fingerprint_parts",
    "fingerprint_string",
    "format_dedup_report",
    "invoice_fingerprint",
    "is_near_duplicate",
    "write_dedup_report_csv",
    "write_dedup_report_json",
    # v2: reconcile
    "AnomalyEntry",
    "GroupSummary",
    "LedgerDiff",
    "LedgerFormatError",
    "LedgerRow",
    "ReconciliationReport",
    "TaxSummary",
    "anomaly_list",
    "build_reconciliation",
    "format_reconciliation",
    "read_ledger",
    "reconcile_ledger",
    "summarize_by_currency",
    "summarize_by_month",
    "summarize_by_vendor",
    "summarize_by_vendor_month",
    "tax_summary",
    "write_reconciliation_csvs",
    # v2: Excel CSV dialect
    "check_excel_dialect",
    "guard_cell",
    "has_bom",
    "read_excel_csv",
    "render_excel_csv",
    "write_excel_csv",
    "write_rows_excel_csv",
    "__version__",
]

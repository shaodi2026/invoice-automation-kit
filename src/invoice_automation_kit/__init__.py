"""invoice-automation-kit: batch invoice text parsing and reporting."""

from .models import FileLogEntry, Invoice, ProcessResult
from .normalize import parse_amount, parse_chinese_amount, parse_date
from .parser import parse_file, parse_text
from .report import monthly_summary, process_directory, write_csv
from .validate import mark_duplicates, validate_all, validate_invoice

__version__ = "0.1.0"

__all__ = [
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
    "__version__",
]

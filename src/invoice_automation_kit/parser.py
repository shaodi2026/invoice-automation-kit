"""Rule-based field extraction from invoice text.

Input is *text-layer* invoice content: .txt/.md files, .csv exports, or
text extracted from a PDF with an external tool such as ``pdftotext``.
Scanned images need OCR first; this package deliberately has no OCR or
PDF dependency.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Optional

from .models import Invoice
from .normalize import (
    detect_currency,
    normalize_currency,
    normalize_invoice_number,
    normalize_tax_id,
    normalize_vendor,
    parse_amount,
    parse_chinese_amount,
    parse_date,
)

# Field -> label variants, longest first so 价税合计 wins over 合计 and
# "Total Amount" wins over "Total". Matching is case-insensitive for
# English labels.
LABELS: dict[str, list[str]] = {
    "invoice_number": [
        "发票号码", "发票编号", "发票号", "票据号码",
        "Invoice Number", "Invoice No.", "Invoice No", "Invoice #",
        "Inv. No.", "Inv No", "Bill No.",
    ],
    "issue_date": [
        "开票日期", "发票日期", "开具日期", "日期",
        "Issue Date", "Invoice Date", "Date of Issue", "Date",
    ],
    "vendor": [
        "销售方名称", "供应商名称", "销售方", "供应商", "卖方", "开票方", "收款方",
        "Vendor Name", "Supplier Name", "Vendor", "Supplier", "Seller",
        "Issued By", "From",
    ],
    "tax_id": [
        "纳税人识别号", "统一社会信用代码", "税号",
        "Tax ID", "Tax No.", "Tax No", "VAT ID", "VAT No.", "TIN",
        "Taxpayer ID",
    ],
    "total": [
        "价税合计（小写）", "价税合计(小写)", "价税合计", "合计金额", "应付金额",
        "总金额", "应付总计", "总计",
        "Grand Total", "Total Amount", "Amount Due", "Total Due",
        "Balance Due", "Total",
    ],
    "subtotal": [
        "不含税金额", "金额（不含税）", "金额(不含税)", "税前金额", "小计",
        "Subtotal", "Sub-total", "Net Amount", "Amount Excl. Tax",
        "Amount (excl. tax)",
    ],
    "tax_amount": [
        "税额合计", "税额", "税金",
        "Tax Amount", "VAT Amount", "Tax", "VAT",
    ],
    "currency": [
        "币种", "货币", "Currency",
    ],
    "chinese_amount": [
        "价税合计（大写）", "价税合计(大写)", "金额大写", "大写金额", "人民币大写",
        "Amount in Words",
    ],
}

# All (field, label) pairs, longest label first. Matching is anchored at
# the start of a line so short labels cannot match inside longer words
# ("Tax" must not match "Tax ID", "Total" must not match "Subtotal",
# "TIN" must not match "Consulting").
_ALL_LABELS: list[tuple[str, str]] = sorted(
    ((field, label) for field, labels in LABELS.items() for label in labels),
    key=lambda pair: len(pair[1]),
    reverse=True,
)

_ANCHORED_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = []
for _field, _label in _ALL_LABELS:
    _ANCHORED_PATTERNS.append((
        _field,
        _label,
        re.compile(
            rf"^[\s\*\#\>\-\|\u2022\u00b7]*{re.escape(_label)}"
            rf"(?=$|[\s\*\|\:\uff1a\=\uff08\(])[\s\*]*[\:\uff1a\=\|]?\s*(.+)$",
            re.IGNORECASE,
        ),
    ))

# Fallback for fields sharing a line ("销售方：X 纳税人识别号：Y"): the label
# must be preceded by a non-letter and followed by an explicit separator.
_FALLBACK_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = []
for _field, _label in _ALL_LABELS:
    _FALLBACK_PATTERNS.append((
        _field,
        _label,
        re.compile(
            rf"(?<![A-Za-z]){re.escape(_label)}\s*[\:\uff1a\=]\s*([^\n]+)",
            re.IGNORECASE,
        ),
    ))

_SEPARATOR_RE = re.compile(r"^\s*(?:-{3,}|={3,}|\*{3,})\s*$", re.MULTILINE)


def _clean_value(value: str) -> str:
    """Trim markdown noise and trailing table pipes from a raw value."""
    value = value.strip().strip("|").strip()
    value = value.strip("*#`> ").strip()
    # Markdown table cells: "value |" already handled; cut at next pipe.
    if "|" in value:
        value = value.split("|")[0].strip()
    return value


def _truncate_at_next_label(value: str) -> str:
    """Cut a fallback value where the next field label begins."""
    cut = len(value)
    for _field, _label, pattern in _FALLBACK_PATTERNS:
        m = pattern.search(value)
        if m and m.start() < cut:
            cut = m.start()
    return value[:cut].strip()


def extract_fields(text: str) -> dict[str, str]:
    """Extract raw ``field -> value`` strings from invoice text.

    Primary pass: one anchored label per line, longest label wins.
    Fallback pass: labels with explicit separators anywhere in a line,
    for fields the primary pass missed.
    """
    fields: dict[str, str] = {}
    for line in text.splitlines():
        for field, _label, pattern in _ANCHORED_PATTERNS:
            m = pattern.match(line)
            if m:
                value = _clean_value(m.group(1))
                if value and field not in fields:
                    fields[field] = value
                break
    for field, _label, pattern in _FALLBACK_PATTERNS:
        if field in fields:
            continue
        m = pattern.search(text)
        if m:
            value = _clean_value(_truncate_at_next_label(m.group(1)))
            if value:
                fields[field] = value
    return fields


def _first_match(text: str, field: str) -> Optional[str]:
    return extract_fields(text).get(field)


def parse_text(text: str, source_file: str = "") -> Invoice:
    """Extract one invoice from a block of text."""
    inv = Invoice(source_file=source_file, raw_text=text)
    fields = extract_fields(text)

    raw_number = fields.get("invoice_number")
    if raw_number:
        # Invoice numbers are alphanumeric codes; keep the first token.
        token = re.search(r"[A-Za-z0-9][A-Za-z0-9\-/]*", raw_number)
        inv.invoice_number = normalize_invoice_number(token.group(0) if token else raw_number)

    raw_date = fields.get("issue_date")
    if raw_date:
        inv.issue_date = parse_date(raw_date)
    if inv.issue_date is None:
        # Fallback: any recognizable date in the document.
        inv.issue_date = parse_date(text)

    inv.vendor = normalize_vendor(fields.get("vendor"))

    raw_tax_id = fields.get("tax_id")
    if raw_tax_id:
        token = re.search(r"[A-Za-z0-9\- ]{6,}", raw_tax_id)
        inv.tax_id = normalize_tax_id(token.group(0) if token else raw_tax_id)

    inv.currency = normalize_currency(fields.get("currency"))

    for field in ("total", "subtotal", "tax_amount"):
        raw = fields.get(field)
        if raw:
            amount = parse_amount(raw)
            if amount is not None:
                setattr(inv, field, amount)
            if inv.currency is None:
                inv.currency = detect_currency(raw)

    # Chinese uppercase amount fills the total when no digit total exists.
    if inv.total is None:
        raw_cn = fields.get("chinese_amount")
        if raw_cn:
            inv.total = parse_chinese_amount(raw_cn)
            if inv.total is not None and inv.currency is None:
                inv.currency = "CNY"

    if inv.currency is None:
        inv.currency = detect_currency(text)

    return inv


def _parse_csv_table(text: str, source_file: str) -> Optional[list[Invoice]]:
    """Parse a CSV export whose header row names invoice fields.

    Returns None when the header does not look like an invoice table,
    so the caller can fall back to plain-text parsing.
    """
    try:
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            return None
        header_map: dict[str, str] = {}
        for header in reader.fieldnames:
            if header is None:
                continue
            for field, labels in LABELS.items():
                if any(header.strip().lower() == label.lower() for label in labels):
                    header_map[header] = field
                    break
        if "invoice_number" not in header_map.values() and "total" not in header_map.values():
            return None

        invoices: list[Invoice] = []
        for row in reader:
            if not row or all(not (v or "").strip() for v in row.values()):
                continue
            lines = []
            for header, value in row.items():
                if header in header_map and value and str(value).strip():
                    label = LABELS[header_map[header]][0]
                    lines.append(f"{label}: {value}")
            if lines:
                invoices.append(parse_text("\n".join(lines), source_file=source_file))
        return invoices or None
    except csv.Error:
        return None


def parse_file(path: str | Path) -> list[Invoice]:
    """Parse one .txt/.md/.csv file into one or more invoices.

    Markdown/text files may contain several invoices separated by a
    line of ``---``, ``===`` or ``***``. CSV files with a recognizable
    header row yield one invoice per data row.
    """
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    source = p.name

    if p.suffix.lower() == ".csv":
        table = _parse_csv_table(text, source)
        if table is not None:
            return table

    blocks = [b for b in _SEPARATOR_RE.split(text) if b.strip()]
    if not blocks:
        return [Invoice(source_file=source, raw_text=text)]
    return [parse_text(block, source_file=source) for block in blocks]


SUPPORTED_SUFFIXES = {".txt", ".md", ".csv"}


def iter_invoice_files(input_dir: str | Path, recursive: bool = False) -> list[Path]:
    """List supported invoice text files in a directory, sorted by name."""
    base = Path(input_dir)
    pattern = "**/*" if recursive else "*"
    files = [
        p for p in base.glob(pattern)
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES
    ]
    return sorted(files, key=lambda p: str(p))

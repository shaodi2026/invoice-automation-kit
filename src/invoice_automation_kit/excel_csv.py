"""Excel-compatible CSV dialect export (v2).

"Excel-compatible" here is a concrete, testable contract, not a hope:

- Encoding is UTF-8 **with BOM** (``EF BB BF``), so Excel on Windows
  detects UTF-8 and Chinese vendor names do not turn into mojibake.
- Comma delimiter, double-quote quoting (``QUOTE_MINIMAL``), embedded
  quotes doubled (``""``), CRLF line endings — the RFC 4180 dialect
  Excel reads natively.
- Formula-injection guard: cells whose text starts with ``=``, ``+``,
  ``-``, ``@``, tab or CR are prefixed with a single quote so a vendor
  named ``=2+5`` cannot execute as a spreadsheet formula. Disable with
  ``guard_formulas=False`` when you need byte-exact round-tripping.

The v1 exporter (``report.write_csv``) is unchanged; this module adds
the stricter dialect plus optional base-currency columns.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Iterable, Mapping, Optional, Sequence

from .models import Invoice

BOM = b"\xef\xbb\xbf"

EXCEL_COLUMNS = [
    "invoice_number", "issue_date", "vendor", "tax_id", "currency",
    "subtotal", "tax_amount", "total", "source_file", "is_duplicate",
    "issues",
]

EXCEL_COLUMNS_WITH_BASE = EXCEL_COLUMNS + [
    "base_currency", "exchange_rate", "subtotal_base", "tax_base", "total_base",
]

_FORMULA_LEADERS = ("=", "+", "-", "@", "\t", "\r")


def guard_cell(value: object) -> str:
    """Return *value* as text with spreadsheet-formula injection defused."""
    text = "" if value is None else str(value)
    if text[:1] in _FORMULA_LEADERS:
        return "'" + text
    return text


def _writer(fh, fieldnames: Sequence[str]):
    return csv.DictWriter(
        fh,
        fieldnames=list(fieldnames),
        delimiter=",",
        quotechar='"',
        quoting=csv.QUOTE_MINIMAL,
        doublequote=True,
        lineterminator="\r\n",
        extrasaction="ignore",
    )


def render_excel_csv(
    rows: Iterable[Mapping],
    fieldnames: Sequence[str],
    *,
    guard_formulas: bool = True,
) -> bytes:
    """Render rows to Excel-dialect CSV bytes (BOM included)."""
    buffer = io.StringIO(newline="")
    writer = _writer(buffer, fieldnames)
    writer.writeheader()
    for row in rows:
        if guard_formulas:
            row = {key: guard_cell(row.get(key, "")) for key in fieldnames}
        writer.writerow(row)
    return BOM + buffer.getvalue().encode("utf-8")


def write_rows_excel_csv(
    rows: Iterable[Mapping],
    fieldnames: Sequence[str],
    path: str | Path,
    *,
    guard_formulas: bool = True,
) -> Path:
    """Write arbitrary row dicts in the Excel dialect."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(render_excel_csv(rows, fieldnames, guard_formulas=guard_formulas))
    return out


def invoice_row_excel(inv: Invoice, *, include_base: bool = False) -> dict:
    """One invoice as an Excel-CSV row (optionally with base amounts)."""
    row = inv.to_dict()
    if include_base:
        row.update({
            "base_currency": inv.base_currency or "",
            "exchange_rate": f"{inv.exchange_rate:.6f}" if inv.exchange_rate is not None else "",
            "subtotal_base": f"{inv.subtotal_base:.2f}" if inv.subtotal_base is not None else "",
            "tax_base": f"{inv.tax_base:.2f}" if inv.tax_base is not None else "",
            "total_base": f"{inv.total_base:.2f}" if inv.total_base is not None else "",
        })
    return row


def write_excel_csv(
    invoices: list[Invoice],
    path: str | Path,
    *,
    include_base: bool = False,
    guard_formulas: bool = True,
) -> Path:
    """Write invoices in the Excel dialect; returns the written path."""
    columns = EXCEL_COLUMNS_WITH_BASE if include_base else EXCEL_COLUMNS
    rows = [invoice_row_excel(inv, include_base=include_base) for inv in invoices]
    return write_rows_excel_csv(rows, columns, path, guard_formulas=guard_formulas)


def read_excel_csv(path: str | Path) -> list[dict]:
    """Read back an Excel-dialect CSV (BOM tolerated) as row dicts."""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def has_bom(path: str | Path) -> bool:
    """True when the file starts with the UTF-8 BOM Excel looks for."""
    with Path(path).open("rb") as fh:
        return fh.read(3) == BOM


def check_excel_dialect(path: str | Path) -> dict:
    """Verify a file against the Excel-dialect contract.

    Returns a dict of booleans: ``bom``, ``crlf`` (CRLF line endings),
    ``parseable`` (csv module reads it back), and ``rows`` (data rows).
    """
    raw = Path(path).read_bytes()
    result = {"bom": raw.startswith(BOM), "crlf": b"\r\n" in raw, "parseable": False, "rows": 0}
    try:
        rows = read_excel_csv(path)
        result["parseable"] = True
        result["rows"] = len(rows)
    except (csv.Error, UnicodeDecodeError):
        pass
    return result

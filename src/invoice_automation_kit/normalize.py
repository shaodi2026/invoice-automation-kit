"""Normalization helpers: dates, amounts, currencies, tax IDs.

Everything here is pure standard library and deterministic, so the same
input text always yields the same normalized value.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str) -> Optional[date]:
    """Parse a date in any supported format, or return None.

    Supported formats:
      - 2026-12-08 / 2026/12/8 / 2026.12.08   (year first)
      - 2026年12月8日                          (Chinese)
      - Dec 8, 2026 / December 8, 2026 / 8 Dec 2026
      - 08.12.2026                             (DD.MM.YYYY)
      - 12/08/2026                             (MM/DD/YYYY, US style)
      - 20261208                               (compact YYYYMMDD)
    """
    if not text:
        return None
    s = text.strip()

    # Chinese: 2026年12月8日 (日 optional)
    m = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", s)
    if m:
        return _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    # English month name: Dec 8, 2026 / December 8 2026
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
    if m and m.group(1).lower() in _MONTHS:
        return _safe_date(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))

    # English month name: 8 Dec 2026
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})", s)
    if m and m.group(2).lower() in _MONTHS:
        return _safe_date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1)))

    # Year first: 2026-12-08 / 2026/12/8 / 2026.12.08
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        return _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    # Dotted European: 08.12.2026 -> DD.MM.YYYY
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return _safe_date(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    # Slash US style: 12/08/2026 -> MM/DD/YYYY
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return _safe_date(int(m.group(3)), int(m.group(1)), int(m.group(2)))

    # Hyphen year-last: 12-08-2026 -> MM-DD-YYYY
    m = re.search(r"(\d{1,2})-(\d{1,2})-(\d{4})", s)
    if m:
        return _safe_date(int(m.group(3)), int(m.group(1)), int(m.group(2)))

    # Compact: 20261208
    m = re.search(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)", s)
    if m:
        return _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    return None


# ---------------------------------------------------------------------------
# Amounts
# ---------------------------------------------------------------------------

_CURRENCY_SYMBOLS = {
    "¥": "CNY",
    "￥": "CNY",
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "₹": "INR",
    "₽": "RUB",
}

_CURRENCY_WORDS = {
    "CNY": "CNY", "RMB": "CNY", "人民币": "CNY", "元": "CNY",
    "USD": "USD", "美元": "USD", "美金": "USD",
    "EUR": "EUR", "欧元": "EUR",
    "GBP": "GBP", "英镑": "GBP",
    "JPY": "JPY", "日元": "JPY",
    "HKD": "HKD", "港币": "HKD", "港元": "HKD",
    "AUD": "AUD", "澳元": "AUD",
    "CAD": "CAD", "加元": "CAD",
}


def detect_currency(text: str) -> Optional[str]:
    """Detect an ISO currency code from symbols or words in *text*."""
    if not text:
        return None
    for symbol, code in _CURRENCY_SYMBOLS.items():
        if symbol in text:
            return code
    upper = text.upper()
    for word, code in _CURRENCY_WORDS.items():
        if word.upper() in upper:
            return code
    return None


def normalize_currency(text: Optional[str]) -> Optional[str]:
    """Normalize a currency label value to an ISO code when possible."""
    if not text:
        return None
    detected = detect_currency(text)
    if detected:
        return detected
    cleaned = text.strip().upper()
    return cleaned or None


_AMOUNT_RE = re.compile(
    r"\(?\s*[-+]?\s*[¥￥$€£₹₽]?\s*\d[\d,]*(?:\.\d+)?\s*\)?"
)


def parse_amount(text: str) -> Optional[Decimal]:
    """Parse the first money amount in *text*.

    Handles thousand separators (1,234.56), currency symbols (¥/$/€/£),
    a trailing 元, negative signs, and accounting parentheses (1,200.00).
    Falls back to Chinese uppercase amounts (壹万贰仟元整) when no digits
    are present.
    """
    if not text:
        return None
    s = text.strip()

    chinese = parse_chinese_amount(s)
    # Prefer digit amounts; use Chinese only when no digit amount exists.
    m = _AMOUNT_RE.search(s)
    if m and any(ch.isdigit() for ch in m.group(0)):
        raw = m.group(0)
        negative = raw.strip().startswith("(") and raw.strip().endswith(")")
        cleaned = re.sub(r"[¥￥$€£₹₽,\s()]", "", raw)
        try:
            value = Decimal(cleaned)
        except InvalidOperation:
            return chinese
        return -value if negative and value > 0 else value
    return chinese


# ---------------------------------------------------------------------------
# Chinese uppercase amounts (壹万贰仟元整)
# ---------------------------------------------------------------------------

_CN_DIGITS = {
    "零": 0, "壹": 1, "贰": 2, "叁": 3, "肆": 4,
    "伍": 5, "陆": 6, "柒": 7, "捌": 8, "玖": 9,
    # common simplified variants seen on real invoices
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}
_CN_SMALL_UNITS = {"拾": 10, "佰": 100, "仟": 1000, "十": 10, "百": 100, "千": 1000}
_CN_BIG_UNITS = {"万": 10_000, "亿": 100_000_000}


def parse_chinese_amount(text: str) -> Optional[Decimal]:
    """Parse a simple Chinese uppercase amount such as 壹万贰仟元整.

    Supports 零壹贰叁肆伍陆柒捌玖, 拾佰仟, 万亿, and 角/分 after 元.
    Returns None when the text contains no Chinese amount characters.
    """
    if not text:
        return None
    m = re.search(r"[零壹贰叁肆伍陆柒捌玖一二三四五六七八九拾佰仟十百千万亿圆元角分整正]+", text)
    if not m:
        return None
    s = m.group(0)
    if not any(ch in _CN_DIGITS or ch in _CN_SMALL_UNITS or ch in _CN_BIG_UNITS for ch in s):
        return None

    # Split integer part (before 元/圆) from 角/分 fraction.
    fraction = Decimal("0")
    for sep in ("元", "圆"):
        if sep in s:
            int_part, _, frac_part = s.partition(sep)
            break
    else:
        int_part, frac_part = s, ""

    if frac_part:
        jiao = re.search(r"([零壹贰叁肆伍陆柒捌玖一二三四五六七八九])\s*角", frac_part)
        fen = re.search(r"([零壹贰叁肆伍陆柒捌玖一二三四五六七八九])\s*分", frac_part)
        if jiao:
            fraction += Decimal(_CN_DIGITS[jiao.group(1)]) / Decimal(10)
        if fen:
            fraction += Decimal(_CN_DIGITS[fen.group(1)]) / Decimal(100)

    total = 0
    section = 0
    number = 0
    seen_digit = False
    for ch in int_part:
        if ch in _CN_DIGITS:
            number = _CN_DIGITS[ch]
            seen_digit = True
        elif ch in _CN_SMALL_UNITS:
            if not seen_digit:
                number = 1  # 拾 alone means 10
            section += number * _CN_SMALL_UNITS[ch]
            number = 0
            seen_digit = False
        elif ch in _CN_BIG_UNITS:
            section = (section + number) * _CN_BIG_UNITS[ch]
            total += section
            section = 0
            number = 0
            seen_digit = False
        # 整/正 and anything else: ignore
    total += section + number
    if total == 0 and fraction == 0 and "零" not in int_part:
        return None
    return Decimal(total) + fraction


# ---------------------------------------------------------------------------
# Other fields
# ---------------------------------------------------------------------------


def normalize_tax_id(text: Optional[str]) -> Optional[str]:
    """Normalize a tax ID: drop spaces/hyphens, uppercase."""
    if not text:
        return None
    cleaned = re.sub(r"[\s\-]", "", text.strip()).upper()
    cleaned = re.sub(r"[^A-Z0-9]", "", cleaned)
    return cleaned or None


def normalize_vendor(text: Optional[str]) -> Optional[str]:
    """Normalize a vendor name: trim and collapse whitespace."""
    if not text:
        return None
    cleaned = " ".join(text.strip().strip(",;，；").split())
    return cleaned or None


def normalize_invoice_number(text: Optional[str]) -> Optional[str]:
    """Normalize an invoice number: trim, drop spaces, uppercase."""
    if not text:
        return None
    cleaned = re.sub(r"\s+", "", text.strip()).strip(",;，；")
    return cleaned.upper() or None

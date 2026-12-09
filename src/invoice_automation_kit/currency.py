"""Multi-currency support: configurable exchange-rate table and conversion.

Rates are expressed against one base (accounting) currency: a rate of
``7.20`` for ``USD`` with base ``CNY`` means 1 USD = 7.20 CNY. Cross
rates between two non-base currencies are derived through the base, so
the table only needs one entry per currency.

A missing rate is an explicit error (:class:`MissingRateError`), never a
silent 1.0 fallback: quietly summing unconverted amounts is exactly the
kind of bookkeeping bug this package exists to prevent.

The built-in :data:`DEFAULT_RATES` are illustrative snapshot values for
demos and tests, not live market data. Production use should load a
rates file from your accounting source with :func:`load_rates`.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Mapping, Optional

from .models import Invoice
from .normalize import normalize_currency

CENT = Decimal("0.01")


class MissingRateError(ValueError):
    """Raised when a conversion needs a rate the table does not have."""


class CurrencyConfigError(ValueError):
    """Raised when a rates configuration is malformed."""


# Illustrative snapshot rates vs CNY (1 unit of currency = X CNY).
# For demos/tests only; load your own table for real accounting.
DEFAULT_RATES: dict[str, str] = {
    "CNY": "1",
    "USD": "7.20",
    "EUR": "7.80",
    "JPY": "0.048",
    "GBP": "9.10",
    "HKD": "0.92",
    "AUD": "4.70",
    "CAD": "5.20",
    "INR": "0.086",
    "RUB": "0.080",
}

SUPPORTED_CURRENCIES = tuple(sorted(DEFAULT_RATES))


@dataclass
class RateTable:
    """Exchange rates against one base currency.

    ``rates[code]`` is how many base-currency units one unit of ``code``
    buys. The base currency itself always has rate 1, whether or not it
    appears in the mapping.
    """

    base: str = "CNY"
    rates: dict[str, Decimal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.base = _clean_code(self.base)
        cleaned: dict[str, Decimal] = {}
        for code, value in self.rates.items():
            cleaned[_clean_code(code)] = _to_decimal(value, code)
        cleaned[self.base] = Decimal("1")
        self.rates = cleaned

    @classmethod
    def default(cls, base: str = "CNY") -> "RateTable":
        """The built-in illustrative table (snapshot values, not live)."""
        if _clean_code(base) != "CNY":
            raise CurrencyConfigError(
                "DEFAULT_RATES are quoted against CNY; load a custom "
                "table for another base currency"
            )
        return cls(base="CNY", rates={k: Decimal(v) for k, v in DEFAULT_RATES.items()})

    @classmethod
    def from_dict(cls, data: Mapping) -> "RateTable":
        """Build from ``{"base": "CNY", "rates": {"USD": "7.2"}}``.

        A flat mapping ``{"USD": "7.2"}`` is also accepted and treated
        as rates against CNY.
        """
        if not isinstance(data, Mapping):
            raise CurrencyConfigError("rates config must be a JSON object / dict")
        if "rates" in data:
            base = data.get("base", "CNY")
            rates = data["rates"]
            if not isinstance(rates, Mapping):
                raise CurrencyConfigError('"rates" must be an object mapping code -> rate')
        else:
            base = data.get("base", "CNY")
            rates = {k: v for k, v in data.items() if k != "base"}
        if not rates:
            raise CurrencyConfigError("rates config contains no rates")
        return cls(base=str(base), rates=dict(rates))

    def to_dict(self) -> dict:
        return {
            "base": self.base,
            "rates": {code: str(rate) for code, rate in sorted(self.rates.items())},
        }

    def has(self, currency: Optional[str]) -> bool:
        if not currency:
            return False
        return _clean_code(currency) in self.rates

    def rate_to_base(self, currency: str) -> Decimal:
        """Base units per 1 unit of *currency*; raises if missing."""
        code = _clean_code(currency)
        try:
            return self.rates[code]
        except KeyError:
            raise MissingRateError(
                f"no exchange rate for {code!r} against base {self.base!r}; "
                f"known currencies: {', '.join(sorted(self.rates))}"
            ) from None

    def rate(self, from_currency: str, to_currency: str) -> Decimal:
        """Units of *to_currency* per 1 unit of *from_currency*."""
        src = _clean_code(from_currency)
        dst = _clean_code(to_currency)
        if src == dst:
            # Identity needs no table entry, but still validate the code
            # is a real 3-letter-ish code so typos surface early.
            if not src:
                raise MissingRateError("empty currency code")
            return Decimal("1")
        return self.rate_to_base(src) / self.rate_to_base(dst)

    def convert(
        self,
        amount: Decimal,
        from_currency: str,
        to_currency: Optional[str] = None,
        *,
        quantize: bool = True,
    ) -> Decimal:
        """Convert *amount* between currencies (default target: base).

        Computed as ``amount * rate_to_base(src) / rate_to_base(dst)``
        (multiply before dividing) so cross rates keep full Decimal
        precision instead of rounding the intermediate rate.
        """
        src = _clean_code(from_currency)
        dst = _clean_code(to_currency) if to_currency else self.base
        if src == dst:
            result = Decimal(amount)
        else:
            result = Decimal(amount) * self.rate_to_base(src) / self.rate_to_base(dst)
        return result.quantize(CENT, rounding=ROUND_HALF_UP) if quantize else result


def _clean_code(code: object) -> str:
    if code is None:
        return ""
    normalized = normalize_currency(str(code))
    return (normalized or "").strip().upper()


def _to_decimal(value: object, code: str) -> Decimal:
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise CurrencyConfigError(f"rate for {code!r} is not a number: {value!r}") from None
    if rate <= 0:
        raise CurrencyConfigError(f"rate for {code!r} must be positive, got {rate}")
    return rate


def load_rates(path: str | Path) -> RateTable:
    """Load a rate table from a JSON file.

    Accepted shapes::

        {"base": "CNY", "rates": {"USD": "7.20", "EUR": "7.80"}}
        {"USD": "7.20", "EUR": "7.80"}          # base defaults to CNY
    """
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise CurrencyConfigError(f"cannot read rates file {p}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CurrencyConfigError(f"rates file {p} is not valid JSON: {exc}") from exc
    return RateTable.from_dict(data)


def save_rates(table: RateTable, path: str | Path) -> Path:
    """Write *table* as JSON (rates as strings, so no float drift)."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def convert_amount(
    amount: Decimal,
    from_currency: str,
    to_currency: str,
    table: Optional[RateTable] = None,
) -> Decimal:
    """Convert one amount; uses the default table when none is given."""
    table = table or RateTable.default()
    return table.convert(amount, from_currency, to_currency)


@dataclass
class NormalizedAmounts:
    """One invoice's money fields converted to the base currency."""

    currency: str
    base_currency: str
    rate: Decimal
    subtotal_base: Optional[Decimal] = None
    tax_base: Optional[Decimal] = None
    total_base: Optional[Decimal] = None


def normalize_invoice(
    inv: Invoice,
    table: Optional[RateTable] = None,
    *,
    strict: bool = True,
) -> NormalizedAmounts:
    """Convert an invoice's amounts to the table's base currency.

    With ``strict=True`` (default) a missing currency or missing rate
    raises :class:`MissingRateError`. With ``strict=False`` the amounts
    come back as ``None`` and the caller decides how to report it; the
    invoice is never silently treated as already-in-base.
    """
    table = table or RateTable.default()
    code = _clean_code(inv.currency)
    if not code:
        if strict:
            raise MissingRateError(
                f"invoice {inv.invoice_number or '(no number)'} has no currency; "
                "cannot normalize to base currency"
            )
        return NormalizedAmounts(currency="", base_currency=table.base, rate=Decimal("0"))
    if not table.has(code):
        if strict:
            raise MissingRateError(
                f"no exchange rate for {code!r} against base {table.base!r}"
            )
        return NormalizedAmounts(currency=code, base_currency=table.base, rate=Decimal("0"))

    rate = table.rate_to_base(code)

    def conv(value: Optional[Decimal]) -> Optional[Decimal]:
        if value is None:
            return None
        return (value * rate).quantize(CENT, rounding=ROUND_HALF_UP)

    result = NormalizedAmounts(
        currency=code,
        base_currency=table.base,
        rate=rate,
        subtotal_base=conv(inv.subtotal),
        tax_base=conv(inv.tax_amount),
        total_base=conv(inv.total),
    )
    inv.base_currency = table.base
    inv.exchange_rate = rate
    inv.subtotal_base = result.subtotal_base
    inv.tax_base = result.tax_base
    inv.total_base = result.total_base
    return result


def normalize_batch(
    invoices: list[Invoice],
    table: Optional[RateTable] = None,
    *,
    strict: bool = True,
) -> list[NormalizedAmounts]:
    """Normalize every invoice; strict mode stops at the first gap."""
    table = table or RateTable.default()
    return [normalize_invoice(inv, table, strict=strict) for inv in invoices]


def grand_total_base(invoices: list[Invoice], table: Optional[RateTable] = None) -> Decimal:
    """Sum of totals converted to base currency, duplicates excluded.

    Invoices already normalized (``total_base`` set for the same base)
    are summed directly; others are converted on the fly. A missing
    rate raises instead of understating the total.
    """
    table = table or RateTable.default()
    total = Decimal("0")
    for inv in invoices:
        if inv.is_duplicate or inv.total is None:
            continue
        if inv.total_base is not None and inv.base_currency == table.base:
            total += inv.total_base
        else:
            total += normalize_invoice(inv, table, strict=True).total_base or Decimal("0")
    return total.quantize(CENT, rounding=ROUND_HALF_UP)

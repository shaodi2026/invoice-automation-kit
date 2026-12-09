"""Example 3: normalize USD/EUR/JPY invoices to CNY with a rate table."""
from decimal import Decimal

from invoice_automation_kit import (
    MissingRateError, RateTable, grand_total_base, normalize_batch, parse_text,
)

table = RateTable.from_dict(
    {"base": "CNY", "rates": {"USD": "7.20", "EUR": "7.80", "JPY": "0.048"}}
)

texts = [
    "Invoice No.: A-1\nIssue Date: 2026-11-02\nVendor: Acme\nTax ID: US1\n"
    "Currency: USD\nSubtotal: 1,000.00\nTax: 80.00\nTotal: 1,080.00\n",
    "Invoice No.: A-2\nIssue Date: 2026-11-03\nVendor: Berlin GmbH\nTax ID: DE2\n"
    "Currency: EUR\nSubtotal: 500.00\nTax: 95.00\nTotal: 595.00\n",
    "Invoice No.: A-3\nIssue Date: 2026-11-04\nVendor: Tokyo KK\nTax ID: JP3\n"
    "Currency: JPY\nSubtotal: 100,000\nTax: 10,000\nTotal: 110,000\n",
]
invoices = [parse_text(t) for t in texts]
normalize_batch(invoices, table)
for inv in invoices:
    print(f"{inv.invoice_number}: {inv.total} {inv.currency} -> "
          f"{inv.total_base} CNY (rate {inv.exchange_rate})")
print(f"grand total CNY: {grand_total_base(invoices)}")

print(f"cross rate EUR->USD: {table.convert(Decimal('100'), 'EUR', 'USD')}")

try:
    table.convert(Decimal("10"), "CHF", "CNY")
except MissingRateError as exc:
    print(f"missing rate is an error, never a guess: {exc}")

"""Example 2: batch-process the bundled sample_invoices folder."""
import tempfile
from datetime import date
from pathlib import Path

from invoice_automation_kit import process_directory

REPO = Path(__file__).resolve().parent.parent

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / "out"
    result = process_directory(
        REPO / "sample_invoices", out, today=date(2026, 12, 9),
        rates=REPO / "examples" / "rates.json",
        ledger_path=REPO / "examples" / "ledger.csv",
        dedup_report=True, excel_csv=True,
    )
    print(f"files processed: {len(result.log_entries)}")
    print(f"invoices found:  {result.total_count}")
    print(f"grand total:     {result.grand_total}")
    print(f"grand tax:       {result.grand_tax}")
    print(f"anomalies:       {result.anomaly_count}")
    print(f"duplicates:      {result.duplicate_count}")
    print(f"base currency:   {result.base_currency}")
    print(f"ledger matched:  {result.reconciliation.matched_count}")
    print("outputs written:")
    for name in sorted(p.name for p in out.iterdir()):
        print(f"  {name}")

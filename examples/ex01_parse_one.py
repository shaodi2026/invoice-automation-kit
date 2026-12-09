"""Example 1: parse one Chinese invoice text and validate it."""
from datetime import date

from invoice_automation_kit import parse_text, validate_invoice

TEXT = """发票号码：044001900111
开票日期：2026年11月15日
销售方名称：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：CNY
不含税金额：10,000.00
税额：600.00
价税合计：10,600.00
"""

invoice = parse_text(TEXT, source_file="demo_cn.txt")
print(f"invoice_number: {invoice.invoice_number}")
print(f"issue_date:     {invoice.issue_date}")
print(f"vendor:         {invoice.vendor}")
print(f"tax_id:         {invoice.tax_id}")
print(f"currency:       {invoice.currency}")
print(f"subtotal:       {invoice.subtotal}")
print(f"tax_amount:     {invoice.tax_amount}")
print(f"total:          {invoice.total}")
print(f"issues:         {validate_invoice(invoice, today=date(2026, 12, 9))}")
print(f"fingerprint:    {invoice.fingerprint_hash()[:16]}...")

"""Example 6: Excel-dialect CSV — BOM, CRLF, RFC 4180 quoting, formula guard."""
import tempfile
from pathlib import Path

from invoice_automation_kit import check_excel_dialect, parse_text, write_excel_csv

invoices = [
    parse_text(
        "发票号码：044001900111\n开票日期：2026年11月15日\n"
        "销售方名称：杭州云帆科技有限公司\n纳税人识别号：91330106MA2KX12345\n"
        "币种：CNY\n价税合计：10,600.00\n", source_file="cn.txt"),
    parse_text(
        "Invoice No.: INV-9\nIssue Date: 2026-11-02\nVendor: =HYPERLINK(evil)\n"
        "Tax ID: US9\nCurrency: USD\nTotal: 108.00\n", source_file="en.txt"),
]

with tempfile.TemporaryDirectory() as tmp:
    path = write_excel_csv(invoices, Path(tmp) / "invoices_excel.csv")
    check = check_excel_dialect(path)
    preview = path.read_bytes().decode("utf-8-sig")

print(f"BOM: {check['bom']}  CRLF: {check['crlf']}  "
      f"parseable: {check['parseable']}  rows: {check['rows']}")
print("--- decoded preview ---")
print(preview, end="")

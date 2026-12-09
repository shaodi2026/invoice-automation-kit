"""Example 4: SHA-256 fingerprints — exact duplicates and near duplicates."""
from invoice_automation_kit import find_duplicates, format_dedup_report, parse_text

BASE = """发票号码：{num}
开票日期：{day}
销售方名称：杭州云帆科技有限公司
纳税人识别号：91330106MA2KX12345
币种：CNY
价税合计：10,600.00
"""

invoices = [
    parse_text(BASE.format(num="044001900111", day="2026年11月15日"), source_file="a.txt"),
    parse_text(BASE.format(num="044001900111", day="2026年11月15日"), source_file="b.txt"),
    parse_text(BASE.format(num="044001900118", day="2026年11月16日"), source_file="c.txt"),
    parse_text(BASE.format(num="044001900999", day="2026年12月01日"), source_file="d.txt"),
]

report = find_duplicates(invoices, near_window_days=3)
print(format_dedup_report(report, invoices))
print(f"exact duplicate count: {report.exact_duplicate_count}")
print(f"near-duplicate pairs:  {len(report.near_pairs)}")

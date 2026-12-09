"""Head-to-head comparison: invoice-automation-kit vs invoice2data.

Reproduces the numbers in the README section "Comparison with similar
tools". Generates 1,000 synthetic invoices (500 English layout, 500
Chinese layout, seed 42, 50 planted exact duplicates) in a temporary
directory, then runs both tools over the identical files:

- invoice-automation-kit: parse + validate + dedup + reconcile
- invoice2data: extract_data with two hand-written templates (one per
  layout, its intended per-issuer workflow), text backend

Requires invoice2data in the same environment (it is NOT a dependency of
this package; install it only to run this comparison):

    pip install invoice2data==1.2.1
    python3 benchmarks/compare_invoice2data.py

Measured 2026-12-10 on the development machine (Python 3.12.3, median
of 5 runs; shared-CPU timings vary): invoice2data extracted in 0.16 s,
this kit parsed in 0.37 s and finished validate+dedup+reconcile at
0.40 s total; both scored 1000/1000 on invoice number, date, and total.
"""
import random
import sys
import tempfile
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

EN_VENDORS = ["Acme Cloud Services Inc.", "Beta Studio", "Gamma Consulting",
              "Delta Design Co.", "Northwind Traders Ltd."]
CN_VENDORS = ["杭州云帆科技有限公司", "上海明州贸易有限公司", "北京星河软件有限公司",
              "深圳蓝桥电子有限公司", "广州南粤食品有限公司"]


def generate(root: Path):
    rng = random.Random(42)
    truth, files = [], []
    for i in range(1000):
        cn = i >= 500
        vendor = rng.choice(CN_VENDORS if cn else EN_VENDORS)
        subtotal = Decimal(rng.randrange(10000, 5000000)) / 100
        tax = (subtotal * Decimal("0.06")).quantize(Decimal("0.01"))
        total = subtotal + tax
        month, day = rng.randrange(1, 12), rng.randrange(1, 28)
        iso = f"2026-{month:02d}-{day:02d}"
        if cn:
            num = f"0440019{i:05d}"
            text = (f"发票号码：{num}\n开票日期：2026年{month}月{day}日\n"
                    f"销售方名称：{vendor}\n纳税人识别号：9133{100000000000 + i}\n"
                    f"币种：CNY\n不含税金额：{subtotal:,.2f}\n税额：{tax:,.2f}\n"
                    f"价税合计：{total:,.2f}\n")
            cur = "CNY"
        else:
            num = f"INV-2026-{i:04d}"
            text = (f"Invoice No.: {num}\nIssue Date: {iso}\nVendor: {vendor}\n"
                    f"Tax ID: 47{1000000 + i}\nCurrency: USD\n"
                    f"Subtotal: {subtotal:,.2f}\nTax: {tax:,.2f}\nTotal: {total:,.2f}\n")
            cur = "USD"
        if i >= 950:  # last 50 are exact duplicates of 0..49
            src = truth[i - 950]
            text, num, iso, vendor, total, cur = (
                src["text"], src["invoice_number"], src["date"], src["vendor"],
                Decimal(src["total"]), src["currency"])
        p = root / f"inv_{i:04d}.txt"
        p.write_text(text, encoding="utf-8")
        truth.append({"text": text, "invoice_number": num, "date": iso,
                      "vendor": vendor, "total": str(total), "currency": cur})
        files.append(p)
    return truth, files


def main() -> int:
    try:
        from invoice2data import extract_data
        from invoice2data.extract.loader import read_templates
    except ImportError:
        print("invoice2data is not installed; run: pip install invoice2data==1.2.1")
        return 2

    from invoice_automation_kit import (build_reconciliation, find_duplicates,
                                        parse_text, validate_all)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        truth, files = generate(root)
        print("generated 1000 files (50 planted exact duplicates)")

        t0 = time.perf_counter()
        parsed = [parse_text(p.read_text(encoding="utf-8"), source_file=p.name)
                  for p in files]
        t_parse = time.perf_counter() - t0
        t0 = time.perf_counter()
        validate_all(parsed, today=date(2026, 12, 9))
        t_val = time.perf_counter() - t0
        t0 = time.perf_counter()
        dedup = find_duplicates(parsed)
        t_dedup = time.perf_counter() - t0
        t0 = time.perf_counter()
        build_reconciliation(parsed)
        t_recon = time.perf_counter() - t0

        def acc_iak(field):
            ok = 0
            for inv, t in zip(parsed, truth):
                if field == "invoice_number":
                    ok += inv.invoice_number == t["invoice_number"]
                elif field == "date":
                    ok += inv.issue_date is not None and inv.issue_date.isoformat() == t["date"]
                elif field == "total":
                    ok += inv.total == Decimal(t["total"])
                elif field == "vendor":
                    ok += inv.vendor == t["vendor"]
            return ok

        print("\n=== invoice-automation-kit ===")
        print(f"parse 1000 files: {t_parse:.3f}s")
        for f in ("invoice_number", "date", "total", "vendor"):
            print(f"  {f}: {acc_iak(f)}/1000")
        print(f"validate {t_val:.3f}s | dedup {t_dedup:.3f}s "
              f"(exact dups found: {dedup.exact_duplicate_count}) | "
              f"reconcile {t_recon:.3f}s")
        print(f"full pipeline total: {t_parse + t_val + t_dedup + t_recon:.3f}s")

        tpl = root / "templates"
        tpl.mkdir()
        (tpl / "en.yml").write_text(
            "issuer: Synthetic EN\nfields:\n"
            "  amount: 'Total: ([\\d,]+\\.\\d+)'\n"
            "  date: 'Issue Date: (\\d{4}-\\d{2}-\\d{2})'\n"
            "  invoice_number: 'Invoice No\\.: (\\S+)'\n"
            "keywords:\n  - 'Invoice No.'\n"
            "options:\n  currency: USD\n  date_formats:\n    - '%Y-%m-%d'\n",
            encoding="utf-8")
        (tpl / "cn.yml").write_text(
            "issuer: Synthetic CN\nfields:\n"
            "  amount: '价税合计：([\\d,]+\\.\\d+)'\n"
            "  date: '开票日期：(\\d{4}年\\d{1,2}月\\d{1,2}日)'\n"
            "  invoice_number: '发票号码：(\\d+)'\n"
            "keywords:\n  - '发票号码'\n"
            "options:\n  currency: CNY\n  date_formats:\n    - '%Y年%m月%d日'\n",
            encoding="utf-8")
        templates = read_templates(str(tpl))
        t0 = time.perf_counter()
        results = [extract_data(str(p), templates=templates, input_module="text")
                   for p in files]
        t_i2d = time.perf_counter() - t0

        def acc_i2d(field):
            ok = 0
            for r, t in zip(results, truth):
                if not r:
                    continue
                if field == "invoice_number":
                    ok += str(r.get("invoice_number", "")) == t["invoice_number"]
                elif field == "date":
                    d = r.get("date")
                    ok += d is not None and d.strftime("%Y-%m-%d") == t["date"]
                elif field == "total":
                    a = r.get("amount")
                    ok += a is not None and abs(float(a) - float(t["total"])) < 0.005
            return ok

        print("\n=== invoice2data (2 hand-written templates, text backend) ===")
        print(f"extract 1000 files: {t_i2d:.3f}s")
        for f in ("invoice_number", "date", "total"):
            print(f"  {f}: {acc_i2d(f)}/1000")
        print("  vendor: per-template constant ('issuer'), not extracted per invoice")
    return 0


if __name__ == "__main__":
    sys.exit(main())

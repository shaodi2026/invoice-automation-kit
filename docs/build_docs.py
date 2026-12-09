"""Generate docs/api.html and docs/examples.html from the live package.

Run from the repository root:  python3 docs/build_docs.py
- api.html: every public name in invoice_automation_kit.__all__ with its
  signature (inspect.signature) and docstring first paragraph.
- examples.html: each examples/ex*.py source plus its real stdout,
  captured by running it during generation. Generation fails if an
  example exits non-zero, so the published output is always verified.
"""
import html
import inspect
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

import invoice_automation_kit as iak  # noqa: E402

NAV = """<nav>
<a href="index.html">Home</a> |
<a href="api.html">API reference</a> |
<a href="examples.html">Examples</a> |
<a href="faq.html">FAQ</a> |
<a href="https://github.com/shaodi2026/invoice-automation-kit">GitHub</a>
</nav>"""


def page(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — invoice-automation-kit</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header><h1>invoice-automation-kit</h1>{NAV}</header>
<main>
{body}
</main>
<footer>invoice-automation-kit {iak.__version__} · MIT license · zero dependencies · Python 3.11+</footer>
</body>
</html>
"""


def first_para(doc: str | None) -> str:
    if not doc:
        return ""
    para = inspect.cleandoc(doc).split("\n\n")[0].replace("\n", " ")
    return html.escape(para)


def build_api() -> str:
    sections = []
    groups = [
        ("Parsing", ["parse_text", "parse_file", "parse_date", "parse_amount",
                     "parse_chinese_amount"]),
        ("Validation", ["validate_invoice", "validate_all", "mark_duplicates"]),
        ("Batch processing & reports", ["process_directory", "monthly_summary",
                                        "write_csv"]),
        ("Multi-currency (v2)", ["RateTable", "load_rates", "save_rates",
                                 "convert_amount", "normalize_invoice",
                                 "normalize_batch", "grand_total_base",
                                 "MissingRateError", "CurrencyConfigError",
                                 "NormalizedAmounts", "DEFAULT_RATES",
                                 "SUPPORTED_CURRENCIES"]),
        ("Duplicate fingerprints (v2)", ["invoice_fingerprint", "fingerprint_string",
                                         "fingerprint_parts", "find_duplicates",
                                         "is_near_duplicate", "apply_exact_duplicates",
                                         "format_dedup_report", "write_dedup_report_csv",
                                         "write_dedup_report_json", "DedupReport",
                                         "DuplicateGroup", "NearDuplicatePair"]),
        ("Reconciliation (v2)", ["build_reconciliation", "format_reconciliation",
                                 "read_ledger", "reconcile_ledger", "tax_summary",
                                 "anomaly_list", "summarize_by_vendor",
                                 "summarize_by_month", "summarize_by_currency",
                                 "summarize_by_vendor_month",
                                 "write_reconciliation_csvs", "ReconciliationReport",
                                 "TaxSummary", "GroupSummary", "AnomalyEntry",
                                 "LedgerRow", "LedgerDiff", "LedgerFormatError"]),
        ("Excel CSV dialect (v2)", ["write_excel_csv", "write_rows_excel_csv",
                                    "render_excel_csv", "read_excel_csv",
                                    "check_excel_dialect", "has_bom", "guard_cell"]),
        ("Data models", ["Invoice", "ProcessResult", "FileLogEntry"]),
    ]
    covered = set()
    for title, names in groups:
        rows = []
        for name in names:
            obj = getattr(iak, name)
            covered.add(name)
            if inspect.isclass(obj) and not issubclass(obj, Exception):
                try:
                    sig = str(inspect.signature(obj))
                except (TypeError, ValueError):
                    sig = ""
                kind = "class"
            elif inspect.isclass(obj):
                sig, kind = "", "exception"
            elif callable(obj):
                sig, kind = str(inspect.signature(obj)), "function"
            else:
                sig, kind = "", "constant"
            rows.append(
                f'<tr><td><code id="{name}">{name}</code><br><small>{kind}</small></td>'
                f"<td><code>{html.escape(sig)}</code><p>{first_para(getattr(obj, '__doc__', None))}</p></td></tr>"
            )
        sections.append(f"<h2>{title}</h2><table>{''.join(rows)}</table>")
    missing = [n for n in iak.__all__ if n not in covered and not n.startswith("__")]
    if missing:
        raise SystemExit(f"public names missing from API docs: {missing}")
    body = (
        "<h2>API reference</h2>"
        "<p>Every public name exported by <code>invoice_automation_kit</code>, "
        "with the signature and summary taken from the installed package. "
        "Money values are <code>decimal.Decimal</code> throughout.</p>"
        + "".join(sections)
    )
    return page("API reference", body)


EXAMPLE_TITLES = {
    "ex01_parse_one": "1. Parse one Chinese invoice",
    "ex02_batch_process": "2. Batch-process a folder (full v2 pipeline)",
    "ex03_multi_currency": "3. Multi-currency normalization to CNY",
    "ex04_dedup": "4. SHA-256 duplicate fingerprints",
    "ex05_reconcile": "5. Reconcile against a ledger CSV",
    "ex06_excel_csv": "6. Excel-dialect CSV export",
}


def build_examples() -> str:
    parts = [
        "<h2>Examples</h2>",
        "<p>Each example is a runnable file in <code>examples/</code>. "
        "The output shown was captured by actually running the file when "
        "this page was generated; generation fails if any example errors.</p>",
    ]
    for script in sorted((REPO / "examples").glob("ex*.py")):
        stem = script.stem
        proc = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True, text=True,
            env={"PYTHONPATH": str(REPO / "src"), "PATH": "/usr/bin:/bin"},
            cwd=REPO, timeout=120,
        )
        if proc.returncode != 0:
            raise SystemExit(f"{script.name} failed:\n{proc.stderr}")
        title = EXAMPLE_TITLES.get(stem, stem)
        parts.append(f'<h3 id="{stem}">{html.escape(title)}</h3>')
        parts.append(f"<p>Run it: <code>python3 examples/{script.name}</code></p>")
        parts.append(f"<h4>Code</h4><pre><code>{html.escape(script.read_text(encoding='utf-8'))}</code></pre>")
        parts.append(f"<h4>Output (verified by running)</h4><pre>{html.escape(proc.stdout)}</pre>")
    return page("Examples", "\n".join(parts))


if __name__ == "__main__":
    docs = REPO / "docs"
    (docs / "api.html").write_text(build_api(), encoding="utf-8")
    (docs / "examples.html").write_text(build_examples(), encoding="utf-8")
    print("wrote docs/api.html and docs/examples.html")

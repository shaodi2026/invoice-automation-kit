---
name: Bug report
about: Something parsed, validated, deduplicated, or reconciled incorrectly
title: "[bug] "
labels: bug
assignees: ""
---

## What happened

<!-- Describe the wrong output or error. -->

## Invoice text that triggers it

<!-- Paste the invoice text (or a minimal excerpt). Redact real tax IDs /
amounts if you need to, but keep the labels and layout — label wording
and line structure are usually what matters. -->

```text

```

## How you ran it

<!-- CLI command or Python code, plus relevant flags (--rates, --ledger, ...). -->

```bash

```

## Expected vs. actual

- Expected:
- Actual:

## Environment

- invoice-automation-kit version: <!-- python -c "import invoice_automation_kit; print(invoice_automation_kit.__version__)" -->
- Python version:
- OS:
- Installed via: <!-- pip / git clone / PYTHONPATH=src -->

# Contributing to invoice-automation-kit

Thanks for helping improve the kit. The project has one hard rule that
shapes everything else: **zero runtime dependencies** — Python 3.11+
standard library only, with `Decimal` for all money math. Contributions
that need a third-party package at runtime will be asked to find a
stdlib route instead.

## Development setup

```bash
git clone https://github.com/shaodi2026/invoice-automation-kit.git
cd invoice-automation-kit
PYTHONPATH=src python3 -m unittest discover -s tests -v   # 173 tests
python3 examples/demo.py                                  # full v2 demo
python3 benchmarks/bench.py                               # 10,000-invoice benchmark
```

No install step is required for development; `PYTHONPATH=src` is enough.
To test the packaged form: `pip install .` in a virtual environment.

## Ground rules

- **Tests first.** New behavior needs tests. The suite includes randomized
  brute-force oracle tests (fast path vs. naive implementation); follow
  that pattern for algorithmic changes.
- **Deterministic output.** Same input, same output, every run. No
  timestamps, randomness, or network access in library code.
- **Money is `Decimal`.** Never route amounts through `float`.
- **Fail loudly, never guess.** A missing exchange rate is an error, not
  1.0; an unparseable field becomes a `MISSING_*` anomaly code, not a
  made-up value.
- **Backward compatibility.** v1 APIs and output files are stable. New
  stages land as opt-in flags/options with defaults that preserve
  existing behavior.
- **Docs stay verified.** Examples in `docs/examples.html` are generated
  by running the files in `examples/`; after changing an example or the
  public API, rerun `python3 docs/build_docs.py` and
  `python3 docs/check_links.py`.

## Adding a label variant or date format

1. Add the label/format to the tables in `parser.py` / `normalize.py`,
   keeping anchored, longest-label-first matching intact (`Tax` must
   never match inside `Tax ID`).
2. Add a test with a realistic invoice snippet, plus a negative test if
   the new label could shadow an existing one.
3. Update the label table in `README.md`.

## Reporting bugs

Use the bug report template. The most useful reports include the invoice
text (redact real tax IDs and amounts if needed — keep the labels and
layout), the command or code you ran, and the output you got vs. expected.

## Versioning

Semantic versioning. Patch releases (2.0.x) are packaging, docs, and
bug fixes with no behavior change beyond the fix; minor releases add
opt-in features; breaking changes bump the major version and are called
out in `CHANGELOG.md` and `RELEASE-NOTES.md`.

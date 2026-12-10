# Contributing

Issues and pull requests are welcome.

```sh
python -m venv .venv
.venv/bin/pip install -e ".[dev]"   # Windows: .venv\Scripts\pip
ruff check . && ruff format --check . && pytest -q
```

- Every behaviour change needs a test. New matching rules should come with a golden vector in
  `tests/vectors/cases.json` (XML file + visual text + expected verdict), so ports can reuse it.
- Legal statements must cite a primary source (UStG, UStAE / BMF letters, EN 16931, ZUGFeRD /
  Factur-X specification). Do not add rules from secondary articles.
- Never commit real invoices with personal data. Use synthetic data or the public ZUGFeRD corpus.

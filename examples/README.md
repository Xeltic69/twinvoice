# Examples

The three PDFs are synthetic hybrid invoices built by `tests/pdfgen.py` from the golden vectors in
`tests/vectors/` (fictitious parties, numbers and IBANs):

| File | Visual part | Expected verdict |
|---|---|---|
| `hybrid-identical.pdf` | same data as the embedded `factur-x.xml` | `identical` |
| `hybrid-vat-manipulated.pdf` | VAT amount 19 % changed from 190,00 to 199,00, totals adjusted | `deviating` |
| `hybrid-iban-swapped.pdf` | a different IBAN than in the XML | `deviating` |

```sh
twinvoice check examples/
python examples/library_usage.py
```

Rebuild them with `python tests/pdfgen.py examples`.

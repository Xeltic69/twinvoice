# twinvoice

[![CI](https://github.com/Xeltic69/twinvoice/actions/workflows/ci.yml/badge.svg)](https://github.com/Xeltic69/twinvoice/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Xeltic69/twinvoice?sort=semver)](https://github.com/Xeltic69/twinvoice/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Language](https://img.shields.io/github/languages/top/Xeltic69/twinvoice)
[![Last commit](https://img.shields.io/github/last-commit/Xeltic69/twinvoice)](https://github.com/Xeltic69/twinvoice/commits/main)

**Status: alpha (v0.1.0).** Not legal or tax advice.

twinvoice checks whether the **visible PDF** of a ZUGFeRD / Factur-X hybrid e-invoice shows the
**same VAT-relevant data** as the **CII XML embedded in it**. A hybrid invoice is two invoices in one
file: the XML that software reads and the PDF page that people read. Nothing forces them to agree.
Under German VAT rules the XML wins. If the PDF shows different invoice details, it can count as a
second invoice under §14c UStG, and a changed IBAN on the PDF is a classic payment-fraud pattern.
twinvoice extracts both parts, searches every §14 / §14a UStG value of the XML in the PDF text
layer (allowing for German, English and French number and date formats), scans the PDF text the
other way for IBANs, VAT ids and totals that are not in the XML, and gives a verdict:
`identical`, `tolerated`, `deviating` or `unverifiable`. It is a Python library and a CLI with
text, JSON and SARIF output.

## Why this exists / what exists already

The BMF letter of 15 October 2025 on mandatory e-invoicing
([PDF](https://www.bundesfinanzministerium.de/Content/DE/Downloads/BMF_Schreiben/Steuerarten/Umsatzsteuer/Umsatzsteuer-Anwendungserlass/2025-10-15-einfuehrung-obligatorische-e-rechnung.pdf))
amends the UStAE:

- **UStAE 14.4 Abs. 3** (readability indent, sentences 5-6): in a hybrid format the structured part
  is the leading part; where the structured data and the image part differ, the structured data
  prevails.
- **UStAE 14c.1 Abs. 4a** (new): if the image part has no deviating invoice details under §§ 14, 14a
  UStG it is a content-identical copy. If it does have deviating details (the letter's example: a
  manipulated VAT amount), it may be a further invoice to be checked under §14c UStG. Technically
  caused minor deviations, clarifying or supplementary information (for example a shortened item
  description) and rounding differences are not objected to. Input VAT can only be deducted from the
  structured part.
- **UStAE 14.1 Abs. 14**: ZUGFeRD from version 2.0.1 is an admissible hybrid e-invoice format, except
  the MINIMUM and BASIC-WL profiles.

German businesses must be able to receive e-invoices since 1 January 2025; the issuing duty follows in
2027/2028 (§27 Abs. 38 UStG). The invoice details themselves are listed in
[§14 Abs. 4 UStG](https://www.gesetze-im-internet.de/ustg_1980/__14.html).

What already exists (checked December 2026):

- [ZUGFeRD/mustangproject](https://github.com/ZUGFeRD/mustangproject) (Java) validates the XML
  (schema, Schematron) and PDF/A conformance. It does not compare the PDF page with the XML.
- [akretion/factur-x](https://github.com/akretion/factur-x) (Python) extracts and embeds the XML.
  It does not compare either.
- Viewers such as the one at kostenlose-erechnung.de show both parts side by side, but say they do no
  automatic field comparison.
- Advice articles recommend a field-level comparison, but we found no open-source tool that does it.
  Document-management plugins (for example
  [paperless-ngx-erechnung](https://github.com/bitbetterde/paperless-ngx-erechnung)) show the XML data
  only.

twinvoice does **not** validate the XML against EN 16931 or the PDF against PDF/A. Use Mustang or the
KoSIT validator for that; twinvoice adds the PDF-vs-XML check that they lack.

## Install

From GitHub (twinvoice is not on PyPI):

```sh
pip install git+https://github.com/Xeltic69/twinvoice
```

Python 3.10 or newer. Dependencies: [pypdf](https://pypi.org/project/pypdf/) and
[defusedxml](https://pypi.org/project/defusedxml/), both pure Python.

## Quickstart

```sh
twinvoice check invoice.pdf
twinvoice check inbox/ --format json -o report.json     # all PDFs in a folder
twinvoice check out/*.pdf --mode issuer --format sarif -o twinvoice.sarif
```

```text
examples\hybrid-vat-manipulated.pdf: DEVIATING
  xml: factur-x.xml CII D16B (Factur-X / ZUGFeRD 2.x / XRechnung CII) urn:cen.eu:en16931:2017
  checked 25: 21 match, 0 tolerated, 4 missing (3 critical), 3 not in XML
  ! missing   BT-117  VAT breakdown S 19.00%: tax amount: '190.00'
    missing   BT-110  Total VAT amount: '204.00'
  ! missing   BT-112  Total with VAT: '1404.00'
  ! missing   BT-115  Amount due for payment: '1404.00'
  ! amount-not-in-xml: '199,00'  [USt 19 % auf 1.000,00 € 199,00 €]
  ! amount-not-in-xml: '213,00'  [Umsatzsteuer gesamt 213,00 €]
  ! amount-not-in-xml: '1.413,00'  [Gesamtbetrag 1.413,00 €]
```

## CLI

```text
twinvoice check FILE_OR_DIR... [--mode recipient|issuer] [--format text|json|sarif]
                               [--tolerance 0.01] [--fail-on deviating|tolerated|never]
                               [-v] [-o OUT]
twinvoice compare --xml invoice.xml --text visual.txt [same options]
twinvoice extract FILE.pdf [--xml-out x.xml] [--text-out x.txt]
```

- `check` reads hybrid PDFs. Directories are searched for `*.pdf`.
- `compare` compares a CII XML file with a UTF-8 text file. Use it when you render the visual part
  yourself, or with the golden vectors.
- `extract` writes the embedded XML and the text layer, for debugging.

Exit codes: `0` ok, `1` the `--fail-on` verdict was reached (default `deviating`), `2` unverifiable
input or usage error.

### Verdicts

| Verdict | Meaning |
|---|---|
| `identical` | every checked XML value is shown in the visual part and nothing extra was found |
| `tolerated` | only minor deviations (rounding within `--tolerance`, case, transliteration, punctuation, shortened item names) or non-critical values not shown |
| `deviating` | a critical value is not shown, or the visual part shows an IBAN, VAT id or total that is not in the XML |
| `unverifiable` | no embedded CII XML, unsupported syntax (UBL), malformed XML, or no text layer |

### Modes

- `recipient` (default, for incoming invoices). Critical values: invoice number (BT-1), issue date
  (BT-2), seller VAT id (BT-31) or tax number (BT-32) (one of them is enough, §14 Abs. 4 Nr. 2),
  payee IBAN (BT-84), taxable amount and VAT amount per rate (BT-116, BT-117), gross total (BT-112),
  amount due (BT-115).
- `issuer` (for issuer CI, before sending). Every value found in the XML must be visible.

### Values checked

| Value | EN 16931 | UStG | Matching |
|---|---|---|---|
| Invoice number | BT-1 | §14(4) Nr. 4 | whole word, letter-spaced text accepted |
| Issue date, delivery date, invoicing period, due date | BT-2, BT-72, BT-73/74, BT-9 | §14(4) Nr. 3, 6 | `15.03.2026`, `15.3.26`, `2026-03-15`, `15/03/2026`, `15. März 2026`, `March 15, 2026`, `15 mars 2026`, ... |
| Seller / buyer name, post code, city | BT-27, BT-44, BT-38, BT-53, BT-37, BT-52 | §14(4) Nr. 1 | case-insensitive; transliteration (ä→ae) and punctuation differences are `tolerated` |
| Seller street (first address line) | BT-35 | §14(4) Nr. 1 | whitespace collapsed; `Str.`/`Straße` differences are `tolerated`; house numbers must match |
| Seller VAT id, tax number; buyer VAT id | BT-31, BT-32, BT-48 | §14(4) Nr. 2, §14a | spaces, dots and slashes ignored |
| Payee IBAN | BT-84 | - | spaces ignored |
| Per VAT rate: taxable amount, rate, tax amount | BT-116, BT-119, BT-117 | §14(4) Nr. 7, 8 | `1.234,50`, `1,234.50`, `1 234,50`, `1'234.50`; rounding within `--tolerance` is `tolerated` |
| Net total, VAT total, gross total, amount due | BT-109, BT-110, BT-112, BT-115 | - | as above |
| Item names (first 50 lines) | BT-153 | §14(4) Nr. 5 | shortened names are `tolerated` |
| Word "Gutschrift" for self-billed invoices (type code 389) | BT-3 | §14(4) Nr. 10 | whole word |

Reverse scan of the visual text:

- every checksum-valid IBAN (ISO 13616 mod-97) that is not a payee or payer IBAN in the XML;
- VAT ids on lines with a VAT-id label (`USt-IdNr`, `VAT ID`, `N° TVA`, ...) and any `DE` + 9 digits,
  when they are not in the XML (skipped when the XML has no VAT id at all: then they are
  supplementary information);
- amounts with two decimals on lines with a total or VAT label (`Gesamtbetrag`, `zu zahlen`, `USt`,
  `Total TTC`, ...) that match no amount in the XML (lines about discounts or share capital are
  skipped).

## Library

```python
from twinvoice import check_pdf, compare

report = check_pdf("invoice.pdf", mode="recipient", tolerance="0.01")
print(report.verdict)  # identical | tolerated | deviating | unverifiable
for f in report.fields:  # FieldResult(key, label, bt, ustg, kind, value, status, critical, ...)
    if f.status != "match":
        print(f.bt, f.label, f.value, f.status)
for c in report.conflicts:  # Conflict(kind, value, line)
    print(c.kind, c.value)
data = report.to_dict()  # JSON-ready

# Without a PDF: XML bytes + visual text you extracted or rendered yourself
report = compare(xml_bytes, visual_text, mode="issuer")
```

Lower-level pieces: `extract()` (PDF → text + XML), `parse_cii()` (XML → values with BT ids),
`compare_invoice()`.

## Supported formats

- Factur-X 1.0 / ZUGFeRD 2.x hybrid PDFs, all profiles (MINIMUM and BASIC WL carry little data; the
  reverse scan for totals is skipped for them). Spec: [FeRD ZUGFeRD](https://www.ferd-net.de/)
  and [FNFE-MPE Factur-X](https://fnfe-mpe.org/factur-x/).
- ZUGFeRD 1.0 (`CrossIndustryDocument`).
- XRechnung in CII syntax embedded as `xrechnung.xml`.
- The XML is located by the file names fixed in these specifications (`factur-x.xml`,
  `zugferd-invoice.xml`, `ZUGFeRD-invoice.xml`, `xrechnung.xml`), else by any attachment with a CII
  root element.
- Element paths follow the CII binding of EN 16931 (EN 16931-3-3). UBL is not supported.

## Golden vectors

`tests/vectors/cases.json` lists 17 cases (CII XML file + visual text file + mode + expected verdict,
non-matching field statuses and conflict kinds). They are plain data files so ports in other
languages can reuse them. All data in them is fictitious.

## Tested against

The public [ZUGFeRD corpus](https://github.com/ZUGFeRD/corpus) (commit `02d4b56`, 2026-11-19,
Apache-2.0): 151 PDFs, run in 6.8 s on a laptop. Recipient mode:

| Verdict | Files |
|---|---|
| identical | 97 |
| tolerated | 34 |
| deviating | 15 |
| unverifiable | 5 |

We checked all 15 `deviating` files by hand against their PDF text and XML:

- **11 are genuine content mismatches between PDF and XML** in the sample files, for example a PDF
  showing invoice `RE-20190610/507` while its XML says `RE-20201121/508`; a PDF total of 1.589,80 EUR
  with an XML total of 119.00; a PDF showing a German invoice while the XML holds a French one; an
  XML issue date one year off; a different seller IBAN on the PDF (BASIC WL sample); a due amount of
  571.04 vs 572.04.
- **3 insurance samples** print the policy number but not the invoice number from the XML, which has
  an extra suffix (`00.123.456.7` vs `00.123.456.7-2014-1`). That is a real difference, though
  probably harmless.
- **1 is a policy decision**: a SEPA direct-debit sample prints the seller's own IBAN in the footer,
  and the XML has no payee IBAN. twinvoice flags any IBAN that is not in the XML on purpose.

Tool errors among the 15: none found. The 5 `unverifiable` files are a PDF without XML, two
pre-release ZUGFeRD drafts (`rsm:Invoice` root), a UBL file named `factur-x.xml` and an XML with an
invalid encoding declaration. The last three are intentional `fail` samples. The 34 `tolerated` files
come from 37 name values that matched only after transliteration or punctuation folding (for example
hyphenation in the PDF) and from non-critical values not shown (mostly buyer VAT ids and post codes).
**Not measured:** false negatives. The corpus has no ground truth for "PDF and XML agree", so we
cannot say how many `identical` verdicts hide a real difference that the presence-based matching
misses (see Limitations). Issuer mode on the same corpus: 97 identical, 19 tolerated, 30 deviating,
5 unverifiable.

## Limitations

- **Presence, not position.** A value counts as shown if it appears anywhere in the text layer. If a
  manipulated PDF still contains the original amount somewhere else, that field passes. The reverse
  scan of total and VAT lines catches the typical case (the manipulated amount appears on a total
  line), but not every case.
- **No OCR.** Scanned or image-only PDFs are `unverifiable`.
- Text extraction relies on pypdf. Unusual font encodings can produce garbled text, which then shows
  up as `missing` values.
- Only CII. UBL attachments and non-ZUGFeRD hybrid formats are `unverifiable`.
- The seller's first street address line is compared, with whitespace and `Str.`/`Straße`
  normalization. Additional address lines, the buyer's street and quantities are not compared yet.
  Line items: only names, first 50 lines.
- The reverse VAT-id scan only knows labelled lines and the German `DE` + 9 digit format.
- Dates are read only in format 102 (`CCYYMMDD`).
- The legal mapping (which values are critical, what counts as tolerated) is our reading of
  UStAE 14c.1 Abs. 4a. It is a documented assumption, not an official interpretation. The final
  §14c assessment is a matter for the tax adviser and the tax office.

## Development

```sh
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
ruff check . && ruff format --check . && pytest -q
python tests/pdfgen.py examples   # rebuild the example PDFs
```

## License

MIT, see [LICENSE](LICENSE). Copyright Xeltic69 and contributors.

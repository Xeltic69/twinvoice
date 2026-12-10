# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses semantic versioning.

## [Unreleased]

### Added
- Compare the seller's first street address line (BT-35), accepting whitespace and
  `Str.`/`Straße` variants and reporting missing or changed streets.

## [0.1.0] - 2026-12-10

### Added
- Extraction of the embedded invoice XML (`factur-x.xml`, `zugferd-invoice.xml`,
  `ZUGFeRD-invoice.xml`, `xrechnung.xml`, or any attachment with a CII root) and of the PDF text layer.
- CII reader for `CrossIndustryInvoice` (Factur-X 1.x, ZUGFeRD 2.x, XRechnung CII) and
  `CrossIndustryDocument` (ZUGFeRD 1.0) with EN 16931 business-term ids per value.
- Forward check: every §14 / §14a UStG relevant XML value (invoice number, dates, party names,
  post codes, cities, VAT id / tax number, IBAN, net and tax per rate, totals, item names) is searched
  in the visual text with locale-aware number and date variants.
- Reverse scan: checksum-valid IBANs, VAT ids and amounts on total/VAT lines in the visual text that
  are not in the XML.
- Verdicts `identical` / `tolerated` / `deviating` / `unverifiable`, recipient and issuer modes,
  configurable rounding tolerance.
- CLI `twinvoice check | compare | extract` with text, JSON and SARIF 2.1.0 output.
- 17 golden vectors in `tests/vectors/cases.json`, synthetic example PDFs.
- Real-world check on the ZUGFeRD corpus (151 PDFs).

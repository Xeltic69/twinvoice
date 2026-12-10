"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import __version__
from .check import check_pdf
from .cii import CiiError
from .compare import Report, compare
from .pdf import PdfError, extract
from .report import to_json, to_sarif, to_text

EPILOG = """\
verdicts:
  identical     every checked XML value is shown in the visual part, nothing extra
  tolerated     only minor technical deviations or rounding (UStAE 14c.1 Abs. 4a S. 3)
  deviating     a critical value is missing, or the visual part shows an IBAN, VAT id
                or total that is not in the XML (possible further invoice, §14c UStG)
  unverifiable  no embedded CII XML, unsupported syntax, or no text layer

exit codes: 0 ok, 1 --fail-on threshold reached, 2 unverifiable or usage error

modes:
  recipient  (default) critical = invoice number, issue date, seller VAT id or tax
             number, IBAN, net and VAT per rate, VAT total, gross total, amount due
  issuer     every value found in the XML must be visible (use in issuer CI)

This tool is not legal or tax advice.
"""

_RANK = {"identical": 0, "tolerated": 1, "deviating": 2}


def _tolerance(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"not a decimal number: {text!r}") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("tolerance must be >= 0")
    return value


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--mode", choices=("recipient", "issuer"), default="recipient")
    p.add_argument("--format", choices=("text", "json", "sarif"), default="text")
    p.add_argument(
        "--tolerance",
        type=_tolerance,
        default=Decimal("0.01"),
        help="maximum rounding difference for amounts (default 0.01)",
    )
    p.add_argument(
        "--fail-on",
        choices=("deviating", "tolerated", "never"),
        default="deviating",
        help="verdict that makes the exit code 1 (default deviating)",
    )
    p.add_argument("-v", "--verbose", action="store_true", help="also list matching values")
    p.add_argument("-o", "--output", type=Path, help="write the report to this file")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="twinvoice",
        description="Check that the visible PDF of a ZUGFeRD / Factur-X hybrid invoice shows "
        "the same VAT-relevant data as its embedded CII XML.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"twinvoice {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser(
        "check",
        help="check hybrid PDF invoices",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("files", nargs="+", type=Path, help="PDF files or directories")
    _common(p)

    p = sub.add_parser("compare", help="compare a CII XML file with a text file (no PDF)")
    p.add_argument("--xml", type=Path, required=True)
    p.add_argument("--text", type=Path, required=True, help="UTF-8 text of the visual part")
    _common(p)

    p = sub.add_parser("extract", help="write the embedded XML and the text layer of a PDF")
    p.add_argument("file", type=Path)
    p.add_argument("--xml-out", type=Path, help="where to write the embedded XML")
    p.add_argument("--text-out", type=Path, help="where to write the text layer")
    return parser


def _expand(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_dir():
            out.extend(sorted(x for x in p.rglob("*") if x.suffix.lower() == ".pdf"))
        else:
            out.append(p)
    return out


def _emit(reports: list[Report], args: argparse.Namespace) -> int:
    if args.format == "json":
        text = to_json(reports)
    elif args.format == "sarif":
        text = to_sarif(reports)
    else:
        text = to_text(reports, verbose=args.verbose)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    if any(r.verdict == "unverifiable" for r in reports):
        return 2
    if args.fail_on == "never":
        return 0
    threshold = _RANK[args.fail_on]
    return 1 if any(_RANK[r.verdict] >= threshold for r in reports) else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.command == "check":
        files = _expand(args.files)
        if not files:
            print("twinvoice: no PDF files found", file=sys.stderr)
            return 2
        reports = [check_pdf(f, mode=args.mode, tolerance=args.tolerance) for f in files]
        return _emit(reports, args)
    if args.command == "compare":
        try:
            report = compare(
                args.xml.read_bytes(),
                args.text.read_text(encoding="utf-8"),
                mode=args.mode,
                tolerance=args.tolerance,
            )
        except (OSError, CiiError) as exc:
            print(f"twinvoice: {exc}", file=sys.stderr)
            return 2
        report.file = str(args.text)
        return _emit([report], args)
    try:
        parts = extract(args.file)
    except (OSError, PdfError) as exc:
        print(f"twinvoice: {exc}", file=sys.stderr)
        return 2
    if args.xml_out and parts.xml:
        args.xml_out.write_bytes(parts.xml)
    if args.text_out:
        args.text_out.write_text(parts.text, encoding="utf-8")
    print(f"pages: {parts.pages}")
    print(f"attachments: {', '.join(parts.attachments) or '-'}")
    print(f"invoice xml: {parts.xml_name or '-'} ({len(parts.xml)} bytes)")
    print(f"text layer: {len(parts.text)} characters")
    return 0 if parts.xml else 2


if __name__ == "__main__":
    raise SystemExit(main())

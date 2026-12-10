"""High-level entry point: check one hybrid PDF."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from .cii import CiiError, parse_cii
from .compare import Report, compare_invoice
from .pdf import PdfError, extract

__all__ = ["check_pdf"]


def check_pdf(
    source: str | Path | bytes,
    *,
    mode: str = "recipient",
    tolerance: Decimal | str = "0.01",
) -> Report:
    """Extract XML and text from a hybrid PDF and compare them.

    Never raises for bad input files; problems give the verdict ``unverifiable``.
    """
    name = "" if isinstance(source, bytes) else str(source)
    try:
        parts = extract(source)
    except PdfError as exc:
        return Report(verdict="unverifiable", mode=mode, file=name, reasons=[str(exc)])
    if not parts.xml:
        why = "no embedded CII invoice XML found"
        if parts.attachments:
            why += f" (attachments: {', '.join(parts.attachments)})"
        return Report(verdict="unverifiable", mode=mode, file=name, reasons=[why])
    try:
        inv = parse_cii(parts.xml)
    except CiiError as exc:
        return Report(
            verdict="unverifiable",
            mode=mode,
            file=name,
            attachment=parts.xml_name,
            reasons=[str(exc)],
        )
    report = compare_invoice(inv, parts.text, mode=mode, tolerance=tolerance)
    report.file = name
    report.attachment = parts.xml_name
    return report

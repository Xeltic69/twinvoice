"""Extract the embedded structured invoice and the text layer from a hybrid PDF."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

__all__ = ["KNOWN_XML_NAMES", "PdfError", "PdfParts", "extract"]

# File names fixed by the specifications: Factur-X 1.x / ZUGFeRD 2.1+ ("factur-x.xml"),
# ZUGFeRD 2.0 ("zugferd-invoice.xml"), ZUGFeRD 1.0 ("ZUGFeRD-invoice.xml") and
# XRechnung embedded with the ZUGFeRD XRECHNUNG profile ("xrechnung.xml").
KNOWN_XML_NAMES = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml")


class PdfError(ValueError):
    """Raised when the PDF cannot be read."""


@dataclass
class PdfParts:
    text: str
    pages: int
    xml_name: str = ""
    xml: bytes = b""
    attachments: list[str] = field(default_factory=list)


def _is_cii(data: bytes) -> bool:
    head = data[:262144]  # skip long licence comments before the root element
    return b"CrossIndustryInvoice" in head or b"CrossIndustryDocument" in head


def extract(source: str | Path | bytes) -> PdfParts:
    """Read a PDF file (path or bytes) and return its text layer and embedded invoice XML."""
    try:
        if isinstance(source, bytes):
            reader = PdfReader(io.BytesIO(source))
        else:
            reader = PdfReader(str(source))
        if reader.is_encrypted:
            reader.decrypt("")
        pages = [page.extract_text() or "" for page in reader.pages]
        attachments = {name: blobs for name, blobs in reader.attachments.items() if blobs}
    except Exception as exc:  # pypdf raises many exception types on broken files
        raise PdfError(f"cannot read PDF: {exc}") from exc

    parts = PdfParts(text="\n".join(pages), pages=len(pages), attachments=sorted(attachments))
    ordered = sorted(
        attachments,
        key=lambda n: (n.lower() not in KNOWN_XML_NAMES, not n.lower().endswith(".xml"), n),
    )
    for name in ordered:
        data = attachments[name][0]
        if _is_cii(data):
            parts.xml_name, parts.xml = name, data
            break
    return parts

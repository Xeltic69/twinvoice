"""Build small hybrid test PDFs (text page + embedded XML) with pypdf only.

Usage as a script: ``python tests/pdfgen.py OUTDIR`` writes the example PDFs.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

VECTORS = Path(__file__).parent / "vectors"


def _escape(line: str) -> bytes:
    raw = line.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", rb"\(").replace(b")", rb"\)")


def make_pdf(lines: list[str], xml: bytes | None, xml_name: str = "factur-x.xml") -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    body = b"BT /F1 10 Tf 14 TL 50 800 Td\n"
    for line in lines:
        body += b"(" + _escape(line) + b") Tj T*\n"
    body += b"ET\n"
    stream = DecodedStreamObject()
    stream.set_data(body)
    page[NameObject("/Contents")] = writer._add_object(stream)
    if xml is not None:
        writer.add_attachment(xml_name, xml)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def vector_pdf(text_name: str, xml_name: str = "base_en16931.xml") -> bytes:
    lines = (VECTORS / text_name).read_text(encoding="utf-8").splitlines()
    return make_pdf(lines, (VECTORS / xml_name).read_bytes())


def main(outdir: str) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "hybrid-identical.pdf").write_bytes(vector_pdf("identical_de.txt"))
    (out / "hybrid-vat-manipulated.pdf").write_bytes(vector_pdf("vat_manipulated.txt"))
    (out / "hybrid-iban-swapped.pdf").write_bytes(vector_pdf("iban_swapped.txt"))
    print(f"wrote 3 example PDFs to {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "examples")

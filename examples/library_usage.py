"""Minimal library usage: check the example PDFs and print the verdicts."""

from pathlib import Path

from twinvoice import check_pdf

here = Path(__file__).parent
for pdf in sorted(here.glob("*.pdf")):
    report = check_pdf(pdf, mode="recipient")
    print(f"{pdf.name}: {report.verdict}")
    for conflict in report.conflicts:
        print(f"  {conflict.kind}: {conflict.value}")
    for field in report.fields:
        if field.status == "missing" and field.critical:
            print(f"  missing {field.bt} {field.label}: {field.value}")

"""Compare the structured part (CII XML) with the visual part (PDF text layer).

Legal background (Germany): UStAE 14.4 Abs. 3 S. 5-6 and UStAE 14c.1 Abs. 4a as amended by
the BMF letter of 15 October 2025. The structured part prevails; an image part with
deviating invoice details may be a further invoice under §14c UStG; minor technical
deviations, shortened item descriptions and rounding differences are not objected to.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from . import __version__
from .cii import Invoice, Value, parse_cii
from .textmatch import VisualText

__all__ = ["Conflict", "FieldResult", "Report", "compare", "compare_invoice"]

MODES = ("recipient", "issuer")
MIN_TEXT_CHARS = 20

# Lengths per the SWIFT IBAN registry for the countries most often seen on EU invoices.
IBAN_LENGTHS = {
    "AD": 24,
    "AT": 20,
    "BE": 16,
    "BG": 22,
    "CH": 21,
    "CY": 28,
    "CZ": 24,
    "DE": 22,
    "DK": 18,
    "EE": 20,
    "ES": 24,
    "FI": 18,
    "FR": 27,
    "GB": 22,
    "GR": 27,
    "HR": 21,
    "HU": 28,
    "IE": 22,
    "IS": 26,
    "IT": 27,
    "LI": 21,
    "LT": 20,
    "LU": 20,
    "LV": 21,
    "MC": 27,
    "MT": 31,
    "NL": 18,
    "NO": 15,
    "PL": 28,
    "PT": 25,
    "RO": 24,
    "SE": 24,
    "SI": 19,
    "SK": 24,
    "SM": 27,
}
VAT_PREFIXES = (
    "AT|BE|BG|CY|CZ|DE|DK|EE|EL|ES|FI|FR|HR|HU|IE|IT|LT|LU|LV|MT|NL|PL|PT|RO|SE|SI|SK|XI|GB"
)
_IBAN_RX = re.compile(r"(?<![A-Z0-9])([A-Z]{2}\d{2}(?: ?[A-Z0-9]){10,32})")
_VAT_LABEL = re.compile(
    r"(?i)(u\.?\s?st\.?[-\s]?id|umsatzsteuer[-\s]?id|ust[-\s]?idnr|vat\s*(?:id|no|reg|number|#)"
    r"|n°\s*tva|tva\s*intra|p\.?\s?iva|btw[-\s]?nr)"
)
_VAT_RX = re.compile(r"(?<![A-Z0-9])(" + VAT_PREFIXES + r")[ .\-]?((?:[0-9A-Z][ .]?){8,12})")
_DE_VAT_RX = re.compile(r"(?<![A-Z0-9])DE ?(\d{3} ?\d{3} ?\d{3})(?![0-9])")
_TOTAL_LABEL = re.compile(
    r"(?i)(gesamtbetrag|rechnungsbetrag|bruttobetrag|endbetrag|zahlbetrag|zu zahlen|gesamtsumme"
    r"|summe brutto|brutto|\bmwst\b|\bust\b|umsatzsteuer|mehrwertsteuer|\bvat\b|\btva\b"
    r"|grand total|total due|amount due|total ttc|net à payer|montant ttc|\btotal\b)"
)
_AMOUNT2 = re.compile(
    r"(?<![\d.,])[-\u2212]?(?:\d{1,3}(?:[.,' \u00a0\u202f]\d{3})+|\d+)[.,]\d{2}(?![\d]|[.,]\d)"
)
# Lines about discounts or share capital carry amounts that are not invoice totals.
_TOTAL_SKIP = re.compile(r"(?i)(rabatt|skonto|nachlass|discount|remise|escompte|capital|kapital)")


@dataclass
class FieldResult:
    key: str
    label: str
    bt: str
    ustg: str
    kind: str
    value: str
    status: str  # match | tolerated | missing
    critical: bool
    found_as: str = ""
    required: bool = True  # False when another value already satisfies the requirement


@dataclass
class Conflict:
    kind: str  # iban-not-in-xml | vat-id-not-in-xml | amount-not-in-xml
    value: str
    line: str


@dataclass
class Report:
    verdict: str  # identical | tolerated | deviating | unverifiable
    mode: str
    file: str = ""
    attachment: str = ""
    syntax: str = ""
    profile: str = ""
    currency: str = ""
    fields: list[FieldResult] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def summary(self) -> dict[str, int]:
        out = {
            "checked": len(self.fields),
            "match": 0,
            "tolerated": 0,
            "missing": 0,
            "missing_critical": 0,
            "conflicts": len(self.conflicts),
        }
        for f in self.fields:
            out[f.status] += 1
            if f.status == "missing" and f.critical:
                out["missing_critical"] += 1
        return out

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d = {"tool": "twinvoice", "version": __version__, **d, "summary": self.summary}
        return d


def _valid_iban(iban: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        return False
    s = iban[4:] + iban[:4]
    num = "".join(str(int(ch, 36)) for ch in s)
    return int(num) % 97 == 1


def find_ibans(text: str) -> list[tuple[str, str]]:
    """Return (IBAN, line) for every checksum-valid IBAN in the text."""
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        up = line.upper().replace("\u00a0", " ")
        pos = 0
        while m := _IBAN_RX.search(up, pos):
            raw = m.group(1)
            compact = raw.replace(" ", "")
            length = IBAN_LENGTHS.get(compact[:2])
            candidates = [length] if length else list(range(min(len(compact), 34), 14, -1))
            hit = next((n for n in candidates if len(compact) >= n and _valid_iban(compact[:n])), 0)
            if not hit:
                pos = m.start() + 1
                continue
            out.append((compact[:hit], line.strip()))
            seen = 0
            for i, ch in enumerate(raw):  # continue right after the IBAN just found
                seen += ch != " "
                if seen == hit:
                    pos = m.start() + i + 1
                    break
    return out


def find_vat_ids(text: str) -> list[tuple[str, str]]:
    """VAT ids on lines carrying a VAT-id label (and the line after it), plus any DE+9 digits."""
    lines = [ln.upper().replace("\u00a0", " ") for ln in text.splitlines()]
    ibans = {iban for iban, _ in find_ibans(text)}
    found: dict[str, str] = {}
    for i, line in enumerate(lines):
        labelled = bool(_VAT_LABEL.search(line)) or (
            i > 0 and bool(_VAT_LABEL.search(lines[i - 1]))
        )
        for rx in (_VAT_RX, _DE_VAT_RX) if labelled else (_DE_VAT_RX,):
            for m in rx.finditer(line):
                norm = "".join(ch for ch in m.group(0) if ch.isalnum())
                if len(norm) < 10 or sum(ch.isdigit() for ch in norm) < 7:
                    continue
                if norm.startswith("DE") and not re.fullmatch(r"DE\d{9}", norm):
                    continue  # German VAT ids are DE + 9 digits
                if any(norm[:10] in iban for iban in ibans):
                    continue
                found.setdefault(norm, line.strip())
    return list(found.items())


def _scan_conflicts(inv: Invoice, vt: VisualText, raw_text: str, tol: Decimal) -> list[Conflict]:
    conflicts: list[Conflict] = []
    limited = _limited_profile(inv.profile)
    for iban, line in find_ibans(raw_text):
        if limited and not inv.ibans:
            continue
        if iban not in inv.ibans:
            conflicts.append(Conflict("iban-not-in-xml", iban, line))
    for vat, line in find_vat_ids(raw_text):
        known = inv.vat_ids
        if not known:
            continue  # supplementary information (UStAE 14c.1 Abs. 4a S. 3); see notes
        if vat not in known and not any(vat.startswith(k) or k.startswith(vat) for k in known):
            conflicts.append(Conflict("vat-id-not-in-xml", vat, line))
    amounts = inv.all_amounts
    if amounts and not limited:
        from .textmatch import number_values

        for line in vt.lines:
            if not _TOTAL_LABEL.search(line) or _TOTAL_SKIP.search(line):
                continue
            if "%" in line and not re.search(r"\d[.,]\d{2}(?!\s?%)", line):
                continue
            for m in _AMOUNT2.finditer(line):
                raw = m.group(0)
                if re.match(r"\s?%", line[m.end() : m.end() + 2]):
                    continue
                # "19 163,16" may be a rate column followed by 163,16: try every suffix.
                parts = re.split(r"[ \u00a0\u202f]", raw)
                vals: set[Decimal] = set()
                for k in range(len(parts)):
                    vals |= {abs(v) for v in number_values("".join(parts[k:]))}
                if not vals:
                    continue
                if any(abs(v - a) <= tol for v in vals for a in amounts):
                    continue
                conflicts.append(Conflict("amount-not-in-xml", m.group(0).strip(), line))
    return conflicts


def _limited_profile(profile: str) -> bool:
    """MINIMUM and BASIC WL carry no VAT breakdown per line and often no payment data."""
    p = profile.lower()
    return p.endswith((":minimum", ":basicwl")) or "minimum" in p.rsplit(":", 1)[-1]


def _check_value(v: Value, vt: VisualText, tol: Decimal) -> tuple[str, str]:
    if v.kind == "amount":
        return vt.find_amount(v.value, tol)
    if v.kind == "percent":
        return vt.find_percent(v.value), ""
    if v.kind == "date":
        return vt.find_date(v.value), ""
    if v.kind in ("vatid", "iban", "taxnumber"):
        status = vt.find_compact_id(v.value)
        if status == "missing" and v.kind == "taxnumber":
            # Tax numbers are printed with slashes or spaces; compare digits only.
            digits = re.sub(r"\D", "", v.value)
            if len(digits) >= 10 and digits in re.sub(r"\D", "", vt.collapsed):
                status = "match"
        return status, ""
    if v.kind == "street":
        return vt.find_street(v.value), ""
    if v.kind == "name":
        if v.key.startswith("line_"):
            return vt.find_line_item(v.value), ""
        return vt.find_name(v.value), ""
    if v.kind == "keyword":
        return ("match" if vt.has_word(v.value) else "missing"), ""
    return vt.find_id(v.value), ""


def compare_invoice(
    inv: Invoice,
    text: str,
    *,
    mode: str = "recipient",
    tolerance: Decimal | str = "0.01",
) -> Report:
    """Compare an already parsed invoice with the visual text."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    tol = Decimal(str(tolerance))
    report = Report(
        verdict="unverifiable",
        mode=mode,
        syntax=inv.syntax,
        profile=inv.profile,
        currency=inv.currency,
    )
    if len(re.sub(r"\s", "", text)) < MIN_TEXT_CHARS:
        report.reasons.append("PDF has no usable text layer (scanned image?); OCR is out of scope")
        return report
    vt = VisualText(text)
    for v in inv.values:
        status, found = _check_value(v, vt, tol)
        critical = v.critical or mode == "issuer"
        report.fields.append(
            FieldResult(v.key, v.label, v.bt, v.ustg, v.kind, v.value, status, critical, found)
        )
    # Seller tax number and VAT id: §14(4) Nr. 2 needs only one of them on the invoice.
    group = [f for f in report.fields if f.key in ("seller_vat_id", "seller_tax_number")]
    if len(group) == 2 and any(f.status != "missing" for f in group):
        for f in group:
            if f.status == "missing":
                f.critical = False
                f.required = False
    report.conflicts = _scan_conflicts(inv, vt, text, tol)
    if not inv.vat_ids and find_vat_ids(text):
        report.notes.append("visual part shows VAT ids although the XML has none (supplementary)")
    if _limited_profile(inv.profile):
        report.notes.append(
            f"profile {inv.profile} carries no VAT breakdown or line data; the reverse scan "
            "skips totals, and IBANs when the XML has none"
        )

    for f in report.fields:
        if f.status == "missing" and f.critical:
            report.reasons.append(f"{f.label} ({f.bt}) {f.value!r} not found in the visual part")
    for c in report.conflicts:
        report.reasons.append(f"{c.kind}: {c.value!r} in visual line {c.line!r}")
    if not report.fields:
        report.reasons.append("no comparable values in the XML")
        return report
    counted = [f for f in report.fields if f.required]
    if any(f.status == "missing" and f.critical for f in counted) or report.conflicts:
        report.verdict = "deviating"
    elif any(f.status != "match" for f in counted):
        # Minor deviations, or non-critical values that the visual part does not show.
        report.verdict = "tolerated"
    else:
        report.verdict = "identical"
    return report


def compare(
    xml: bytes,
    text: str,
    *,
    mode: str = "recipient",
    tolerance: Decimal | str = "0.01",
) -> Report:
    """Compare CII XML bytes with the visual text of the same invoice."""
    return compare_invoice(parse_cii(xml), text, mode=mode, tolerance=tolerance)

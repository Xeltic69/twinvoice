"""Read the VAT-relevant values out of a UN/CEFACT Cross Industry Invoice (CII).

Supported syntaxes:

* ``CrossIndustryInvoice`` (CII D16B / D22B) as used by Factur-X 1.x and ZUGFeRD 2.x
  (all profiles) and by XRechnung in CII syntax.
* ``CrossIndustryDocument`` as used by ZUGFeRD 1.0.

Element lookup works on local names only, so namespace prefixes do not matter. The
element paths follow the EN 16931-3-3 CII binding (business term ids ``BT-n`` are given
for every field) and the ZUGFeRD 1.0 schema for the legacy syntax.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element

from defusedxml.ElementTree import fromstring

__all__ = ["CiiError", "Invoice", "Value", "parse_cii"]


class CiiError(ValueError):
    """Raised when the XML is not a CII invoice this tool understands."""


# Field kinds decide how a value is searched for in the visual text.
KINDS = ("id", "name", "date", "amount", "percent", "vatid", "taxnumber", "iban", "keyword")


@dataclass(frozen=True)
class Value:
    """One VAT-relevant value taken from the structured part."""

    key: str
    label: str
    kind: str
    value: str
    bt: str = ""
    ustg: str = ""
    critical: bool = False
    group: str = ""


@dataclass
class Invoice:
    syntax: str
    profile: str
    type_code: str
    currency: str
    values: list[Value] = field(default_factory=list)
    all_amounts: set[Decimal] = field(default_factory=set)
    ibans: set[str] = field(default_factory=set)
    vat_ids: set[str] = field(default_factory=set)


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _find(root: Element, path: str) -> list[Element]:
    """Resolve ``A|B/C|D`` style paths (alternatives per step) on local names."""
    current = [root]
    for step in path.split("/"):
        names = set(step.split("|"))
        current = [child for el in current for child in el if _local(child.tag) in names]
        if not current:
            return []
    return current


def _text(root: Element, path: str) -> str:
    for el in _find(root, path):
        if el.text and el.text.strip():
            return el.text.strip()
    return ""


def _texts(root: Element, path: str) -> list[str]:
    return [el.text.strip() for el in _find(root, path) if el.text and el.text.strip()]


def _dec(text: str) -> Decimal | None:
    try:
        return Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        return None


def _date(root: Element, path: str) -> str:
    """Return an ISO date for a ``udt:DateTimeString`` with format 102 (CCYYMMDD)."""
    for el in _find(root, path):
        raw = (el.text or "").strip()
        fmt = el.get("format", "102")
        if fmt == "102" and len(raw) == 8 and raw.isdigit():
            try:
                return date(int(raw[0:4]), int(raw[4:6]), int(raw[6:8])).isoformat()
            except ValueError:
                return ""  # not a calendar date; XML validation is out of scope
    return ""


TX = "SupplyChainTradeTransaction|SpecifiedSupplyChainTradeTransaction"
AGR = TX + "/ApplicableHeaderTradeAgreement|ApplicableSupplyChainTradeAgreement"
DLV = TX + "/ApplicableHeaderTradeDelivery|ApplicableSupplyChainTradeDelivery"
STL = TX + "/ApplicableHeaderTradeSettlement|ApplicableSupplyChainTradeSettlement"
SUM = (
    STL + "/SpecifiedTradeSettlementHeaderMonetarySummation"
    "|SpecifiedTradeSettlementMonetarySummation"
)
DOC = "ExchangedDocument|HeaderExchangedDocument"
CTX = "ExchangedDocumentContext|SpecifiedExchangedDocumentContext"
LINE = TX + "/IncludedSupplyChainTradeLineItem"

MAX_LINE_ITEMS = 50


def parse_cii(data: bytes) -> Invoice:
    """Parse CII XML bytes into an :class:`Invoice` with the values to cross-check."""
    try:
        root = fromstring(data)
    except Exception as exc:  # defusedxml raises several exception types
        raise CiiError(f"XML is not well-formed or forbidden: {exc}") from exc
    rootname = _local(root.tag)
    if rootname == "CrossIndustryInvoice":
        syntax = "CII D16B (Factur-X / ZUGFeRD 2.x / XRechnung CII)"
    elif rootname == "CrossIndustryDocument":
        syntax = "ZUGFeRD 1.0 CII"
    else:
        raise CiiError(f"unsupported root element {rootname!r} (only CII is supported)")

    inv = Invoice(
        syntax=syntax,
        profile=_text(root, CTX + "/GuidelineSpecifiedDocumentContextParameter/ID"),
        type_code=_text(root, DOC + "/TypeCode"),
        currency=_text(root, STL + "/InvoiceCurrencyCode"),
    )
    vals = inv.values

    def add(key: str, label: str, kind: str, value: str, bt: str, ustg: str, **kw: object) -> None:
        if value:
            vals.append(Value(key, label, kind, value, bt, ustg, **kw))  # type: ignore[arg-type]

    add(
        "invoice_number",
        "Invoice number",
        "id",
        _text(root, DOC + "/ID"),
        "BT-1",
        "§14(4) Nr. 4",
        critical=True,
    )
    add(
        "issue_date",
        "Invoice issue date",
        "date",
        _date(root, DOC + "/IssueDateTime/DateTimeString"),
        "BT-2",
        "§14(4) Nr. 3",
        critical=True,
    )
    if inv.type_code == "389":
        # Self-billed invoice: §14(4) Nr. 10 requires the word "Gutschrift".
        add(
            "self_billing_note",
            "Self-billing note 'Gutschrift'",
            "keyword",
            "Gutschrift",
            "BT-3",
            "§14(4) Nr. 10",
        )

    for role, bt_name, bt_vat, crit_vat in (
        ("Seller", "BT-27", "BT-31", True),
        ("Buyer", "BT-44", "BT-48", False),
    ):
        party = f"{AGR}/{role}TradeParty"
        prefix = role.lower()
        add(
            f"{prefix}_name",
            f"{role} name",
            "name",
            _text(root, party + "/Name"),
            bt_name,
            "§14(4) Nr. 1",
        )
        addr = party + "/PostalTradeAddress"
        if role == "Seller":
            add(
                "seller_street",
                "Seller street address",
                "street",
                _text(root, addr + "/LineOne"),
                "BT-35",
                "§14(4) Nr. 1",
            )
        add(
            f"{prefix}_postcode",
            f"{role} post code",
            "id",
            _text(root, addr + "/PostcodeCode"),
            "BT-38" if role == "Seller" else "BT-53",
            "§14(4) Nr. 1",
        )
        add(
            f"{prefix}_city",
            f"{role} city",
            "name",
            _text(root, addr + "/CityName"),
            "BT-37" if role == "Seller" else "BT-52",
            "§14(4) Nr. 1",
        )
        for reg in _find(root, party + "/SpecifiedTaxRegistration/ID"):
            scheme = reg.get("schemeID", "")
            text = (reg.text or "").strip()
            if not text:
                continue
            if scheme == "VA":
                inv.vat_ids.add(_norm_id(text))
                add(
                    f"{prefix}_vat_id",
                    f"{role} VAT identifier",
                    "vatid",
                    text,
                    bt_vat,
                    "§14(4) Nr. 2" if role == "Seller" else "§14a(1)",
                    critical=crit_vat,
                    group="seller_tax_id" if role == "Seller" else "",
                )
            elif scheme == "FC" and role == "Seller":
                add(
                    "seller_tax_number",
                    "Seller tax registration number",
                    "taxnumber",
                    text,
                    "BT-32",
                    "§14(4) Nr. 2",
                    critical=True,
                    group="seller_tax_id",
                )
    for text in _texts(
        root, AGR + "/SellerTaxRepresentativeTradeParty/SpecifiedTaxRegistration/ID"
    ):
        inv.vat_ids.add(_norm_id(text))

    add(
        "delivery_date",
        "Actual delivery date",
        "date",
        _date(root, DLV + "/ActualDeliverySupplyChainEvent/OccurrenceDateTime/DateTimeString"),
        "BT-72",
        "§14(4) Nr. 6",
    )
    period = STL + "/BillingSpecifiedPeriod"
    add(
        "period_start",
        "Invoicing period start",
        "date",
        _date(root, period + "/StartDateTime/DateTimeString"),
        "BT-73",
        "§14(4) Nr. 6",
    )
    add(
        "period_end",
        "Invoicing period end",
        "date",
        _date(root, period + "/EndDateTime/DateTimeString"),
        "BT-74",
        "§14(4) Nr. 6",
    )
    add(
        "due_date",
        "Payment due date",
        "date",
        _date(root, STL + "/SpecifiedTradePaymentTerms/DueDateDateTime/DateTimeString"),
        "BT-9",
        "",
    )

    for i, iban in enumerate(
        _texts(
            root,
            STL + "/SpecifiedTradeSettlementPaymentMeans/PayeePartyCreditorFinancialAccount/IBANID",
        )
    ):
        inv.ibans.add(_norm_id(iban))
        add(f"payee_iban_{i + 1}", "Payee IBAN", "iban", iban, "BT-84", "", critical=True)
    for iban in _texts(
        root, STL + "/SpecifiedTradeSettlementPaymentMeans/PayerPartyDebtorFinancialAccount/IBANID"
    ):
        inv.ibans.add(_norm_id(iban))

    for i, tax in enumerate(_find(root, STL + "/ApplicableTradeTax")):
        n = i + 1
        rate = _text(tax, "RateApplicablePercent|ApplicablePercent")
        cat = _text(tax, "CategoryCode")
        type_code = _text(tax, "TypeCode") or "VAT"
        is_vat = type_code == "VAT"  # e.g. ZF_INSURANCE_TAX is not VAT: §14 UStG does not apply
        what = "VAT breakdown" if is_vat else f"Other tax {type_code}"
        tag = f"{cat} {rate}%".strip() if rate else cat
        basis = _text(tax, "BasisAmount")
        vat = _text(tax, "CalculatedAmount")
        vat_dec = _dec(vat) if vat else None
        add(
            f"vat_{n}_basis",
            f"{what} {tag}: taxable amount",
            "amount",
            basis,
            "BT-116",
            "§14(4) Nr. 7" if is_vat else "",
            critical=is_vat,
        )
        add(
            f"vat_{n}_rate",
            f"{what} {tag}: rate",
            "percent",
            rate,
            "BT-119",
            "§14(4) Nr. 8" if is_vat else "",
        )
        add(
            f"vat_{n}_amount",
            f"{what} {tag}: tax amount",
            "amount",
            vat,
            "BT-117",
            "§14(4) Nr. 8" if is_vat else "",
            critical=is_vat and bool(vat_dec),
        )
        b, v = _dec(basis), vat_dec
        if b is not None and v is not None:
            inv.all_amounts.add(abs(b + v))  # per-rate gross, often printed

    add(
        "tax_basis_total",
        "Total without VAT",
        "amount",
        _text(root, SUM + "/TaxBasisTotalAmount"),
        "BT-109",
        "§14(4) Nr. 7",
    )
    tax_totals = _find(root, SUM + "/TaxTotalAmount")
    for el in tax_totals:
        cur = el.get("currencyID", "")
        text = (el.text or "").strip()
        if cur and inv.currency and cur != inv.currency:
            add(
                "tax_total_accounting",
                f"VAT total in accounting currency {cur}",
                "amount",
                text,
                "BT-111",
                "",
            )
        elif not any(v.key == "tax_total" for v in vals):
            # Not critical: §14(4) Nr. 8 is satisfied by the VAT amount per rate (BT-117).
            add("tax_total", "Total VAT amount", "amount", text, "BT-110", "§14(4) Nr. 8")
    add(
        "grand_total",
        "Total with VAT",
        "amount",
        _text(root, SUM + "/GrandTotalAmount"),
        "BT-112",
        "",
        critical=True,
    )
    add(
        "due_payable",
        "Amount due for payment",
        "amount",
        _text(root, SUM + "/DuePayableAmount"),
        "BT-115",
        "",
        critical=True,
    )

    for i, line in enumerate(_find(root, LINE)[:MAX_LINE_ITEMS]):
        add(
            f"line_{i + 1}_name",
            "Item name",
            "name",
            _text(line, "SpecifiedTradeProduct/Name"),
            "BT-153",
            "§14(4) Nr. 5",
        )

    for el in root.iter():
        if _local(el.tag).endswith("Amount") and el.text:
            d = _dec(el.text)
            if d is not None:
                inv.all_amounts.add(abs(d))
    return inv


def _norm_id(text: str) -> str:
    return "".join(ch for ch in text.upper() if ch.isalnum())

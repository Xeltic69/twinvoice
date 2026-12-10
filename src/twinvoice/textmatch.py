"""Locale-aware search of structured values in the visual (text layer) of an invoice."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

__all__ = ["NumberToken", "VisualText", "date_variants", "number_values"]

_SPACES = re.compile(r"[ \t\u00a0\u2007\u202f\u2009]+")
_NUM_TOKEN = re.compile(r"(?<![\w])[-+\u2212]?\d(?:[\d.,']*\d)?(?![\d])")
_NUM_SPACED = re.compile(
    r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f\u2009]\d{3})+(?:[.,]\d{1,2})?(?![\d])"
)
_GROUPS = (".", ",", "'")

MONTHS = {
    "de": [
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ],
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
    "fr": [
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ],
}


def _dec(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def number_values(token: str) -> set[Decimal]:
    """All plausible values of a printed number such as ``1.234,50`` or ``1,234.50``.

    Both decimal separators are tried, so ``1.234`` yields 1234 and 1.234.
    Grouping separators must split the integer part into groups of three digits.
    """
    token = token.replace("\u2212", "-").lstrip("+")
    sign = ""
    if token.startswith("-"):
        sign, token = "-", token[1:]
    out: set[Decimal] = set()
    if token.isdigit():
        d = _dec(sign + token)
        return {d} if d is not None else out
    for dec_sep in (".", ","):
        if token.count(dec_sep) > 1:
            continue
        if dec_sep in token:
            int_part, _, frac = token.rpartition(dec_sep)
        else:
            int_part, frac = token, ""
        if frac and not frac.isdigit():
            continue
        groups = re.split(r"[.,']", int_part)
        if len(groups) > 1 and (
            not 1 <= len(groups[0]) <= 3 or any(len(g) != 3 for g in groups[1:])
        ):
            continue
        digits = "".join(groups)
        if not digits.isdigit():
            continue
        d = _dec(f"{sign}{digits}.{frac}" if frac else f"{sign}{digits}")
        if d is not None:
            out.add(d)
    return out


@dataclass(frozen=True)
class NumberToken:
    text: str
    values: frozenset[Decimal]
    decimals: int
    percent: bool
    line: int


def date_variants(iso: str) -> list[str]:
    """Printed variants of an ISO date (German, English, French and ISO styles)."""
    y, m, d = iso.split("-")
    mi, di = int(m), int(d)
    out = [
        f"{d}.{m}.{y}",
        f"{di}.{mi}.{y}",
        f"{d}.{m}.{y[2:]}",
        f"{di}.{mi}.{y[2:]}",
        f"{y}-{m}-{d}",
        f"{d}/{m}/{y}",
        f"{d}-{m}-{y}",
        f"{m}/{d}/{y}",
        f"{y}/{m}/{d}",
        f"{y}{m}{d}",
    ]
    for names in MONTHS.values():
        name = names[mi - 1]
        out += [
            f"{di}. {name} {y}",
            f"{d}. {name} {y}",
            f"{di} {name} {y}",
            f"{name} {di}, {y}",
            f"{di}. {name[:3]}. {y}",
            f"{di} {name[:3]} {y}",
            f"{d}-{name[:3]}-{y}",
        ]
    return out


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


_TRANSLIT = str.maketrans(
    {
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "ß": "ss",
        "é": "e",
        "è": "e",
        "à": "a",
        "ç": "c",
        "ô": "o",
        "û": "u",
        "î": "i",
        "â": "a",
    }
)


def _squash(text: str) -> str:
    """Case-folded, transliterated, alphanumerics only."""
    folded = _fold(text).translate(_TRANSLIT)
    return "".join(ch for ch in folded if ch.isalnum())


class VisualText:
    """Pre-processed visual text with search helpers."""

    def __init__(self, text: str) -> None:
        text = unicodedata.normalize("NFKC", text.replace("\r\n", "\n").replace("\r", "\n"))
        self.raw = text
        self.lines = [_SPACES.sub(" ", ln).strip() for ln in text.split("\n")]
        self.collapsed = " ".join(ln for ln in self.lines if ln)
        self.folded = _fold(self.collapsed)
        self.nospace = re.sub(r"\s+", "", self.collapsed)
        self.upper_id = "".join(ch for ch in self.collapsed.upper() if ch.isalnum())
        self.squashed = _squash(self.collapsed)
        self.tokens = self._tokenize()

    def _tokenize(self) -> list[NumberToken]:
        toks: list[NumberToken] = []
        for no, line in enumerate(self.lines):
            seen: set[tuple[int, int]] = set()
            for rx in (_NUM_TOKEN, _NUM_SPACED):
                for m in rx.finditer(line):
                    if m.span() in seen:
                        continue
                    seen.add(m.span())
                    tok = m.group(0)
                    clean = re.sub(r"[ \u00a0\u202f\u2009]", "", tok)
                    vals = number_values(clean)
                    if not vals:
                        continue
                    tail = re.search(r"[.,](\d+)$", clean)
                    decimals = len(tail.group(1)) if tail else 0
                    percent = bool(re.match(r"\s?%", line[m.end() : m.end() + 2]))
                    toks.append(NumberToken(tok, frozenset(vals), decimals, percent, no))
        return toks

    # -- searches ---------------------------------------------------------------------------
    def has_word(self, value: str) -> bool:
        """Case-insensitive whole-word search on whitespace-collapsed text."""
        pat = r"(?<![\w])" + re.escape(_fold(re.sub(r"\s+", " ", value).strip())) + r"(?![\w])"
        return re.search(pat, self.folded) is not None

    def find_id(self, value: str) -> str:
        """Search an identifier. Returns ``match``, ``tolerated`` or ``missing``."""
        v = re.sub(r"\s+", " ", value).strip()
        if re.search(r"(?<![0-9A-Za-z])" + re.escape(v) + r"(?![0-9A-Za-z])", self.collapsed):
            return "match"
        compact = re.sub(r"\s+", "", v)
        if len(compact) >= 6 and compact in self.nospace:
            return "match"  # letter-spaced or wrapped text layer
        if self.has_word(v) or (
            len(compact) >= 6 and compact.casefold() in self.nospace.casefold()
        ):
            return "tolerated"
        return "missing"

    def find_street(self, value: str) -> str:
        """Compare a street line, accepting whitespace and Str./Straße variants."""
        if not value.strip():
            return "missing"
        if self.has_word(value):
            return "match"
        # Keep word/house-number boundaries: 42 must not match 420 or 42a.
        street = re.sub(r"str\.(?=\s|$)", "strasse", _fold(value))
        street = re.sub(r"\s+", " ", street).strip()
        visual = re.sub(r"str\.(?=\s|$)", "strasse", self.folded)
        pattern = r"(?<!\w)" + re.escape(street) + r"(?!\w)"
        return "tolerated" if re.search(pattern, visual) else "missing"

    def find_name(self, value: str) -> str:
        if self.has_word(value):
            return "match"
        sq = _squash(value)
        if sq and len(sq) >= 3 and sq in self.squashed:
            return "tolerated"
        return "missing"

    def find_line_item(self, value: str) -> str:
        """Item names may be shortened for presentation (UStAE 14c.1 Abs. 4a S. 3)."""
        status = self.find_name(value)
        if status != "missing":
            return status
        sq = _squash(value)
        if len(sq) >= 12 and sq[:12] in self.squashed:
            return "tolerated"
        return "missing"

    def find_compact_id(self, value: str) -> str:
        """VAT ids, IBANs, tax numbers: compare alphanumerics only."""
        norm = "".join(ch for ch in value.upper() if ch.isalnum())
        if norm and norm in self.upper_id:
            return "match"
        return "missing"

    def find_date(self, iso: str) -> str:
        for variant in date_variants(iso):
            if self.has_word(variant):
                return "match"
            if (
                len(variant) >= 8
                and re.sub(r"\s+", "", variant).casefold() in self.nospace.casefold()
            ):
                return "match"
        return "missing"

    def find_amount(self, value: str, tolerance: Decimal) -> tuple[str, str]:
        target = _dec(value.strip())
        if target is None:
            return "missing", ""
        target = abs(target)
        best: tuple[str, str] = ("missing", "")
        for tok in self.tokens:
            if tok.percent:
                continue
            vals = {abs(v) for v in tok.values}
            if target in vals:
                return "match", tok.text
            if (
                tolerance > 0
                and tok.decimals >= 1
                and any(abs(v - target) <= tolerance for v in vals)
            ):
                best = ("tolerated", tok.text)
        return best

    def find_percent(self, value: str) -> str:
        target = _dec(value.strip())
        if target is None:
            return "missing"
        return "match" if any(target in tok.values for tok in self.tokens) else "missing"

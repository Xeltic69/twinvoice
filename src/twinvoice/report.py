"""Render reports as text, JSON or SARIF 2.1.0."""

from __future__ import annotations

import json
from typing import Any

from . import __version__
from .compare import Report

__all__ = ["to_json", "to_sarif", "to_text"]

_RULES = {
    "missing-value": "A value of the structured part (XML) is not shown in the visual part.",
    "tolerated-value": "A value is shown only with a minor technical deviation or rounding.",
    "value-not-in-xml": "The visual part shows an IBAN, VAT id or total that is not in the XML.",
    "unverifiable": "The PDF could not be compared (no XML, unsupported syntax, no text layer).",
}


def _clean(text: str) -> str:
    """Escape control characters so file content cannot rewrite the terminal."""
    return "".join(ch if ch.isprintable() else f"\\x{ord(ch):02x}" for ch in text)


def to_text(reports: list[Report], *, verbose: bool = False) -> str:
    out: list[str] = []
    for r in reports:
        s = r.summary
        out.append(f"{_clean(r.file or '<input>')}: {r.verdict.upper()}")
        if r.attachment or r.syntax:
            out.append(
                f"  xml: {_clean(r.attachment)} {_clean(r.syntax)} {_clean(r.profile)}".rstrip()
            )
        if r.fields:
            out.append(
                f"  checked {s['checked']}: {s['match']} match, {s['tolerated']} tolerated, "
                f"{s['missing']} missing ({s['missing_critical']} critical), "
                f"{s['conflicts']} not in XML"
            )
        for f in r.fields:
            if f.status != "match" or verbose:
                flag = "!" if f.status == "missing" and f.critical else " "
                out.append(
                    f"  {flag} {f.status:<9} {f.bt:<7} {_clean(f.label)}: {_clean(f.value)!r}"
                    + (
                        f" (seen as {_clean(f.found_as)!r})"
                        if f.found_as and f.status != "match"
                        else ""
                    )
                )
        for c in r.conflicts:
            out.append(f"  ! {c.kind}: {_clean(c.value)!r}  [{_clean(c.line)[:90]}]")
        if r.verdict == "unverifiable":
            out.extend(f"  reason: {_clean(x)}" for x in r.reasons)
    return "\n".join(out)


def to_json(reports: list[Report]) -> str:
    data: Any = [r.to_dict() for r in reports]
    return json.dumps(data[0] if len(data) == 1 else data, indent=2, ensure_ascii=False)


def to_sarif(reports: list[Report]) -> str:
    results: list[dict[str, Any]] = []
    for r in reports:
        loc = [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": (r.file or "input").replace("\\", "/")}
                }
            }
        ]
        if r.verdict == "unverifiable":
            results.append(
                {
                    "ruleId": "unverifiable",
                    "level": "warning",
                    "locations": loc,
                    "message": {"text": "; ".join(r.reasons) or "unverifiable"},
                }
            )
        for f in r.fields:
            if f.status == "match":
                continue
            missing = f.status == "missing"
            level = ("error" if f.critical else "warning") if missing else "note"
            results.append(
                {
                    "ruleId": "missing-value" if missing else "tolerated-value",
                    "level": level,
                    "locations": loc,
                    "message": {
                        "text": f"{f.label} ({f.bt}) {f.value!r}: {f.status} in the visual part"
                    },
                    "properties": {"key": f.key, "bt": f.bt, "ustg": f.ustg},
                }
            )
        for c in r.conflicts:
            results.append(
                {
                    "ruleId": "value-not-in-xml",
                    "level": "error",
                    "locations": loc,
                    "message": {
                        "text": f"{c.kind}: {c.value!r} shown in the visual part but not in the XML"
                    },
                    "properties": {"kind": c.kind, "line": c.line},
                }
            )
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "twinvoice",
                        "version": __version__,
                        "informationUri": "https://github.com/Xeltic69/twinvoice",
                        "rules": [
                            {"id": k, "shortDescription": {"text": v}} for k, v in _RULES.items()
                        ],
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2, ensure_ascii=False)

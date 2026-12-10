"""Golden vectors: tests/vectors/cases.json (reusable by ports in other languages)."""

import json
from pathlib import Path

import pytest

from twinvoice import compare

VECTORS = Path(__file__).parent / "vectors"
CASES = json.loads((VECTORS / "cases.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_vector(case):
    report = compare(
        (VECTORS / case["xml"]).read_bytes(),
        (VECTORS / case["text"]).read_text(encoding="utf-8"),
        mode=case["mode"],
        tolerance=case["tolerance"],
    )
    assert report.verdict == case["verdict"]
    for f in report.fields:
        assert f.status == case["fields"].get(f.key, "match"), f.key
    assert sorted(c.kind for c in report.conflicts) == case["conflicts"]


def test_vector_files_exist():
    for case in CASES:
        assert (VECTORS / case["xml"]).is_file()
        assert (VECTORS / case["text"]).is_file()

"""Seeded random mutations: the comparator must never raise on odd input."""

import random
from pathlib import Path

from twinvoice import compare

VECTORS = Path(__file__).parent / "vectors"
XML = (VECTORS / "base_en16931.xml").read_bytes()
TEXT = (VECTORS / "identical_de.txt").read_text(encoding="utf-8")
ALPHABET = "0123456789.,'% €-/ \n\u00a0\u202fABCDEFGHIJKLMNOPQRSTUVWXYZäöüß()\x00"


def test_random_text_mutations_never_raise():
    rng = random.Random(1234)
    for _ in range(300):
        chars = list(TEXT)
        for _ in range(rng.randint(1, 40)):
            op = rng.random()
            pos = rng.randrange(len(chars) + 1)
            if op < 0.4 and chars:
                chars.pop(min(pos, len(chars) - 1))
            elif op < 0.8:
                chars.insert(pos, rng.choice(ALPHABET))
            else:
                chars[min(pos, len(chars) - 1)] = rng.choice(ALPHABET)
        report = compare(XML, "".join(chars))
        assert report.verdict in {"identical", "tolerated", "deviating", "unverifiable"}


def test_random_xml_value_mutations_never_raise():
    rng = random.Random(99)
    for _ in range(100):
        xml = XML.replace(b"1404.00", str(rng.uniform(-1e6, 1e6)).encode())
        xml = xml.replace(b"20260315", str(rng.randint(10000000, 99999999)).encode())
        compare(xml, TEXT)


def test_long_number_runs():
    compare(XML, "1" * 5000 + " " + ",".join(["123"] * 2000))

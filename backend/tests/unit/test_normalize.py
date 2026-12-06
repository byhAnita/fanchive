"""normalize() and simplify() against DESIGN section 6.

Expected values are hand-written in tests/fixtures/normalize/cases.json (UTF-8
data, so this source stays ASCII).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import example, find, given
from hypothesis import strategies as st

from fanchive.normalize.text import normalize, simplify

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "normalize" / "cases.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", CASES["normalize"], ids=lambda c: c["id"])
def test_normalize_cases(case):
    assert normalize(case["text"]) == case["norm"]


@pytest.mark.parametrize("case", CASES["simplify"], ids=lambda c: c["id"])
def test_simplify_cases(case):
    assert simplify(case["text"]) == case["norm"]


# Any code point, lone surrogates included: JSON from a platform can carry them.
# characters() includes them; text()'s default alphabet (UTF-8 only) does not.
ANY_TEXT = st.text(st.characters())


@given(ANY_TEXT)
@example(chr(0xD800))  # a lone surrogate, which OpenCC cannot encode
@example(chr(0xFDFA))  # NFKC: one character to 18
@example(chr(0xFB01) + chr(0xDF))  # fi ligature, sharp s: NFKC / case-fold to two
@example("[haha]" + chr(0x1F431))  # emoji code, and an emoji outside the BMP
def test_normalize_keeps_length(text):
    assert len(normalize(text)) == len(text)


@given(ANY_TEXT)
@example(chr(0xD800))
@example(chr(0xFDFA))
def test_simplify_keeps_length(text):
    assert len(simplify(text)) == len(text)


def test_length_tests_reach_surrogates():
    # The length tests are only as strong as their input: check it can produce one.
    assert find(ANY_TEXT, lambda t: any("\ud800" <= c <= "\udfff" for c in t))


TRAD = "".join(map(chr, [0x5F8C, 0x4F86, 0x7684, 0x9AEE, 0x578B]))  # hou lai de fa xing
SIMP = "".join(map(chr, [0x540E, 0x6765, 0x7684, 0x53D1, 0x578B]))  # the same, simplified
WIDE_LI = chr(0xFF2C) + chr(0xFF29)  # "LI" in full width


@pytest.mark.parametrize(
    "doc, query, passage",
    [
        ("Li Na: " + TRAD + " 2010", SIMP[3:], TRAD[3:]),
        ("Li Na: " + SIMP + " 2010", TRAD[3:], SIMP[3:]),
        ("[haha] Li Na: " + TRAD, WIDE_LI + " na", "Li Na"),
    ],
    ids=["simp query, trad text", "trad query, simp text", "full width query after emoji"],
)
def test_document_and_query_paths_meet_at_the_same_offset(doc, query, passage):
    # One normalize() for both sides; the match offset in the folded text must
    # point at the passage in the original, which is what the UI highlights.
    i = normalize(doc).find(normalize(query))
    assert doc[i : i + len(query)] == passage

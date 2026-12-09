"""Search folding: one normalize() for stored text and for queries (DESIGN section 6).

Every step maps one character to one character, so len(normalize(t)) == len(t)
and a match offset in the folded text is also the highlight offset in the
original. A step whose result for some character is longer than one character
(NFKC turns U+FB01 into "fi") leaves that character as it is.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence

import opencc

# Weibo emoji codes such as [haha], and Baidu link placeholders, on folded text:
# "[" + 1 to 8 CJK characters or ASCII letters and digits, not all digits, + "]".
EMOJI_CODE_RE = re.compile(r"\[(?![0-9]+\])[0-9a-z\u3400-\u4dbf\u4e00-\u9fff]{1,8}\]")

_T2S = opencc.OpenCC("t2s")


def _nfkc(c: str) -> str:
    return unicodedata.normalize("NFKC", c)


def _t2s(c: str) -> str:
    if "\ud800" <= c <= "\udfff":  # a lone surrogate has no UTF-8 form; OpenCC raises
        return c
    converted: str = _T2S.convert(c)  # opencc ships no type hints
    return converted


def _space(c: str) -> str:
    return " " if c.isspace() else c


class _FoldTable(dict[int, int]):
    """A str.translate table that computes each code point on first use.

    Converting one character at a time is what keeps t2s character-level:
    OpenCC's phrase rules need neighbours, and a lone character has none.
    """

    def __init__(self, steps: Sequence[Callable[[str], str]]) -> None:
        super().__init__()
        self._steps = steps

    def __missing__(self, cp: int) -> int:
        c = chr(cp)
        for step in self._steps:
            out = step(c)
            if len(out) == 1:
                c = out
        self[cp] = ord(c)
        return self[cp]


_FOLD = _FoldTable([_nfkc, _t2s, str.casefold, _space])
_SIMPLIFY = _FoldTable([_t2s])


def normalize(text: str) -> str:
    """The search form of a document text or a query; same length as `text`."""
    folded = text.translate(_FOLD)
    return EMOJI_CODE_RE.sub(lambda m: " " * len(m.group()), folded)


def simplify(pattern: str) -> str:
    """Character-level t2s only, for regex patterns: case, width and brackets
    stay, because a lower-cased \\D would mean \\d."""
    return pattern.translate(_SIMPLIFY)

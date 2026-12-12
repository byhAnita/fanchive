"""The server-side citation check (DESIGN 10, step 4; 10.1, 3-3 details).

A quote counts only if it occurs in the document it names. Both sides go through
normalize(), the same folding search uses, because a model often rewrites traditional
characters as simplified or full-width forms as half-width.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fanchive.agent.prompt import PromptDoc
from fanchive.normalize.text import normalize

MIN_QUOTE_CHARS = 2  # one character occurs almost anywhere and proves nothing


@dataclass(frozen=True)
class Quote:
    ref: str
    text: str


def quote_found(quote: str, doc: PromptDoc) -> bool:
    needle = normalize(quote).strip()
    if len(needle) < MIN_QUOTE_CHARS:
        return False
    return needle in doc.text_norm or (doc.title_norm is not None and needle in doc.title_norm)


def check(quotes: Sequence[Quote], docs: Mapping[str, PromptDoc]) -> tuple[list[Quote], int]:
    """The quotes that pass, in their order, and how many were dropped."""
    kept = [q for q in quotes if q.ref in docs and quote_found(q.text, docs[q.ref])]
    return kept, len(quotes) - len(kept)

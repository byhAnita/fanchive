"""Highlights as segments (DESIGN 7.3, DATAFLOW 3). Pure: no database.

Positions are code-point offsets into text_norm; by the length rule of DESIGN 6
they are the same offsets in text, so the segments cut the original text.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel

Span = tuple[int, int]  # [start, end) in code points

SNIPPET_WIDTH = 80
SNIPPET_LEAD = 20  # code points shown before the first hit


class Segment(BaseModel):
    text: str
    hit: bool


class Snippet(BaseModel):
    segments: list[Segment]
    cut_before: bool  # text precedes the window; the PWA draws the ellipsis
    cut_after: bool


def find_all(haystack: str, needle: str) -> list[Span]:
    """Every occurrence of needle, overlapping ones too ('aa' in 'aaa' twice)."""
    spans: list[Span] = []
    start = haystack.find(needle)
    while needle and start != -1:
        spans.append((start, start + len(needle)))
        start = haystack.find(needle, start + 1)
    return spans


def merge(spans: Iterable[Span]) -> list[Span]:
    """Sorted, with spans that overlap or touch joined; empty spans dropped."""
    merged: list[Span] = []
    for start, end in sorted(s for s in spans if s[1] > s[0]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def segments(
    text: str, spans: Iterable[Span], start: int = 0, end: int | None = None
) -> list[Segment]:
    """text[start:end] as plain and hit segments. Spans are clipped to the window."""
    end = len(text) if end is None else end
    out: list[Segment] = []
    pos = start
    for s, e in merge(spans):
        s, e = max(s, start), min(e, end)
        if s >= e:
            continue
        if s > pos:
            out.append(Segment(text=text[pos:s], hit=False))
        out.append(Segment(text=text[s:e], hit=True))
        pos = e
    if pos < end:
        out.append(Segment(text=text[pos:end], hit=False))
    return out


def snippet(text: str, spans: Iterable[Span]) -> Snippet:
    """A window of SNIPPET_WIDTH code points, starting SNIPPET_LEAD before the first hit."""
    merged = merge(spans)
    start = max(0, merged[0][0] - SNIPPET_LEAD) if merged else 0
    end = min(len(text), start + SNIPPET_WIDTH)
    return Snippet(
        segments=segments(text, merged, start, end),
        cut_before=start > 0,
        cut_after=end < len(text),
    )

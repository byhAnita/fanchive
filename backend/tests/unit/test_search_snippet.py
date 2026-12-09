"""Highlights as segments (DESIGN 7.3): positions, merging, the window."""

from __future__ import annotations

from fanchive.search.snippet import (
    SNIPPET_LEAD,
    SNIPPET_WIDTH,
    Segment,
    find_all,
    merge,
    segments,
    snippet,
)


def plain(text: str) -> Segment:
    return Segment(text=text, hit=False)


def hit(text: str) -> Segment:
    return Segment(text=text, hit=True)


def test_find_all_returns_every_occurrence_including_overlapping_ones():
    assert find_all("aaa", "aa") == [(0, 2), (1, 3)]
    assert find_all("abcabc", "bc") == [(1, 3), (4, 6)]
    assert find_all("abc", "x") == []


def test_merge_joins_overlapping_and_touching_spans_and_drops_empty_ones():
    assert merge([(5, 7), (0, 2), (1, 3), (3, 4), (6, 6), (9, 9)]) == [(0, 4), (5, 7)]


def test_segments_cover_the_whole_text_in_order():
    assert segments("a\u5389\u5a1cb\u5389\u5a1c", [(1, 3), (4, 6)]) == [
        plain("a"),
        hit("\u5389\u5a1c"),
        plain("b"),
        hit("\u5389\u5a1c"),
    ]
    assert segments("abc", []) == [plain("abc")]
    assert segments("", []) == []


def test_segments_clip_hits_to_the_window():
    assert segments("abcdef", [(0, 3), (4, 6)], 2, 5) == [hit("c"), plain("d"), hit("e")]
    # A hit that ends where the window starts leaves nothing, not an empty hit segment.
    assert segments("abcdef", [(0, 2)], 2, 6) == [plain("cdef")]


def test_an_emoji_outside_the_bmp_does_not_shift_the_highlight():
    # One code point in Python and Postgres, two UTF-16 units in JavaScript (DESIGN 6).
    text = "\U0001f431\U0001f431 \u5389\u5a1c"
    assert snippet(text, find_all(text, "\u5389\u5a1c")).segments == [
        plain("\U0001f431\U0001f431 "),
        hit("\u5389\u5a1c"),
    ]


def test_the_window_starts_a_lead_before_the_first_hit():
    text = "x" * 100 + "\u5389\u5a1c" + "y" * 200
    s = snippet(text, [(100, 102)])
    assert s.segments == [
        plain("x" * SNIPPET_LEAD),
        hit("\u5389\u5a1c"),
        plain("y" * (SNIPPET_WIDTH - SNIPPET_LEAD - 2)),
    ]
    assert (s.cut_before, s.cut_after) == (True, True)


def test_a_hit_near_the_start_opens_the_window_at_zero():
    s = snippet("ab\u5389\u5a1c" + "y" * 100, [(2, 4)])
    assert s.segments[0] == plain("ab")
    assert (s.cut_before, s.cut_after) == (False, True)


def test_hits_outside_the_window_are_not_shown():
    text = "\u5389\u5a1c" + "y" * 200 + "\u5389\u5a1c"
    s = snippet(text, [(0, 2), (202, 204)])
    assert [seg for seg in s.segments if seg.hit] == [hit("\u5389\u5a1c")]


def test_without_hits_the_window_is_the_start_of_the_text():
    s = snippet("z" * 100, [])
    assert s.segments == [plain("z" * SNIPPET_WIDTH)]
    assert (s.cut_before, s.cut_after) == (False, True)


def test_a_short_text_is_not_cut_and_an_empty_one_has_no_segments():
    assert snippet("abc", [(0, 1)]).model_dump() == {
        "segments": [{"text": "a", "hit": True}, {"text": "bc", "hit": False}],
        "cut_before": False,
        "cut_after": False,
    }
    assert snippet("", []).model_dump() == {"segments": [], "cut_before": False, "cut_after": False}

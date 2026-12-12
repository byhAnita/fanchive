"""Pieces of a sentence, the retrieval blend, and the cost rounding found by the
3-3 live smoke run (DESIGN 10.1)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fanchive.agent.providers import DEEPSEEK, estimate_cost
from fanchive.agent.verify import KEYWORD_SLOTS, TOP_K, blend
from fanchive.search.bigrams import pieces

T = datetime(2008, 1, 1, tzinfo=UTC)


def test_cjk_runs_give_overlapping_pairs_and_latin_or_digit_runs_stay_whole():
    assert pieces("她2008年第一次去北京") == [
        "她", "2008", "年第", "第一", "一次", "次去", "去北", "北京",
    ]  # fmt: skip


def test_pieces_come_from_the_normalized_text():
    # full-width letters, upper case and traditional characters, as normalize() maps them
    assert pieces("Ｄａｙ 單曲") == ["day", "单曲"]


def test_each_piece_once_in_first_seen_order():
    assert pieces("北京北京") == ["北京", "京北"]


def test_punctuation_and_spaces_give_no_piece():
    assert pieces("？！ ... ，") == []


def ranked(*names: str) -> list[tuple[uuid.UUID, datetime]]:
    return [(uuid.uuid5(uuid.NAMESPACE_DNS, n), T) for n in names]


def names_of(ids: list[uuid.UUID], *pool: str) -> list[str]:
    by_id = {uuid.uuid5(uuid.NAMESPACE_DNS, n): n for n in pool}
    return [by_id[i] for i in ids]


POOL = tuple("abcdefghxyz")


def test_the_keyword_slots_come_first_and_the_vector_list_fills_the_rest():
    assert (TOP_K, KEYWORD_SLOTS) == (8, 6)
    got = blend(ranked(*"abcdefg"), ranked("x", "a", "y", "z"), TOP_K)
    assert names_of(got, *POOL) == list("abcdef") + ["x", "y"]


def test_a_post_in_both_lists_is_taken_once():
    got = blend(ranked("a", "b"), ranked("a", "c", "d"), 4)
    assert names_of(got, *POOL) == ["a", "b", "c", "d"]


def test_a_short_vector_list_is_filled_from_the_rest_of_the_keyword_list():
    got = blend(ranked(*"abcdefgh"), ranked("x"), TOP_K)
    assert names_of(got, *POOL) == list("abcdef") + ["x", "g"]


def test_cost_has_no_float_noise():
    off_peak = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)  # a Saturday
    assert repr(estimate_cost(DEEPSEEK, "deepseek-flash", 600, 0, 42, off_peak)) == "0.0001152"

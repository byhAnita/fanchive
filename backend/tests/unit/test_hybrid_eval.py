"""RRF and the eval metrics on hand-worked examples (DESIGN 10.1, 3-2 details)."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime

import pytest

from fanchive.evalsearch import ndcg_at, recall_at
from fanchive.search import hybrid
from fanchive.search.hybrid import query_terms, rrf
from fanchive.search.query import SearchQuery

A, B, C, D = (uuid.UUID(int=i) for i in range(1, 5))
OLD = datetime(2008, 1, 1, tzinfo=UTC)
NEW = datetime(2020, 1, 1, tzinfo=UTC)


def test_rrf_sums_one_over_k_plus_rank() -> None:
    # A: 1/61 + 1/62, B: 1/62 + 1/61 (a tie, broken by date), C: 1/63, D: 1/63.
    fused = rrf([[(A, OLD), (B, NEW), (C, OLD)], [(B, NEW), (A, OLD), (D, NEW)]])
    assert [doc for doc, _ in fused] == [B, A, D, C]


def test_rrf_prefers_a_document_in_both_lists() -> None:
    fused = rrf([[(A, OLD), (B, OLD)], [(C, OLD), (B, OLD)]])
    assert fused[0][0] == B  # 2/62 beats 1/61


def test_rrf_k_changes_the_weight_of_the_top_rank() -> None:
    # B is third in both lists; A tops one list. k=60: B 2/63 > A 1/61. k=0: A 1/1 > B 2/3.
    x, y = uuid.UUID(int=8), uuid.UUID(int=9)
    lists = [[(A, NEW), (x, OLD), (B, OLD)], [(C, OLD), (y, OLD), (B, OLD)]]
    assert rrf(lists, k=60)[0][0] == B
    assert rrf(lists, k=0)[0][0] == A  # ties with C, newer


def test_query_terms_are_folded_and_split_on_spaces() -> None:
    assert query_terms("  Daybreak 杭州 ") == ["daybreak", "杭州"]
    assert query_terms("她第一次去北京") == ["她第一次去北京"]
    assert query_terms("   ") == []


def test_hybrid_refuses_keyword_fields_in_its_filters() -> None:
    with pytest.raises(ValueError, match="filters only"):
        hybrid._filters(SearchQuery.model_validate({"all": ["x"]}))


def test_recall_at_10_by_hand() -> None:
    ranked = ["x", "a", "y", "b"] + ["z"] * 6 + ["c"]
    assert recall_at(ranked, {"a", "b", "c"}) == pytest.approx(2 / 3)  # c is 11th
    assert recall_at([], {"a"}) == 0


def test_ndcg_at_10_by_hand() -> None:
    # hits at ranks 2 and 4 of 2 relevant: (1/log2 3 + 1/log2 5) / (1 + 1/log2 3)
    expected = (1 / math.log2(3) + 1 / math.log2(5)) / (1 + 1 / math.log2(3))
    assert ndcg_at(["x", "a", "y", "b"], {"a", "b"}) == pytest.approx(expected)
    assert ndcg_at(["a", "b"], {"a", "b"}) == pytest.approx(1.0)
    # the ideal is capped at 10 hits, so 12 relevant posts can still score 1
    many = {str(i) for i in range(12)}
    assert ndcg_at([str(i) for i in range(10)], many) == pytest.approx(1.0)

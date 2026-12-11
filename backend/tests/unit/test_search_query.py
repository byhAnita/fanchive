"""SearchQuery rules (DESIGN 7.1): folding, refusals, Shanghai years."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fanchive.search.query import SearchQuery


def test_terms_are_folded_like_documents():
    q = SearchQuery(all=[" \u53b2\u5a1c "], any=["\uff21\uff22\uff23"], not_terms=["Caf\u00e9"])
    assert (q.all_terms, q.any_terms, q.not_terms) == (["\u5389\u5a1c"], ["abc"], ["caf\u00e9"])


def test_a_term_that_folds_to_nothing_is_refused_not_dropped():
    with pytest.raises(ValidationError, match="nothing to search for"):
        SearchQuery(all=["[\u5fc3]"])  # an emoji code: spaces in text_norm
    with pytest.raises(ValidationError, match="nothing to search for"):
        SearchQuery(any=["\u5389\u5a1c", "   "])


def test_spaces_left_by_an_emoji_code_at_the_edge_are_trimmed():
    assert SearchQuery(all=["[\u5fc3]\u5389\u5a1c"]).all_terms == ["\u5389\u5a1c"]


def test_term_length_counts_code_points_as_typed():
    assert SearchQuery(all=["\U0001f600" * 50]).all_terms == ["\U0001f600" * 50]
    with pytest.raises(ValidationError, match="longer than 50"):
        SearchQuery(all=["a" * 51])


def test_at_most_ten_terms_per_list():
    SearchQuery(not_terms=["a"] * 10)
    with pytest.raises(ValidationError, match="at most 10"):
        SearchQuery(not_terms=["a"] * 11)


def test_the_regex_is_simplified_but_never_case_folded():
    q = SearchQuery(regex="\u53b2\\D[A-Z]")
    assert q.regex == "\u5389\\D[A-Z]"


@pytest.mark.parametrize("pattern", ["", "a" * 201])
def test_an_empty_or_long_regex_is_refused(pattern):
    with pytest.raises(ValidationError):
        SearchQuery(regex=pattern)


def test_years_are_shanghai_calendar_years():
    q = SearchQuery.model_validate({"from": 2010, "to": 2010})
    assert q.published_from() == datetime(2009, 12, 31, 16, 0, tzinfo=UTC)
    assert q.published_before() == datetime(2010, 12, 31, 16, 0, tzinfo=UTC)
    assert SearchQuery().published_from() is None and SearchQuery().published_before() is None


def test_years_out_of_order_are_refused():
    with pytest.raises(ValidationError, match="after"):
        SearchQuery.model_validate({"from": 2010, "to": 2009})


@pytest.mark.parametrize(
    "params",
    [{"role": ["star"]}, {"page": 0}, {"page_size": 0}, {"page_size": 51}, {"sort": "best"}],
)
def test_out_of_range_values_are_refused(params):
    with pytest.raises(ValidationError):
        SearchQuery.model_validate(params)


def test_an_unknown_parameter_is_refused():
    with pytest.raises(ValidationError, match="extra"):
        SearchQuery.model_validate({"al": ["x"]})


def test_offset_of_a_page():
    assert SearchQuery(page=3, page_size=20).offset == 40


# sort=semantic (DESIGN 10.1, 3-2b step 2 details)


def test_semantic_keeps_q_as_typed_only_trimmed():
    q = SearchQuery(q="  她第一次去北京 First ", sort="semantic")
    assert q.q == "她第一次去北京 First"


def test_semantic_needs_q():
    with pytest.raises(ValidationError, match="needs q"):
        SearchQuery(sort="semantic")


@pytest.mark.parametrize("sort", ["newest", "oldest"])
def test_q_is_refused_without_semantic(sort):
    with pytest.raises(ValidationError, match="only with sort=semantic"):
        SearchQuery(q="x", sort=sort)


@pytest.mark.parametrize("field", [{"all": ["a"]}, {"any": ["a"]}, {"not": ["a"]}, {"regex": "a"}])
def test_semantic_refuses_the_keyword_fields(field):
    with pytest.raises(ValidationError, match="all/any/not/regex are refused"):
        SearchQuery(q="x", sort="semantic", **field)


def test_semantic_takes_filters():
    q = SearchQuery(q="x", sort="semantic", source=["s"], **{"from": 2008, "to": 2009})
    assert (q.source, q.year_from, q.year_to) == (["s"], 2008, 2009)


def test_q_that_normalizes_to_nothing_is_refused():
    with pytest.raises(ValidationError, match="nothing to search for"):
        SearchQuery(q=" [心] ", sort="semantic")


def test_q_length():
    SearchQuery(q="a" * 200, sort="semantic")
    with pytest.raises(ValidationError, match="at most 200"):
        SearchQuery(q="a" * 201, sort="semantic")

"""bigram_list() on the test database (DESIGN 10.1, 3-3 live smoke run): a whole
Chinese sentence finds the posts that share its words, weighted by how rare each
piece is."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from test_semantic_db import add  # noqa: F401  (a fixture)

from fanchive.search.bigrams import bigram_list
from fanchive.search.hybrid import keyword_list
from fanchive.search.query import SearchQuery

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)
CLAIM = "她2008年第一次去北京"


def ranked_ids(db, sentence):
    with db.connect() as conn:
        return [doc_id for doc_id, _ in bigram_list(conn, sentence)]


def test_a_sentence_finds_the_post_sharing_most_of_its_words(db, add):  # noqa: F811
    trip = add("b1", "今天第一次去北京录节目")
    rain = add("b2", "北京下雨了", at=T0 + timedelta(days=1))
    add("b3", "我的狗叫豆豆")
    with db.connect() as conn:
        # why this exists: split on spaces, the sentence is one term that matches nothing
        assert keyword_list(conn, CLAIM, SearchQuery()) == []
    assert ranked_ids(db, CLAIM) == [trip, rain]


def test_a_piece_in_every_post_adds_nothing(db, add):  # noqa: F811
    add("a1", "厉娜今天唱歌")
    add("a2", "厉娜今天跳舞")
    dog = add("a3", "厉娜的豆豆")
    assert ranked_ids(db, "厉娜的豆豆") == [dog]  # 厉娜 is in all three: ln(3/3) = 0


def test_rarer_pieces_rank_higher_and_ties_go_oldest_first(db, add):  # noqa: F811
    dogs = [add(f"d{n}", "狗狗", at=T0 + timedelta(days=10 - n)) for n in range(3)]
    cat = add("c1", "猫猫", at=T0 + timedelta(days=30))
    add("x1", "无关")
    assert ranked_ids(db, "猫猫和狗狗") == [cat, *reversed(dogs)]


def test_the_title_counts(db, add):  # noqa: F811
    titled = add("t1", "")
    add("t2", "别的")
    with db.begin() as conn:
        conn.execute(
            text("UPDATE documents SET title = '北京', title_norm = '北京' WHERE id = :id"),
            {"id": titled},
        )
    assert ranked_ids(db, "去北京") == [titled]


def test_no_piece_means_no_query(db, add):  # noqa: F811
    add("p1", "？！")
    assert ranked_ids(db, "？！，") == []

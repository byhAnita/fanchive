"""Embeddings, vector and hybrid ranking on Postgres with pgvector (DESIGN 10.1, 3-2 details).

The encoder is a stand-in that maps known texts to chosen vectors, so the SQL is what
is under test: what gets embedded, idempotence, the cascade, cosine order, filters.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime

import numpy as np
import pytest
from sqlalchemy import insert, select, text, update

from fanchive.db.tables import Base, DocumentRow, EmbeddingRow
from fanchive.embed.encoder import Encoded
from fanchive.embed.specs import SPECS
from fanchive.embed.store import embed_documents, embed_input
from fanchive.evalsearch import NoEmbeddings, document_keys, run_model
from fanchive.evalsets import SearchCase
from fanchive.load import document_row
from fanchive.models import Document
from fanchive.search.hybrid import keyword_list, rrf, vector_list
from fanchive.search.query import SearchQuery

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)
SOURCE = "sina_blog:1"
NONE = SearchQuery()


class FakeEncoder:
    """Vectors from a dict keyed by the input text; unknown texts get [0, 0, 1]."""

    def __init__(self, vectors: dict[str, list[float]], name: str = "e5-small") -> None:
        self.spec = replace(SPECS["e5-small"], name=name, dims=3)
        self.vectors = vectors
        self.calls: list[list[str]] = []

    def encode(self, texts, kind) -> Encoded:
        self.calls.append(list(texts))
        rows = [self.vectors.get(t, [0.0, 0.0, 1.0]) for t in texts]
        array = np.array(rows, dtype=np.float32).reshape(len(rows), 3)
        return Encoded(array / np.linalg.norm(array, axis=1, keepdims=True), truncated=0)


@pytest.fixture
def add(db):
    with db.begin() as conn:
        conn.execute(
            text("INSERT INTO sources VALUES (:k, 'p', :k, 't', 'x', 'idol', '{}')"), {"k": SOURCE}
        )

    def add(external_id, body, *, title=None, at=T0) -> uuid.UUID:
        doc = Document(
            platform="sina_blog",
            source_key=SOURCE,
            external_id=external_id,
            url=f"https://example.org/{external_id}",
            role="idol",
            title=title,
            text=body,
            lang="zh",
            published_at=at,
            date_precision="exact",
            raw_path="r",
            fetched_at=T0,
            parser_version="v",
        )
        table = Base.metadata.tables["documents"]
        with db.begin() as conn:
            return conn.execute(
                insert(table).returning(table.c.id), [document_row(doc)]
            ).scalar_one()

    return add


def stored(db, model="e5-small") -> dict[uuid.UUID, str]:
    with db.connect() as conn:
        rows = conn.execute(
            select(EmbeddingRow.document_id, EmbeddingRow.input_sha256).where(
                EmbeddingRow.model == model
            )
        )
        return dict(rows.all())


def test_embed_stores_one_vector_per_document_with_text_and_a_rerun_changes_nothing(db, add):
    a = add("a", "北京", title="标题")
    b = add("b", "杭州")
    add("photo", "")  # a photo post: nothing to embed
    enc = FakeEncoder({})
    first = embed_documents(db, enc)
    assert (first.inserted, first.updated, first.unchanged, first.no_text) == (2, 0, 0, 1)
    assert enc.calls == [["标题\n北京", "杭州"]] or enc.calls == [["杭州", "标题\n北京"]]
    assert set(stored(db)) == {a, b}
    second = embed_documents(db, enc)
    assert (second.inserted, second.updated, second.unchanged) == (0, 0, 2)
    assert len(enc.calls) == 1  # nothing sent to the model the second time


def test_a_changed_text_is_embedded_again_and_an_emptied_one_is_deleted(db, add):
    a = add("a", "北京")
    b = add("b", "杭州")
    enc = FakeEncoder({})
    embed_documents(db, enc)
    before = stored(db)
    docs = DocumentRow.__table__
    with db.begin() as conn:
        conn.execute(update(docs).where(docs.c.id == a).values(text="上海", text_norm="上海"))
        conn.execute(update(docs).where(docs.c.id == b).values(text="", text_norm=""))
    counts = embed_documents(db, enc)
    assert (counts.updated, counts.deleted, counts.inserted) == (1, 1, 0)
    after = stored(db)
    assert set(after) == {a}
    assert after[a] != before[a]
    assert enc.calls[-1] == ["上海"]


def test_models_are_kept_apart(db, add):
    a = add("a", "北京")
    embed_documents(db, FakeEncoder({}, name="e5-small"))
    counts = embed_documents(db, FakeEncoder({}, name="bge-m3"))
    assert counts.inserted == 1  # the e5 row does not count for bge-m3
    assert set(stored(db, "bge-m3")) == {a}


def test_deleting_a_document_deletes_its_vectors(db, add):
    add("a", "北京")
    embed_documents(db, FakeEncoder({}))
    with db.begin() as conn:
        conn.execute(text("DELETE FROM documents"))
    assert stored(db) == {}


def test_a_stored_vector_reads_back_as_written(db, add):
    add("a", "北京")
    embed_documents(db, FakeEncoder({"北京": [3.0, 4.0, 0.0]}))
    with db.connect() as conn:
        (vector,) = conn.execute(select(EmbeddingRow.embedding)).scalars()
    assert vector == pytest.approx([0.6, 0.8, 0.0])


def test_vector_list_orders_by_cosine_distance_and_applies_filters(db, add):
    near = add("near", "x1", at=datetime(2009, 1, 1, tzinfo=UTC))
    mid = add("mid", "x2")
    far = add("far", "x3")
    embed_documents(
        db, FakeEncoder({"x1": [1.0, 0.1, 0.0], "x2": [1.0, 1.0, 0.0], "x3": [0.0, 1.0, 0.0]})
    )
    with db.connect() as conn:
        ranked = vector_list(conn, [1.0, 0.0, 0.0], "e5-small", NONE)
        assert [d for d, _ in ranked] == [near, mid, far]
        in_2008 = vector_list(
            conn,
            [1.0, 0.0, 0.0],
            "e5-small",
            SearchQuery.model_validate({"from": 2008, "to": 2008}),
        )
        assert [d for d, _ in in_2008] == [mid, far]
        assert vector_list(conn, [1.0, 0.0, 0.0], "bge-m3", NONE) == []
        assert len(vector_list(conn, [1.0, 0.0, 0.0], "e5-small", NONE, limit=2)) == 2


def test_keyword_list_ranks_by_terms_matched_then_newest(db, add):
    one_old = add("one_old", "北京", at=datetime(2007, 1, 1, tzinfo=UTC))
    one_new = add("one_new", "北京", at=datetime(2009, 1, 1, tzinfo=UTC))
    both = add("both", "北京和杭州", at=datetime(2006, 1, 1, tzinfo=UTC))
    add("none", "上海")
    titled = add("titled", "正文", title="杭州")
    with db.connect() as conn:
        ranked = keyword_list(conn, "北京 杭州", NONE)
        assert [d for d, _ in ranked] == [both, one_new, titled, one_old]  # titled: 2008
        assert keyword_list(conn, "   ", NONE) == []


def test_run_model_scores_each_ranking(db, add):
    hit = add("hit", "她去了首都")
    add("other", "天气很好")
    keys = document_keys(db)
    assert keys[hit] == f"{SOURCE}/hit"
    enc = FakeEncoder(
        {"她去了首都": [1.0, 0.0, 0.0], "天气很好": [0.0, 1.0, 0.0], "北京": [0.9, 0.1, 0.0]}
    )
    cases = [
        SearchCase(
            id="s01",
            lang="zh",
            kind="paraphrase",
            query="北京",
            relevant=[f"{SOURCE}/hit"],
            checked=True,
        )
    ]
    with pytest.raises(NoEmbeddings, match="fanchive embed --model e5-small"):
        run_model(db, cases, enc, keys)
    embed_documents(db, enc)
    run = run_model(db, cases, enc, keys)
    assert run.scores["vector"].recall["all"] == [1.0]
    assert run.scores["vector"].ndcg["paraphrase"] == [1.0]
    assert run.scores["keyword"].recall["all"] == [0.0]  # 北京 is not in the text
    assert run.misses == {"keyword": ["s01"], "vector": [], "hybrid": []}
    assert run.scores["hybrid"].recall["all"] == [1.0]


def test_rrf_over_real_lists(db, add):
    a = add("a", "北京")
    b = add("b", "杭州")
    embed_documents(db, FakeEncoder({"北京": [0.0, 1.0, 0.0], "杭州": [1.0, 0.0, 0.0]}))
    with db.connect() as conn:
        kw = keyword_list(conn, "北京", NONE)
        vec = vector_list(conn, [1.0, 0.0, 0.0], "e5-small", NONE)
    assert [d for d, _ in kw] == [a]
    assert [d for d, _ in vec] == [b, a]
    assert [d for d, _ in rrf([kw, vec])] == [a, b]  # a: 1/61 + 1/62 beats b: 1/61
    assert embed_input(None, "北京") == "北京"

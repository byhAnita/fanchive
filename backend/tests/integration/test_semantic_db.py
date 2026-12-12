"""The semantic sort through the API, and its startup checks (DESIGN 10.1, 3-2b step 2).

The encoder is a stand-in (texts mapped to chosen 3-d vectors), so what is under test
is the wiring: rank order kept through the page read, the cut at 50, paging, filters,
highlights, the 503 when no model is loaded, and the refusals at startup.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from fanchive import cli
from fanchive.api.app import create_app
from fanchive.api.semantic import SemanticSetupError, VectorCounts, load_semantic
from fanchive.api.settings import ApiSettings
from fanchive.db.tables import Base
from fanchive.embed.encoder import Encoded, ModelMissing
from fanchive.embed.specs import SPECS
from fanchive.embed.store import embed_documents
from fanchive.load import document_row
from fanchive.models import Document

T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)
BLOG = "sina_blog:1"
MIRROR = "baidu_mirror:1"
ON = ApiSettings(semantic_model="e5-small", models_dir=Path("/models"))


class FakeEncoder:
    """Vectors from a dict keyed by the input text; unknown texts get [0, 0, 1]."""

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.spec = replace(SPECS["e5-small"], dims=3)
        self.vectors = vectors
        self.calls: list[tuple[list[str], str]] = []

    def encode(self, texts, kind) -> Encoded:
        self.calls.append((list(texts), kind))
        rows = [self.vectors.get(t, [0.0, 0.0, 1.0]) for t in texts]
        array = np.array(rows, dtype=np.float32).reshape(len(rows), 3)
        return Encoded(array / np.linalg.norm(array, axis=1, keepdims=True), truncated=0)


@pytest.fixture
def add(db):
    with db.begin() as conn:
        for key in (BLOG, MIRROR):
            conn.execute(
                text("INSERT INTO sources VALUES (:k, 'p', :k, 't', 'x', 'idol', '{}')"),
                {"k": key},
            )

    def add(external_id, body, *, at=T0, source=BLOG) -> uuid.UUID:
        doc = Document(
            platform=source.split(":")[0],
            source_key=source,
            external_id=external_id,
            url=f"https://example.org/{external_id}",
            role="idol",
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


def client(db, encoder) -> TestClient:
    return TestClient(create_app(db, ON, encoder))


def ids(response) -> list[str]:
    return [r["id"] for r in response.json()["results"]]


def test_vector_rank_order_survives_the_page_read(db, add):
    """Stored A, B, C; the vectors rank A, C, B. The page is read with `IN`, which
    returns rows in no promised order, so the rank must be restored afterwards."""
    vectors = {"sunset": [1, 0, 0], "a": [1, 0, 0], "b": [0, 1, 0], "c": [0.8, 0.2, 0]}
    a, b, c = add("a", "a"), add("b", "b"), add("c", "c")
    encoder = FakeEncoder(vectors)
    embed_documents(db, encoder)
    response = client(db, encoder).get("/api/search", params={"q": "sunset", "sort": "semantic"})
    assert response.status_code == 200
    assert ids(response) == [str(a), str(c), str(b)]
    assert response.json()["total"] == 3
    assert encoder.calls[-1] == (["sunset"], "query")


def test_a_post_in_both_lists_comes_first_and_its_words_are_marked(db, add):
    """B is only third by vector but the only keyword hit: RRF puts it first."""
    vectors = {"海边": [1, 0, 0], "x1": [1, 0, 0], "x2": [0.9, 0.1, 0]}
    add("x1", "x1")
    add("x2", "x2")
    hit = add("b", "去海边了")  # in the keyword list, vector [0, 0, 1]
    encoder = FakeEncoder(vectors)
    embed_documents(db, encoder)
    response = client(db, encoder).get("/api/search", params={"q": "海边", "sort": "semantic"})
    first = response.json()["results"][0]
    assert first["id"] == str(hit)
    marked = [s["text"] for s in first["snippet"]["segments"] if s["hit"]]
    assert marked == ["海边"]


def test_the_ranking_is_cut_at_50_and_paged(db, add):
    """Each list stops at 50 by itself; here the two together hold more than 50
    posts (the keyword list takes the 50 newest, the vector list the even ones
    first), so only the cut keeps the ranking at 50."""
    vectors = {"\u6d77": [1, 0, 0]}
    for n in range(60):
        body = f"\u6d77{n}"
        vectors[body] = [1, 0, 0] if n % 2 == 0 else [0, 1, 0]
        add(f"d{n}", body, at=T0 + timedelta(days=n))
    encoder = FakeEncoder(vectors)
    embed_documents(db, encoder)
    api = client(db, encoder)
    pages = [
        api.get("/api/search", params={"q": "\u6d77", "sort": "semantic", "page": p}).json()
        for p in (1, 2, 3, 4)
    ]
    assert [page["total"] for page in pages] == [50, 50, 50, 50]
    assert [len(page["results"]) for page in pages] == [20, 20, 10, 0]
    seen = [r["id"] for page in pages for r in page["results"]]
    assert len(set(seen)) == 50


def test_filters_apply_to_both_lists(db, add):
    vectors = {"海": [1, 0, 0], "海边": [1, 0, 0], "海水": [1, 0, 0]}
    kept = add("a", "海边", source=BLOG)
    add("b", "海水", source=MIRROR)  # a keyword and a vector hit, other source
    add("c", "海边", at=datetime(2012, 6, 1, tzinfo=UTC))  # other year
    encoder = FakeEncoder(vectors)
    embed_documents(db, encoder)
    params = {"q": "海", "sort": "semantic", "source": BLOG, "from": 2008, "to": 2008}
    response = client(db, encoder).get("/api/search", params=params)
    assert ids(response) == [str(kept)]


def test_no_model_loaded_is_a_503_of_its_own_type(db, add):
    add("a", "a")
    response = TestClient(create_app(db, ApiSettings())).get(
        "/api/search", params={"q": "a", "sort": "semantic"}
    )
    assert response.status_code == 503
    assert response.json()["type"] == "semantic_unavailable"
    assert response.headers["cache-control"] == "no-store"


def test_keyword_search_does_not_touch_the_encoder(db, add):
    add("a", "海边")
    encoder = FakeEncoder({})
    response = client(db, encoder).get("/api/search", params={"all": "海"})
    assert response.json()["total"] == 1
    assert encoder.calls == []


# --- startup ---


def loader_returning(encoder, calls):
    def load(spec, folder):
        calls.append((spec.name, folder))
        return encoder

    return load


def test_off_loads_nothing(db):
    calls: list = []
    assert load_semantic(db, ApiSettings(), loader_returning(None, calls)) is None
    assert calls == []


def test_no_vector_at_all_refuses_to_start(db, add):
    add("a", "a")
    calls: list = []
    with pytest.raises(SemanticSetupError, match="run `fanchive embed --model e5-small`"):
        load_semantic(db, ON, loader_returning(FakeEncoder({}), calls))
    assert calls == []  # refused before the model is loaded


def test_vectors_present_load_the_model_and_count_the_rest(db, add):
    encoder = FakeEncoder({})
    add("a", "a")
    add("b", "b")
    embed_documents(db, encoder)
    add("c", "c")  # loaded after the embed run
    calls: list = []
    semantic = load_semantic(db, ON, loader_returning(encoder, calls))
    assert semantic is not None
    assert semantic.encoder is encoder
    assert semantic.counts == VectorCounts(current=2, pending=1)
    assert calls == [("e5-small", Path("/models"))]


def test_an_empty_database_may_start(db):
    calls: list = []
    semantic = load_semantic(db, ON, loader_returning(FakeEncoder({}), calls))
    assert semantic is not None
    assert semantic.counts == VectorCounts(current=0, pending=0)


def test_missing_model_files_refuse_to_start(db, add):
    encoder = FakeEncoder({})
    add("a", "a")
    embed_documents(db, encoder)

    def missing(spec, folder):
        raise ModelMissing("e5-small: missing or incomplete model.onnx")

    with pytest.raises(SemanticSetupError, match="missing or incomplete"):
        load_semantic(db, ON, missing)


def test_serve_passes_the_loaded_model_to_the_app(db, add, test_url, monkeypatch, capsys):
    encoder = FakeEncoder({})
    add("a", "a")
    embed_documents(db, encoder)
    monkeypatch.setenv("DATABASE_URL", test_url)
    monkeypatch.setenv("SEMANTIC_MODEL", "e5-small")
    monkeypatch.setenv("MODELS_DIR", "/models")
    monkeypatch.setattr("fanchive.api.semantic.load_encoder", lambda spec, folder: encoder)
    ran = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: ran.append(app))
    assert cli.main(["serve"]) == 0
    assert ran[0].state.encoder is encoder
    assert "1 documents with a vector, 0 without" in capsys.readouterr().err


def test_serve_refuses_to_start_without_vectors(db, add, test_url, monkeypatch, capsys):
    add("a", "a")
    monkeypatch.setenv("DATABASE_URL", test_url)
    monkeypatch.setenv("SEMANTIC_MODEL", "e5-small")
    monkeypatch.setenv("MODELS_DIR", "/models")
    ran = []
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: ran.append(app))
    assert cli.main(["serve"]) == 1
    assert ran == []
    assert "no document has a vector" in capsys.readouterr().err

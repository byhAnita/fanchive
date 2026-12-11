"""The real models, end to end (DESIGN 10.1, 3-2 details). Local only, never in CI.

Needs `fanchive models fetch NAME` first. Deselected by default (pyproject addopts);
run with `uv run pytest -m models`. A missing model fails here instead of skipping:
asking for this test means wanting it to run.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from tokenizers import Tokenizer

from fanchive.embed.encoder import HfTokenizer, load_encoder, load_tokenizer
from fanchive.embed.fetch import model_dir
from fanchive.embed.specs import SPECS

pytestmark = pytest.mark.models

# The repo's data/ folder, not $DATA_DIR: .env gives it relative to the repo root
# (./data), and pytest runs from backend/.
MODELS_DIR = Path(__file__).resolve().parents[3] / "data" / "models"
QUERY_ZH = "第一次去北京"
QUERY_EN = "a trip to Beijing"
ANSWER = "今天终于到了北京，天安门比电视上看到的还要大。"
UNRELATED = "新歌下周发布，大家记得去听。"


@pytest.mark.parametrize("name", ["e5-small", "minilm-l12"])
def test_a_query_is_closer_to_the_post_that_answers_it(name: str) -> None:
    enc = load_encoder(SPECS[name], MODELS_DIR)
    queries = enc.encode([QUERY_ZH, QUERY_EN], "query").vectors
    posts = enc.encode([ANSWER, UNRELATED], "passage").vectors
    similarity = queries @ posts.T  # unit vectors: dot product = cosine
    assert np.all(similarity[:, 0] > similarity[:, 1]), similarity
    np.testing.assert_allclose(np.linalg.norm(posts, axis=1), 1.0, rtol=1e-5)


# --- e5-small's sentencepiece tokenizer against its tokenizer.json (DESIGN 10.1, step 1b) ---

EVAL_DIR = Path(__file__).resolve().parents[3] / "eval"
EDGE_TEXTS = [
    "厉娜" * 400,  # far over 512 tokens: both must cut at the same place
    "這是繁體字，還有「引號」與全形標點！",
    "🐈",
    "🍐🍐🍐 ❄️",
    "First time in Beijing, the Forbidden City was huge.",
    "新歌上线啦 https://music.example.com/song?id=123&from=weibo #厉娜# @某人",
    "  前后有空格  \n\n第二段\t制表符",
    "ｆｕｌｌ ｗｉｄｔｈ ＡＢＣ １２３",
]


def eval_texts() -> tuple[list[str], list[str]]:
    queries = [json.loads(line)["query"] for line in (EVAL_DIR / "search.jsonl").open("rb")]
    claims = [json.loads(line)["claim"] for line in (EVAL_DIR / "claims.jsonl").open("rb")]
    return queries, claims


def comparison_texts() -> list[str]:
    """What the encoder would tokenise: prefix included."""
    queries, claims = eval_texts()
    spec = SPECS["e5-small"]
    return [spec.query_prefix + q for q in queries + claims] + [
        spec.passage_prefix + t for t in claims + EDGE_TEXTS
    ]


def test_e5_small_sentencepiece_gives_the_ids_of_tokenizer_json() -> None:
    spec = SPECS["e5-small"]
    assert spec.reference_tokenizer is not None
    base = model_dir(MODELS_DIR, spec)
    fast = load_tokenizer(spec, base / spec.tokenizer)
    reference = HfTokenizer(Tokenizer.from_file(str(base / spec.reference_tokenizer)), 512)
    texts = comparison_texts()
    assert len(texts) > 150
    for text in texts:  # one at a time: a batch pads every row to the longest
        got, want = fast.encode_batch([text]), reference.encode_batch([text])
        assert got.ids.tolist() == want.ids.tolist(), text[:40]
        assert got.truncated == want.truncated, text[:40]
    assert fast.encode_batch([EDGE_TEXTS[0]]).truncated == 1


def test_e5_small_vectors_do_not_change_with_the_tokenizer() -> None:
    # The stored vectors stay valid only if this holds (DESIGN 10.1, step 1b).
    spec = SPECS["e5-small"]
    assert spec.reference_tokenizer is not None
    enc = load_encoder(spec, MODELS_DIR)
    as_before = replace(spec, tokenizer=spec.reference_tokenizer, tokenizer_kind="hf")
    old = load_encoder(as_before, MODELS_DIR)
    queries, claims = eval_texts()
    for texts, kind in ((queries[:10], "query"), (claims[:10] + EDGE_TEXTS, "passage")):
        np.testing.assert_allclose(
            enc.encode(texts, kind).vectors, old.encode(texts, kind).vectors, atol=1e-6
        )

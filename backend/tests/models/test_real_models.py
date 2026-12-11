"""The real models, end to end (DESIGN 10.1, 3-2 details). Local only, never in CI.

Needs `fanchive models fetch NAME` first. Deselected by default (pyproject addopts);
run with `uv run pytest -m models`. A missing model fails here instead of skipping:
asking for this test means wanting it to run.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from fanchive.embed.encoder import load_encoder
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

"""`fanchive eval search`: how well each ranking finds the relevant posts (DESIGN 10.1, 3-2).

Two numbers per ranking, both over the top 10 and both from 0 to 1:
- recall@10: the share of a query's relevant posts that are in its top 10;
- nDCG@10: the same hits, weighted by position (a hit at rank 1 counts 1, at rank r
  1/log2(r + 1)), divided by the best score possible for that query.
Relevance is yes/no (the search set has no grades). Means over queries, overall and
per kind. Numbers only, no pass/fail: the call on them is Yuhan's.
"""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import Engine, func, select

from fanchive.db.tables import DocumentRow, EmbeddingRow
from fanchive.embed.encoder import Encoder
from fanchive.evalsets import SearchCase
from fanchive.search.hybrid import Ranked, keyword_list, rrf, vector_list
from fanchive.search.query import SearchQuery

K = 10
METHODS = ("keyword", "vector", "hybrid")
KINDS = ("exact", "variant", "paraphrase", "english")


class NoEmbeddings(Exception):
    pass


def recall_at(ranked: Sequence[str], relevant: set[str], k: int = K) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant)


def ndcg_at(ranked: Sequence[str], relevant: set[str], k: int = K) -> float:
    dcg = sum(1 / math.log2(rank + 1) for rank, key in enumerate(ranked[:k], 1) if key in relevant)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return dcg / ideal


@dataclass
class MethodScores:
    recall: dict[str, list[float]] = field(default_factory=dict)  # kind -> one per query
    ndcg: dict[str, list[float]] = field(default_factory=dict)

    def add(self, kind: str, recall: float, ndcg: float) -> None:
        for bucket, value in ((self.recall, recall), (self.ndcg, ndcg)):
            bucket.setdefault(kind, []).append(value)
            bucket.setdefault("all", []).append(value)


@dataclass
class ModelRun:
    model: str
    scores: dict[str, MethodScores]
    query_ms: float  # mean time to embed one query, on this machine
    misses: dict[str, list[str]]  # method -> ids of the queries with no hit in the top 10


def document_keys(engine: Engine) -> dict[uuid.UUID, str]:
    docs = DocumentRow.__table__
    with engine.connect() as conn:
        rows = conn.execute(select(docs.c.id, docs.c.source_key, docs.c.external_id))
        return {row.id: f"{row.source_key}/{row.external_id}" for row in rows}


def run_model(
    engine: Engine,
    cases: Sequence[SearchCase],
    encoder: Encoder,
    keys: dict[uuid.UUID, str],
    clock: Callable[[], float] = time.perf_counter,
) -> ModelRun:
    model = encoder.spec.name
    filters = SearchQuery()
    scores = {method: MethodScores() for method in METHODS}
    misses: dict[str, list[str]] = {method: [] for method in METHODS}
    elapsed = 0.0
    with engine.connect() as conn:
        stored = conn.execute(
            select(func.count()).select_from(EmbeddingRow).where(EmbeddingRow.model == model)
        ).scalar_one()
        if not stored:
            raise NoEmbeddings(f"no {model} embeddings; run `fanchive embed --model {model}`")
        for case in cases:
            started = clock()
            vector = encoder.encode([case.query], "query").vectors[0]
            elapsed += clock() - started
            lists: dict[str, Ranked] = {
                "keyword": keyword_list(conn, case.query, filters),
                "vector": vector_list(conn, vector.tolist(), model, filters),
            }
            lists["hybrid"] = rrf([lists["keyword"], lists["vector"]])
            relevant = set(case.relevant)
            for method, ranked in lists.items():
                ranked_keys = [keys[doc_id] for doc_id, _ in ranked]
                recall = recall_at(ranked_keys, relevant)
                scores[method].add(case.kind, recall, ndcg_at(ranked_keys, relevant))
                if recall == 0:
                    misses[method].append(case.id)
    return ModelRun(model, scores, 1000 * elapsed / len(cases), misses)


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def report(runs: Sequence[ModelRun], cases: Sequence[SearchCase]) -> list[str]:
    counts = {kind: sum(c.kind == kind for c in cases) for kind in KINDS}
    columns = ["all", *(kind for kind in KINDS if counts[kind])]
    head = "  ".join(f"{c} ({counts.get(c, len(cases))})".rjust(17) for c in columns)
    lines = [f"recall@{K} / nDCG@{K}, mean over queries", f"{'':22}{head}"]

    def row(label: str, s: MethodScores) -> str:
        cells = "  ".join(
            f"{mean(s.recall[c]):.2f} / {mean(s.ndcg[c]):.2f}".rjust(17) for c in columns
        )
        return f"{label:22}{cells}"

    lines.append(row("keyword", runs[0].scores["keyword"]))
    for run in runs:
        for method in ("vector", "hybrid"):
            lines.append(row(f"{method} {run.model}", run.scores[method]))
    lines.append("")
    for run in runs:
        lines.append(f"{run.model}: {run.query_ms:.1f} ms to embed one query (mean, this machine)")
        for method in ("vector", "hybrid"):
            missed = ", ".join(run.misses[method]) or "-"
            lines.append(f"  no hit in top {K}, {method}: {missed}")
    lines.append(f"  no hit in top {K}, keyword: {', '.join(runs[0].misses['keyword']) or '-'}")
    return lines

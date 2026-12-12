"""`fanchive embed`: keep the embeddings table in step with the documents for one model.

Same idempotence rule as `load` (DESIGN 4.3): a document is embedded when it has no
row for this model or its input changed; a second run changes nothing.
"""

from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine, delete, select
from sqlalchemy.dialects.postgresql import insert

from fanchive.db.tables import DocumentRow, EmbeddingRow
from fanchive.embed.encoder import Encoder


@dataclass
class EmbedCounts:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0
    no_text: int = 0
    truncated: int = 0
    seconds: float = 0.0


def embed_input(title: str | None, text: str) -> str | None:
    """Title and text, each trimmed, joined by a newline; None when both are empty.
    The display text, not text_norm: the model was trained on text as people write it."""
    parts = [p.strip() for p in (title, text) if p and p.strip()]
    return "\n".join(parts) if parts else None


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass
class Plan:
    """What embed would do for one model: one comparison of inputs and stored hashes,
    shared by `fanchive embed` and the API's startup check."""

    todo: list[tuple[uuid.UUID, str, str]]  # id, input, its hash: no row or a stale one
    gone: list[uuid.UUID]  # rows whose document now has no text
    stored: dict[uuid.UUID, str]
    unchanged: int
    no_text: int


def plan(conn: Connection, model: str) -> Plan:
    docs = DocumentRow.__table__
    emb = EmbeddingRow.__table__
    rows = conn.execute(select(docs.c.id, docs.c.title, docs.c.text)).all()
    stored = dict(
        conn.execute(
            select(emb.c.document_id, emb.c.input_sha256).where(emb.c.model == model)
        ).all()
    )
    result = Plan(todo=[], gone=[], stored=stored, unchanged=0, no_text=0)
    for row in rows:
        value = embed_input(row.title, row.text)
        if value is None:
            result.no_text += 1
            if row.id in stored:
                result.gone.append(row.id)
            continue
        digest = sha256_hex(value)
        if stored.get(row.id) == digest:
            result.unchanged += 1
        else:
            result.todo.append((row.id, value, digest))
    return result


def embed_documents(engine: Engine, encoder: Encoder) -> EmbedCounts:
    model = encoder.spec.name
    started = time.monotonic()
    counts = EmbedCounts()
    with engine.begin() as conn:
        p = plan(conn, model)
        todo, gone, stored = p.todo, p.gone, p.stored
        counts.unchanged, counts.no_text = p.unchanged, p.no_text
        if gone:
            conn.execute(
                delete(EmbeddingRow).where(
                    EmbeddingRow.model == model, EmbeddingRow.document_id.in_(gone)
                )
            )
        counts.deleted = len(gone)
        if todo:
            encoded = encoder.encode([value for _, value, _ in todo], "passage")
            counts.truncated = encoded.truncated
            now = datetime.now(UTC)
            values = [
                {
                    "document_id": doc_id,
                    "model": model,
                    "input_sha256": digest,
                    "embedding": vector.tolist(),
                    "embedded_at": now,
                }
                for (doc_id, _, digest), vector in zip(todo, encoded.vectors, strict=True)
            ]
            stmt = insert(EmbeddingRow).values(values)
            stmt = stmt.on_conflict_do_update(
                index_elements=["document_id", "model"],
                set_={
                    "input_sha256": stmt.excluded.input_sha256,
                    "embedding": stmt.excluded.embedding,
                    "embedded_at": stmt.excluded.embedded_at,
                },
            )
            conn.execute(stmt)
            counts.updated = sum(doc_id in stored for doc_id, _, _ in todo)
            counts.inserted = len(todo) - counts.updated
    counts.seconds = time.monotonic() - started
    return counts

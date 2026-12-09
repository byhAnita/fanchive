# ADR 0001: Postgres as the only datastore

Date: 2026-12-06. Status: accepted.

## Context

The first corpus (厉娜, 2005–2015) is estimated at tens of thousands of documents, up to a few hundred thousand with the full Tieba bar. We need keyword, regex and filtered search now, and vector search later.

## Decision

Use Postgres for documents, metadata and search. Add pg_bigm for Chinese keyword search if needed, and pgvector for embeddings in Phase 3. No Elasticsearch, Meilisearch or separate vector DB for now.

## Consequences

- One service to run, back up and snapshot.
- Regex uses Postgres POSIX syntax, which differs a little from PCRE; document it in the UI.
- Revisit if search latency on the full corpus exceeds about 500 ms at p95 after indexing.

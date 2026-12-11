# ADR 0002: pgvector for embeddings

Date: 2026-12-11. Status: accepted (Yuhan's OK to go ahead with 3-2, 2026-12-11).

## Context

Phase 3 adds semantic search: each document gets an embedding vector, and a query's vector is compared with them (DESIGN 10.1). The vectors need a store that can rank by cosine distance and apply the same filters as keyword search (years, sources). ADR 0001 planned pgvector for this.

The corpus is 325 documents today; Phase 4 sources may bring it to tens of thousands.

## Decision

Use the pgvector extension in the existing Postgres. The image becomes `pgvector/pgvector:0.8.7-pg16-trixie` on the laptop, in CI and on the server (from the next deploy). It is the official `postgres:16` image (same Postgres 16.16, Debian trixie, glibc 2.41) with the extension added, so the existing data volume is reused without a dump.

Vectors go in their own table, `embeddings(document_id, model, ...)`, so several models can be compared on the same data. No vector index for now: an exact scan of 325 rows takes milliseconds.

## Alternatives

- **A separate vector database** (Qdrant, Chroma): a second service to run, back up and keep in step with Postgres, and filters by year or source would have to be copied into it. Not worth it at this size.
- **Vectors in Python** (numpy over all rows on each query): works at 325 rows, but every query loads every vector, and it does not grow with Phase 4.
- **pgvector 1.0.0**: released 2026-12-08, three days before this ADR. 0.8.7 has been out a month; move up later on purpose.

## Consequences

- One service, one backup (`deploy/backup.sh` dumps the vectors with everything else).
- The image is no longer the plain official one; its tag pins the pgvector version, and a pgvector upgrade is an image change, done on purpose.
- Switching the image is safe only while the Postgres version and glibc stay the same (`en_US.utf8` text order comes from glibc). Check both before any future image change.
- Revisit if the corpus grows past about 100,000 vectors or vector queries exceed 100 ms: then add an HNSW index (a per-model expression index, since the column has no fixed dimension).

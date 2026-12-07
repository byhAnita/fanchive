"""`fanchive load`: one finished crawl run into Postgres, in one transaction (DESIGN 4.3).

Reading and parsing the run happens first, with no database. Writing then
happens inside one transaction: the sources row, the pack's aliases, the
documents (an upsert that skips unchanged rows) and the crawl_runs row.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Boolean, Connection, Engine, Table, delete, literal_column, or_
from sqlalchemy.dialects.postgresql import Insert, insert

from fanchive.crawl import open_source
from fanchive.db.tables import Base
from fanchive.fetch.store import RawRun, RawStore
from fanchive.models import Document
from fanchive.normalize.dates import SHANGHAI
from fanchive.normalize.text import normalize
from fanchive.packs import DateRange, Pack
from fanchive.sources.base import Source

log = logging.getLogger(__name__)

TABLES = Base.metadata.tables
DOCUMENT_KEY = ("source_key", "external_id")
# A row whose content is the same keeps the raw_path and fetched_at it was first stored with.
NOT_COMPARED = frozenset({"id", "fetched_at", "raw_path"})


class LoadError(ValueError):
    """The run cannot be loaded as it is; the database was not touched."""


@dataclass
class LoadCounts:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    out_of_range: int = 0


@dataclass(frozen=True)
class ParsedRun:
    source: Source
    run: RawRun
    documents: list[Document]  # in the pack's range only
    out_of_range: int


def _utc_now() -> datetime:
    return datetime.now(UTC)


def in_range(doc: Document, date_range: DateRange) -> bool:
    """The pack's range is in calendar days, read in Asia/Shanghai like the platforms."""
    day = doc.published_at.astimezone(SHANGHAI).date()
    return date_range.from_ <= day <= date_range.to


def read_run(pack: Pack, key: str, store: RawStore, run_id: str | None = None) -> ParsedRun:
    """Parse every saved response of the run. No database; raises before any write."""
    source = open_source(pack, key)
    run = store.finished_run(source.platform, key, run_id)
    documents: list[Document] = []
    seen: set[str] = set()
    out_of_range = 0
    for raw in run.responses():
        for doc in source.parse(raw):
            if doc.source_key != source.source_key:
                raise LoadError(f"{raw.url}: document of source {doc.source_key!r}")
            if doc.external_id in seen:
                raise LoadError(f"{raw.url}: external_id {doc.external_id!r} twice in one run")
            seen.add(doc.external_id)
            if in_range(doc, pack.range):
                documents.append(doc)
            else:
                out_of_range += 1
    return ParsedRun(source, run, documents, out_of_range)


def document_row(doc: Document) -> dict[str, Any]:
    """The documents row for doc, without id: Postgres makes it."""
    row = doc.model_dump()
    row["text_norm"] = normalize(doc.text)
    row["title_norm"] = None if doc.title is None else normalize(doc.title)
    row["content_hash"] = hashlib.sha256(row["text_norm"].encode("utf-8")).hexdigest()
    return row


def load(
    engine: Engine,
    pack: Pack,
    key: str,
    store: RawStore,
    *,
    run_id: str | None = None,
    now: Callable[[], datetime] = _utc_now,
) -> LoadCounts:
    parsed = read_run(pack, key, store, run_id)
    rows = [document_row(doc) for doc in parsed.documents]
    counts = LoadCounts(out_of_range=parsed.out_of_range)
    with engine.begin() as conn:  # one transaction: commit at the end, roll back on any error
        _upsert_source(conn, pack, key, parsed.source)
        _replace_aliases(conn, pack)
        counts.inserted, counts.updated = _upsert_documents(conn, rows)
        counts.unchanged = len(rows) - counts.inserted - counts.updated
        _record_run(conn, parsed, store, counts, now())
    log.info("loaded run %s: %s", parsed.run.id, counts)
    return counts


def _upsert(table: Table, keys: tuple[str, ...], *, compare: tuple[str, ...] = ()) -> Insert:
    """INSERT ... ON CONFLICT (keys) DO UPDATE SET every other column but id.
    With `compare`: only WHERE the stored row differs from the new one in one of them."""
    stmt = insert(table)
    new = stmt.excluded  # Postgres's name for the row that hit the conflict
    update = {name: new[name] for name in table.columns.keys() if name not in (*keys, "id")}
    where = or_(*(table.c[n].is_distinct_from(new[n]) for n in compare)) if compare else None
    return stmt.on_conflict_do_update(index_elements=keys, set_=update, where=where)


def _upsert_source(conn: Connection, pack: Pack, key: str, source: Source) -> None:
    cfg = pack.source(key)
    row = {
        "source_key": source.source_key,
        "pack": pack.pack,
        "key": key,
        "type": cfg.type,
        "platform": source.platform,
        "role": cfg.role,
        "name": cfg.name,
    }
    conn.execute(_upsert(TABLES["sources"], ("source_key",)), [row])


def _replace_aliases(conn: Connection, pack: Pack) -> None:
    aliases = TABLES["aliases"]
    conn.execute(delete(aliases).where(aliases.c.pack == pack.pack))
    rows = [
        {"pack": pack.pack, "entity_id": entity.id, "lang": lang, "alias": alias}
        for entity in pack.entities
        for lang, names in entity.aliases.items()
        for alias in dict.fromkeys(names)  # a name listed twice is one row
    ]
    if rows:
        conn.execute(insert(aliases), rows)


def _upsert_documents(conn: Connection, rows: list[dict[str, Any]]) -> tuple[int, int]:
    """(inserted, updated). A row equal to the stored one in every compared column
    is not written: the WHERE skips it, so RETURNING gives nothing for it.
    xmax is 0 on a row version no update has touched, i.e. a fresh insert."""
    if not rows:
        return 0, 0
    documents = TABLES["documents"]
    compare = tuple(
        name for name in documents.columns.keys() if name not in (*NOT_COMPARED, *DOCUMENT_KEY)
    )
    stmt = _upsert(documents, DOCUMENT_KEY, compare=compare).returning(
        literal_column("xmax = 0", Boolean).label("inserted")
    )
    flags = conn.execute(stmt, rows).scalars().all()
    inserted = sum(1 for flag in flags if flag)
    return inserted, len(flags) - inserted


def _record_run(
    conn: Connection, parsed: ParsedRun, store: RawStore, counts: LoadCounts, loaded_at: datetime
) -> None:
    finished = parsed.run.finished_record()
    row = {
        "source_key": parsed.source.source_key,
        "run_id": parsed.run.id,
        "raw_dir": parsed.run.path.relative_to(store.root).as_posix(),
        "started_at": parsed.run.started_at,
        "finished_at": datetime.fromisoformat(finished["finished_at"]),
        "crawl_counts": finished["counts"],
        "loaded_at": loaded_at,
        "load_counts": asdict(counts),
    }
    conn.execute(_upsert(TABLES["crawl_runs"], ("source_key", "run_id")), [row])

"""Raw store: every response saved under data/raw/ before anything parses it.

Layout and rules: DESIGN 5.5. A run folder holds one file per response and a
manifest.jsonl with one line per request; the manifest is also the run's
checkpoint, because a resumed run serves every URL it lists from disk.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from fanchive.fetch.http import NotFound, Response
from fanchive.sources.base import RawItem

MANIFEST = "manifest.jsonl"
FINISHED = "finished.json"
RUN_ID_FORMAT = "%Y%m%dT%H%M%SZ"
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")
SEGMENT_RE = re.compile(r"[a-z0-9_]+")  # platform and pack key: safe as folder names

log = logging.getLogger(__name__)


class RunNotFound(LookupError):
    """No run to load: none finished, or the one named is missing or unfinished."""


@dataclass(frozen=True)
class Entry:
    """One manifest line."""

    url: str
    final_url: str
    kind: str
    file: str | None  # None for a 404/410
    status: int
    content_type: str | None
    fetched_at: datetime
    sha256: str | None


class RawRun:
    """One crawl run of one source: a folder under data/raw/<platform>/<key>/."""

    def __init__(self, raw_root: Path, path: Path) -> None:
        self.raw_root = raw_root
        self.path = path
        self.id = path.name
        self._entries: dict[str, Entry] = {}
        self._files: set[str] = set()
        manifest = path / MANIFEST
        if manifest.exists():
            for line in manifest.read_text(encoding="utf-8").splitlines():
                entry = _entry_from_json(json.loads(line))
                self._entries[entry.url] = entry
                if entry.file:
                    self._files.add(entry.file)

    @property
    def finished(self) -> bool:
        return (self.path / FINISHED).exists()

    def __len__(self) -> int:
        return len(self._entries)

    def lookup(self, url: str) -> RawItem | None:
        """The stored response for url, or None if this run has not fetched it.
        A stored 404/410 raises NotFound again, so a resumed run sees what the
        first attempt saw."""
        entry = self._entries.get(url)
        if entry is None:
            return None
        if entry.file is None:
            raise NotFound(url, entry.status)
        return self._item(entry, (self.path / entry.file).read_bytes())

    def save(self, response: Response, *, kind: str, name: str, fetched_at: datetime) -> RawItem:
        if response.url in self._entries:
            raise ValueError(f"{response.url} is already in run {self.id}")
        _check_name(name)
        if name in self._files:
            raise ValueError(f"file name {name!r} already used in run {self.id}")
        # Body first, under a temporary name, then renamed: a manifest line
        # never points at a missing or half-written file.
        tmp = self.path / (name + ".part")
        tmp.write_bytes(response.body)
        os.replace(tmp, self.path / name)
        entry = Entry(
            url=response.url,
            final_url=response.final_url,
            kind=kind,
            file=name,
            status=response.status,
            content_type=response.content_type,
            fetched_at=fetched_at,
            sha256=hashlib.sha256(response.body).hexdigest(),
        )
        self._append(entry)
        self._files.add(name)
        return self._item(entry, response.body)

    def save_not_found(self, error: NotFound, *, kind: str, fetched_at: datetime) -> None:
        entry = Entry(
            url=error.url,
            final_url=error.url,
            kind=kind,
            file=None,
            status=error.status,
            content_type=None,
            fetched_at=fetched_at,
            sha256=None,
        )
        self._append(entry)

    def responses(self) -> Iterator[RawItem]:
        """Every saved 200 response, in the order it was fetched."""
        for entry in self._entries.values():
            if entry.file is not None and entry.status == 200:
                yield self._item(entry, (self.path / entry.file).read_bytes())

    def finished_record(self) -> dict[str, Any]:
        """finished.json: {"finished_at": ..., "counts": {...}}."""
        record: dict[str, Any] = json.loads((self.path / FINISHED).read_text(encoding="utf-8"))
        return record

    @property
    def started_at(self) -> datetime:
        """The run id is the start time in UTC."""
        return datetime.strptime(self.id, RUN_ID_FORMAT).replace(tzinfo=UTC)

    def finish(self, counts: dict[str, int], finished_at: datetime) -> None:
        record = {"finished_at": finished_at.isoformat(), "counts": counts}
        (self.path / FINISHED).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    def _append(self, entry: Entry) -> None:
        line = json.dumps(_entry_to_json(entry), ensure_ascii=False)
        with (self.path / MANIFEST).open("a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")
        self._entries[entry.url] = entry

    def _item(self, entry: Entry, body: bytes) -> RawItem:
        assert entry.file is not None
        rel = PurePosixPath(*self.path.relative_to(self.raw_root).parts, entry.file)
        return RawItem(
            url=entry.url,
            kind=entry.kind,
            body=body,
            content_type=entry.content_type,
            fetched_at=entry.fetched_at,
            raw_path=str(rel),
        )


class RawStore:
    """data/raw/ itself. Opens runs; never edits or deletes a saved response."""

    def __init__(self, data_dir: Path) -> None:
        self.root = data_dir / "raw"

    def open_run(self, platform: str, key: str, *, now: datetime, new: bool = False) -> RawRun:
        """The newest unfinished run of this source, or a new one."""
        base = self._source_dir(platform, key)
        if not new and base.is_dir():
            runs = sorted(p for p in base.iterdir() if p.is_dir())
            if runs and not (runs[-1] / FINISHED).exists():
                return RawRun(self.root, runs[-1])
        path = base / now.astimezone(UTC).strftime(RUN_ID_FORMAT)
        path.mkdir(parents=True)  # an existing folder is an error: two runs in one second
        return RawRun(self.root, path)

    def finished_run(self, platform: str, key: str, run_id: str | None = None) -> RawRun:
        """The run named, or else the newest finished run of this source (DESIGN 4.3).
        Raises RunNotFound when there is none, or when the named run is unfinished."""
        base = self._source_dir(platform, key)
        if run_id is not None:
            try:
                datetime.strptime(run_id, RUN_ID_FORMAT)  # also keeps `..` out of the path
            except ValueError:
                raise RunNotFound(f"{run_id!r} is not a run id like 20261206T091348Z") from None
            path = base / run_id
            if not path.is_dir():
                raise RunNotFound(f"no run {run_id} in {base}")
            if not (path / FINISHED).exists():
                raise RunNotFound(f"run {run_id} is unfinished; crawl again to finish it")
            return RawRun(self.root, path)
        runs = sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []
        finished = [p for p in runs if (p / FINISHED).exists()]
        if not finished:
            raise RunNotFound(f"no finished run in {base}")
        if finished[-1] != runs[-1]:
            log.info("skipping unfinished run %s", runs[-1].name)
        return RawRun(self.root, finished[-1])

    def _source_dir(self, platform: str, key: str) -> Path:
        for segment in (platform, key):
            if not SEGMENT_RE.fullmatch(segment):
                raise ValueError(f"{segment!r} is not a safe folder name")
        return self.root / platform / key


def _check_name(name: str) -> None:
    if not NAME_RE.fullmatch(name) or name in (MANIFEST, FINISHED) or name.endswith(".part"):
        raise ValueError(f"{name!r} is not an allowed raw file name")


def _entry_to_json(entry: Entry) -> dict[str, Any]:
    return {
        "url": entry.url,
        "final_url": entry.final_url,
        "kind": entry.kind,
        "file": entry.file,
        "status": entry.status,
        "content_type": entry.content_type,
        "fetched_at": entry.fetched_at.isoformat(),
        "sha256": entry.sha256,
    }


def _entry_from_json(d: dict[str, Any]) -> Entry:
    return Entry(
        url=d["url"],
        final_url=d["final_url"],
        kind=d["kind"],
        file=d["file"],
        status=d["status"],
        content_type=d["content_type"],
        fetched_at=datetime.fromisoformat(d["fetched_at"]),
        sha256=d["sha256"],
    )

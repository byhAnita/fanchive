"""The Phase 3 eval sets, `eval/search.jsonl` and `eval/claims.jsonl` (DESIGN 10.1, 3-1).

One loader for every consumer: the unit test, `fanchive eval check`, and later
`fanchive eval search` / `eval claims`. A document is named by its stable key
`<source_key>/<external_id>`, never by the row's UUID (made at insert, different
in every database).
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator
from sqlalchemy import Engine, text

Label = Literal["supported", "contradicted", "not_enough_evidence"]
SEARCH_FILE = "search.jsonl"
CLAIMS_FILE = "claims.jsonl"


class EvalSetError(Exception):
    pass


def key_parts(key: str) -> tuple[str, str]:
    """Split a document key into (source_key, external_id); refuse anything else."""
    source_key, sep, external_id = key.partition("/")
    if not sep or not source_key or not external_id or "/" in external_id or key != key.strip():
        raise ValueError(f"not a document key <source_key>/<external_id>: {key!r}")
    return source_key, external_id


def _keys(value: list[str]) -> list[str]:
    for key in value:
        key_parts(key)
    if len(set(value)) != len(value):
        raise ValueError("a key is listed twice")
    return value


class _Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    lang: Literal["zh", "en"]
    note: str = ""
    checked: bool


class SearchCase(_Case):
    kind: Literal["exact", "variant", "paraphrase", "english"]
    query: str = Field(min_length=1)
    relevant: list[str] = Field(min_length=1)

    _check_relevant = field_validator("relevant")(_keys)


class ClaimCase(_Case):
    split: Literal["dev", "test"]
    claim: str = Field(min_length=1)
    label: Label
    gold: list[str]
    near: list[str] = []

    _check_gold = field_validator("gold", "near")(_keys)

    @model_validator(mode="after")
    def _gold_matches_label(self) -> Self:
        if self.label == "not_enough_evidence" and self.gold:
            raise ValueError("not_enough_evidence takes no gold posts (put them in near)")
        if self.label != "not_enough_evidence" and not self.gold:
            raise ValueError(f"{self.label} needs at least one gold post")
        if set(self.gold) & set(self.near):
            raise ValueError("a post is both gold and near")
        return self


def _read[T: _Case](path: Path, model: type[T], prefix: str) -> list[T]:
    cases: list[T] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise EvalSetError(f"{path.name}:{number}: empty line")
        try:
            case = model.model_validate_json(line)
        except ValidationError as exc:
            raise EvalSetError(f"{path.name}:{number}: {exc}") from exc
        expected = f"{prefix}{len(cases) + 1:02d}"
        if case.id != expected:
            raise EvalSetError(f"{path.name}:{number}: id {case.id!r}, expected {expected!r}")
        cases.append(case)
    if not cases:
        raise EvalSetError(f"{path.name}: no cases")
    return cases


def load_search(eval_dir: Path) -> list[SearchCase]:
    return _read(eval_dir / SEARCH_FILE, SearchCase, "s")


def load_claims(eval_dir: Path) -> list[ClaimCase]:
    return _read(eval_dir / CLAIMS_FILE, ClaimCase, "c")


def split_leaks(claims: Iterable[ClaimCase]) -> set[str]:
    """Posts that are gold for both a dev and a test claim (tuning on dev would see them)."""
    gold: dict[str, set[str]] = {"dev": set(), "test": set()}
    for case in claims:
        gold[case.split].update(case.gold)
    return gold["dev"] & gold["test"]


def all_keys(search: Iterable[SearchCase], claims: Iterable[ClaimCase]) -> set[str]:
    keys = {key for case in search for key in case.relevant}
    return keys | {key for case in claims for key in [*case.gold, *case.near]}


def missing_keys(engine: Engine, keys: Iterable[str]) -> list[str]:
    """The keys with no document in the database, sorted."""
    wanted = {key_parts(key): key for key in keys}
    sources = sorted({source_key for source_key, _ in wanted})
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT source_key, external_id FROM documents WHERE source_key = ANY(:sources)"),
            {"sources": sources},
        ).all()
    present = {(row.source_key, row.external_id) for row in rows}
    return sorted(key for parts, key in wanted.items() if parts not in present)

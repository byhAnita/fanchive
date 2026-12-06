"""Load and validate a source pack (packs/<idol>.yaml), DESIGN 5.5.

yaml.safe_load builds plain dicts, lists, strings, numbers and dates only.
Each source entry is validated by its adapter's config model when the adapter
exists; entries for adapters not written yet get the common fields checked.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from fanchive.models import Role, SourceConfig
from fanchive.sources.base import registered_types, source_class


class PackError(ValueError):
    """The pack file is not a valid pack; the message names the file and the entry."""


class UnimplementedSourceConfig(SourceConfig):
    """A source whose `type` has no adapter yet: common fields checked, the rest kept."""

    model_config = ConfigDict(extra="allow", frozen=True)


class DateRange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    from_: date = Field(alias="from")
    to: date

    @model_validator(mode="after")
    def _ordered(self) -> DateRange:
        if self.from_ > self.to:
            raise ValueError(f"range from {self.from_} is after to {self.to}")
        return self


class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    primary: str
    aliases: dict[str, list[str]]


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pack: str
    version: int
    display_name: dict[str, str]
    range: DateRange
    entities: list[Entity]
    role_weights: dict[Role, float]
    featured_boost: float
    sources: list[SourceConfig]

    def source(self, key: str) -> SourceConfig:
        for cfg in self.sources:
            if cfg.key == key:
                return cfg
        known = ", ".join(cfg.key for cfg in self.sources)
        raise KeyError(f"no source {key!r} in pack {self.pack!r}; known: {known}")


def load_pack(path: Path) -> Pack:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PackError(f"{path}: not valid YAML: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise PackError(f"{path}: expected a mapping with a `sources:` list")

    configs = [_source_config(path, i, entry) for i, entry in enumerate(data["sources"])]
    seen: set[str] = set()
    for cfg in configs:
        if cfg.key in seen:
            raise PackError(f"{path}: source key {cfg.key!r} used twice")
        seen.add(cfg.key)

    try:
        return Pack.model_validate({**data, "sources": configs})
    except ValidationError as exc:
        raise PackError(f"{path}: {exc}") from None


def _source_config(path: Path, index: int, entry: Any) -> SourceConfig:
    where = f"{path}: sources[{index}]"
    if not isinstance(entry, dict) or not isinstance(entry.get("type"), str):
        raise PackError(f"{where}: expected a mapping with a `type`")
    if entry["type"] in registered_types():
        model: type[SourceConfig] = source_class(entry["type"]).config_model
    else:
        model = UnimplementedSourceConfig
    try:
        return model.model_validate(entry)
    except ValidationError as exc:
        raise PackError(f"{where} ({entry.get('key', '?')}): {exc}") from None

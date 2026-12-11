"""The semantic sort's model, loaded once when the API starts (DESIGN 10.1, 3-2b step 2).

At startup, not on the first search: the loading peak (923 MiB on the laptop) then
happens at boot, where the deploy watches it, and no visitor waits 1.5 s for it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine

from fanchive.api.settings import ApiSettings
from fanchive.embed.encoder import ModelMissing, load_encoder
from fanchive.embed.specs import SPECS, ModelSpec
from fanchive.embed.store import plan
from fanchive.search.service import QueryEncoder

Loader = Callable[[ModelSpec, Path], QueryEncoder]


class SemanticSetupError(Exception):
    """The settings ask for a model the server cannot serve; the API must not start."""


@dataclass(frozen=True)
class VectorCounts:
    current: int  # documents whose stored vector matches their text
    pending: int  # documents with text and no vector, or a stale one


def vector_counts(engine: Engine, model: str) -> VectorCounts:
    with engine.connect() as conn:
        p = plan(conn, model)
    return VectorCounts(current=p.unchanged, pending=len(p.todo))


@dataclass(frozen=True)
class Semantic:
    encoder: QueryEncoder
    counts: VectorCounts


def load_semantic(
    engine: Engine, settings: ApiSettings, loader: Loader | None = None
) -> Semantic | None:
    """None when SEMANTIC_MODEL is unset. Refuses to start when no document has a
    current vector: hybrid ranking would then be keyword ranking under another name,
    which nobody would notice from the results (a deploy that skipped `embed`)."""
    name = settings.semantic_model
    if name is None:
        return None
    if settings.models_dir is None:  # read_settings refuses this; kept for direct callers
        raise SemanticSetupError("SEMANTIC_MODEL is set but MODELS_DIR is not")
    counts = vector_counts(engine, name)  # first: cheap, and it fails fast
    if counts.current == 0 and counts.pending > 0:
        raise SemanticSetupError(
            f"{name}: no document has a vector; run `fanchive embed --model {name}` first"
        )
    try:
        encoder = (loader or load_encoder)(SPECS[name], settings.models_dir)
    except ModelMissing as exc:
        raise SemanticSetupError(str(exc)) from None
    return Semantic(encoder, counts)

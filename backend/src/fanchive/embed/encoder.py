"""Text to unit vectors with an ONNX model (DESIGN 10.1, 3-2 details).

Four steps, the same for every spec: add the spec's prefix, tokenise (cut at the
token limit), run the model, pool its per-token vectors into one (the mean over
real tokens, or the first token), and scale to length 1. With unit vectors,
cosine distance is 1 - dot product.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from tokenizers import Tokenizer

from fanchive.embed.fetch import missing_files, model_dir
from fanchive.embed.specs import Kind, ModelSpec

BATCH = 16
PAD_TOKENS = ("<pad>", "[PAD]")


class OnnxSession(Protocol):
    """The part of onnxruntime.InferenceSession we use (a fake one stands in for tests)."""

    def get_inputs(self) -> Sequence[Any]: ...

    def run(self, output_names: Any, input_feed: dict[str, Any]) -> Sequence[Any]: ...


class ModelMissing(Exception):
    pass


@dataclass
class Encoded:
    vectors: NDArray[np.float32]  # one row per text, each of length 1
    truncated: int  # texts cut at the token limit


class Encoder:
    def __init__(self, spec: ModelSpec, tokenizer: Tokenizer, session: OnnxSession) -> None:
        self.spec = spec
        self._tok = tokenizer
        self._session = session
        self._input_names = {i.name for i in session.get_inputs()}
        pad_id = next((i for t in PAD_TOKENS if (i := tokenizer.token_to_id(t)) is not None), 0)
        tokenizer.enable_truncation(spec.max_tokens)
        tokenizer.enable_padding(pad_id=pad_id)

    def encode(self, texts: Sequence[str], kind: Kind) -> Encoded:
        prefix = self.spec.prefix(kind)
        rows: list[NDArray[np.float32]] = []
        truncated = 0
        for start in range(0, len(texts), BATCH):
            batch = [prefix + t for t in texts[start : start + BATCH]]
            encodings = self._tok.encode_batch(batch)
            truncated += sum(bool(e.overflowing) for e in encodings)
            ids = np.array([e.ids for e in encodings], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._input_names:
                feed["token_type_ids"] = np.zeros_like(ids)
            hidden = np.asarray(self._session.run(None, feed)[0], dtype=np.float32)
            rows.append(unit(pool(hidden, mask, self.spec)))
        vectors = np.concatenate(rows) if rows else np.zeros((0, self.spec.dims), np.float32)
        if vectors.shape[1] != self.spec.dims:
            raise ValueError(
                f"{self.spec.name}: got {vectors.shape[1]} dims, spec says {self.spec.dims}"
            )
        return Encoded(vectors=vectors, truncated=truncated)


def pool(
    hidden: NDArray[np.float32], mask: NDArray[np.int64], spec: ModelSpec
) -> NDArray[np.float32]:
    """[batch, tokens, dims] -> [batch, dims]. Padding tokens never count."""
    if spec.pooling == "cls":
        return hidden[:, 0, :]
    weights = mask[:, :, None].astype(np.float32)
    summed = (hidden * weights).sum(axis=1)
    counts = np.clip(weights.sum(axis=1), 1e-9, None)
    return (summed / counts).astype(np.float32)


def unit(vectors: NDArray[np.float32]) -> NDArray[np.float32]:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.clip(norms, 1e-12, None)).astype(np.float32)


def load_encoder(spec: ModelSpec, models_dir: Path) -> Encoder:
    """The real thing: files from `fanchive models fetch`, run on the CPU."""
    import onnxruntime as ort  # imported here: the API never loads a model today

    if missing := missing_files(models_dir, spec):
        names = ", ".join(f.path for f in missing)
        raise ModelMissing(
            f"{spec.name}: missing or incomplete {names}; run `fanchive models fetch {spec.name}`"
        )
    base = model_dir(models_dir, spec)
    tokenizer = Tokenizer.from_file(str(base / spec.tokenizer))
    session = ort.InferenceSession(str(base / spec.onnx), providers=["CPUExecutionProvider"])
    return Encoder(spec, tokenizer, session)

"""Text to unit vectors with an ONNX model (DESIGN 10.1, 3-2 details).

Four steps, the same for every spec: add the spec's prefix, tokenise (cut at the
token limit; through `tokenizers` or `sentencepiece`, the spec says which), run
the model, pool its per-token vectors into one (the mean over real tokens, or the
first token), and scale to length 1. With unit vectors, cosine distance is
1 - dot product.
"""

from __future__ import annotations

import os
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
ORT_TELEMETRY_OFF = "ORT_DISABLE_TELEMETRY"
PAD_TOKENS = ("<pad>", "[PAD]")

# XLM-R's ids around its sentencepiece model (DESIGN 10.1, step 1b): four specials
# first, then every piece one place up; sentencepiece's own <unk> (0) becomes 3.
XLMR_BOS, XLMR_PAD, XLMR_EOS, XLMR_UNK = 0, 1, 2, 3
XLMR_OFFSET = 1


@dataclass
class Batch:
    ids: NDArray[np.int64]  # [texts, tokens], padded to the longest row
    mask: NDArray[np.int64]  # 1 for real tokens, 0 for padding
    truncated: int  # texts cut at the token limit


class TextTokenizer(Protocol):
    def encode_batch(self, texts: Sequence[str]) -> Batch: ...


class HfTokenizer:
    """A tokenizer.json through the `tokenizers` package."""

    def __init__(self, tokenizer: Tokenizer, max_tokens: int) -> None:
        pad_id = next((i for t in PAD_TOKENS if (i := tokenizer.token_to_id(t)) is not None), 0)
        tokenizer.enable_truncation(max_tokens)
        tokenizer.enable_padding(pad_id=pad_id)
        self._tok = tokenizer

    def encode_batch(self, texts: Sequence[str]) -> Batch:
        encodings = self._tok.encode_batch(list(texts))
        return Batch(
            ids=np.array([e.ids for e in encodings], dtype=np.int64),
            mask=np.array([e.attention_mask for e in encodings], dtype=np.int64),
            truncated=sum(bool(e.overflowing) for e in encodings),
        )


class SentencePieceModel(Protocol):
    """The part of sentencepiece.SentencePieceProcessor we use."""

    def encode(self, input: list[str]) -> list[list[int]]: ...

    def unk_id(self) -> int: ...


class XlmrSentencePiece:
    """XLM-R's sentencepiece.bpe.model with the XLM-R id mapping. Same ids as the
    repo's tokenizer.json, at a sixth of the memory (DESIGN 10.1, step 1 results)."""

    def __init__(self, sp: SentencePieceModel, max_tokens: int) -> None:
        self._sp = sp
        self._room = max_tokens - 2  # <s> and </s> take two places

    def encode_batch(self, texts: Sequence[str]) -> Batch:
        unk = self._sp.unk_id()
        rows: list[list[int]] = []
        truncated = 0
        for pieces in self._sp.encode(list(texts)):
            ids = [XLMR_UNK if i == unk else i + XLMR_OFFSET for i in pieces]
            if len(ids) > self._room:
                ids = ids[: self._room]
                truncated += 1
            rows.append([XLMR_BOS, *ids, XLMR_EOS])
        width = max((len(r) for r in rows), default=0)
        ids_array = np.full((len(rows), width), XLMR_PAD, dtype=np.int64)
        mask = np.zeros((len(rows), width), dtype=np.int64)
        for n, row in enumerate(rows):
            ids_array[n, : len(row)] = row
            mask[n, : len(row)] = 1
        return Batch(ids=ids_array, mask=mask, truncated=truncated)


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
    def __init__(self, spec: ModelSpec, tokenizer: TextTokenizer, session: OnnxSession) -> None:
        self.spec = spec
        self._tok = tokenizer
        self._session = session
        self._input_names = {i.name for i in session.get_inputs()}

    def encode(self, texts: Sequence[str], kind: Kind) -> Encoded:
        prefix = self.spec.prefix(kind)
        rows: list[NDArray[np.float32]] = []
        truncated = 0
        for start in range(0, len(texts), BATCH):
            batch = [prefix + t for t in texts[start : start + BATCH]]
            tokens = self._tok.encode_batch(batch)
            truncated += tokens.truncated
            ids, mask = tokens.ids, tokens.mask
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
    # Its Linux build reports to Microsoft unless this is set when it is imported
    # (packet capture, DESIGN 10.1 step 4 action 1). Imported here and nowhere else.
    os.environ[ORT_TELEMETRY_OFF] = "1"
    import onnxruntime as ort

    if missing := missing_files(models_dir, spec):
        names = ", ".join(f.path for f in missing)
        raise ModelMissing(
            f"{spec.name}: missing or incomplete {names}; run `fanchive models fetch {spec.name}`"
        )
    base = model_dir(models_dir, spec)
    tokenizer = load_tokenizer(spec, base / spec.tokenizer)
    session = ort.InferenceSession(str(base / spec.onnx), providers=["CPUExecutionProvider"])
    return Encoder(spec, tokenizer, session)


def load_tokenizer(spec: ModelSpec, path: Path) -> TextTokenizer:
    """The tokenizer file the spec names, read the way its `tokenizer_kind` says."""
    if spec.tokenizer_kind == "xlmr-sentencepiece":
        import sentencepiece as spm

        return XlmrSentencePiece(spm.SentencePieceProcessor(model_file=str(path)), spec.max_tokens)
    return HfTokenizer(Tokenizer.from_file(str(path)), spec.max_tokens)

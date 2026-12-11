"""The embedding models we can run, each pinned to a commit and to file hashes.

A spec says everything that differs between models: which files, how to pool the
token vectors, which prefix a query or a passage gets, and the token limit.
Changing a revision means a new spec name, so stored vectors from the old files
are never mistaken for vectors from the new ones (DESIGN 10.1, 3-2 details).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

Pooling = Literal["mean", "cls"]
Kind = Literal["query", "passage"]
# "hf": a tokenizer.json through `tokenizers`. "xlmr-sentencepiece": XLM-R's
# sentencepiece.bpe.model with the XLM-R id mapping (DESIGN 10.1, step 1b).
TokenizerKind = Literal["hf", "xlmr-sentencepiece"]


@dataclass(frozen=True)
class ModelFile:
    path: str  # inside the repo, also the path under the model's folder
    sha256: str
    size: int


@dataclass(frozen=True)
class ModelSpec:
    name: str
    repo: str
    revision: str
    onnx: str
    tokenizer: str
    files: tuple[ModelFile, ...]
    dims: int
    pooling: Pooling
    max_tokens: int
    query_prefix: str = ""
    passage_prefix: str = ""
    tokenizer_kind: TokenizerKind = "hf"
    # A tokenizer.json the encoder never loads; the models test checks that the
    # tokenizer above gives the same ids. None when there is nothing to compare.
    reference_tokenizer: str | None = None

    def url(self, file: ModelFile) -> str:
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{file.path}"

    def prefix(self, kind: Kind) -> str:
        return self.query_prefix if kind == "query" else self.passage_prefix


E5_SMALL = ModelSpec(
    name="e5-small",
    repo="intfloat/multilingual-e5-small",
    revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
    onnx="onnx/model.onnx",
    # tokenizer.json costs 251 MiB loaded, this file 41 MiB, same ids (DESIGN 10.1,
    # 3-2b step 1 results); the name stays e5-small because the vectors do not change.
    tokenizer="onnx/sentencepiece.bpe.model",
    tokenizer_kind="xlmr-sentencepiece",
    reference_tokenizer="onnx/tokenizer.json",
    files=(
        ModelFile(
            "onnx/model.onnx",
            "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
            470268510,
        ),
        ModelFile(
            "onnx/sentencepiece.bpe.model",
            "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
            5069051,
        ),
        ModelFile(
            "onnx/tokenizer.json",
            "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
            17082730,
        ),
    ),
    dims=384,
    pooling="mean",
    max_tokens=512,
    query_prefix="query: ",
    passage_prefix="passage: ",
)

MINILM_L12 = ModelSpec(
    name="minilm-l12",
    repo="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
    onnx="onnx/model.onnx",
    tokenizer="tokenizer.json",
    files=(
        ModelFile(
            "onnx/model.onnx",
            "10f7a088420252b26caf819236ca2c9d2987afd0fc06fec7553b542a5655a05a",
            470301610,
        ),
        ModelFile(
            "tokenizer.json",
            "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
            9081518,
        ),
    ),
    dims=384,
    pooling="mean",
    max_tokens=128,
)

BGE_M3 = ModelSpec(
    name="bge-m3",
    repo="BAAI/bge-m3",
    revision="5617a9f61b028005a4858fdac845db406aefb181",
    onnx="onnx/model.onnx",
    tokenizer="onnx/tokenizer.json",
    files=(
        ModelFile(
            "onnx/model.onnx",
            "f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b",
            724923,
        ),
        ModelFile(
            "onnx/model.onnx_data",
            "1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4",
            2266820608,
        ),
        ModelFile(
            "onnx/Constant_7_attr__value",
            "cdf16f72c5d07b36484056e601ed9687f78477e5d85cee85a34f2406b7fb5906",
            65552,
        ),
        ModelFile(
            "onnx/tokenizer.json",
            "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790",
            17082821,
        ),
    ),
    dims=1024,
    pooling="cls",
    max_tokens=8192,
)

# The same model with int8 weights, for the 2 GB server (DESIGN 10.1, 3-2b). Only the
# weights file differs; its vectors are stored under their own name.
E5_SMALL_INT8 = replace(
    E5_SMALL,
    name="e5-small-int8",
    onnx="onnx/model_qint8_avx512_vnni.onnx",
    files=(
        ModelFile(
            "onnx/model_qint8_avx512_vnni.onnx",
            "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
            118346824,
        ),
        *E5_SMALL.files[1:],
    ),
)

SPECS: dict[str, ModelSpec] = {
    spec.name: spec for spec in (E5_SMALL, E5_SMALL_INT8, MINILM_L12, BGE_M3)
}

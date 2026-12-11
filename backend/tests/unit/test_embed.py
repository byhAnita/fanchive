"""The embed package without real model files (DESIGN 10.1, 3-2 details): pinned specs,
the hash-checked download, and the encoder with a tiny tokenizer and a fake ONNX session."""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
import sentencepiece as spm
from tokenizers import Tokenizer
from tokenizers.models import WordLevel
from tokenizers.pre_tokenizers import Whitespace

from fanchive.embed import encoder as encoder_module
from fanchive.embed.encoder import (
    Encoder,
    HfTokenizer,
    XlmrSentencePiece,
    load_tokenizer,
    pool,
    unit,
)
from fanchive.embed.fetch import ModelFetchError, fetch_model, missing_files
from fanchive.embed.specs import SPECS, ModelFile, ModelSpec
from fanchive.embed.store import embed_input

# --- specs ---


@pytest.mark.parametrize("spec", SPECS.values(), ids=list(SPECS))
def test_every_spec_is_pinned_to_a_commit_and_file_hashes(spec: ModelSpec) -> None:
    assert re.fullmatch(r"[0-9a-f]{40}", spec.revision)
    paths = [f.path for f in spec.files]
    assert len(set(paths)) == len(paths)
    assert spec.onnx in paths and spec.tokenizer in paths
    assert spec.reference_tokenizer is None or spec.reference_tokenizer in paths
    for f in spec.files:
        assert re.fullmatch(r"[0-9a-f]{64}", f.sha256), f.path
        assert f.size > 0
    assert spec.url(spec.files[0]) == (
        f"https://huggingface.co/{spec.repo}/resolve/{spec.revision}/{spec.files[0].path}"
    )


def test_e5_marks_queries_and_passages_and_the_others_do_not() -> None:
    # The e5 model card: inputs must start with "query: " or "passage: ".
    assert SPECS["e5-small"].prefix("query") == "query: "
    assert SPECS["e5-small"].prefix("passage") == "passage: "
    assert SPECS["minilm-l12"].prefix("query") == SPECS["bge-m3"].prefix("passage") == ""


def test_pooling_follows_each_model_card() -> None:
    pooling = {name: (s.pooling, s.dims, s.max_tokens) for name, s in SPECS.items()}
    assert pooling == {
        "e5-small": ("mean", 384, 512),
        "e5-small-int8": ("mean", 384, 512),
        "minilm-l12": ("mean", 384, 128),
        "bge-m3": ("cls", 1024, 8192),
    }


def test_the_int8_spec_is_e5_small_with_other_weights_only() -> None:
    # Requirement: int8 must encode exactly like e5-small (same tokenizer, prefixes,
    # pooling); only the weights file may differ, or the comparison means nothing.
    fp32, int8 = SPECS["e5-small"], SPECS["e5-small-int8"]
    assert (int8.repo, int8.revision, int8.tokenizer) == (fp32.repo, fp32.revision, fp32.tokenizer)
    assert (int8.query_prefix, int8.passage_prefix) == (fp32.query_prefix, fp32.passage_prefix)
    assert int8.onnx != fp32.onnx
    assert int8.tokenizer_kind == fp32.tokenizer_kind
    assert {f.path for f in int8.files} == {int8.onnx, int8.tokenizer, int8.reference_tokenizer}


@pytest.mark.parametrize("spec", SPECS.values(), ids=list(SPECS))
def test_the_tokenizer_kind_matches_the_file(spec: ModelSpec) -> None:
    # A .model file is a sentencepiece model, a .json one a tokenizers file; the
    # wrong reader fails at load time on the server, not here, unless this holds.
    suffix = {"hf": ".json", "xlmr-sentencepiece": ".model"}[spec.tokenizer_kind]
    assert spec.tokenizer.endswith(suffix)
    assert spec.reference_tokenizer is None or spec.reference_tokenizer.endswith(".json")


def test_e5_small_runs_on_the_sentencepiece_file() -> None:
    # DESIGN 10.1 step 1b: tokenizer.json costs 251 MiB, so the server must not load it.
    spec = SPECS["e5-small"]
    assert spec.tokenizer_kind == "xlmr-sentencepiece"
    assert spec.tokenizer.endswith("sentencepiece.bpe.model")


# --- fetch ---

GOOD = b"model bytes"
SPEC = ModelSpec(
    name="tiny",
    repo="org/tiny",
    revision="0" * 40,
    onnx="onnx/model.onnx",
    tokenizer="tokenizer.json",
    files=(
        ModelFile("onnx/model.onnx", hashlib.sha256(GOOD).hexdigest(), len(GOOD)),
        ModelFile("tokenizer.json", hashlib.sha256(b"tok").hexdigest(), 3),
    ),
    dims=2,
    pooling="mean",
    max_tokens=8,
)


def client(bodies: dict[str, bytes], seen: list[str] | None = None) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request.url.path)
        name = request.url.path.split(f"/resolve/{'0' * 40}/", 1)[1]
        if name not in bodies:
            return httpx.Response(404)
        return httpx.Response(200, content=bodies[name])

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_fetch_writes_files_whose_hash_matches(tmp_path) -> None:
    bodies = {"onnx/model.onnx": GOOD, "tokenizer.json": b"tok"}
    fetched = fetch_model(SPEC, tmp_path, client(bodies))
    assert fetched == ["onnx/model.onnx", "tokenizer.json"]
    assert (tmp_path / "tiny" / "onnx" / "model.onnx").read_bytes() == GOOD
    assert missing_files(tmp_path, SPEC) == []


def test_fetch_refuses_a_file_with_another_hash_and_leaves_nothing(tmp_path) -> None:
    bodies = {"onnx/model.onnx": b"tampered!!!", "tokenizer.json": b"tok"}
    with pytest.raises(ModelFetchError, match="onnx/model.onnx: sha256 .* file refused"):
        fetch_model(SPEC, tmp_path, client(bodies))
    folder = tmp_path / "tiny" / "onnx"
    assert list(folder.iterdir()) == []  # neither the file nor its .part


def test_fetch_reports_an_http_error(tmp_path) -> None:
    with pytest.raises(ModelFetchError, match="HTTP 404"):
        fetch_model(SPEC, tmp_path, client({}))


def test_fetch_skips_a_file_already_there_with_the_right_hash(tmp_path) -> None:
    target = tmp_path / "tiny" / "onnx" / "model.onnx"
    target.parent.mkdir(parents=True)
    target.write_bytes(GOOD)
    seen: list[str] = []
    fetched = fetch_model(SPEC, tmp_path, client({"tokenizer.json": b"tok"}, seen))
    assert fetched == ["tokenizer.json"]
    assert len(seen) == 1


def test_a_file_of_the_wrong_size_counts_as_missing(tmp_path) -> None:
    fetch_model(SPEC, tmp_path, client({"onnx/model.onnx": GOOD, "tokenizer.json": b"tok"}))
    (tmp_path / "tiny" / "tokenizer.json").write_bytes(b"to")
    assert [f.path for f in missing_files(tmp_path, SPEC)] == ["tokenizer.json"]


# --- encoder ---

VOCAB = {"<pad>": 0, "[UNK]": 1, "a": 2, "b": 3, "c": 4, "query": 5, "passage": 6, ":": 7}
# Each token id's vector: [id, 1, 0] for real tokens. Padding gets a huge vector, so
# any pooling that lets padding in moves the result visibly.
TABLE = np.array([[1000.0, 1000.0, 1000.0]] + [[float(i), 1.0, 0.0] for i in range(1, 8)])


def tiny_tokenizer() -> Tokenizer:
    tok = Tokenizer(WordLevel(VOCAB, unk_token="[UNK]"))
    tok.pre_tokenizer = Whitespace()
    return tok


class FakeSession:
    def __init__(self, inputs=("input_ids", "attention_mask")) -> None:
        self.inputs = [SimpleNamespace(name=n) for n in inputs]
        self.feeds: list[dict] = []

    def get_inputs(self):
        return self.inputs

    def run(self, output_names, feed):
        self.feeds.append(feed)
        return [TABLE[feed["input_ids"]]]


def make_encoder(**changes) -> tuple[Encoder, FakeSession]:
    session = FakeSession(**changes.pop("session", {}))
    spec = replace(SPEC, dims=3, **changes)
    return Encoder(spec, HfTokenizer(tiny_tokenizer(), spec.max_tokens), session), session


def test_mean_pooling_ignores_padding() -> None:
    enc, _ = make_encoder()
    together = enc.encode(["a", "a b c"], "passage").vectors
    alone = enc.encode(["a"], "passage").vectors
    np.testing.assert_allclose(together[0], alone[0], rtol=1e-6)
    np.testing.assert_allclose(alone[0], unit(np.array([[2.0, 1.0, 0.0]], np.float32))[0])


def test_cls_pooling_takes_the_first_token() -> None:
    enc, _ = make_encoder(pooling="cls")
    vector = enc.encode(["c a"], "passage").vectors[0]
    np.testing.assert_allclose(vector, unit(np.array([[4.0, 1.0, 0.0]], np.float32))[0])


def test_vectors_have_length_one() -> None:
    enc, _ = make_encoder()
    vectors = enc.encode(["a b", "c", "b c a"], "passage").vectors
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, rtol=1e-6)


def test_the_prefix_of_the_kind_is_added() -> None:
    enc, session = make_encoder(query_prefix="query: ", passage_prefix="passage: ")
    enc.encode(["a"], "query")
    enc.encode(["a"], "passage")
    assert session.feeds[0]["input_ids"].tolist() == [[5, 7, 2]]
    assert session.feeds[1]["input_ids"].tolist() == [[6, 7, 2]]


def test_texts_over_the_token_limit_are_cut_and_counted() -> None:
    enc, session = make_encoder(max_tokens=2)
    result = enc.encode(["a b c", "a", "a b"], "passage")
    assert result.truncated == 1
    assert session.feeds[0]["input_ids"].shape[1] == 2


def test_token_type_ids_are_sent_only_when_the_model_declares_them() -> None:
    enc, session = make_encoder()
    enc.encode(["a"], "passage")
    assert set(session.feeds[0]) == {"input_ids", "attention_mask"}
    declared = ("input_ids", "attention_mask", "token_type_ids")
    enc, session = make_encoder(session={"inputs": declared})
    enc.encode(["a b"], "passage")
    assert session.feeds[0]["token_type_ids"].tolist() == [[0, 0]]


def test_batches_come_back_in_input_order(monkeypatch) -> None:
    monkeypatch.setattr(encoder_module, "BATCH", 2)
    enc, session = make_encoder(pooling="cls")
    vectors = enc.encode(["a", "b", "c", "a", "b"], "passage").vectors
    assert len(session.feeds) == 3
    firsts = [round(float(v[0] / v[1])) for v in vectors]  # [id, 1, 0] scaled: id = x / y
    assert firsts == [2, 3, 4, 2, 3]


def test_a_model_of_another_size_than_the_spec_is_refused() -> None:
    enc, _ = make_encoder()
    enc.spec = replace(enc.spec, dims=4)
    with pytest.raises(ValueError, match="got 3 dims, spec says 4"):
        enc.encode(["a"], "passage")


def test_pool_mean_by_hand() -> None:
    hidden = np.array([[[1.0, 2.0], [3.0, 4.0], [100.0, 100.0]]], np.float32)
    mask = np.array([[1, 1, 0]], np.int64)
    np.testing.assert_allclose(pool(hidden, mask, SPEC), [[2.0, 3.0]])


# --- the XLM-R sentencepiece tokenizer (DESIGN 10.1, step 1b) ---


class FakeSp:
    """Fixed sentencepiece ids per text; sentencepiece's own <unk> is 0."""

    def __init__(self, table: dict[str, list[int]]) -> None:
        self.table = table

    def encode(self, texts: list[str]) -> list[list[int]]:
        return [self.table[t] for t in texts]

    def unk_id(self) -> int:
        return 0


def test_xlmr_ids_are_wrapped_and_shifted() -> None:
    # <s>=0 <pad>=1 </s>=2 <unk>=3; every other piece is sentencepiece's id + 1.
    tok = XlmrSentencePiece(FakeSp({"x": [5, 0, 9]}), max_tokens=512)
    batch = tok.encode_batch(["x"])
    assert batch.ids.tolist() == [[0, 6, 3, 10, 2]]
    assert batch.mask.tolist() == [[1, 1, 1, 1, 1]]
    assert batch.truncated == 0


def test_xlmr_rows_are_padded_with_pad_and_masked() -> None:
    tok = XlmrSentencePiece(FakeSp({"long": [4, 5, 6], "short": [7]}), max_tokens=512)
    batch = tok.encode_batch(["long", "short"])
    assert batch.ids.tolist() == [[0, 5, 6, 7, 2], [0, 8, 2, 1, 1]]
    assert batch.mask.tolist() == [[1, 1, 1, 1, 1], [1, 1, 1, 0, 0]]
    assert batch.ids.dtype == np.int64 and batch.mask.dtype == np.int64


def test_xlmr_cuts_at_the_limit_counting_the_two_specials() -> None:
    # max_tokens 5 leaves room for 3 pieces: 3 fit, 4 are cut and counted.
    tok = XlmrSentencePiece(FakeSp({"fits": [4, 5, 6], "over": [4, 5, 6, 7]}), max_tokens=5)
    batch = tok.encode_batch(["fits", "over"])
    assert batch.ids.tolist() == [[0, 5, 6, 7, 2], [0, 5, 6, 7, 2]]
    assert batch.truncated == 1


def tiny_sentencepiece(tmp_path) -> str:
    model = io.BytesIO()
    spm.SentencePieceTrainer.train(
        sentence_iterator=iter(["a b c d e f g", "b c d a"] * 20),
        model_writer=model,
        vocab_size=12,
        model_type="char",
        minloglevel=3,
    )
    path = tmp_path / "sentencepiece.bpe.model"
    path.write_bytes(model.getvalue())
    return str(path)


def test_load_tokenizer_reads_the_file_the_way_the_spec_says(tmp_path) -> None:
    sp_path = tiny_sentencepiece(tmp_path)
    sp = spm.SentencePieceProcessor(model_file=sp_path)
    spec = replace(SPEC, tokenizer_kind="xlmr-sentencepiece", max_tokens=8)
    tok = load_tokenizer(spec, tmp_path / "sentencepiece.bpe.model")
    assert isinstance(tok, XlmrSentencePiece)
    expected = [0, *(i + 1 for i in sp.encode("a b")), 2]
    assert tok.encode_batch(["a b"]).ids.tolist() == [expected]

    json_path = tmp_path / "tokenizer.json"
    tiny_tokenizer().save(str(json_path))
    assert isinstance(load_tokenizer(SPEC, json_path), HfTokenizer)


# --- what is embedded ---


@pytest.mark.parametrize(
    ("title", "text", "expected"),
    [
        ("忘", "正文", "忘\n正文"),
        (None, "  正文 ", "正文"),
        ("  标题 ", "", "标题"),
        (None, "   ", None),
        ("", "", None),
    ],
)
def test_embed_input_joins_title_and_text(title, text, expected) -> None:
    assert embed_input(title, text) == expected


def test_onnxruntime_is_imported_with_its_telemetry_off(tmp_path):
    # Its Linux build reports to Microsoft unless ORT_DISABLE_TELEMETRY is set when
    # it is imported (DESIGN 10.1 step 4 action 1). A fresh interpreter, so an
    # onnxruntime imported earlier in this session cannot hide the order; a stand-in
    # module records what the real one would have read.
    fake = tmp_path / "fake"
    fake.mkdir()
    seen = tmp_path / "seen.txt"
    (fake / "onnxruntime.py").write_text(
        "import os, pathlib\n"
        f"value = os.environ.get('ORT_DISABLE_TELEMETRY', 'unset')\n"
        f"pathlib.Path({str(seen)!r}).write_text(value)\n"
    )
    script = (
        "import sys, pathlib\n"
        f"sys.path.insert(0, {str(fake)!r})\n"
        "from fanchive.embed.encoder import ModelMissing, load_encoder\n"
        "from fanchive.embed.specs import SPECS\n"
        "try:\n"
        f"    load_encoder(SPECS['e5-small'], pathlib.Path({str(tmp_path / 'none')!r}))\n"
        "except ModelMissing:\n"
        "    pass\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    subprocess.run([sys.executable, "-c", script], check=True, env=env, timeout=60)
    assert seen.read_text() == "1"

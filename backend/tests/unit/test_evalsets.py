"""The eval sets and their loader (DESIGN 10.1, 3-1)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from fanchive.evalsets import (
    CLAIMS_FILE,
    SEARCH_FILE,
    ClaimCase,
    EvalSetError,
    key_parts,
    load_claims,
    load_search,
    split_leaks,
)

EVAL_DIR = Path(__file__).resolve().parents[3] / "eval"
KEY = "sina_blog:1/a"
KEY2 = "baidu_mirror:2/b"


def claim(**fields) -> dict:
    base = {
        "id": "c01",
        "split": "dev",
        "lang": "zh",
        "claim": "x",
        "label": "supported",
        "gold": [KEY],
        "near": [],
        "note": "",
        "checked": False,
    }
    return base | fields


def query(**fields) -> dict:
    base = {
        "id": "s01",
        "lang": "zh",
        "kind": "exact",
        "query": "x",
        "relevant": [KEY],
        "note": "",
        "checked": False,
    }
    return base | fields


def write(tmp_path: Path, name: str, rows: list[dict]) -> Path:
    lines = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    (tmp_path / name).write_bytes(lines.encode("utf-8"))
    return tmp_path


# The committed sets, through the loader the eval uses.


def test_the_claim_set_has_the_labels_yuhan_checked():
    """20 of each at 3-1 (c31/c34 relabelled in 3-6 and back in 3-7), plus the ten
    English dev claims of 3-7: 5 supported, 3 contradicted, 2 not enough evidence."""
    labels = Counter(case.label for case in load_claims(EVAL_DIR))
    assert labels == {"supported": 25, "contradicted": 23, "not_enough_evidence": 22}


def test_the_dev_split_is_twelve_ten_eight_and_the_rest_is_test():
    """7/7/6 at 3-1, plus c61-c70 (English) in 3-7."""
    claims = load_claims(EVAL_DIR)
    dev = Counter(case.label for case in claims if case.split == "dev")
    assert dev == {"supported": 12, "contradicted": 10, "not_enough_evidence": 8}
    assert sum(case.split == "test" for case in claims) == 40


def test_no_post_is_gold_in_both_splits():
    assert split_leaks(load_claims(EVAL_DIR)) == set()


def test_the_search_set_loads_with_every_kind():
    cases = load_search(EVAL_DIR)
    assert len(cases) >= 30
    assert {case.kind for case in cases} == {"exact", "variant", "paraphrase", "english"}
    assert {case.lang for case in cases} == {"zh", "en"}


# The loader's rules.


def test_key_parts_splits_on_the_slash():
    assert key_parts("sina_blog:1282376182/4c6f81f6010007zq") == (
        "sina_blog:1282376182",
        "4c6f81f6010007zq",
    )


@pytest.mark.parametrize("key", ["", "nokey", "/x", "x/", "a/b/c", " a/b", "a/b "])
def test_key_parts_refuses_anything_else(key):
    with pytest.raises(ValueError):
        key_parts(key)


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"label": "not_enough_evidence"}, "takes no gold"),
        ({"gold": []}, "needs at least one gold"),
        ({"label": "contradicted", "gold": []}, "needs at least one gold"),
        ({"near": [KEY]}, "both gold and near"),
        ({"gold": [KEY, KEY]}, "listed twice"),
        ({"gold": ["no-slash"]}, "not a document key"),
        ({"near": ["a/b/c"]}, "not a document key"),
        ({"split": "train"}, "split"),
        ({"label": "true"}, "label"),
        ({"extra": 1}, "extra"),
        ({"checked": None}, "checked"),
    ],
)
def test_a_bad_claim_is_refused_with_its_line(tmp_path, fields, message):
    write(tmp_path, CLAIMS_FILE, [claim(**fields)])
    with pytest.raises(EvalSetError, match=rf"(?s)claims\.jsonl:1:.*{message}"):
        load_claims(tmp_path)


def test_a_not_enough_evidence_claim_may_name_near_posts(tmp_path):
    write(tmp_path, CLAIMS_FILE, [claim(label="not_enough_evidence", gold=[], near=[KEY])])
    (case,) = load_claims(tmp_path)
    assert case.near == [KEY]


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"relevant": []}, "relevant"),
        ({"relevant": ["x"]}, "not a document key"),
        ({"query": ""}, "query"),
        ({"kind": "fuzzy"}, "kind"),
        ({"lang": "fr"}, "lang"),
    ],
)
def test_a_bad_query_is_refused_with_its_line(tmp_path, fields, message):
    write(tmp_path, SEARCH_FILE, [query(**fields)])
    with pytest.raises(EvalSetError, match=rf"(?s)search\.jsonl:1:.*{message}"):
        load_search(tmp_path)


def test_ids_must_run_in_order(tmp_path):
    write(tmp_path, SEARCH_FILE, [query(), query(id="s03")])
    with pytest.raises(EvalSetError, match=r"search\.jsonl:2: id 's03', expected 's02'"):
        load_search(tmp_path)


def test_an_empty_line_is_refused(tmp_path):
    (tmp_path / SEARCH_FILE).write_text(json.dumps(query()) + "\n\n", encoding="utf-8")
    with pytest.raises(EvalSetError, match=r"search\.jsonl:2: empty line"):
        load_search(tmp_path)


def test_an_empty_file_is_refused(tmp_path):
    (tmp_path / CLAIMS_FILE).write_bytes(b"")
    with pytest.raises(EvalSetError, match="no cases"):
        load_claims(tmp_path)


def test_split_leaks_names_a_post_gold_in_both_splits():
    dev = ClaimCase.model_validate(claim(gold=[KEY, KEY2]))
    test = ClaimCase.model_validate(claim(id="c02", split="test", gold=[KEY2]))
    other = ClaimCase.model_validate(claim(id="c03", split="test", near=[KEY2], gold=["x:1/z"]))
    assert split_leaks([dev, test]) == {KEY2}
    assert split_leaks([dev, other]) == set()

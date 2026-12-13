"""The 3-5 eval metrics and the command's refusals (DESIGN 10.1, 3-5 details).

Responses here are hand-made: what is under test is the arithmetic over them and
what the command refuses before any call. No network, no database.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fanchive.agent.providers import DEEPSEEK
from fanchive.agent.verify import Citation, RetrievedDoc, VerifyResponse, VerifyUsage
from fanchive.cli import main
from fanchive.evalclaims import (
    DASH,
    EvalRun,
    Failure,
    Flags,
    Outcome,
    default_layout,
    load_run,
    percentile,
    provider_for,
    reason_lang,
    report,
    save,
    spread_lines,
    summarize,
    summary_lines,
)
from fanchive.evalsets import ClaimCase

T = datetime(2026, 12, 13, tzinfo=UTC)
G1, G2, OTHER = "sina_blog:1/g1", "sina_blog:1/g2", "sina_blog:1/x"


def case(cid: str, label: str, gold=(), lang="zh") -> ClaimCase:
    return ClaimCase(
        id=cid, split="dev", lang=lang, claim="c", label=label, gold=list(gold), checked=True
    )


def usage(inp=100, cached=50, out=10, latency=500, cost=0.001) -> VerifyUsage:
    return VerifyUsage(
        provider="deepseek", model="deepseek-flash", reported_model=None,
        system_fingerprint=None, finish_reason="stop", input_tokens=inp,
        cached_input_tokens=cached, output_tokens=out, latency_ms=latency,
        retrieval_ms=5, total_ms=latency + 5, cost_usd=cost,
    )  # fmt: skip


def answered(
    c: ClaimCase,
    verdict: str,
    quotes=(),
    reason="理由",
    retrieved=(),
    u: VerifyUsage | None = None,
    dropped=0,
    downgraded=False,
    attempts=1,
) -> Outcome:
    cites = [
        Citation(document_id=uuid.uuid4(), published_at=T, source_key="s", role="idol", text="q")
        for _ in quotes
    ]
    response = VerifyResponse(
        verdict=verdict, reason=reason, downgraded=downgraded, quotes=cites,
        dropped_quotes=dropped, attempts=attempts, context="retrieved", given=len(retrieved),
        retrieved=[], usage=u or usage(),
    )  # fmt: skip
    return Outcome(
        case=c,
        response=response,
        retrieved_keys=list(retrieved),
        quote_keys=list(quotes),
        wall_ms=1,
    )


def failed(c: ClaimCase, kind="bad_model_output", attempts=1) -> Outcome:
    return Outcome(
        case=c,
        failure=Failure(kind=kind, message="m", attempts=attempts),
        retrieved_keys=[],
        wall_ms=1,
    )


def test_accuracy_confusion_and_failures():
    outs = [
        answered(case("c01", "supported", [G1]), "supported"),
        answered(case("c02", "supported", [G1]), "not_enough_evidence"),
        answered(case("c03", "contradicted", [G1]), "contradicted"),
        failed(case("c04", "not_enough_evidence")),
    ]
    s = summarize(outs)
    assert (s.correct, s.total, s.answered) == (2, 4, 3)
    assert s.per_label == {
        "supported": (1, 2),
        "contradicted": (1, 1),
        "not_enough_evidence": (0, 1),
    }
    assert s.confusion["supported"] == {"supported": 1, "not_enough_evidence": 1}
    assert s.confusion["not_enough_evidence"] == {"failed": 1}
    assert s.failures == {"bad_model_output": 1}
    assert s.calls == 4  # three answered calls + one failed call
    assert s.misses == ["c02 sup->nee", "c04 nee->fail"]


def test_citation_precision_counts_gold_quotes_only_on_labelled_claims():
    outs = [
        answered(case("c01", "supported", [G1, G2]), "supported", quotes=[G1, OTHER, G2]),
        answered(case("c02", "contradicted", [G1]), "supported", quotes=[OTHER, OTHER]),
        answered(case("c03", "not_enough_evidence"), "not_enough_evidence", quotes=[G1, OTHER]),
    ]
    s = summarize(outs)
    assert (s.gold_quotes, s.labelled_quotes, s.nee_quotes) == (2, 5, 2)


def test_dropped_downgraded_dlabel_and_language():
    outs = [
        answered(case("c01", "supported", [G1]), "supported", dropped=2, reason="见 D3 的帖子"),
        answered(case("c02", "supported", [G1], lang="en"), "supported", reason="帖子里写了"),
        answered(
            case("c03", "supported", [G1], lang="en"),
            "not_enough_evidence",
            downgraded=True,
            reason="The post of 2008-03-02 says so (DD2 is not a label).",
        ),
    ]
    s = summarize(outs)
    assert s.dropped == 2 and s.downgraded == 1
    assert s.d_label_reasons == ["c01"]
    assert s.wrong_lang_reasons == ["c02"]


def test_reason_lang():
    assert reason_lang("2008-10-07 的博客里写着去看了演唱会。") == "zh"
    assert reason_lang("The blog of 2008-10-07 says 演唱会.") == "en"
    assert reason_lang("") == "en"


def test_recall_counts_only_claims_with_gold():
    outs = [
        answered(case("c01", "supported", [G1, G2]), "supported", retrieved=[OTHER, G2]),
        answered(case("c02", "supported", [G1]), "supported", retrieved=[OTHER]),
        answered(case("c03", "not_enough_evidence"), "not_enough_evidence", retrieved=[]),
    ]
    s = summarize(outs)
    assert (s.recall_hits, s.recall_of) == (1, 2)


def test_percentile_nearest_rank():
    values = list(range(1, 11))  # 1..10
    assert percentile(values, 0.5) == 5
    assert percentile(values, 0.9) == 9
    assert percentile([7], 0.9) == 7
    assert percentile([], 0.5) is None


def test_latency_and_tokens_sum_known_values_and_count_unknown():
    outs = [
        answered(case("c01", "supported", [G1]), "supported", u=usage(latency=300)),
        answered(case("c02", "supported", [G1]), "supported", u=usage(latency=900)),
        answered(
            case("c03", "supported", [G1]),
            "supported",
            u=usage(inp=None, cached=None, out=None, latency=600, cost=None),
        ),
    ]
    s = summarize(outs)
    assert (s.latency_median, s.latency_p90) == (600, 900)
    assert s.input_tokens.text() == "200 (1 unknown)"
    assert s.cost.text(lambda v: f"${v:.4f}") == "$0.0020 (1 unknown)"


def test_latency_leaves_out_answers_with_no_call():
    # Nothing retrieved: verify answers without a call, latency 0; not an LLM latency.
    outs = [
        answered(case("c01", "supported", [G1]), "supported", u=usage(latency=800)),
        answered(case("c02", "not_enough_evidence"), "not_enough_evidence",
                 u=usage(latency=0), attempts=0),
    ]  # fmt: skip
    s = summarize(outs)
    assert (s.latency_median, s.latency_p90) == (800, 800)
    assert s.calls == 1


def test_thinking_on_drops_only_the_thinking_field():
    on = provider_for(DEEPSEEK, "on")
    assert "thinking" not in on.extra_body
    assert DEEPSEEK.extra_body == {"thinking": {"type": "disabled"}}  # list unchanged
    assert provider_for(DEEPSEEK, "off") is DEEPSEEK
    with_other = replace(DEEPSEEK, extra_body={"thinking": 1, "other": 2})
    assert provider_for(with_other, "on").extra_body == {"other": 2}


def test_unknown_usage_is_a_dash_never_zero():
    outs = [
        answered(
            case("c01", "supported", [G1]),
            "supported",
            u=usage(inp=None, cached=None, out=None, cost=None),
        )
    ]
    lines = "\n".join(summary_lines(summarize(outs), "retrieved", no_llm=False))
    assert f"input {DASH}, cached {DASH}, output {DASH}" in lines
    assert f"cost (estimate from the price table): {DASH}" in lines
    empty = "\n".join(
        summary_lines(summarize([failed(case("c01", "supported", [G1]))]), "all", False)
    )
    assert f"median {DASH}, p90 {DASH}" in empty
    assert "n/a (whole archive given)" in empty


def flags(**kw) -> Flags:
    base = dict(
        split="dev", provider="deepseek", model="deepseek-flash", context="retrieved",
        thinking="off", repeat=1, no_llm=False, max_output_tokens=800,
    )  # fmt: skip
    return Flags(**{**base, **kw})


def test_spread_names_claims_whose_verdict_changed():
    a = case("c01", "supported", [G1])
    b = case("c02", "supported", [G1])
    runs = [
        [answered(a, "supported"), answered(b, "supported")],
        [answered(a, "not_enough_evidence"), answered(b, "supported")],
    ]
    lines = spread_lines(runs)
    assert lines[0].startswith("across runs: accuracy 2/2, 1/2; mean 75.0%")
    assert lines[1:] == ["claims whose verdict changed between runs: 1", "  c01 sup/nee"]


def test_stored_run_reprints_the_same_report(tmp_path: Path):
    run = EvalRun(
        started_at=T,
        commit="abc",
        flags=flags(),
        claims=2,
        runs=[[answered(case("c01", "supported", [G1]), "supported", quotes=[G1])]],
        stopped="c02: provider_rate_limited: x",
    )
    path = tmp_path / "run.json"
    save(run, path)
    assert report(load_run(path)) == report(run)
    text = "\n".join(report(run))
    assert "STOPPED: c02" in text and "(1 of 2 claims)" in text


def test_the_default_layout_is_the_shipped_one():
    assert default_layout("all") == "docs-first"
    assert default_layout("retrieved") == "claim-first"


@pytest.mark.parametrize("context", ["retrieved", "all"])
def test_a_run_stored_before_3_6_loads_with_its_context_and_given(tmp_path: Path, context):
    """Old responses have no context / given; their retrieved list was every post given."""
    out = answered(case("c01", "supported", [G1]), "supported", quotes=[G1])
    assert out.response is not None
    doc = RetrievedDoc(document_id=uuid.uuid4(), published_at=T, source_key="s",
                       title=None, preview="p")  # fmt: skip
    out.response.retrieved = [doc, doc, doc]
    run = EvalRun(started_at=T, commit="abc", flags=flags(context=context), claims=1,
                  runs=[[out]])  # fmt: skip
    data = json.loads(run.model_dump_json())
    for key in ("context", "given"):
        del data["runs"][0][0]["response"][key]
    path = tmp_path / "old.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    [[loaded]] = load_run(path).runs
    assert loaded.response is not None
    assert (loaded.response.context, loaded.response.given) == (context, 3)


# -- the command's refusals: no call, no database ----------------------------------------


def write_claims(tmp: Path, checked: bool) -> Path:
    row = case("c01", "supported", [G1]).model_dump()
    row["checked"] = checked
    (tmp / "claims.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    return tmp


def test_refuses_without_split(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["eval", "claims", "--dir", str(write_claims(tmp_path, True))])
    assert exc.value.code == 2
    assert "--split" in capsys.readouterr().err


def test_refuses_without_key(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    code = main(["eval", "claims", "--dir", str(write_claims(tmp_path, True)), "--split", "dev"])
    assert code == 2
    assert "DEEPSEEK_API_KEY" in capsys.readouterr().err


def test_refuses_an_unchecked_line(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-not-real")
    code = main(["eval", "claims", "--dir", str(write_claims(tmp_path, False)), "--split", "dev"])
    assert code == 2
    assert "not yet checked by Yuhan: c01" in capsys.readouterr().err


def test_report_mode_reads_the_file_only(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    run = EvalRun(started_at=T, commit="abc", flags=flags(), claims=1, runs=[[]])
    save(run, tmp_path / "r.json")
    assert main(["eval", "claims", "--report", str(tmp_path / "r.json")]) == 0
    assert "commit abc" in capsys.readouterr().out

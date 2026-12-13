"""run_claims() through verify() and the test database (DESIGN 10.1, 3-5 details).

DeepSeek is httpx.MockTransport (FakeDeepSeek from test_agent_db), so what is under
test is the wiring: posts named by their stable keys, the whole-archive context,
the stop on a refused key, and that --no-llm makes no call.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from test_agent_db import FakeDeepSeek, ok
from test_semantic_db import FakeEncoder, add  # noqa: F401  (add is a fixture)

from fanchive.agent.providers import DEEPSEEK
from fanchive.embed.store import embed_documents
from fanchive.evalclaims import EvalRun, Flags, run_claims
from fanchive.evalsets import ClaimCase

KEY = "sk-canary-eval-0123456789"
T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)


@pytest.fixture
def archive(db, add):  # noqa: F811
    add("b1", "今天第一次去北京录节目", at=T0 + timedelta(days=365))
    add("d1", "我的狗叫豆豆", at=T0)
    add("z1", "下雨了", at=T0 + timedelta(days=10))
    encoder = FakeEncoder({"今天第一次去北京录节目": [1, 0, 0], "我的狗叫豆豆": [0, 1, 0]})
    embed_documents(db, encoder)
    return encoder


def claim(cid: str, text: str, label="supported", gold=("sina_blog:1/b1",)) -> ClaimCase:
    return ClaimCase(
        id=cid, split="dev", lang="zh", claim=text, label=label, gold=list(gold), checked=True
    )


def new_run(**kw) -> EvalRun:
    base = dict(
        split="dev", provider="deepseek", model="deepseek-flash", context="retrieved",
        thinking="off", repeat=1, no_llm=False, max_output_tokens=800,
    )  # fmt: skip
    return EvalRun(started_at=T0, commit="t", flags=Flags(**{**base, **kw}), claims=1, runs=[])


def go(db, encoder, fake, cases, run):
    client = httpx.Client(transport=httpx.MockTransport(fake))
    seen = []
    run_claims(
        db, encoder, client, DEEPSEEK, KEY, cases, run,
        timeout_ms=5000, on_outcome=lambda r, o: seen.append(o.case.id),
    )  # fmt: skip
    return seen


def answer(ref: str, text: str) -> httpx.Response:
    return ok({"quotes": [{"ref": ref, "text": text}], "verdict": "supported", "reason": "r"})


def test_outcome_names_posts_by_their_keys(db, archive):
    # Retrieved oldest first: d1 (2008-06-01), z1 (2008-06-11), b1 (2009): b1 is D3.
    fake = FakeDeepSeek(answer("D3", "第一次去北京"))
    run = new_run()
    seen = go(db, archive, fake, [claim("c01", "她第一次去北京")], run)
    assert seen == ["c01"]
    [[o]] = run.runs
    assert o.response is not None and o.response.verdict == "supported"
    assert o.quote_keys == ["sina_blog:1/b1"]
    assert "sina_blog:1/b1" in o.retrieved_keys
    assert len(fake.requests) == 1
    assert fake.requests[0].headers["authorization"] == f"Bearer {KEY}"


def test_context_all_sends_every_post(db, archive, add):  # noqa: F811
    # Ten posts, more than the TOP_K of 8 that retrieval would give.
    for n in range(7):
        add(f"e{n}", f"\u5176\u4ed6\u5e16\u5b50{n}", at=T0 + timedelta(days=20 + n))
    fake = FakeDeepSeek(answer("D1", "我的狗叫豆豆"))
    run = new_run(context="all")
    go(db, archive, fake, [claim("c01", "豆豆", gold=("sina_blog:1/d1",))], run)
    sent = json.loads(fake.requests[0].content)["messages"][1]["content"]
    assert sent.count("<doc ") == 10
    assert "下雨了" in sent
    # Oldest first: d1 is D1, b1 the last.
    assert sent.index("我的狗叫豆豆") < sent.index("下雨了") < sent.index("今天第一次去北京录节目")
    [[o]] = run.runs
    assert o.response is not None
    assert (o.response.context, o.response.given) == ("all", 10)
    assert o.retrieved_keys == []  # recall is for --context retrieved only


def test_docs_first_layout_reaches_the_request(db, archive):
    fake = FakeDeepSeek(answer("D3", "第一次去北京"), answer("D3", "第一次去北京"))
    cases = [claim("c01", "她第一次去北京")]
    go(db, archive, fake, cases, new_run())
    go(db, archive, fake, cases, new_run(layout="docs-first"))
    first, second = (json.loads(r.content)["messages"][1]["content"] for r in fake.requests)
    assert first.index("<claim>") < first.index("<documents>")
    assert second.index("</documents>") < second.index("<reply_language>")


def test_top_sets_how_many_posts_are_retrieved(db, archive, add):  # noqa: F811
    for n in range(7):
        add(f"e{n}", f"\u5176\u4ed6\u5e16\u5b50{n}", at=T0 + timedelta(days=20 + n))
    embed_documents(db, archive)  # the vector list only holds embedded posts
    fake = FakeDeepSeek(answer("D1", "x"), answer("D1", "x"))
    for top in (8, 9):
        go(db, archive, fake, [claim("c01", "她第一次去北京")], new_run(top=top))
    counts = [json.loads(r.content)["messages"][1]["content"].count("<doc ") for r in fake.requests]
    assert counts == [8, 9]


def test_max_output_tokens_reaches_the_request(db, archive):
    fake = FakeDeepSeek(answer("D3", "第一次去北京"))
    go(db, archive, fake, [claim("c01", "她第一次去北京")], new_run(max_output_tokens=8000))
    assert json.loads(fake.requests[0].content)["max_tokens"] == 8000


def test_refused_key_stops_the_run(db, archive):
    fake = FakeDeepSeek(httpx.Response(401, json={}), answer("D3", "第一次去北京"))
    run = new_run(repeat=2)
    cases = [claim("c01", "她第一次去北京"), claim("c02", "她第一次去北京")]
    seen = go(db, archive, fake, cases, run)
    assert seen == ["c01"]
    assert run.stopped is not None and run.stopped.startswith("c01: provider_auth")
    assert len(run.runs) == 1 and run.runs[0][0].failure is not None
    assert len(fake.requests) == 1


def test_bad_output_is_recorded_and_the_run_goes_on(db, archive):
    fake = FakeDeepSeek(ok("not json"), ok("still not json"), answer("D3", "第一次去北京"))
    run = new_run()
    cases = [claim("c01", "她第一次去北京"), claim("c02", "她第一次去北京")]
    assert go(db, archive, fake, cases, run) == ["c01", "c02"]
    first, second = run.runs[0]
    assert first.failure is not None and first.failure.kind == "bad_model_output"
    assert first.failure.attempts == 2
    assert first.failure.raw == "still not json"  # kept for reading, in the run file only
    assert second.response is not None and run.stopped is None


def test_no_llm_makes_no_call(db, archive):
    fake = FakeDeepSeek()
    run = new_run(no_llm=True, repeat=1)
    go(db, archive, fake, [claim("c01", "她第一次去北京")], run)
    assert fake.requests == []
    [[o]] = run.runs
    assert o.response is None and o.failure is None
    assert "sina_blog:1/b1" in o.retrieved_keys


@pytest.mark.parametrize(("context", "top", "given"), [("retrieved", 2, 2), ("all", 2, 3)])
def test_no_llm_lists_the_posts_its_context_gives(db, archive, context, top, given):
    """--no-llm follows --context and --top like a paid run (3-6)."""
    run = new_run(no_llm=True, context=context, top=top)
    go(db, archive, FakeDeepSeek(), [claim("c01", "她第一次去北京")], run)
    [[o]] = run.runs
    assert len(o.retrieved_keys) == given

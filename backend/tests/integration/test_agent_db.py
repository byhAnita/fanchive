"""POST /api/agent/verify through the app and the test database (DESIGN 10.1, 3-3).

The encoder is test_semantic_db's stand-in and DeepSeek is httpx.MockTransport, so
what is under test is the wiring: the documents given (whole archive or retrieved,
3-6), the request sent, the citation check, the retry on an unreadable reply, the
error shapes, the limits, and that the key never reaches a log or a response.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from test_semantic_db import ON, FakeEncoder, add  # noqa: F401  (add is a fixture)

from fanchive.agent import verify as verify_module
from fanchive.agent.providers import DEEPSEEK, PROVIDERS
from fanchive.agent.verify import retrieve, verify
from fanchive.api.app import create_app
from fanchive.embed.store import embed_documents

KEY = "sk-canary-7f3a9b2c4d5e6f70"
# Most tests here check the retrieved path (v0.5.0, still the fallback past the size
# guard); the whole-archive default has its own tests below (DESIGN 10.1, 3-6).
AGENT_ON = replace(ON, agent_enabled=True, agent_context="retrieved")
AGENT_ALL = replace(ON, agent_enabled=True)
T0 = datetime(2008, 6, 1, 4, 0, tzinfo=UTC)


class FakeDeepSeek:
    """Answers the queued replies in order; records every request."""

    def __init__(self, *replies: httpx.Response) -> None:
        self.replies = list(replies)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.replies.pop(0)


def ok(content: dict | str, model: str = "deepseek-flash") -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return httpx.Response(
        200,
        json={
            "model": model,
            "system_fingerprint": "fp_test_build",
            "choices": [{"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {
                "prompt_tokens": 900,
                "completion_tokens": 60,
                "prompt_cache_hit_tokens": 500,
            },
        },
    )


@pytest.fixture
def archive(db, add):  # noqa: F811
    ids = {
        "beijing": add("b1", "今天第一次去北京录节目", at=T0 + timedelta(days=365)),
        "dog": add("d1", "我的狗叫豆豆", at=T0),
    }
    encoder = FakeEncoder({"今天第一次去北京录节目": [1, 0, 0], "我的狗叫豆豆": [0, 1, 0]})
    embed_documents(db, encoder)
    return ids, encoder


def app_client(db, encoder, fake, settings=AGENT_ON) -> TestClient:
    llm = httpx.Client(transport=httpx.MockTransport(fake))
    return TestClient(create_app(db, settings, encoder, llm_client=llm))


def post(client, claim="她2008年第一次去北京", key=KEY, **body):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return client.post(
        "/api/agent/verify",
        json={"claim": claim, "provider": "deepseek", "lang": "zh", **body},
        headers=headers,
    )


def test_verify_end_to_end(db, archive):
    ids, encoder = archive
    fake = FakeDeepSeek(
        ok(
            {
                "quotes": [{"ref": "D2", "text": "第一次去北京"}],
                "verdict": "contradicted",
                "reason": "帖子是2009年的。",
            },
            model="deepseek-v4.1-flash",
        )
    )
    response = post(app_client(db, encoder, fake))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["verdict"] == "contradicted"
    assert body["reason"] == "帖子是2009年的。"
    assert body["downgraded"] is False
    assert body["attempts"] == 1
    assert body["dropped_quotes"] == 0
    # Oldest first: the dog post (2008) is D1, the Beijing post (2009) is D2.
    assert [r["document_id"] for r in body["retrieved"]] == [str(ids["dog"]), str(ids["beijing"])]
    first = body["retrieved"][0]
    assert first["published_at"] == "2008-06-01T04:00:00Z"
    assert first["source_key"] == "sina_blog:1"
    assert first["preview"] == "我的狗叫豆豆"
    [quote] = body["quotes"]
    assert quote["document_id"] == str(ids["beijing"])
    assert quote["text"] == "第一次去北京"
    assert quote["source_key"] == "sina_blog:1" and quote["role"] == "idol"
    usage = body["usage"]
    assert usage["provider"] == "deepseek" and usage["model"] == "deepseek-flash"
    assert usage["reported_model"] == "deepseek-v4.1-flash"
    assert (usage["input_tokens"], usage["cached_input_tokens"], usage["output_tokens"]) == (
        900,
        500,
        60,
    )
    assert usage["cost_usd"] > 0
    assert usage["finish_reason"] == "stop"
    assert usage["system_fingerprint"] == "fp_test_build"
    assert usage["retrieval_ms"] >= 0 and usage["total_ms"] >= usage["retrieval_ms"]
    # What was sent: the default model, both posts as data, the claim.
    [sent] = fake.requests
    payload = json.loads(sent.content)
    assert payload["model"] == "deepseek-flash"
    user = payload["messages"][1]["content"]
    assert user.startswith("<reply_language>Chinese (simplified)</reply_language>\n<claim>")
    assert "她2008年第一次去北京" in user
    assert user.index("我的狗叫豆豆") < user.index("今天第一次去北京录节目")
    assert encoder.calls[-1] == (["她2008年第一次去北京"], "query")


def test_the_page_language_reaches_the_prompt(db, archive):
    """The reader's language comes from the request (DESIGN 10.1, "Reply language from
    the page"); the posts are Chinese, so the model cannot be left to guess it."""
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok(good))
    assert post(app_client(db, encoder, fake), lang="en").status_code == 200
    [sent] = fake.requests
    user = json.loads(sent.content)["messages"][1]["content"]
    assert user.startswith("<reply_language>English</reply_language>\n<claim>")


def test_a_request_without_a_known_language_is_refused_before_any_call(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek()
    client = app_client(db, encoder, fake)
    for body in [
        {"claim": "x", "provider": "deepseek"},
        {"claim": "x", "provider": "deepseek", "lang": "fr"},
    ]:
        response = client.post(
            "/api/agent/verify", json=body, headers={"Authorization": f"Bearer {KEY}"}
        )
        assert response.status_code == 422
    assert fake.requests == []


def test_a_quote_not_in_its_document_is_dropped_and_the_verdict_downgraded(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek(
        ok(
            {
                "quotes": [{"ref": "D1", "text": "第一次去北京"}],  # D1 is the dog post
                "verdict": "supported",
                "reason": "r",
            }
        )
    )
    body = post(app_client(db, encoder, fake)).json()
    assert body["verdict"] == "not_enough_evidence"
    assert body["downgraded"] is True
    assert body["quotes"] == [] and body["dropped_quotes"] == 1


def test_one_blank_reply_is_retried_and_both_are_paid_for(db, archive):
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok("   "), ok(good))
    body = post(app_client(db, encoder, fake)).json()
    assert body["attempts"] == 2 and len(fake.requests) == 2
    assert body["usage"]["input_tokens"] == 1800
    assert body["downgraded"] is False


def test_two_blank_replies_are_a_502(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek(ok(""), ok("  "), ok(""))
    response = post(app_client(db, encoder, fake))
    assert response.status_code == 502
    assert response.json()["type"] == "bad_model_output"
    assert response.json()["attempts"] == 2
    assert len(fake.requests) == 2


def test_one_malformed_reply_is_retried(db, archive):
    """3-6: a reply that is not the json asked for gets one more call, like a blank one."""
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok('{"quotes": []\uff0c "verdict": "supported"}'), ok(good))
    body = post(app_client(db, encoder, fake)).json()
    assert body["verdict"] == "not_enough_evidence" and body["reason"] == "r"
    assert body["attempts"] == 2 and len(fake.requests) == 2


def test_two_malformed_replies_are_a_502(db, archive):
    _, encoder = archive
    bad = {"quotes": [{"ref": "D9", "text": "x"}], "verdict": "supported"}
    fake = FakeDeepSeek(ok(bad), ok(bad), ok(bad))
    response = post(app_client(db, encoder, fake))
    assert response.status_code == 502
    assert response.json() == {
        "detail": response.json()["detail"],
        "type": "bad_model_output",
        "attempts": 2,
    }
    assert len(fake.requests) == 2
    assert "D9" not in response.text  # the raw reply stays in the eval's run file only


def test_the_last_unreadable_reply_is_kept_for_the_eval(db, archive):
    _, encoder = archive
    llm = httpx.Client(
        transport=httpx.MockTransport(FakeDeepSeek(ok("first slip"), ok("second slip")))
    )
    with pytest.raises(verify_module.AgentFailure) as info:
        verify(
            db, encoder, llm, DEEPSEEK, "deepseek-flash", KEY, "claim", "zh", timeout_ms=2000
        )  # fmt: skip
    assert info.value.attempts == 2 and info.value.raw == "second slip"


@pytest.mark.parametrize(
    ("status", "ours", "kind"),
    [
        (401, 401, "provider_auth"),
        (402, 402, "provider_balance"),
        (429, 429, "provider_rate_limited"),
        (500, 502, "provider_error"),
    ],
)
def test_provider_errors(db, archive, status, ours, kind):
    _, encoder = archive
    fake = FakeDeepSeek(httpx.Response(status, json={"error": {"message": f"bad key {KEY}"}}))
    response = post(app_client(db, encoder, fake))
    assert response.status_code == ours
    assert response.json()["type"] == kind
    assert response.json()["attempts"] == 1
    assert KEY not in response.text


def test_provider_timeout_is_a_504(db, archive):
    _, encoder = archive

    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    response = post(app_client(db, encoder, slow))
    assert response.status_code == 504
    assert response.json()["type"] == "provider_timeout"


def test_a_call_with_no_answer_logs_unknown_usage_not_zero(db, archive, caplog):
    # A timed-out call may still have used (and billed) tokens nobody reported:
    # the log says unknown, never 0 (3-4 screenshots found input=0 cost_usd=0.000000).
    _, encoder = archive

    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    caplog.set_level(logging.INFO, logger="fanchive.agent.verify")
    assert post(app_client(db, encoder, slow)).status_code == 504
    [line] = [r.getMessage() for r in caplog.records if r.name == "fanchive.agent.verify"]
    for part in ("input=None", "cached=None", "output=None", "cost_usd=-", "attempts=1"):
        assert part in line


def test_an_answered_call_then_an_unanswered_one_is_unknown_too(db, archive, caplog):
    _, encoder = archive
    replies = [ok(""), None]  # a blank reply (retried), then a timeout

    def blank_then_slow(request):
        reply = replies.pop(0)
        if reply is None:
            raise httpx.ReadTimeout("slow", request=request)
        return reply

    caplog.set_level(logging.INFO, logger="fanchive.agent.verify")
    assert post(app_client(db, encoder, blank_then_slow)).status_code == 504
    [line] = [r.getMessage() for r in caplog.records if r.name == "fanchive.agent.verify"]
    for part in ("input=None", "output=None", "cost_usd=-", "attempts=2"):
        assert part in line


def test_off_unless_enabled_and_the_model_is_loaded(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek()
    for client in (
        app_client(db, encoder, fake, settings=ON),  # AGENT_ENABLED unset
        app_client(db, None, fake),  # no semantic model
    ):
        response = post(client)
        assert response.status_code == 503
        assert response.json()["type"] == "agent_unavailable"
    assert fake.requests == []


@pytest.mark.parametrize("key", [None, "short", "has space inside"])
def test_no_usable_key_is_a_401_before_any_call(db, archive, key):
    _, encoder = archive
    fake = FakeDeepSeek()
    response = post(app_client(db, encoder, fake), key=key)
    assert response.status_code == 401
    assert response.json()["type"] == "missing_key"
    assert response.json()["attempts"] == 0
    assert fake.requests == []
    assert [c for c in encoder.calls if c[1] == "query"] == []


def test_unknown_model_or_provider_is_a_422_before_any_call(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek()
    client = app_client(db, encoder, fake)
    assert post(client, model="deepseek-chat").status_code == 422
    assert (
        client.post(
            "/api/agent/verify",
            json={"claim": "x", "provider": "other", "lang": "zh"},
            headers={"Authorization": f"Bearer {KEY}"},
        ).status_code
        == 422
    )
    assert fake.requests == []


def test_rate_limit_has_its_own_bucket(db, archive):
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok(good), ok(good))
    client = app_client(db, encoder, fake, settings=replace(AGENT_ON, agent_burst=1))
    assert post(client).status_code == 200
    limited = post(client)
    assert limited.status_code == 429
    assert limited.json()["type"] == "rate_limited"
    assert "fact-checks" in limited.json()["detail"]
    assert "Retry-After" in limited.headers
    assert client.get("/api/search", params={"all": "北京"}).status_code == 200


def test_busy_when_every_slot_is_taken(db, archive):
    _, encoder = archive
    fake = FakeDeepSeek()
    client = app_client(db, encoder, fake, settings=replace(AGENT_ON, agent_max_concurrent=1))
    with client.app.state.agent_slots.hold():
        response = post(client)
    assert response.status_code == 503
    assert response.json()["type"] == "agent_busy"
    assert fake.requests == []


def test_the_key_and_the_claim_never_reach_a_log(db, archive, caplog):
    """The canary (DESIGN 10.1, 3-3 details): every logger at DEBUG, then the key is
    searched for in every record and every response; the claim in every record."""
    _, encoder = archive
    claim = "她2008年第一次去北京 canary-claim"
    good = {
        "quotes": [{"ref": "D2", "text": "第一次去北京"}],
        "verdict": "supported",
        "reason": "r",
    }
    fake = FakeDeepSeek(
        ok(good),
        httpx.Response(401, json={"error": {"message": f"key {KEY} refused"}}),
        ok(""),
        ok(""),
    )
    client = app_client(db, encoder, fake)
    caplog.set_level(logging.DEBUG)
    responses = [post(client, claim=claim) for _ in range(3)]
    responses.append(post(client, key=KEY + " x"))
    assert [r.status_code for r in responses] == [200, 401, 502, 401]
    records = [r.getMessage() for r in caplog.records]
    assert any("agent verify:" in m for m in records)
    for message in records:
        assert KEY not in message
        assert "canary-claim" not in message
    for response in responses:
        assert KEY not in response.text


def test_one_log_line_per_verify_with_tokens_and_cost(db, archive, caplog):
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    client = app_client(db, encoder, FakeDeepSeek(ok(good)))
    caplog.set_level(logging.INFO, logger="fanchive.agent.verify")
    usage = post(client).json()["usage"]
    [line] = [r.getMessage() for r in caplog.records if r.name == "fanchive.agent.verify"]
    # The logged timings are the ones the visitor got back, not placeholders.
    assert f"latency_ms={usage['latency_ms']} retrieval_ms={usage['retrieval_ms']} " in line
    assert f" total_ms={usage['total_ms']} " in line
    assert usage["total_ms"] > 0
    for part in ("provider=deepseek", "model=deepseek-flash", "reported_model=deepseek-flash",
                 "input=900", "cached=500", "output=60", "outcome=not_enough_evidence",
                 "attempts=1", "retrieved=2", "finish=stop",
                 "fingerprint=fp_test_build"):  # fmt: skip
        assert part in line
    assert "cost_usd=-" not in line


@pytest.mark.parametrize(
    ("lang", "reason"),
    [
        ("zh", "档案里没有和这句话相关的帖子。"),
        ("en", "No post in the archive matches this claim."),
    ],
)
def test_nothing_retrieved_means_no_call(db, add, lang, reason):  # noqa: F811
    add("x1", "完全无关")  # no vector stored, and no keyword overlap with the claim
    encoder = FakeEncoder({})
    fake = FakeDeepSeek()
    body = post(app_client(db, encoder, fake), claim="北京", lang=lang).json()
    assert body["verdict"] == "not_enough_evidence"
    assert body["reason"] == reason  # in the page's language, like a model's reason
    assert body["attempts"] == 0 and body["retrieved"] == []
    assert body["usage"]["cost_usd"] == 0
    assert fake.requests == []


def test_retrieval_takes_the_top_eight_oldest_first_with_no_year_filter(db, add):  # noqa: F811
    vectors = {}
    for n in range(10):
        text = f"post number {n}"
        add(f"p{n}", text, at=T0 + timedelta(days=400 * n))  # 2008 .. 2018
        vectors[text] = [1.0, n / 10, 0.0]  # closest to the claim: low n
    encoder = FakeEncoder({**vectors, "claim in 2030": [1.0, 0.0, 0.0]})
    embed_documents(db, encoder)
    docs = retrieve(db, encoder, "claim in 2030", timeout_ms=2000)
    assert [d.ref for d in docs] == [f"D{n}" for n in range(1, 9)]
    assert [d.text for d in docs] == [f"post number {n}" for n in range(8)]
    assert [d.published_at for d in docs] == sorted(d.published_at for d in docs)


def test_a_post_sharing_the_claims_words_is_retrieved_even_with_a_far_vector(db, add):  # noqa: F811
    vectors = {}
    for n in range(10):
        body = f"post number {n}"
        add(f"p{n}", body, at=T0 + timedelta(days=n))
        vectors[body] = [1.0, n / 10, 0.0]  # all closer to the claim than the trip post
    add("trip", "今天第一次去北京录节目", at=T0 + timedelta(days=99))
    encoder = FakeEncoder({**vectors, "今天第一次去北京录节目": [0.0, 0.0, 1.0],
                           "她第一次去北京": [1.0, 0.0, 0.0]})  # fmt: skip
    embed_documents(db, encoder)
    texts = [d.text for d in retrieve(db, encoder, "她第一次去北京", timeout_ms=2000)]
    assert len(texts) == 8 and "今天第一次去北京录节目" in texts


def test_timings_split_retrieval_from_the_whole_verify(db, archive):
    """retrieval_ms is the clock around retrieval only; total_ms runs to the answer."""
    _, encoder = archive
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    llm = httpx.Client(transport=httpx.MockTransport(FakeDeepSeek(ok(good))))
    ticks = iter([100.0, 100.040, 101.5])  # start, after retrieval, at the answer
    answer = verify(
        db, encoder, llm, DEEPSEEK, "deepseek-flash", KEY, "她2008年第一次去北京", "zh",
        timeout_ms=2000, clock=lambda: next(ticks),
    )  # fmt: skip
    assert (answer.usage.retrieval_ms, answer.usage.total_ms) == (40, 1500)


def test_providers_lists_what_verify_accepts(db, archive):
    _, encoder = archive
    client = app_client(db, encoder, FakeDeepSeek())
    response = client.get("/api/agent/providers")
    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("public")
    body = response.json()
    assert [p["name"] for p in body] == list(PROVIDERS)
    [deepseek] = body
    assert deepseek["display_name"] == "DeepSeek"
    assert [m["id"] for m in deepseek["models"]] == list(DEEPSEEK.models)
    assert [m["id"] for m in deepseek["models"] if m["default"]] == [DEEPSEEK.default_model]
    flash = deepseek["models"][0]
    price = DEEPSEEK.models[flash["id"]]
    assert flash["input_per_million"] == price.input
    assert flash["cached_input_per_million"] == price.cached_input
    assert flash["output_per_million"] == price.output
    assert deepseek["prices_read"] == DEEPSEEK.prices_read
    assert deepseek["key_url"] == DEEPSEEK.key_url
    assert deepseek["peak_multiplier"] == DEEPSEEK.peak_multiplier
    # Every listed model is one verify accepts.
    for model in deepseek["models"]:
        good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
        one = app_client(db, encoder, FakeDeepSeek(ok(good)))
        assert post(one, model=model["id"]).status_code == 200


def test_providers_is_503_when_the_agent_is_off(db, archive):
    _, encoder = archive
    for client in (
        app_client(db, encoder, FakeDeepSeek(), settings=ON),
        app_client(db, None, FakeDeepSeek()),
    ):
        response = client.get("/api/agent/providers")
        assert response.status_code == 503
        assert response.json()["type"] == "agent_unavailable"
        assert response.headers["cache-control"] == "no-store"


@pytest.fixture
def ten_posts(db, add):  # noqa: F811
    """Ten posts, more than retrieval's 8, so the whole archive is visible as such."""
    vectors = {}
    for n in range(10):
        text = f"post number {n}"
        add(f"p{n}", text, at=T0 + timedelta(days=30 * (9 - n)))  # stored newest first
        vectors[text] = [1.0, n / 10, 0.0]
    encoder = FakeEncoder({**vectors, "她2008年第一次去北京": [1.0, 0.0, 0.0]})
    embed_documents(db, encoder)
    return encoder


def user_message(request: httpx.Request) -> str:
    return json.loads(request.content)["messages"][1]["content"]


def test_by_default_the_model_reads_the_whole_archive_documents_first(db, ten_posts, caplog):
    good = {"quotes": [{"ref": "D10", "text": "post number 0"}], "verdict": "supported",
            "reason": "r"}  # fmt: skip
    fake = FakeDeepSeek(ok(good))
    with caplog.at_level(logging.INFO, logger="fanchive.agent.verify"):
        body = post(app_client(db, ten_posts, fake, settings=AGENT_ALL)).json()
    assert body["context"] == "all" and body["given"] == 10
    assert body["retrieved"] == []  # ten previews nobody reads; the quotes link the posts
    assert body["verdict"] == "supported"  # D10 exists only in the whole archive
    sent = user_message(fake.requests[0])
    # Every post, oldest first (post 9 is the oldest), and before the claim: the cacheable prefix.
    order = [sent.index(f"post number {n}") for n in range(9, -1, -1)]
    assert order == sorted(order) and 'ref="D10"' in sent
    assert sent.index("</documents>") < sent.index("<claim>")
    [line] = [r.getMessage() for r in caplog.records if "agent verify" in r.getMessage()]
    assert "context=all" in line and "retrieved=10" in line


def test_past_the_size_guard_retrieval_takes_over_with_the_claim_first(
    db, ten_posts, monkeypatch, caplog
):
    monkeypatch.setattr(verify_module, "ARCHIVE_MAX_CHARS", 10 * len("post number 0") - 1)
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok(good))
    with caplog.at_level(logging.INFO, logger="fanchive.agent.verify"):
        body = post(app_client(db, ten_posts, fake, settings=AGENT_ALL)).json()
    [line] = [r.getMessage() for r in caplog.records if "agent verify" in r.getMessage()]
    assert "context=retrieved" in line and "retrieved=8" in line
    assert body["context"] == "retrieved" and body["given"] == 8
    assert len(body["retrieved"]) == 8
    sent = user_message(fake.requests[0])
    assert 'ref="D9"' not in sent
    assert sent.index("<claim>") < sent.index("<documents>")


def test_the_size_guard_counts_the_archive_inclusively(db, ten_posts, monkeypatch):
    monkeypatch.setattr(verify_module, "ARCHIVE_MAX_CHARS", 10 * len("post number 0"))
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    body = post(app_client(db, ten_posts, FakeDeepSeek(ok(good)), settings=AGENT_ALL)).json()
    assert body["context"] == "all" and body["given"] == 10


def test_agent_context_retrieved_is_v050s_behaviour(db, ten_posts):
    good = {"quotes": [], "verdict": "not_enough_evidence", "reason": "r"}
    fake = FakeDeepSeek(ok(good))
    body = post(app_client(db, ten_posts, fake)).json()  # AGENT_ON: agent_context="retrieved"
    assert body["context"] == "retrieved" and body["given"] == 8
    sent = user_message(fake.requests[0])
    assert sent.index("<claim>") < sent.index("<documents>")

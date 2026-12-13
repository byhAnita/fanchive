"""verify(): one claim checked against the archive (DESIGN 10, 10.1 items 3 and 3-6).

The documents: the whole archive, oldest first and before the claim so the provider
caches it, unless it is too large; then retrieval (top 8, no filters: the 6 best by
bigram score, then the vector list) with the claim first. One prompt, one LLM call (an
unreadable reply is retried once), the reply parsed, every quote checked against its
document, and one log line per verify. The claim and the key are never logged.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel
from sqlalchemy import Engine, Row, Select, select
from sqlalchemy.exc import DBAPIError

from fanchive.agent.citations import Quote, check
from fanchive.agent.llm import LlmError, LlmReply, chat
from fanchive.agent.prompt import MAX_QUOTES, VERDICTS, PromptDoc, ReplyLang, render
from fanchive.agent.providers import Provider, estimate_cost
from fanchive.search.bigrams import bigram_list
from fanchive.search.hybrid import Ranked, vector_list
from fanchive.search.query import SearchQuery
from fanchive.search.service import QueryEncoder, search_error, set_timeout
from fanchive.search.sql import DOCS

log = logging.getLogger(__name__)

TOP_K = 8
KEYWORD_SLOTS = 6  # of the 8: measured on the eval claims (DESIGN 10.1, live smoke run)
MAX_ATTEMPTS = 2  # an unreadable reply (blank, or not the json asked for) is retried once
# Above this many code points of titles and texts the whole archive is not sent and
# retrieval picks the posts (DESIGN 10.1, 3-6 details; 12,029 in the demo archive).
ARCHIVE_MAX_CHARS = 40_000
MAX_OUTPUT_TOKENS = 800
PREVIEW_CHARS = 80  # code points of a retrieved post shown under the verdict
# Shown as the reason when retrieval finds nothing, in the reader's language.
NOTHING_RETRIEVED: dict[ReplyLang, str] = {
    "zh": (
        "\u6863\u6848\u91cc\u6ca1\u6709\u548c\u8fd9\u53e5\u8bdd\u76f8\u5173\u7684\u5e16\u5b50\u3002"
    ),
    "en": "No post in the archive matches this claim.",
}

Verdict = Literal["supported", "contradicted", "not_enough_evidence"]
Context = Literal["all", "retrieved"]
AgentFailureType = Literal[
    "provider_auth",
    "provider_balance",
    "provider_rate_limited",
    "provider_timeout",
    "provider_error",
    "bad_model_output",
]
FAILURE_STATUS: dict[str, int] = {
    "provider_auth": 401,
    "provider_balance": 402,
    "provider_rate_limited": 429,
    "provider_timeout": 504,
    "provider_error": 502,
    "bad_model_output": 502,
}


class AgentFailure(Exception):
    """No verdict. The message is fixed text, safe to show; `kind` picks the status."""

    def __init__(
        self, kind: AgentFailureType, message: str, attempts: int, raw: str | None = None
    ) -> None:
        super().__init__(message)
        self.kind: AgentFailureType = kind
        self.status = FAILURE_STATUS[kind]
        self.attempts = attempts
        # The model's last reply, for the eval's stored run only; never sent or logged
        # (it may repeat the claim).
        self.raw = raw


class BadModelOutput(ValueError):
    pass


class BlankReply(BadModelOutput):
    pass


class Citation(BaseModel):
    document_id: uuid.UUID
    published_at: datetime
    source_key: str
    role: str
    text: str


class RetrievedDoc(BaseModel):
    """A post the model was given, for the list under the verdict (3-4 details)."""

    document_id: uuid.UUID
    published_at: datetime
    source_key: str
    title: str | None
    preview: str  # the first PREVIEW_CHARS code points of the text, whitespace folded


class VerifyUsage(BaseModel):
    provider: str
    model: str  # the model asked for
    reported_model: str | None  # the response's `model` field; null if absent
    system_fingerprint: str | None  # the provider's build id from the last reply, if given
    finish_reason: str | None  # of the last reply: "stop", "length", ...
    input_tokens: int | None
    cached_input_tokens: int | None  # prefix-cache hits, part of input_tokens
    output_tokens: int | None
    latency_ms: int  # time waiting for the provider, all attempts
    retrieval_ms: int  # embedding the claim plus the database lists, on this server
    total_ms: int  # the whole verify on this server
    cost_usd: float | None  # an estimate; null = unknown, shown as a dash


class VerifyResponse(BaseModel):
    verdict: Verdict
    reason: str
    downgraded: bool  # the model's verdict needed a quote and none passed the check
    quotes: list[Citation]
    dropped_quotes: int
    attempts: int  # LLM calls made, each one paid for
    context: Context  # what the model was given: the whole archive, or retrieved posts
    given: int  # posts the model was given
    retrieved: list[RetrievedDoc]  # those posts with context "retrieved"; empty with "all"
    usage: VerifyUsage


@dataclass(frozen=True)
class Answer:
    quotes: list[Quote]
    verdict: Verdict
    reason: str


def blend(
    keyword: Ranked, vector: Ranked, top: int, keyword_slots: int = KEYWORD_SLOTS
) -> list[uuid.UUID]:
    """The first `keyword_slots` of the keyword list, then the vector list, then the
    rest of the keyword list, each post once, `top` in all. Plain RRF let the vector
    list push out exact word matches (DESIGN 10.1, live smoke run)."""
    out: dict[uuid.UUID, None] = {}
    for doc_id, _ in [*keyword[:keyword_slots], *vector, *keyword[keyword_slots:]]:
        if len(out) == top:
            break
        out[doc_id] = None
    return list(out)


def retrieve(
    engine: Engine, encoder: QueryEncoder, claim: str, timeout_ms: int, top: int = TOP_K
) -> list[PromptDoc]:
    """Bigram and vector lists on the claim, blended, no filters: a year filter would
    hide the post that contradicts a claim with the wrong year. Oldest first, refs
    D1.. in that order."""
    vector = encoder.encode([claim], "query").vectors[0].tolist()
    filters = SearchQuery()
    try:
        with engine.begin() as conn:
            set_timeout(conn, timeout_ms)
            ids = blend(
                bigram_list(conn, claim),
                vector_list(conn, vector, encoder.spec.name, filters),
                top,
            )
            rows = []
            if ids:
                stmt = (
                    _doc_columns()
                    .where(DOCS.c.id.in_(ids))
                    .order_by(DOCS.c.published_at, DOCS.c.id)
                )
                rows = list(conn.execute(stmt))
    except DBAPIError as exc:
        raise search_error(exc) from None
    return _prompt_docs(rows)


def whole_archive(engine: Engine, timeout_ms: int) -> list[PromptDoc]:
    """Every post, oldest first, D1..Dn (DESIGN 10.1, 3-6 details)."""
    try:
        with engine.begin() as conn:
            set_timeout(conn, timeout_ms)
            rows = list(conn.execute(_doc_columns().order_by(DOCS.c.published_at, DOCS.c.id)))
    except DBAPIError as exc:
        raise search_error(exc) from None
    return _prompt_docs(rows)


def _doc_columns() -> Select[Any]:
    return select(
        DOCS.c.id,
        DOCS.c.published_at,
        DOCS.c.platform,
        DOCS.c.role,
        DOCS.c.source_key,
        DOCS.c.title,
        DOCS.c.text,
        DOCS.c.title_norm,
        DOCS.c.text_norm,
    )


def _prompt_docs(rows: Sequence[Row[Any]]) -> list[PromptDoc]:
    return [
        PromptDoc(
            ref=f"D{n}",
            document_id=r.id,
            published_at=r.published_at,
            platform=r.platform,
            role=r.role,
            source_key=r.source_key,
            title=r.title,
            text=r.text,
            title_norm=r.title_norm,
            text_norm=r.text_norm,
        )
        for n, r in enumerate(rows, 1)
    ]


def given_documents(
    engine: Engine,
    encoder: QueryEncoder,
    claim: str,
    timeout_ms: int,
    context: Context,
    top: int = TOP_K,
) -> tuple[list[PromptDoc], Context]:
    """The posts for the prompt and the context they really are: `all` falls back to
    retrieval when the archive passes ARCHIVE_MAX_CHARS."""
    if context == "all":
        docs = whole_archive(engine, timeout_ms)
        size = sum(len(d.text) + len(d.title or "") for d in docs)
        if size <= ARCHIVE_MAX_CHARS:
            return docs, "all"
    return retrieve(engine, encoder, claim, timeout_ms, top), "retrieved"


def retrieved_doc(doc: PromptDoc) -> RetrievedDoc:
    return RetrievedDoc(
        document_id=doc.document_id,
        published_at=doc.published_at,
        source_key=doc.source_key,
        title=doc.title,
        preview=" ".join(doc.text.split())[:PREVIEW_CHARS],
    )


def parse_answer(content: str, refs: set[str]) -> tuple[Answer, int]:
    """The answer and how many quotes beyond MAX_QUOTES were cut (counted as dropped)."""
    if not content.strip():
        raise BlankReply("the model's answer was blank")
    try:
        data = json.loads(content)
    except ValueError:
        raise BadModelOutput("the model's answer is not json") from None
    if not isinstance(data, dict):
        raise BadModelOutput("the model's answer is not a json object")
    verdict = data.get("verdict")
    reason = data.get("reason")
    raw_quotes = data.get("quotes")
    if verdict not in VERDICTS:
        raise BadModelOutput("the model's answer has no valid verdict")
    if not isinstance(reason, str):
        raise BadModelOutput("the model's answer has no reason")
    if not isinstance(raw_quotes, list):
        raise BadModelOutput("the model's answer has no quote list")
    quotes = []
    for item in raw_quotes:
        if not isinstance(item, dict):
            raise BadModelOutput("a quote is not an object")
        ref, text = item.get("ref"), item.get("text")
        if not isinstance(ref, str) or not isinstance(text, str):
            raise BadModelOutput("a quote has no ref or text")
        if ref not in refs:
            raise BadModelOutput("a quote names a document the model was not given")
        quotes.append(Quote(ref=ref, text=text))
    cut = max(0, len(quotes) - MAX_QUOTES)
    return Answer(quotes=quotes[:MAX_QUOTES], verdict=verdict, reason=reason.strip()), cut


def _sum(values: list[int | None]) -> int | None:
    return None if any(v is None for v in values) else sum(v for v in values if v is not None)


def verify(
    engine: Engine,
    encoder: QueryEncoder,
    client: httpx.Client,
    provider: Provider,
    model: str,
    key: str,
    claim: str,
    lang: ReplyLang,
    *,
    timeout_ms: int,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    clock: Callable[[], float] = time.perf_counter,
    context: Context = "all",
    top: int = TOP_K,
    max_output_tokens: int = MAX_OUTPUT_TOKENS,
    docs_first: bool | None = None,
) -> VerifyResponse:
    """`context` comes from the server's AGENT_CONTEXT. `top`, `max_output_tokens` and
    `docs_first` exist for the eval; None = documents first exactly when the whole
    archive is given (the cacheable layout), claim first for retrieved posts."""
    began = clock()
    docs, used = given_documents(engine, encoder, claim, timeout_ms, context, top)
    if docs_first is None:
        docs_first = used == "all"
    retrieval_ms = round((clock() - began) * 1000)
    by_ref = {d.ref: d for d in docs}
    started_at = now()
    replies: list[LlmReply] = []  # answers received; a call that failed has none
    attempts = 0  # calls made, answered or not

    def usage() -> VerifyUsage:
        # A call that got no answer may still have used tokens nobody reported:
        # its usage is unknown, so the sums are too (logged as None / "-", never 0).
        unanswered: list[int | None] = [None] * (attempts - len(replies))
        inputs = _sum([r.usage.input_tokens for r in replies] + unanswered)
        cached = _sum([r.usage.cached_input_tokens for r in replies] + unanswered)
        outputs = _sum([r.usage.output_tokens for r in replies] + unanswered)
        last = replies[-1] if replies else None
        return VerifyUsage(
            provider=provider.name,
            model=model,
            reported_model=last.reported_model if last else None,
            system_fingerprint=last.system_fingerprint if last else None,
            finish_reason=last.finish_reason if last else None,
            input_tokens=inputs,
            cached_input_tokens=cached,
            output_tokens=outputs,
            latency_ms=sum(r.latency_ms for r in replies),
            retrieval_ms=retrieval_ms,
            total_ms=round((clock() - began) * 1000),
            cost_usd=estimate_cost(provider, model, inputs, cached, outputs, started_at),
        )

    def logged(outcome: str, u: VerifyUsage, kept: int = 0, dropped: int = 0) -> None:
        cost = "-" if u.cost_usd is None else f"{u.cost_usd:.6f}"
        log.info(
            "agent verify: provider=%s model=%s reported_model=%s fingerprint=%s "
            "finish=%s input=%s cached=%s output=%s latency_ms=%d retrieval_ms=%d "
            "total_ms=%d cost_usd=%s outcome=%s quotes_kept=%d quotes_dropped=%d "
            "attempts=%d context=%s retrieved=%d",
            u.provider, u.model, u.reported_model, u.system_fingerprint, u.finish_reason,
            u.input_tokens, u.cached_input_tokens, u.output_tokens, u.latency_ms,
            u.retrieval_ms, u.total_ms, cost, outcome, kept, dropped, attempts, used,
            len(docs),
        )  # fmt: skip

    if not docs:
        none = VerifyUsage(
            provider=provider.name, model=model, reported_model=None,
            system_fingerprint=None, finish_reason=None, input_tokens=0,
            cached_input_tokens=0, output_tokens=0, latency_ms=0,
            retrieval_ms=retrieval_ms, total_ms=round((clock() - began) * 1000),
            cost_usd=0.0,
        )  # fmt: skip
        logged("not_enough_evidence", none)
        return VerifyResponse(
            verdict="not_enough_evidence", reason=NOTHING_RETRIEVED[lang], downgraded=False,
            quotes=[], dropped_quotes=0, attempts=0, context=used, given=0, retrieved=[],
            usage=none,
        )  # fmt: skip

    messages = render(claim, docs, lang, docs_first=docs_first)
    answer: Answer | None = None
    cut = 0
    while answer is None:
        attempts += 1
        try:
            replies.append(chat(client, provider, model, key, messages, max_output_tokens))
        except LlmError as exc:
            logged(exc.kind, usage())
            raise AgentFailure(exc.kind, str(exc), attempts) from None
        try:
            answer, cut = parse_answer(replies[-1].content, set(by_ref))
        except BadModelOutput as exc:
            if attempts < MAX_ATTEMPTS:
                continue
            logged("bad_model_output", usage())
            raw = None if isinstance(exc, BlankReply) else replies[-1].content
            raise AgentFailure("bad_model_output", str(exc), attempts, raw) from None

    kept, failed = check(answer.quotes, by_ref)
    verdict: Verdict = answer.verdict
    downgraded = verdict != "not_enough_evidence" and not kept
    if downgraded:
        verdict = "not_enough_evidence"
    u = usage()
    logged(verdict, u, len(kept), failed + cut)
    return VerifyResponse(
        verdict=verdict,
        reason=answer.reason,
        downgraded=downgraded,
        quotes=[
            Citation(
                document_id=by_ref[q.ref].document_id,
                published_at=by_ref[q.ref].published_at,
                source_key=by_ref[q.ref].source_key,
                role=by_ref[q.ref].role,
                text=q.text,
            )
            for q in kept
        ],
        dropped_quotes=failed + cut,
        attempts=attempts,
        context=used,
        given=len(docs),
        retrieved=[retrieved_doc(d) for d in docs] if used == "retrieved" else [],
        usage=u,
    )

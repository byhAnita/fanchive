"""`fanchive eval claims`: the fact-check run over eval/claims.jsonl (DESIGN 10.1, 3-5 details).

Each claim goes through verify(), the function the route calls, in this process.
Every answer is stored in full (EvalRun, JSON under data/eval-runs/), and the report
is computed from that file only, so a grader fix never needs a paid rerun.

Numbers only, no pass/fail. An unknown is printed as a dash, never as 0.
"""

from __future__ import annotations

import json
import re
import statistics
import subprocess
import time
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine

from fanchive.agent.providers import Provider
from fanchive.agent.verify import (
    TOP_K,
    AgentFailure,
    AgentFailureType,
    Context,
    VerifyResponse,
    given_documents,
    verify,
)
from fanchive.evalsearch import document_keys
from fanchive.evalsets import ClaimCase, Label
from fanchive.search.service import QueryEncoder, SearchError

LABELS: tuple[Label, ...] = ("supported", "contradicted", "not_enough_evidence")
SHORT = {"supported": "sup", "contradicted": "con", "not_enough_evidence": "nee", "failed": "fail"}
DASH = "\u2014"
# A reason counts as Chinese when more than this share of its characters are CJK.
ZH_SHARE = 0.2
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
D_LABEL = re.compile(r"(?<![A-Za-z0-9])D\d+(?![0-9])")
STOP_KINDS: frozenset[str] = frozenset(
    {"provider_rate_limited", "provider_auth", "provider_balance"}
)

EVAL_MODEL = "e5-small"  # the encoder the server ships (DESIGN 10.1, 3-2b)
KEY_ENV = {"deepseek": "DEEPSEEK_API_KEY"}  # read from the shell only, never stored
THINKING_OUTPUT_TOKENS = 8000  # thinking tokens count against max_tokens
EVAL_LLM_TIMEOUT_S = 180.0  # the whole-archive prompt is about 25 times the usual size

Thinking = Literal["off", "on"]
Layout = Literal["claim-first", "docs-first"]


def default_layout(context: Context) -> Layout:
    """As shipped (DESIGN 10.1, 3-6): the whole archive goes first, so it is cached."""
    return "docs-first" if context == "all" else "claim-first"


class Flags(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    split: Literal["dev", "test"]
    provider: str
    model: str
    context: Context
    thinking: Thinking
    repeat: int
    no_llm: bool
    max_output_tokens: int
    layout: Layout = "claim-first"  # absent in runs stored before the option existed
    top: int = TOP_K  # posts retrieved for --context retrieved


class Failure(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: AgentFailureType | Literal["search_error"]
    message: str
    attempts: int
    raw: str | None = None  # the model's reply when it could not be read


class Outcome(BaseModel):
    """One claim in one repeat. `response` and `failure` are both None in a --no-llm run."""

    model_config = ConfigDict(extra="forbid")

    case: ClaimCase
    response: VerifyResponse | None = None
    failure: Failure | None = None
    retrieved_keys: list[str]  # <source_key>/<external_id>, in the order given to the model
    quote_keys: list[str] = []  # the kept quotes' posts, one per quote
    wall_ms: int


class EvalRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    started_at: datetime
    commit: str  # git HEAD, "+dirty" when the tree had changes
    flags: Flags
    claims: int  # in the split, so a stopped run shows as one
    runs: list[list[Outcome]]
    stopped: str | None = None  # why the run stopped early, if it did


# -- metrics -------------------------------------------------------------------------


def predicted(o: Outcome) -> str:
    return o.response.verdict if o.response is not None else "failed"


def reason_lang(reason: str) -> Literal["zh", "en"]:
    chars = [c for c in reason if not c.isspace()]
    if not chars:
        return "en"
    return "zh" if len(HAN.findall(reason)) / len(chars) > ZH_SHARE else "en"


def percentile(values: Sequence[int], p: float) -> int | None:
    """Nearest rank: the smallest value with at least p of the values at or below it."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * p // 1))
    return ordered[int(rank) - 1]


@dataclass(frozen=True)
class Known:
    """A sum over the values that are known, and how many were not."""

    total: float
    unknown: int
    count: int

    def text(self, fmt: Callable[[float], str] = lambda v: f"{v:.0f}") -> str:
        if self.count == 0 or self.unknown == self.count:
            return DASH
        extra = f" ({self.unknown} unknown)" if self.unknown else ""
        return fmt(self.total) + extra


def known_sum(values: Iterable[float | None]) -> Known:
    seen = list(values)
    return Known(
        total=sum(v for v in seen if v is not None),
        unknown=sum(v is None for v in seen),
        count=len(seen),
    )


@dataclass(frozen=True)
class Summary:
    answered: int
    total: int
    correct: int
    per_label: dict[str, tuple[int, int]]  # gold label -> (correct, claims)
    confusion: dict[str, dict[str, int]]  # gold label -> predicted (or "failed") -> count
    gold_quotes: int  # kept quotes on supported/contradicted claims from a gold post
    labelled_quotes: int  # all kept quotes on supported/contradicted claims
    nee_quotes: int  # kept quotes on not_enough_evidence claims
    dropped: int
    downgraded: int
    d_label_reasons: list[str]  # claim ids
    wrong_lang_reasons: list[str]
    recall_hits: int  # claims with a gold post among the retrieved (gold-bearing claims only)
    recall_of: int
    input_tokens: Known
    cached_tokens: Known
    output_tokens: Known
    cost: Known
    latency_median: int | None
    latency_p90: int | None
    calls: int
    failures: dict[str, int]
    misses: list[str]  # "c12 sup->nee"


def summarize(outcomes: Sequence[Outcome]) -> Summary:
    answered = [o for o in outcomes if o.response is not None]
    per_label: dict[str, tuple[int, int]] = {}
    confusion: dict[str, dict[str, int]] = {label: {} for label in LABELS}
    for o in outcomes:
        if o.response is None and o.failure is None:
            continue  # --no-llm
        got = predicted(o)
        right, n = per_label.get(o.case.label, (0, 0))
        per_label[o.case.label] = (right + (got == o.case.label), n + 1)
        row = confusion[o.case.label]
        row[got] = row.get(got, 0) + 1
    gold_quotes = labelled_quotes = nee_quotes = 0
    for o in answered:
        if o.case.label == "not_enough_evidence":
            nee_quotes += len(o.quote_keys)
        else:
            labelled_quotes += len(o.quote_keys)
            gold_quotes += sum(k in o.case.gold for k in o.quote_keys)
    with_gold = [o for o in outcomes if o.case.gold]
    usages = [o.response.usage for o in answered if o.response is not None]
    responses = [o.response for o in answered if o.response is not None]
    llm_latency = [u.latency_ms for u, r in zip(usages, responses, strict=True) if r.attempts]
    failures: dict[str, int] = {}
    for o in outcomes:
        if o.failure is not None:
            failures[o.failure.kind] = failures.get(o.failure.kind, 0) + 1
    tried = [o for o in outcomes if o.response is not None or o.failure is not None]
    return Summary(
        answered=len(answered),
        total=len(tried),
        correct=sum(predicted(o) == o.case.label for o in tried),
        per_label=per_label,
        confusion=confusion,
        gold_quotes=gold_quotes,
        labelled_quotes=labelled_quotes,
        nee_quotes=nee_quotes,
        dropped=sum(r.dropped_quotes for r in responses),
        downgraded=sum(r.downgraded for r in responses),
        d_label_reasons=[
            o.case.id for o in answered if o.response and D_LABEL.search(o.response.reason)
        ],
        wrong_lang_reasons=[
            o.case.id
            for o in answered
            if o.response and reason_lang(o.response.reason) != o.case.lang
        ],
        recall_hits=sum(bool(set(o.case.gold) & set(o.retrieved_keys)) for o in with_gold),
        recall_of=len(with_gold),
        input_tokens=known_sum(u.input_tokens for u in usages),
        cached_tokens=known_sum(u.cached_input_tokens for u in usages),
        output_tokens=known_sum(u.output_tokens for u in usages),
        cost=known_sum(u.cost_usd for u in usages),
        latency_median=percentile(llm_latency, 0.5),
        latency_p90=percentile(llm_latency, 0.9),
        calls=sum(r.attempts for r in responses)
        + sum(o.failure.attempts for o in outcomes if o.failure),
        failures=failures,
        misses=[
            f"{o.case.id} {SHORT[o.case.label]}->{SHORT[predicted(o)]}"
            for o in tried
            if predicted(o) != o.case.label
        ],
    )


def _ratio(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b:.0%})" if b else DASH


def summary_lines(s: Summary, context: Context, no_llm: bool) -> list[str]:
    recall = (
        f"retrieval recall: {_ratio(s.recall_hits, s.recall_of)} claims, a gold post retrieved"
        if context == "retrieved"
        else "retrieval recall: n/a (whole archive given)"
    )
    if no_llm:
        return [recall]
    lines = [f"accuracy: {_ratio(s.correct, s.total)}"]
    lines.append(
        "  per label: "
        + ", ".join(
            f"{SHORT[label]} {_ratio(*s.per_label[label])}"
            for label in LABELS
            if label in s.per_label
        )
    )
    cols = [*LABELS, "failed"]
    lines.append("  gold \\ got   " + " ".join(f"{SHORT[c]:>5}" for c in cols))
    for label in LABELS:
        if label in s.per_label:
            row = s.confusion[label]
            lines.append(f"  {SHORT[label]:12}" + " ".join(f"{row.get(c, 0):>5}" for c in cols))
    lines += [
        f"citation precision: {_ratio(s.gold_quotes, s.labelled_quotes)} kept quotes from a gold "
        f"post (supported/contradicted claims); {s.nee_quotes} kept on not_enough_evidence claims",
        f"quotes dropped by the check: {s.dropped}; verdicts downgraded: {s.downgraded}",
        f"reasons with a D-label: {len(s.d_label_reasons)}"
        + (f" ({', '.join(s.d_label_reasons)})" if s.d_label_reasons else ""),
        f"reasons not in the claim's language: {len(s.wrong_lang_reasons)}"
        + (f" ({', '.join(s.wrong_lang_reasons)})" if s.wrong_lang_reasons else ""),
        recall,
        f"tokens: input {s.input_tokens.text()}, cached {s.cached_tokens.text()}, "
        f"output {s.output_tokens.text()}",
        "LLM latency: median "
        + (DASH if s.latency_median is None else f"{s.latency_median} ms")
        + ", p90 "
        + (DASH if s.latency_p90 is None else f"{s.latency_p90} ms"),
        f"cost (estimate from the price table): {s.cost.text(lambda v: f'${v:.4f}')}; "
        f"LLM calls {s.calls}",
        "failed: " + (", ".join(f"{k} {v}" for k, v in sorted(s.failures.items())) or "0"),
        "misses: " + (", ".join(s.misses) or "-"),
    ]
    return lines


def report(run: EvalRun) -> list[str]:
    f = run.flags
    head = (
        f"eval claims: split {f.split}, {f.provider}/{f.model}, context {f.context}, "
        f"thinking {f.thinking}, layout {f.layout}, max_output_tokens {f.max_output_tokens}"
        + (f", top {f.top}" if f.context == "retrieved" else "")
        + (", no LLM" if f.no_llm else "")
    )
    lines = [head, f"commit {run.commit}, started {run.started_at.isoformat()}"]
    if run.stopped:
        lines.append(f"STOPPED: {run.stopped}")
    for n, outcomes in enumerate(run.runs, 1):
        done = len(outcomes)
        lines.append("")
        lines.append(f"run {n} of {len(run.runs)} ({done} of {run.claims} claims)")
        lines += ["  " + line for line in summary_lines(summarize(outcomes), f.context, f.no_llm)]
    if len(run.runs) > 1 and not f.no_llm:
        lines += [""] + spread_lines(run.runs)
    return lines


def spread_lines(runs: Sequence[Sequence[Outcome]]) -> list[str]:
    accs = [summarize(r) for r in runs]
    values = [s.correct / s.total for s in accs if s.total]
    lines = [
        "across runs: accuracy "
        + ", ".join(f"{s.correct}/{s.total}" for s in accs)
        + (
            f"; mean {statistics.mean(values):.1%}, min {min(values):.1%}, max {max(values):.1%}"
            if values
            else ""
        )
    ]
    verdicts: dict[str, list[str]] = {}
    for outcomes in runs:
        for o in outcomes:
            verdicts.setdefault(o.case.id, []).append(SHORT[predicted(o)])
    unstable = [f"{cid} {'/'.join(v)}" for cid, v in verdicts.items() if len(set(v)) > 1]
    lines.append(f"claims whose verdict changed between runs: {len(unstable)}")
    lines += [f"  {u}" for u in unstable]
    return lines


# -- running ---------------------------------------------------------------------------


def outcome(
    case: ClaimCase,
    keys: dict[uuid.UUID, str],
    started: float,
    clock: Callable[[], float],
    *,
    response: VerifyResponse | None = None,
    failure: Failure | None = None,
    retrieved: Sequence[uuid.UUID] = (),
) -> Outcome:
    if response is not None:
        retrieved = [d.document_id for d in response.retrieved]
    return Outcome(
        case=case,
        response=response,
        failure=failure,
        retrieved_keys=[keys[i] for i in retrieved],
        quote_keys=[keys[q.document_id] for q in response.quotes] if response else [],
        wall_ms=round((clock() - started) * 1000),
    )


def default_out(data_dir: Path, run: EvalRun) -> Path:
    f = run.flags
    stamp = run.started_at.strftime("%Y%m%dT%H%M%SZ")
    context = f.context if f.context == "all" or f.top == TOP_K else f"top{f.top}"
    kind = "nollm" if f.no_llm else f"{f.model}-{context}-{f.layout}-think{f.thinking}-x{f.repeat}"
    return data_dir / "eval-runs" / f"{stamp}-{f.split}-{kind}.json"


def provider_for(provider: Provider, thinking: Thinking) -> Provider:
    """Thinking on = the provider's own default: drop the field that turns it off
    (`thinking: disabled`), for this run only. The provider list is not changed."""
    if thinking == "off":
        return provider
    return replace(
        provider, extra_body={k: v for k, v in provider.extra_body.items() if k != "thinking"}
    )


def git_commit() -> str:
    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head + ("+dirty" if dirty else "")


def save(run: EvalRun, path: Path) -> None:
    """The whole run, rewritten after every claim, so a stopped run keeps what it paid for."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(run.model_dump_json(indent=1), encoding="utf-8")
    tmp.replace(path)


def load_run(path: Path) -> EvalRun:
    """A stored run. Runs from before 3-6 have no `context` / `given` on their
    responses: there `retrieved` listed every post given, in either context."""
    data = json.loads(path.read_text(encoding="utf-8"))
    for outcomes in data.get("runs", []):
        for o in outcomes:
            response = o.get("response")
            if response is not None and "context" not in response:
                response["context"] = data["flags"]["context"]
                response["given"] = len(response["retrieved"])
    return EvalRun.model_validate(data)


def run_claims(
    engine: Engine,
    encoder: QueryEncoder,
    client: httpx.Client,
    provider: Provider,
    key: str,
    cases: Sequence[ClaimCase],
    run: EvalRun,
    *,
    timeout_ms: int,
    on_outcome: Callable[[EvalRun, Outcome], None] = lambda run, o: None,
    clock: Callable[[], float] = time.perf_counter,
) -> EvalRun:
    """Every case `run.flags.repeat` times, in order, no pause. A refused key, an empty
    balance, a provider rate limit or a database error stops the run (recorded in
    `run.stopped`); any other failure is recorded and the run goes on."""
    f = run.flags
    keys = document_keys(engine)
    for _ in range(f.repeat):
        outcomes: list[Outcome] = []
        run.runs.append(outcomes)
        for case in cases:
            started = clock()
            try:
                if f.no_llm:
                    docs, _ = given_documents(
                        engine, encoder, case.claim, timeout_ms, f.context, f.top
                    )
                    o = outcome(case, keys, started, clock, retrieved=[d.document_id for d in docs])
                else:
                    response = verify(
                        engine, encoder, client, provider, f.model, key, case.claim, case.lang,
                        timeout_ms=timeout_ms, context=f.context, top=f.top,
                        max_output_tokens=f.max_output_tokens, clock=clock,
                        docs_first=f.layout == "docs-first",
                    )  # fmt: skip
                    o = outcome(case, keys, started, clock, response=response)
            except AgentFailure as exc:
                failure = Failure(
                    kind=exc.kind, message=str(exc), attempts=exc.attempts, raw=exc.raw
                )
                o = outcome(case, keys, started, clock, failure=failure)
                if exc.kind in STOP_KINDS:
                    run.stopped = f"{case.id}: {exc.kind}: {exc}"
            except SearchError as exc:
                failure = Failure(kind="search_error", message=str(exc), attempts=0)
                o = outcome(case, keys, started, clock, failure=failure)
                run.stopped = f"{case.id}: search_error: {exc}"
            outcomes.append(o)
            on_outcome(run, o)
            if run.stopped:
                return run
    return run

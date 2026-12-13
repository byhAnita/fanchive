"""One real DeepSeek call (DESIGN 10.1, 3-3 details). Deselected by default; spends
the key owner's credits, so each run is their call:

    DEEPSEEK_API_KEY=... uv run pytest -m live -s

Settles what the docs leave open: whether `thinking: disabled` is accepted, and what
the response's `model` field says. The key is read from the shell, never a file.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest

from fanchive.agent.citations import check
from fanchive.agent.llm import chat, make_client
from fanchive.agent.prompt import PromptDoc, render
from fanchive.agent.providers import DEEPSEEK, estimate_cost
from fanchive.agent.verify import MAX_OUTPUT_TOKENS, parse_answer
from fanchive.normalize.text import normalize

pytestmark = pytest.mark.live


def test_one_real_verify_call():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        pytest.fail("set DEEPSEEK_API_KEY in the shell to run the live test")
    text = "今天第一次去北京录节目"
    doc = PromptDoc(
        ref="D1", document_id=uuid.uuid4(), published_at=datetime(2009, 5, 1, tzinfo=UTC),
        platform="blog", role="idol", source_key="sina_blog:1", title=None, text=text,
        title_norm=None, text_norm=normalize(text),
    )  # fmt: skip
    claim = "她 2008 年第一次去北京"
    with make_client() as client:
        reply = chat(client, DEEPSEEK, DEEPSEEK.default_model, key, render(claim, [doc], "zh"),
                     MAX_OUTPUT_TOKENS)  # fmt: skip
    answer, _ = parse_answer(reply.content, {"D1"})
    kept, dropped = check(answer.quotes, {"D1": doc})
    u = reply.usage
    cost = estimate_cost(DEEPSEEK, DEEPSEEK.default_model, u.input_tokens,
                         u.cached_input_tokens, u.output_tokens, datetime.now(UTC))  # fmt: skip
    print(
        f"\nreported_model={reply.reported_model} verdict={answer.verdict} "
        f"quotes_kept={len(kept)} dropped={dropped} input={u.input_tokens} "
        f"cached={u.cached_input_tokens} output={u.output_tokens} "
        f"latency_ms={reply.latency_ms} cost_usd={cost}\nreason={answer.reason}"
    )
    assert answer.verdict in ("contradicted", "not_enough_evidence", "supported")
